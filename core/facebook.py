import os
import requests

FACEBOOK_TOKEN = os.getenv("FACEBOOK_ACCESS_TOKEN", "")
FACEBOOK_PAGE_ID = os.getenv("FACEBOOK_PAGE_ID", "")

def fb_post_text(message: str, image_url: str | None = None, page_id: str | None = None) -> dict:
    """
    Đăng bài lên Facebook cá nhân hoặc Fanpage.
    Nếu page_id có -> đăng lên Page, nếu không -> cá nhân.
    """
    token = FACEBOOK_TOKEN
    if not token:
        raise RuntimeError("Thiếu FACEBOOK_ACCESS_TOKEN trong .env")

    if page_id:
        endpoint = f"https://graph.facebook.com/{page_id}/photos" if image_url else f"https://graph.facebook.com/{page_id}/feed"
    else:
        endpoint = "https://graph.facebook.com/me/photos" if image_url else "https://graph.facebook.com/me/feed"

    params = {"access_token": token, "message": message}
    if image_url:
        params["url"] = image_url

    r = requests.post(endpoint, data=params, timeout=60)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"Lỗi Facebook API ({r.status_code}): {r.text}")
    return r.json()
