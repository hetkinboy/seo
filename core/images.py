from __future__ import annotations
import os, io, requests, re
from typing import Dict, Optional, List
from PIL import Image, ImageDraw, ImageFont
from slugify import slugify

from .ai_images import generate_ai_images

PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "")
UNSPLASH_ACCESS_KEY = os.getenv("UNSPLASH_ACCESS_KEY", "")

def fetch_image_from_pexels(query: str) -> Optional[Dict]:
    if not PEXELS_API_KEY:
        return None
    try:
        headers = {"Authorization": PEXELS_API_KEY}
        r = requests.get(
            "https://api.pexels.com/v1/search",
            params={"query": query, "per_page": 1},
            headers=headers, timeout=30
        )
        if r.status_code == 200:
            data = r.json()
            photos = data.get("photos", [])
            if photos:
                url = photos[0]["src"]["large"]
                img = requests.get(url, timeout=30).content
                return {"bytes": img, "filename": f"{slugify(query)}-pexels.jpg", "mime": "image/jpeg", "source": "pexels"}
    except Exception:
        pass
    return None

def fetch_image_from_unsplash(query: str) -> Optional[Dict]:
    if not UNSPLASH_ACCESS_KEY:
        return None
    try:
        r = requests.get(
            "https://api.unsplash.com/search/photos",
            params={"query": query, "per_page": 1, "client_id": UNSPLASH_ACCESS_KEY},
            timeout=30
        )
        if r.status_code == 200:
            data = r.json()
            results = data.get("results", [])
            if results:
                url = results[0]["urls"]["regular"]
                img = requests.get(url, timeout=30).content
                return {"bytes": img, "filename": f"{slugify(query)}-unsplash.jpg", "mime": "image/jpeg", "source": "unsplash"}
    except Exception:
        pass
    return None

def generate_placeholder_image(title: str, size=(1280, 720), bg=(17, 24, 39), fg=(255, 255, 255)) -> Dict:
    img = Image.new("RGB", size, color=bg)
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 56)
    except Exception:
        font = ImageFont.load_default()
    text = (title or "Featured Image")[:80]
    bbox = d.textbbox((0, 0), text, font=font)
    w = bbox[2] - bbox[0]
    h = bbox[3] - bbox[1]
    x = (size[0] - w) // 2
    y = (size[1] - h) // 2
    d.text((x, y), text, font=font, fill=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return {"bytes": buf.getvalue(), "filename": f"{slugify(title or 'featured')}-placeholder.jpg", "mime": "image/jpeg", "source": "placeholder"}

def get_feature_image(keyword: str, hint: str, title: str, ai_first: bool = True) -> Dict:
    q = (keyword or "").strip() or (hint or "").strip() or (title or "").strip() or "blog"
    if ai_first:
        try:
            imgs = generate_ai_images(f"Ảnh minh hoạ đẹp, chất lượng cao cho chủ đề: {q}", n=1)
            if imgs:
                imgs[0]["source"] = "whomeai"
                return imgs[0]
        except Exception:
            pass
    return (
        fetch_image_from_pexels(q)
        or fetch_image_from_unsplash(q)
        or generate_placeholder_image(title or q)
    )

def _figure_block(url: str, alt: str) -> str:
    return f'<figure class="wp-block-image is-resized"><img src="{url}" alt="{alt}" loading="lazy" /></figure>\n'

def inject_inline_images_html(content_md: str, uploaded_urls: List[str]) -> str:
    """
    Chèn ảnh:
    - 1 ảnh đầu bài (trước nội dung)
    - 1 ảnh sau heading H2 đầu tiên (nếu có)
    - các ảnh còn lại chèn cuối bài
    """
    if not uploaded_urls:
        return content_md

    parts = [ _figure_block(uploaded_urls[0], "minh hoạ 1") ]

    body = content_md
    # sau H2 đầu tiên
    h2_match = re.search(r"(^|\n)##\s+.+", body)
    inserted_second = False
    if len(uploaded_urls) >= 2 and h2_match:
        pos = h2_match.end()
        body = body[:pos] + "\n\n" + _figure_block(uploaded_urls[1], "minh hoạ 2") + body[pos:]
        inserted_second = True

    # các ảnh còn lại xuống cuối
    tail_urls = uploaded_urls[2:] if inserted_second else uploaded_urls[1:]
    for i, url in enumerate(tail_urls, start=3 if inserted_second else 2):
        body += "\n\n" + _figure_block(url, f"minh hoạ {i}")

    return "".join(parts) + body
