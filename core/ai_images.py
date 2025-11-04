from __future__ import annotations
import os, base64, requests
from typing import List, Dict
from slugify import slugify

API_URL = "https://api.whomeai.com/v1/images/generations"
API_KEY = os.getenv("WHOMEAI_API_KEY", "sk-demo")
DEFAULT_MODEL = os.getenv("WHOMEAI_MODEL", "nano-banana")
DEFAULT_SIZE = os.getenv("WHOMEAI_DEFAULT_SIZE", "1024x1024")

def generate_ai_images(prompt: str, n: int = 1, size: str = None, model: str = None) -> List[Dict]:
    """
    Gọi API whomeai.com để tạo ảnh AI từ prompt.
    Trả về danh sách dict: [{"bytes": ..., "filename": ..., "mime": "image/jpeg"}]
    """
    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model or DEFAULT_MODEL,
        "prompt": prompt,
        "n": int(n),
        "size": size or DEFAULT_SIZE
    }

    r = requests.post(API_URL, headers=headers, json=payload, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"WhomeAI HTTP {r.status_code}: {r.text[:400]}")
    data = r.json()
    results: List[Dict] = []
    for i, img in enumerate(data.get("data", []), start=1):
        if "b64_json" in img:
            img_bytes = base64.b64decode(img["b64_json"])
        elif "url" in img:
            img_bytes = requests.get(img["url"], timeout=60).content
        else:
            continue
        results.append({
            "bytes": img_bytes,
            "filename": f"{slugify(prompt) or 'ai-image'}-{i}.jpg",
            "mime": "image/jpeg"
        })
    return results
