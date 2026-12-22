import os
import boto3
import requests
from botocore.client import Config
from crypto_core import CryptoCore

API_URL = "http://localhost:8000"
MINIO_ENDPOINT = "http://localhost:9000"
BUCKET_NAME = "secure-cloud-bucket"


class CloudClient:
    def __init__(self, username: str, password: str):
        self.username = username
        self.password = password
        self.s3 = boto3.client(
            "s3",
            endpoint_url=MINIO_ENDPOINT,
            aws_access_key_id="admin",
            aws_secret_access_key="password123",
            config=Config(signature_version="s3v4"),
            region_name="us-east-1",
        )
        # Tự động tạo Bucket nếu chưa có
        existing = [b["Name"] for b in self.s3.list_buckets().get("Buckets", [])]
        if BUCKET_NAME not in existing:
            self.s3.create_bucket(Bucket=BUCKET_NAME)

    def register(self):
        pub_pem = CryptoCore.generate_and_save_keys(self.username, self.password)
        res = requests.post(
            f"{API_URL}/register", json={"username": self.username, "public_key": pub_pem}
        )
        res.raise_for_status()
        print(f"[+] Đã đăng ký '{self.username}'. Private Key lưu cục bộ, Public Key đã gửi lên Server.")

    def upload_file(self, local_filepath: str) -> str:
        filename = os.path.basename(local_filepath)
        with open(local_filepath, "rb") as f:
            plaintext = f.read()

        # 1. Sinh DEK ngẫu nhiên & dẫn xuất khóa con
        dek = os.urandom(32)
        k_gcm, k_siv = CryptoCore.derive_subkeys(dek)

        # 2. Mã hóa tên tệp (AES-SIV) & nội dung (AES-256-GCM)
        cloud_obj_name = CryptoCore.encrypt_filename(filename, k_siv)
        encrypted_payload = CryptoCore.encrypt_content(plaintext, k_gcm)

        # 3. Bọc DEK bằng Public Key của chính chủ sở hữu
        pub_pem = requests.get(f"{API_URL}/users/{self.username}/public_key").json()["public_key"]
        wrapped_dek = CryptoCore.wrap_dek(dek, pub_pem)

        # 4. Tải bản mã lên MinIO & lưu metadata lên Server
        self.s3.put_object(Bucket=BUCKET_NAME, Key=cloud_obj_name, Body=encrypted_payload)
        res = requests.post(
            f"{API_URL}/files",
            json={
                "owner": self.username,
                "cloud_object_name": cloud_obj_name,
                "wrapped_dek": wrapped_dek,
            },
        ).json()
        print(f"[+] Upload thành công! File ID: {res['file_id']} | Tên trên Bucket: {cloud_obj_name}")
        return res["file_id"]

    def list_files(self):
        sk = CryptoCore.load_private_key(self.username, self.password)
        items = requests.get(f"{API_URL}/files/{self.username}").json()
        print(f"\n--- Danh sách tệp của {self.username} ---")
        for item in items:
            dek = CryptoCore.unwrap_dek(item["wrapped_dek"], sk)
            _, k_siv = CryptoCore.derive_subkeys(dek)
            orig_name = CryptoCore.decrypt_filename(item["cloud_object_name"], k_siv)
            print(f"ID: {item['file_id']} | Chủ sở hữu: {item['owner']} | Tên gốc: {orig_name}")
        return items

    def download_file(self, file_id: str, output_dir: str = "./downloads"):
        os.makedirs(output_dir, exist_ok=True)
        sk = CryptoCore.load_private_key(self.username, self.password)
        items = requests.get(f"{API_URL}/files/{self.username}").json()
        target = next((x for x in items if x["file_id"] == file_id), None)
        if not target:
            raise PermissionError("Bạn không có quyền truy cập tệp này hoặc tệp đã bị thu hồi quyền!")

        dek = CryptoCore.unwrap_dek(target["wrapped_dek"], sk)
        k_gcm, k_siv = CryptoCore.derive_subkeys(dek)
        orig_name = CryptoCore.decrypt_filename(target["cloud_object_name"], k_siv)

        obj = self.s3.get_object(Bucket=BUCKET_NAME, Key=target["cloud_object_name"])
        encrypted_payload = obj["Body"].read()

        # Giải mã & Kiểm tra tính toàn vẹn tự động
        plaintext = CryptoCore.decrypt_content(encrypted_payload, k_gcm)
        out_path = os.path.join(output_dir, f"{self.username}_{orig_name}")
        with open(out_path, "wb") as f:
            f.write(plaintext)
        print(f"[+] Tải về & xác thực toàn vẹn thành công: {out_path}")
        return out_path

    def share_file(self, file_id: str, target_user: str):
        sk = CryptoCore.load_private_key(self.username, self.password)
        items = requests.get(f"{API_URL}/files/{self.username}").json()
        target = next((x for x in items if x["file_id"] == file_id), None)
        if not target:
            raise ValueError("Không tìm thấy tệp")

        # Mở bọc DEK bằng Private Key của mình, sau đó bọc lại bằng Public Key người nhận
        dek = CryptoCore.unwrap_dek(target["wrapped_dek"], sk)
        target_pub = requests.get(f"{API_URL}/users/{target_user}/public_key").json()["public_key"]
        wrapped_for_target = CryptoCore.wrap_dek(dek, target_pub)

        requests.post(
            f"{API_URL}/share",
            json={
                "file_id": file_id,
                "owner": self.username,
                "target_user": target_user,
                "wrapped_dek_for_target": wrapped_for_target,
            },
        ).raise_for_status()
        print(f"[+] Đã chia sẻ tệp {file_id} cho '{target_user}' bằng RSA-OAEP.")

    def revoke_access(self, file_id: str, revoked_user: str):
        sk = CryptoCore.load_private_key(self.username, self.password)
        items = requests.get(f"{API_URL}/files/{self.username}").json()
        target = next((x for x in items if x["file_id"] == file_id), None)

        # 1. Tải & giải mã tệp bằng DEK cũ
        old_dek = CryptoCore.unwrap_dek(target["wrapped_dek"], sk)
        old_k_gcm, old_k_siv = CryptoCore.derive_subkeys(old_dek)
        orig_name = CryptoCore.decrypt_filename(target["cloud_object_name"], old_k_siv)
        old_payload = self.s3.get_object(Bucket=BUCKET_NAME, Key=target["cloud_object_name"])["Body"].read()
        plaintext = CryptoCore.decrypt_content(old_payload, old_k_gcm)

        # 2. Sinh DEK MỚI hoàn toàn & tái mã hóa tệp (Active Re-encryption)
        new_dek = os.urandom(32)
        new_k_gcm, new_k_siv = CryptoCore.derive_subkeys(new_dek)
        new_cloud_name = CryptoCore.encrypt_filename(orig_name, new_k_siv)
        new_payload = CryptoCore.encrypt_content(plaintext, new_k_gcm)

        # Đẩy bản mã mới lên MinIO và xóa bản mã cũ
        self.s3.put_object(Bucket=BUCKET_NAME, Key=new_cloud_name, Body=new_payload)
        self.s3.delete_object(Bucket=BUCKET_NAME, Key=target["cloud_object_name"])

        # 3. Chỉ bọc DEK mới cho những người còn quyền hợp lệ
        recipients = requests.get(f"{API_URL}/files/{file_id}/recipients").json()["recipients"]
        remaining_users = [u for u in recipients if u != revoked_user]

        updated_wrapped_deks = {}
        for u in remaining_users:
            u_pub = requests.get(f"{API_URL}/users/{u}/public_key").json()["public_key"]
            updated_wrapped_deks[u] = CryptoCore.wrap_dek(new_dek, u_pub)

        requests.post(
            f"{API_URL}/revoke",
            json={
                "file_id": file_id,
                "owner": self.username,
                "target_user": revoked_user,
                "new_cloud_object_name": new_cloud_name,
                "updated_wrapped_deks": updated_wrapped_deks,
            },
        ).raise_for_status()
        print(f"[+] Đã thu hồi quyền của '{revoked_user}' và tái mã hóa tệp với khóa mới!")
