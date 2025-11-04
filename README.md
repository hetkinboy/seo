
# SEO Writer GUI (v2) — Gemini 2.5 + WordPress + JSON log + Ảnh featured

**Mới trong v2:**
- Lưu mỗi bài vào `data/<slug>.json` và thêm 1 dòng vào `data/records.jsonl` (log).
- Tự tìm/tạo **ảnh đại diện** và upload lên WordPress:
  - Ưu tiên **Pexels API** (`PEXELS_API_KEY`)
  - Sau đó **Unsplash** (`UNSPLASH_ACCESS_KEY`)
  - Nếu không có khóa API, tạo **ảnh placeholder** (Pillow) có tiêu đề.
- Gắn `featured_media` khi đăng bài.

## Cài đặt
```bash
python -m venv .venv
# Windows: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # điền các biến
mkdir -p data
```

## Chạy
```bash
streamlit run app.py
```

## .env
```
GOOGLE_API_KEY=your_google_api_key
GEMINI_MODEL=gemini-2.5-pro
WP_SITE=https://your-wordpress-site.com
WP_USER=your-wp-username
WP_APP_PASSWORD=your-application-password
APP_TIMEZONE=Asia/Ho_Chi_Minh

# optional (để lấy ảnh đẹp tự động)
PEXELS_API_KEY=your_pexels_api_key
UNSPLASH_ACCESS_KEY=your_unsplash_access_key

# optional
DATA_DIR=data
```

## Ghi chú
- Nếu không có Pexels/Unsplash key, app sẽ sinh ảnh placeholder (JPG 1280x720) rồi upload.
- Mỗi lần tạo/đăng bài, JSON chi tiết (meta, nội dung, schema, WP response, ảnh) sẽ lưu trong thư mục `data`.
- Scheduler chạy trong ứng dụng; để 24/7, nên deploy trên server.
