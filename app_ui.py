import os
import tempfile
import streamlit as st
from cryptography.exceptions import InvalidTag
from client_cli import CloudClient
from crypto_core import CryptoCore
import requests

API_URL = "http://localhost:8000"

st.set_page_config(page_title="CSE Cloud Storage", page_icon="🔐", layout="wide")
st.title("🔐 Lưu trữ Đám mây Mã hóa Phía Người dùng (CSE)")
st.caption("Mã hóa AES-256-GCM & AES-SIV tại Client | Khóa không rời thiết bị | Chia sẻ RSA-OAEP")

# --- THANH BÊN: ĐĂNG NHẬP / ĐĂNG KÝ TÀI KHOẢN ---
with st.sidebar:
    st.header("👤 Tài khoản Client")
    username = st.text_input("Tên người dùng (VD: alice, bob)", value="alice")
    password = st.text_input("Mật khẩu mở khóa Private Key", type="password", value="AliceSecret@123")

    col1, col2 = st.columns(2)
    with col1:
        if st.button("Đăng ký mới", use_container_width=True):
            try:
                client = CloudClient(username, password)
                client.register()
                st.success(f"Đã tạo khóa cục bộ & đăng ký '{username}'!")
            except Exception as e:
                st.error(f"Lỗi đăng ký: {e}")

    with col2:
        if st.button("Đăng nhập", type="primary", use_container_width=True):
            try:
                # Kiểm tra mở khóa Private Key cục bộ bằng mật khẩu
                CryptoCore.load_private_key(username, password)
                st.session_state["user"] = username
                st.session_state["pass"] = password
                st.success(f"Xin chào, {username}!")
            except Exception as e:
                st.error(f"Sai mật khẩu hoặc chưa đăng ký: {e}")

    if "user" in st.session_state:
        st.info(f"Đang đăng nhập: **{st.session_state['user']}**\n\n🔑 *Private Key đang giải mã cục bộ trên RAM*")

# --- KHU VỰC CHÍNH KHI ĐÃ ĐĂNG NHẬP ---
if "user" not in st.session_state:
    st.warning("👈 Vui lòng Đăng ký hoặc Đăng nhập ở thanh bên trái để bắt đầu.")
    st.stop()

current_user = st.session_state["user"]
current_pass = st.session_state["pass"]
client = CloudClient(current_user, current_pass)

tab1, tab2, tab3 = st.tabs(["📤 Tải tệp lên (Mã hóa)", "📂 Kho tệp & Tải về", "🤝 Chia sẻ & Thu hồi quyền"])

# === TAB 1: UPLOAD ===
with tab1:
    st.subheader("Tải tệp từ máy tính lên Cloud")
    uploaded_file = st.file_uploader("Chọn tệp bất kỳ từ máy tính của bạn", type=None)

    if uploaded_file is not None:
        st.write(f"**Tệp đã chọn:** `{uploaded_file.name}` ({uploaded_file.size / 1024:.2f} KB)")
        if st.button("🔒 Mã hóa & Tải lên Cloud", type="primary"):
            with st.spinner("Đang sinh DEK, mã hóa tên tệp (AES-SIV) và nội dung (AES-256-GCM)..."):
                try:
                    # Lưu tạm giữ đúng tên tệp gốc để client mã hóa tên tệp
                    temp_dir = tempfile.mkdtemp()
                    temp_path = os.path.join(temp_dir, uploaded_file.name)
                    with open(temp_path, "wb") as f:
                        f.write(uploaded_file.getbuffer())

                    file_id = client.upload_file(temp_path)
                    os.remove(temp_path)
                    st.success(f"✅ Tải lên thành công! Mã tệp (File ID): **{file_id}**")
                    st.info("💡 Bạn có thể mở RustFS Console để kiểm tra: tên tệp và nội dung trên Bucket đã bị mã hóa hoàn toàn.")
                except Exception as e:
                    st.error(f"Lỗi khi tải lên: {e}")

# === TAB 2: DANH SÁCH & DOWNLOAD ===
with tab2:
    st.subheader(f"Danh sách tệp của {current_user} (Tên tệp đã giải mã cục bộ)")
    if st.button("🔄 Làm mới danh sách"):
        st.rerun()

    try:
        sk = CryptoCore.load_private_key(current_user, current_pass)
        items = requests.get(f"{API_URL}/files/{current_user}").json()

        if not items:
            st.info("Chưa có tệp nào trong kho lưu trữ hoặc được chia sẻ với bạn.")
        else:
            for item in items:
                dek = CryptoCore.unwrap_dek(item["wrapped_dek"], sk)
                _, k_siv = CryptoCore.derive_subkeys(dek)
                orig_name = CryptoCore.decrypt_filename(item["cloud_object_name"], k_siv)

                with st.container(border=True):
                    c1, c2, c3 = st.columns([3, 2, 2])
                    c1.markdown(f"**📄 {orig_name}**\n\n`ID: {item['file_id']}` | Chủ sở hữu: `{item['owner']}`")
                    c2.caption(f"Tên trên Cloud:\n`{item['cloud_object_name'][:28]}...`")

                    with c3:
                        if st.button("⬇️ Tải về & Giải mã", key=f"dl_{item['file_id']}", use_container_width=True):
                            try:
                                out_path = client.download_file(item["file_id"], output_dir="./downloads")
                                with open(out_path, "rb") as f:
                                    st.download_button(
                                        label="💾 Lưu tệp bản rõ về máy",
                                        data=f.read(),
                                        file_name=orig_name,
                                        key=f"save_{item['file_id']}",
                                        use_container_width=True,
                                    )
                                st.success("Xác thực toàn vẹn GCM Tag thành công!")
                            except InvalidTag:
                                st.error("🚨 CẢNH BÁO: Tệp trên Cloud đã bị sửa đổi trái phép (Lỗi xác thực toàn vẹn)!")
                            except Exception as e:
                                st.error(f"Lỗi: {e}")
    except Exception as e:
        st.error(f"Không thể tải danh sách tệp: {e}")

# === TAB 3: CHIA SẺ & THU HỒI QUYỀN ===
with tab3:
    st.subheader("Quản lý chia sẻ & Thu hồi quyền truy cập")
    try:
        sk = CryptoCore.load_private_key(current_user, current_pass)
        items = requests.get(f"{API_URL}/files/{current_user}").json()
        owned_files = [i for i in items if i["owner"] == current_user]

        if not owned_files:
            st.info("Bạn chưa sở hữu tệp nào để chia sẻ.")
        else:
            file_options = {}
            for item in owned_files:
                dek = CryptoCore.unwrap_dek(item["wrapped_dek"], sk)
                _, k_siv = CryptoCore.derive_subkeys(dek)
                orig_name = CryptoCore.decrypt_filename(item["cloud_object_name"], k_siv)
                file_options[f"{orig_name} (ID: {item['file_id']})"] = item["file_id"]

            selected_label = st.selectbox("Chọn tệp bạn sở hữu:", list(file_options.keys()))
            selected_fid = file_options[selected_label]

            col_share, col_revoke = st.columns(2)

            # Cột Chia sẻ
            with col_share:
                st.markdown("#### ➕ Chia sẻ cho người nhận")
                target_user = st.text_input("Tên tài khoản người nhận (VD: bob)", value="bob")
                if st.button("🔑 Bọc khóa RSA & Chia sẻ", type="primary"):
                    try:
                        client.share_file(selected_fid, target_user)
                        st.success(f"Đã bọc DEK bằng Public Key của '{target_user}' và chia sẻ thành công!")
                    except Exception as e:
                        st.error(f"Lỗi chia sẻ: {e}")

            # Cột Thu hồi quyền
            with col_revoke:
                st.markdown("#### 🚫 Thu hồi quyền truy cập")
                recipients = requests.get(f"{API_URL}/files/{selected_fid}/recipients").json()["recipients"]
                shared_others = [u for u in recipients if u != current_user]

                if not shared_others:
                    st.caption("Tệp này hiện chưa chia sẻ cho ai khác.")
                else:
                    revoke_target = st.selectbox("Chọn người dùng cần thu hồi:", shared_others)
                    if st.button("🗑️ Thu hồi & Tái mã hóa tệp"):
                        with st.spinner("Đang thu hồi quyền, sinh DEK mới và tái mã hóa tệp trên Cloud..."):
                            try:
                                client.revoke_access(selected_fid, revoke_target)
                                st.success(f"Đã thu hồi quyền của '{revoke_target}' và tái mã hóa tệp với khóa mới!")
                            except Exception as e:
                                st.error(f"Lỗi thu hồi: {e}")
    except Exception as e:
        st.error(f"Lỗi: {e}")
