import os
import time
from cryptography.exceptions import InvalidTag
from client_cli import CloudClient, BUCKET_NAME


def run_functional_tests():
    print("==========================================================")
    print("1. KIỂM THỬ CHỨC NĂNG BẢO MẬT, CHIA SẺ, THU HỒI & TOÀN VẸN")
    print("==========================================================")
    alice = CloudClient("alice", "AliceSecret@123")
    bob = CloudClient("bob", "BobSecret@123")

    alice.register()
    bob.register()

    # Tạo tệp mẫu nhạy cảm
    sample_file = "Hop_dong_kinh_te_2026.txt"
    with open(sample_file, "w", encoding="utf-8") as f:
        f.write("Nội dung bí mật: Chuyển khoản 500.000.000 VNĐ cho dự án nghiên cứu.")

    # Alice tải lên -> Bạn có thể mở MinIO Console (http://localhost:9001) lúc này để chụp ảnh Bucket!
    file_id = alice.upload_file(sample_file)

    # Alice chia sẻ cho Bob -> Bob tải về thành công
    alice.share_file(file_id, "bob")
    bob.list_files()
    bob.download_file(file_id)

    # Alice thu hồi quyền của Bob -> Bob thử tải lại sẽ bị chặn
    alice.revoke_access(file_id, "bob")
    try:
        bob.download_file(file_id)
    except PermissionError as e:
        print(f"[OK] Kiểm thử thu hồi quyền thành công: {e}")

    # Kiểm thử toàn vẹn: Cố tình sửa 1 byte trên MinIO rồi Alice tải về
    items = alice.list_files()
    cloud_name = items[0]["cloud_object_name"]
    corrupted_data = bytearray(
        alice.s3.get_object(Bucket=BUCKET_NAME, Key=cloud_name)["Body"].read()
    )
    corrupted_data[-1] ^= 0xFF  # Đảo bit cuối cùng của bản mã / GCM Tag
    alice.s3.put_object(Bucket=BUCKET_NAME, Key=cloud_name, Body=bytes(corrupted_data))

    try:
        alice.download_file(file_id)
    except InvalidTag:
        print("[OK] Kiểm thử toàn vẹn thành công: AES-GCM phát hiện dữ liệu bị sửa đổi (InvalidTag)!")


def run_performance_benchmark():
    print("\n==========================================================")
    print("2. ĐO TỐC ĐỘ UPLOAD / DOWNLOAD (KHÔNG MÃ HÓA VS MÃ HÓA CSE)")
    print("==========================================================")
    alice = CloudClient("alice", "AliceSecret@123")
    sizes_mb = [1, 10, 50, 100, 200]

    print(f"{'Kích thước':<12} | {'Plain Up (s)':<13} | {'CSE Up (s)':<12} | {'Plain Down (s)':<15} | {'CSE Down (s)':<13}")
    print("-" * 75)

    for size in sizes_mb:
        temp_file = f"bench_{size}MB.bin"
        raw_bytes = os.urandom(size * 1024 * 1024)
        with open(temp_file, "wb") as f:
            f.write(raw_bytes)

        # 1. Đo Upload KHÔNG mã hóa trực tiếp lên MinIO
        t0 = time.perf_counter()
        alice.s3.put_object(Bucket=BUCKET_NAME, Key=f"plain_{temp_file}", Body=raw_bytes)
        plain_up = time.perf_counter() - t0

        # 2. Đo Download KHÔNG mã hóa
        t0 = time.perf_counter()
        _ = alice.s3.get_object(Bucket=BUCKET_NAME, Key=f"plain_{temp_file}")["Body"].read()
        plain_down = time.perf_counter() - t0

        # 3. Đo Upload CÓ MÃ HÓA phía Client (CSE)
        t0 = time.perf_counter()
        fid = alice.upload_file(temp_file)
        cse_up = time.perf_counter() - t0

        # 4. Đo Download CÓ GIẢI MÃ phía Client (CSE)
        t0 = time.perf_counter()
        alice.download_file(fid)
        cse_down = time.perf_counter() - t0

        print(f"{str(size) + ' MB':<12} | {plain_up:<13.4f} | {cse_up:<12.4f} | {plain_down:<15.4f} | {cse_down:<13.4f}")

        # Dọn dẹp tệp tạm
        os.remove(temp_file)


if __name__ == "__main__":
    run_functional_tests()
    run_performance_benchmark()
