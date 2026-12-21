import os
import json
import base64
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.ciphers.aead import AESGCM, AESSIV

KEYSTORE_DIR = "./client_keystore"
os.makedirs(KEYSTORE_DIR, exist_ok=True)


class CryptoCore:
    # 1. Sinh cặp khóa RSA-2048 và lưu Private Key cục bộ (mã hóa bằng mật khẩu qua PBKDF2)
    @staticmethod
    def generate_and_save_keys(username: str, password: str) -> str:
        private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public_key = private_key.public_key()

        salt = os.urandom(16)
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=600_000,
        )
        kek = kdf.derive(password.encode("utf-8"))

        pem_private = private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )

        nonce = os.urandom(12)
        encrypted_sk = AESGCM(kek).encrypt(nonce, pem_private, None)

        keystore_path = os.path.join(KEYSTORE_DIR, f"{username}_keystore.json")
        with open(keystore_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "salt": base64.b64encode(salt).decode("ascii"),
                    "nonce": base64.b64encode(nonce).decode("ascii"),
                    "encrypted_sk": base64.b64encode(encrypted_sk).decode("ascii"),
                },
                f,
            )

        pem_public = public_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        ).decode("utf-8")
        return pem_public

    # 2. Mở khóa Private Key cục bộ từ mật khẩu người dùng
    @staticmethod
    def load_private_key(username: str, password: str):
        keystore_path = os.path.join(KEYSTORE_DIR, f"{username}_keystore.json")
        if not os.path.exists(keystore_path):
            raise FileNotFoundError(f"Không tìm thấy khóa cục bộ của {username} trên máy này!")

        with open(keystore_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        salt = base64.b64decode(data["salt"])
        nonce = base64.b64decode(data["nonce"])
        encrypted_sk = base64.b64decode(data["encrypted_sk"])

        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=600_000,
        )
        kek = kdf.derive(password.encode("utf-8"))
        pem_private = AESGCM(kek).decrypt(nonce, encrypted_sk, None)
        return serialization.load_pem_private_key(pem_private, password=None)

    # 3. Dẫn xuất khóa con K_GCM (256-bit) và K_SIV (512-bit) từ DEK bằng HKDF
    @staticmethod
    def derive_subkeys(dek: bytes):
        k_gcm = HKDF(
            algorithm=hashes.SHA256(), length=32, salt=None, info=b"file-content-gcm"
        ).derive(dek)
        k_siv = HKDF(
            algorithm=hashes.SHA256(), length=64, salt=None, info=b"file-name-siv"
        ).derive(dek)
        return k_gcm, k_siv

    # 4. Mã hóa tên tệp bằng AES-SIV + Base64 URL-safe
    @staticmethod
    def encrypt_filename(filename: str, k_siv: bytes) -> str:
        ct = AESSIV(k_siv).encrypt(filename.encode("utf-8"), None)
        return base64.urlsafe_b64encode(ct).decode("ascii") + ".enc"

    @staticmethod
    def decrypt_filename(enc_filename: str, k_siv: bytes) -> str:
        raw_b64 = enc_filename.removesuffix(".enc")
        ct = base64.urlsafe_b64decode(raw_b64.encode("ascii"))
        return AESSIV(k_siv).decrypt(ct, None).decode("utf-8")

    # 5. Mã hóa nội dung tệp bằng AES-256-GCM (Gói tin: [Nonce 12B | Ciphertext + Tag 16B])
    @staticmethod
    def encrypt_content(plaintext: bytes, k_gcm: bytes) -> bytes:
        nonce = os.urandom(12)
        ciphertext_with_tag = AESGCM(k_gcm).encrypt(nonce, plaintext, None)
        return nonce + ciphertext_with_tag

    @staticmethod
    def decrypt_content(package: bytes, k_gcm: bytes) -> bytes:
        nonce = package[:12]
        ciphertext_with_tag = package[12:]
        # Hàm decrypt tự động kiểm tra GCM Tag; ném ngoại lệ InvalidTag nếu bị sửa 1 bit
        return AESGCM(k_gcm).decrypt(nonce, ciphertext_with_tag, None)

    # 6. Bọc và mở bọc DEK bằng RSA-OAEP
    @staticmethod
    def wrap_dek(dek: bytes, recipient_public_pem: str) -> str:
        pub_key = serialization.load_pem_public_key(recipient_public_pem.encode("utf-8"))
        wrapped = pub_key.encrypt(
            dek,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None,
            ),
        )
        return base64.b64encode(wrapped).decode("ascii")

    @staticmethod
    def unwrap_dek(wrapped_dek_b64: str, private_key) -> bytes:
        wrapped = base64.b64decode(wrapped_dek_b64)
        return private_key.decrypt(
            wrapped,
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None,
            ),
        )
