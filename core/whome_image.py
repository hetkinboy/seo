# -*- coding: utf-8 -*-
"""
WhomeAI Image Generation Integration
------------------------------------
POST https://api.whomeai.com/v1/images/generations
Headers:
  Content-Type: application/json
  Authorization: Bearer <WHOME_API_KEY or sk-demo>

Payload example:
{
  "model": "nano-banana",
  "prompt": "Image a cat on the moon",
  "n": 1,
  "size": "1024x1792"
}
"""
import os
import io
import base64
import requests
from typing import Optional, Tuple
from PIL import Image


def whomeai_image_generate(
    prompt: str,
    model_name: str = "nano-banana",
    api_key: Optional[str] = None,
    size: str = "1024x1792",
    n: int = 1,
    timeout: int = 90
) -> Tuple[Optional[Image.Image], str]:
    """
    Sinh ảnh AI bằng WhomeAI.
    Trả về: (PIL.Image hoặc None, message)
    - Nếu API trả về URL thay vì base64, hàm trả None + message chứa URL.
    """
    api_key = api_key or os.getenv("WHOME_API_KEY") or "sk-demo"
    endpoint = "https://api.whomeai.com/v1/images/generations"

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    payload = {
        "model": model_name,
        "prompt": prompt,
        "n": int(n),
        "size": size,
    }

    try:
        resp = requests.post(endpoint, headers=headers, json=payload, timeout=timeout)
        if resp.status_code != 200:
            return None, f"HTTP {resp.status_code}: {resp.text}"

        data = resp.json()
        if not isinstance(data, dict):
            return None, f"Unexpected response format: {data}"

        # OpenAI-style: data:[{b64_json|url}, ...]
        items = data.get("data") or []
        if not items:
            return None, f"No image data found in response: {data}"

        item = items[0]
        if "b64_json" in item:
            try:
                image_bytes = base64.b64decode(item["b64_json"])
                img = Image.open(io.BytesIO(image_bytes))
                return img, "ok"
            except Exception as ex:
                return None, f"Decode error: {ex}"

        if "url" in item:
            # Không tự tải về để tránh phụ thuộc; trả URL cho UI xử lý nếu muốn
            return None, f"URL returned: {item['url']}"

        return None, f"Unsupported item format: {item}"
    except Exception as e:
        return None, f"WhomeAI image error: {e}"
