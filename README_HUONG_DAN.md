# HƯỚNG DẪN CHẠY THỬ NGHIỆM ĐỒ ÁN

## 1. Yêu cầu môi trường
- Đã cài đặt Python 3.10+ và Docker Desktop (đang bật).
- Cài đặt thư viện (chỉ chạy 1 lần đầu):
  `python -m venv .venv`
  `.\.venv\Scripts\python.exe -m pip install fastapi uvicorn cryptography boto3 requests pydantic streamlit`

## 2. Khởi chạy nhanh (1-Click)
- Nháy đúp vào tệp **`START_DEMO.bat`**.
- Hệ thống tự động khởi chạy Cloud Storage (cổng 9000/9001), Metadata Server (cổng 8000) và mở giao diện người dùng tại **`http://localhost:8501`**.

## 3. Kịch bản kiểm tra nhanh
1. **Đăng ký người dùng:** Ở thanh bên trái, nhập `bob` -> bấm **Đăng ký mới**. Tiếp theo nhập `alice` -> bấm **Đăng ký mới** -> bấm **Đăng nhập**.
2. **Mã hóa & Tải lên:** Vào tab **Tải tệp lên**, chọn tệp bất kỳ và bấm **Mã hóa & Tải lên Cloud**.
3. **Kiểm chứng Cloud chỉ thấy bản mã:** Mở `http://localhost:9001` (`admin` / `password123`) -> mở bucket `secure-cloud-bucket` để kiểm tra tên tệp và nội dung đã bị mã hóa hoàn toàn.
4. **Chia sẻ & Thu hồi quyền:** Vào tab **Chia sẻ & Thu hồi quyền**, chia sẻ tệp cho `bob`, đăng nhập `bob` để kiểm tra tải về thành công, sau đó quay lại `alice` bấm **Thu hồi & Tái mã hóa tệp**.
5. **Chạy đo tốc độ & kiểm thử toàn vẹn tự động:** Chạy lệnh `.\.venv\Scripts\python.exe benchmark.py`.