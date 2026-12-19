# Tra cứu Phiếu In Đơn Shopee (Desktop + Web Mobile)

Tool giúp người bán hàng Shopee lưu trữ và tìm kiếm nhanh phiếu in đơn (kể cả ảnh ghép 1–5 phiếu) theo **Mã vận đơn**, **Mã đơn hàng** hoặc **Tên người nhận**.

## 1. Chạy trên máy tính (Desktop App)
- Nhấp đúp `Mo_Tool_Tim_Don.bat` hoặc chạy:
  ```bash
  python app.py
  ```

## 2. Chạy bản Web Mobile ở máy tính
```bash
uvicorn web_app:app --host 0.0.0.0 --port 8000
```
Mở trình duyệt vào `http://localhost:8000` (hoặc dùng IP máy tính để mở trên điện thoại cùng WiFi).

## 3. Hướng dẫn đẩy lên GitHub & Deploy mở từ điện thoại mọi lúc

### Bước 1: Tạo 2 repository trên GitHub
1. **Repo 1 (Code app)**: Ví dụ `shopee-label-finder` (Public hoặc Private đều được) — đẩy toàn bộ thư mục code này lên.
2. **Repo 2 (Kho lưu ảnh riêng tư)**: Ví dụ `shopee-labels-data` — chọn **Private**, tick tạo sẵn file `README.md` (để có nhánh `main`).

### Bước 2: Tạo GitHub Personal Access Token
1. Vào GitHub -> **Settings** -> **Developer settings** -> **Personal access tokens** -> **Fine-grained tokens** -> **Generate new token**.
2. Chọn **Only select repositories** -> chọn repo `shopee-labels-data`.
3. Ở mục **Repository permissions** -> **Contents**: chọn **Read and write**.
4. Copy token vừa tạo.

### Bước 3: Deploy miễn phí từ GitHub (chọn 1 trong 2 nơi)
#### Cách A: Deploy lên **Hugging Face Spaces** (khuyên dùng, chạy Docker nhanh)
1. Đăng nhập [huggingface.co](https://huggingface.co) -> **New Space** -> chọn SDK: **Docker** (Blank).
2. Kết nối hoặc đẩy code lên Space, vào **Settings -> Variables and secrets** thêm:
   - `APP_PASSWORD`: mật khẩu đăng nhập web của bạn (ví dụ `123456`)
   - `GITHUB_STORAGE_REPO`: `ten-github-cua-ban/shopee-labels-data`
   - `GITHUB_TOKEN`: token đã tạo ở Bước 2
3. Mở link Space trên điện thoại và thêm ra màn hình chính (Add to Home Screen) để dùng như app!

#### Cách B: Deploy lên **Render.com**
1. Đăng nhập [render.com](https://render.com) -> **New + -> Web Service** -> chọn repo `shopee-label-finder` trên GitHub.
2. Environment: **Docker**.
3. Thêm các Environment Variables: `APP_PASSWORD`, `GITHUB_STORAGE_REPO`, `GITHUB_TOKEN`.
4. Bấm **Create Web Service** để nhận link `https://....onrender.com`.
