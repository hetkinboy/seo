# core/wp.py
from __future__ import annotations
import os
import requests

WP_SITE = os.getenv("WP_SITE", "")
WP_USER = os.getenv("WP_USER", "")
WP_APP_PASSWORD = os.getenv("WP_APP_PASSWORD", "")

def _require_wp():
    if not (WP_SITE and WP_USER and WP_APP_PASSWORD):
        raise RuntimeError("Thiếu WP_SITE / WP_USER / WP_APP_PASSWORD trong .env")

def wp_upload_media_from_bytes(data: bytes, filename: str, mime: str = "image/jpeg"):
    _require_wp()
    url = WP_SITE.rstrip("/") + "/wp-json/wp/v2/media"
    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Content-Type": mime,
    }
    r = requests.post(url, auth=(WP_USER, WP_APP_PASSWORD), headers=headers, data=data, timeout=120)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"WP upload error {r.status_code}: {r.text}")
    return r.json()

def wp_post(
    title: str,
    content_html: str,
    status: str = "publish",
    date_gmt: str | None = None,
    featured_media: int | None = None,
    post_type: str = "posts",
    categories: list[int] | None = None,
):
    """
    post_type: 'posts' (default) hoặc custom post type (vd: 'news', 'travel'…)
    categories: danh sách category IDs (taxonomy 'category' mặc định của post)
    """
    _require_wp()
    api = WP_SITE.rstrip("/") + f"/wp-json/wp/v2/{post_type}"
    auth = (WP_USER, WP_APP_PASSWORD)

    payload = {"title": title, "content": content_html, "status": status}
    if date_gmt and status == "future":
        payload["date_gmt"] = date_gmt
    if featured_media:
        payload["featured_media"] = featured_media
    if categories:
        payload["categories"] = categories

    r = requests.post(api, auth=auth, json=payload, timeout=60)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"WP API error {r.status_code}: {r.text}")
    return r.json()

# -------- Category helpers --------

def _cat_endpoint() -> str:
    _require_wp()
    return WP_SITE.rstrip("/") + "/wp-json/wp/v2/categories"

def wp_list_categories(per_page: int = 100, search: str | None = None) -> list[dict]:
    """
    Lấy danh sách category (phân trang).
    """
    _require_wp()
    url = _cat_endpoint()
    params = {"per_page": per_page}
    if search:
        params["search"] = search
    page = 1
    out = []
    while True:
        params["page"] = page
        r = requests.get(url, auth=(WP_USER, WP_APP_PASSWORD), params=params, timeout=30)
        if r.status_code == 400 and "rest_post_invalid_page_number" in r.text:
            break
        if r.status_code not in (200, 201):
            raise RuntimeError(f"WP categories list error {r.status_code}: {r.text}")
        items = r.json()
        if not items:
            break
        out.extend(items)
        if len(items) < per_page:
            break
        page += 1
    return out

def wp_get_category_by_slug(slug: str) -> dict | None:
    """
    Tìm category theo slug (chính xác). /categories?slug=slug
    """
    _require_wp()
    url = _cat_endpoint()
    r = requests.get(url, auth=(WP_USER, WP_APP_PASSWORD), params={"slug": slug}, timeout=20)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"WP get category by slug error {r.status_code}: {r.text}")
    arr = r.json()
    return arr[0] if isinstance(arr, list) and arr else None

def _prettify_name_from_slug(slug: str) -> str:
    return " ".join([w.capitalize() for w in slug.strip().split("-") if w])

def wp_create_category(name: str, slug: str, parent: int | None = None) -> dict:
    """
    Tạo category mới (nếu chưa tồn tại). Trả về object category.
    """
    _require_wp()
    url = _cat_endpoint()
    payload = {"name": name, "slug": slug}
    if parent:
        payload["parent"] = parent
    r = requests.post(url, auth=(WP_USER, WP_APP_PASSWORD), json=payload, timeout=30)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"WP create category error {r.status_code}: {r.text}")
    return r.json()

def wp_ensure_categories(slugs: list[str], create_missing: bool = True) -> list[int]:
    """
    Nhận list slug → trả về list category IDs.
    Nếu chưa có và create_missing=True → tự tạo.
    """
    ids: list[int] = []
    for raw in slugs or []:
        slug = (raw or "").strip().lower()
        if not slug:
            continue
        # tìm theo slug
        found = wp_get_category_by_slug(slug)
        if found and isinstance(found, dict) and found.get("id"):
            ids.append(found["id"])
            continue
        # chưa có → tạo
        if create_missing:
            name = _prettify_name_from_slug(slug)
            created = wp_create_category(name=name, slug=slug)
            if created and created.get("id"):
                ids.append(created["id"])
    # loại trùng
    ids = list(dict.fromkeys(ids))
    return ids
def wp_check_connection():
    if not (WP_SITE and WP_USER and WP_APP_PASSWORD):
        raise RuntimeError("Thiếu WP_SITE / WP_USER / WP_APP_PASSWORD trong .env / sidebar")
    base = WP_SITE.rstrip("/")
    # 1) Ping REST root
    r_root = requests.get(f"{base}/wp-json/wp/v2", timeout=20)
    # 2) Gọi /users/me với Basic Auth để kiểm tra quyền
    r_me = requests.get(f"{base}/wp-json/wp/v2/users/me", auth=(WP_USER, WP_APP_PASSWORD), timeout=20)
    return {
        "root_status": r_root.status_code,
        "me_status": r_me.status_code,
        "me_json": (r_me.json() if r_me.headers.get("content-type","").startswith("application/json") else r_me.text) if r_me.status_code != 401 else {"error":"Unauthorized"},
    }
