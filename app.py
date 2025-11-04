# app.py — SEO Writer GUI v2.3 (WhomeAI images + Categories + No-H1 + FAQ)
import os, io, json, uuid, pytz, logging, streamlit as st
import datetime as dt
import streamlit as st
import pandas as pd
from slugify import slugify
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from dotenv import load_dotenv

# ---- core helpers (bạn đã có trong thư mục core/) ----
from core.ai import (
    generate_text, build_prompt_article, parse_json_or_repair,
    minimal_article, ensure_faq
)
from core.render import (
    md_to_html, md_to_html, faq_block_html
)
from core.images import get_feature_image, inject_inline_images_html
from core.ai_images import generate_ai_images
from core.humanize import humanize_text, extract_brand_from_domain
from core.wp import (
    wp_upload_media_from_bytes, wp_post, wp_list_categories,
    wp_ensure_categories, wp_check_connection
)

def _load_secrets_into_env():
    # WP
    if "wp" in st.secrets:
        os.environ["WP_SITE"] = st.secrets["wp"].get("site", os.getenv("WP_SITE",""))
        os.environ["WP_USER"] = st.secrets["wp"].get("user", os.getenv("WP_USER",""))
        os.environ["WP_APP_PASSWORD"] = st.secrets["wp"].get("app_password", os.getenv("WP_APP_PASSWORD",""))
    # Google
    if "google" in st.secrets:
        os.environ["GOOGLE_API_KEY"] = st.secrets["google"].get("api_key", os.getenv("GOOGLE_API_KEY",""))
    # WhomeAI (nếu bạn dùng)
    if "whomeai" in st.secrets:
        os.environ["WHOMEAI_API_KEY"] = st.secrets["whomeai"].get("api_key", os.getenv("WHOMEAI_API_KEY",""))
    # App
    if "app" in st.secrets:
        os.environ["APP_TIMEZONE"] = st.secrets["app"].get("timezone", os.getenv("APP_TIMEZONE","Asia/Ho_Chi_Minh"))
        os.environ["DATA_DIR"] = st.secrets["app"].get("data_dir", os.getenv("DATA_DIR","data"))

# GỌI NGAY TRƯỚC KHI load_dotenv() VÀ os.getenv(...)
_load_secrets_into_env()

# ====== Load env & Globals ======
load_dotenv()

TIMEZONE = os.getenv("APP_TIMEZONE", "Asia/Ho_Chi_Minh")
tz = pytz.timezone(TIMEZONE)

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-pro")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")

WP_SITE = os.getenv("WP_SITE", "")
WP_USER = os.getenv("WP_USER", "")
WP_APP_PASSWORD = os.getenv("WP_APP_PASSWORD", "")

DATA_DIR = os.getenv("DATA_DIR", "data")
os.makedirs(DATA_DIR, exist_ok=True)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("seo_gui")

# ====== Streamlit base ======
st.set_page_config(page_title="SEO Writer GUI v2.3 — WhomeAI images", layout="wide")
st.title("📝 SEO Writer GUI v2.3 — AI Images + Categories + FAQ/No-H1")
st.caption("• WhomeAI images (featured + inline) • Chọn post type & categories • FAQ luôn có • Strip H1 • Markdown→HTML (có bảng) • JSON lưu trữ")

if "scheduler" not in st.session_state:
    st.session_state.scheduler = BackgroundScheduler(timezone=TIMEZONE)
    st.session_state.scheduler.start()

if "jobs" not in st.session_state:
    st.session_state.jobs = {}

# ====== Utils ======
def save_record(slug: str, payload: dict):
    path_json = os.path.join(DATA_DIR, f"{slug}.json")
    with open(path_json, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    with open(os.path.join(DATA_DIR, "records.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")
    return path_json

@st.cache_data(ttl=300)
def load_wp_categories_cached():
    """Tải danh mục từ WP và cache 5 phút."""
    cats = wp_list_categories(per_page=100)
    return [{"id": c["id"], "name": c["name"], "slug": c["slug"]} for c in cats]

def get_brand() -> str:
    sb_brand = st.session_state.get("sb_brand_override")
    if sb_brand:
        return sb_brand.strip()
    return extract_brand_from_domain(os.getenv("WP_SITE", ""))

# ====== Sidebar ======
with st.sidebar:
    st.header("⚙️ Cấu hình")
    st.subheader("🧑‍🎨 Humanize & Brand")
    st.text_input(
        "Brand hiển thị (tuỳ chọn, mặc định suy từ WP_SITE)",
        value=extract_brand_from_domain(WP_SITE),
        key="sb_brand_override"
    )

    st.caption("Để trống để đọc từ .env")
    _api   = st.text_input("GOOGLE_API_KEY", value=GOOGLE_API_KEY, type="password", key="sb_api")
    _model = st.text_input("GEMINI_MODEL", value=GEMINI_MODEL, key="sb_model")
    _site  = st.text_input("WP_SITE (https://example.com)", value=WP_SITE, key="sb_site")
    _user  = st.text_input("WP_USER", value=WP_USER, key="sb_user")
    _app_pw= st.text_input("WP_APP_PASSWORD", value=WP_APP_PASSWORD, type="password", key="sb_pw")
    _tz    = st.text_input("APP_TIMEZONE", value=TIMEZONE, key="sb_tz")
    _data_dir = st.text_input("DATA_DIR", value=DATA_DIR, key="sb_data")

    st.divider()
    st.subheader("🖼️ Ảnh AI (WhomeAI)")
    ai_featured_enable = st.checkbox("Dùng ảnh AI cho featured", value=True, key="sb_ai_feat")
    ai_inline_enable   = st.checkbox("Chèn ảnh AI vào nội dung", value=True, key="sb_ai_inline")
    ai_count           = st.number_input("Số ảnh inline (0–4)", 0, 4, 2, key="sb_ai_count")
    ai_size            = st.text_input("Kích thước (size) cho API", value=os.getenv("WHOMEAI_DEFAULT_SIZE","1024x1024"), key="sb_ai_size")

    if st.button("Lưu tạm cho phiên này", key="sb_save"):
        os.environ.update({
            "GOOGLE_API_KEY": _api,
            "GEMINI_MODEL": _model,
            "WP_SITE": _site,
            "WP_USER": _user,
            "WP_APP_PASSWORD": _app_pw,
            "APP_TIMEZONE": _tz,
            "DATA_DIR": _data_dir
        })
        globals().update({
            "GOOGLE_API_KEY": _api,
            "GEMINI_MODEL": _model,
            "WP_SITE": _site,
            "WP_USER": _user,
            "WP_APP_PASSWORD": _app_pw,
            "TIMEZONE": _tz,
            "DATA_DIR": _data_dir,
            "tz": pytz.timezone(_tz)
        })
        os.makedirs(_data_dir, exist_ok=True)
        st.success("Đã lưu cấu hình vào session.")

    if st.button("Kiểm tra WordPress", key="sb_check_wp"):
        try:
            info = wp_check_connection()
            st.success(f"REST: {info['root_status']} | /users/me: {info['me_status']}")
            with st.expander("Chi tiết /users/me"):
                st.write(info["me_json"])
        except Exception as ex:
            st.error(f"Lỗi kiểm tra WP: {ex}")

# ====== Tabs ======
tab1, tab2, tab3 = st.tabs(["✍️ Viết & đăng 1 bài", "🗂 Danh sách bài & lịch", "⏰ Lịch lặp hằng ngày"])

# ====== TAB 1 ======
with tab1:
    st.subheader("Viết 1 bài từ gợi ý/keyword rồi đăng lên WordPress (ảnh + FAQ + categories)")

    c1, c2 = st.columns(2)
    with c1:
        hint    = st.text_area("Gợi ý nội dung", key="t1_hint")
        keyword = st.text_input("Từ khóa chính (để trống sẽ suy ra)", key="t1_keyword")
        words   = st.number_input("Độ dài mục tiêu (từ)", 400, 4000, 1400, step=100, key="t1_words")
        brand   = st.text_input("Brand (CTA nhẹ)", value="", key="t1_brand")
        auto_kw = st.checkbox("Tự suy ra từ khóa nếu trống", value=True, key="t1_auto_kw")
        add_image = st.checkbox("Tự động thêm ảnh featured", value=True, key="t1_addimg")

    with c2:
        post_type = st.text_input("Post type (REST route, mặc định: posts)", value="posts", key="t1_post_type")

        st.markdown("**Danh mục đăng bài**")
        col_reload, _ = st.columns([1,3])
        with col_reload:
            if st.button("🔄 Tải/Reload danh mục", key="t1_reload_cats"):
                load_wp_categories_cached.clear()

        try:
            cats = load_wp_categories_cached()
            if not cats:
                st.info("Chưa tải được danh mục hoặc site không có category.")
                selected_cat_ids = []
            else:
                options = list(range(len(cats)))
                selected_cat_idx = st.multiselect(
                    "Chọn category có sẵn",
                    options=options,
                    format_func=lambda i: f"{cats[i]['name']} ({cats[i]['slug']})",
                    key="t1_existing_cats"
                )
                selected_cat_ids = [cats[i]["id"] for i in selected_cat_idx]
        except Exception as ex:
            st.warning(f"Không load được danh mục: {ex}")
            cats = []
            selected_cat_ids = []

        new_cat_slugs = st.text_input(
            "Thêm category mới theo slug (phân tách bằng dấu phẩy)",
            value="",
            placeholder="vd: tin-tuc, phong-thuy",
            key="t1_new_cat_slugs"
        )

        publish_now = st.checkbox("Đăng ngay (Publish now)", value=True, key="t1_publish_now")
        date_pick = st.date_input("Ngày đăng (khi không đăng ngay)", value=dt.date.today(), key="t1_date_pick")
        time_pick = st.time_input("Giờ đăng (khi không đăng ngay)", value=dt.time(5, 0), key="t1_time_pick")

    if st.button("Tạo bài & (tuỳ) đăng", key="t1_run"):
        try:
            # 1) keyword + article JSON
            infer_kw_prompt, article_prompt = build_prompt_article(keyword, hint, int(words), brand, auto_kw=auto_kw)
            if infer_kw_prompt and (not (keyword or "").strip()) and (hint or "").strip():
                raw_kw = generate_text(GOOGLE_API_KEY, GEMINI_MODEL, infer_kw_prompt, mime="application/json")
                keyword_final = parse_json_or_repair(raw_kw, GOOGLE_API_KEY, GEMINI_MODEL).get("keyword", "").strip() or (keyword or "").strip()
            else:
                keyword_final = (keyword or "").strip()

            article_prompt_resolved = article_prompt.replace(
                f'Từ khóa chính: "{keyword}".', f'Từ khóa chính: "{keyword_final}".'
            )
            raw = generate_text(GOOGLE_API_KEY, GEMINI_MODEL, article_prompt_resolved, mime="application/json")
            try:
                data = parse_json_or_repair(raw, GOOGLE_API_KEY, GEMINI_MODEL)
            except Exception:
                data = minimal_article(title_hint=(keyword_final or "Bài viết"), keyword=keyword_final)

            title = data["meta"]["title"] or keyword_final or "Bài viết mới"
            content_md = data["content_markdown"]
            slug = data["meta"]["slug"] or slugify(title)

            # 2) ensure FAQ
            data = ensure_faq(
                data,
                fallback_prompt_fn=generate_text,
                api_key=GOOGLE_API_KEY,
                model=GEMINI_MODEL,
                content_text=content_md,
                keyword=keyword_final or title
            )

            # 3) strip H1 + humanize (title+content)
            content_md = md_to_html(content_md, title)
            brand_name = get_brand()
            content_md = humanize_text(content_md, brand_name)
            title = humanize_text(title, brand_name)

            st.success(f"Đã tạo nội dung: {title}")
            st.markdown(content_md)

            # 4) ảnh featured + inline
            featured_media_id = None
            img_info = None
            inline_urls = []

            if add_image:
                # ưu tiên WhomeAI → nếu module tự fallback thì không cần lo
                try:
                    ai_img = generate_ai_images(
                        f"Ảnh minh hoạ featured, tự nhiên, không watermark cho chủ đề: {title} — {keyword_final}",
                        n=1,
                        size=os.getenv("WHOMEAI_DEFAULT_SIZE", "1024x1024")
                    )
                    if ai_img:
                        media = wp_upload_media_from_bytes(ai_img[0]["bytes"], ai_img[0]["filename"], ai_img[0]["mime"])
                        featured_media_id = media.get("id")
                    else:
                        raise RuntimeError("WhomeAI không trả ảnh")
                except Exception:
                    # fallback sang provider khác
                    img_info = get_feature_image(keyword_final, hint, title, ai_first=False)
                    media = wp_upload_media_from_bytes(img_info["bytes"], img_info["filename"], img_info["mime"])
                    featured_media_id = media.get("id")

            if st.session_state.get("sb_ai_inline", True) and int(st.session_state.get("sb_ai_count", 0)) > 0:
                try:
                    inline_imgs = generate_ai_images(
                        f"Ảnh minh hoạ đẹp, tự nhiên, không watermark cho chủ đề: {title} — {keyword_final}",
                        n=int(st.session_state["sb_ai_count"]),
                        size=os.getenv("WHOMEAI_DEFAULT_SIZE", "1024x1024")
                    )
                    for im in inline_imgs:
                        m = wp_upload_media_from_bytes(im["bytes"], im["filename"], im["mime"])
                        if "source_url" in m:
                            inline_urls.append(m["source_url"])
                    if inline_urls:
                        st.info(f"Đã upload ảnh inline: {len(inline_urls)}")
                except Exception as ex:
                    st.warning(f"Không chèn được ảnh inline (AI): {ex}")

            # 5) build HTML (inject images + FAQ)
            content_md_final = inject_inline_images_html(content_md, inline_urls)
            content_html_body = md_to_html(content_md_final)            # MD → HTML (giữ bảng/h2/h3…)
            content_html_body += faq_block_html(data.get("faq", []))    # cắm FAQ HTML
            content_html = f"<div class='entry-content'>\n{content_html_body}\n</div>"

            # 6) resolve categories
            category_ids = list(selected_cat_ids)
            if new_cat_slugs.strip():
                slugs = [s.strip().lower() for s in new_cat_slugs.split(",") if s.strip()]
                try:
                    created_ids = wp_ensure_categories(slugs, create_missing=True)
                    category_ids = list(dict.fromkeys(category_ids + created_ids))
                except Exception as ex:
                    st.warning(f"Không thể đảm bảo categories từ slugs ({new_cat_slugs}): {ex}")

            # 7) post WP
            wp_response = None
            if os.environ.get("WP_SITE"):
                if publish_now:
                    wp_response = wp_post(
                        title, content_html,
                        status="publish",
                        featured_media=featured_media_id,
                        post_type=post_type or "posts",
                        categories=(category_ids or None)
                    )
                    st.success(f"Đã đăng lên WordPress: #{wp_response.get('id')}")
                else:
                    local_dt = tz.localize(dt.datetime.combine(date_pick, time_pick))
                    date_gmt = local_dt.astimezone(pytz.UTC).isoformat()
                    wp_response = wp_post(
                        title, content_html,
                        status="future",
                        date_gmt=date_gmt,
                        featured_media=featured_media_id,
                        post_type=post_type or "posts",
                        categories=(category_ids or None)
                    )
                    st.success(f"Đã lên lịch WP lúc {local_dt.strftime('%H:%M %d/%m/%Y')} — Post #{wp_response.get('id')}")
            else:
                st.info("Chưa cấu hình WP trong sidebar. Bài vẫn được lưu JSON.")

            # 8) save JSON
            record = {
                "ts": dt.datetime.now(tz).isoformat(),
                "mode": "tab1",
                "meta": data.get("meta", {}),
                "primary_keyword": data.get("primary_keyword", keyword_final),
                "secondary_keywords": data.get("secondary_keywords", []),
                "faq": data.get("faq", []),
                "schema": data.get("schema", {}),
                "content_markdown": content_md_final,
                "slug": slug,
                "wp_response": wp_response,
                "featured_media_id": featured_media_id,
                "inline_image_urls": inline_urls,
                "post_type": post_type,
                "categories": category_ids,
            }
            path_json = save_record(slug, record)
            st.success(f"Đã lưu JSON: {path_json}")

            with st.expander("Xem HTML đã render (debug)"):
                st.code(content_html, language="html")

        except Exception as e:
            st.error(f"Lỗi: {e}")
            st.exception(e)

# ====== TAB 2 ======
with tab2:
    st.subheader("Sinh danh sách bài từ 1 đề bài, chọn & đặt lịch tự viết + đăng (ảnh + lưu JSON)")

    topic = st.text_input("Đề bài (vd: Danh sách các nhà xe tại Việt Nam)", key="t2_topic")

    if st.button("Gợi ý danh sách bài", key="t2_gen_list"):
        if not (topic or "").strip():
            st.warning("Vui lòng nhập đề bài trước.")
        else:
            try:
                prompt_list = (
                    'Bạn là biên tập SEO. Từ đề bài: "' + topic + '", CHỈ TRẢ VỀ JSON THUẦN (application/json), '
                    'KHÔNG dùng ``` hay giải thích. Mẫu:\n'
                    '{\n  "items": [\n    {"title":"", "keyword":"", "note": ""}\n  ]\n}\n'
                    '- "title": tiêu đề gợi ý bài viết\n'
                    '- "keyword": từ khóa chính gợi ý\n'
                    '- "note": mô tả ngắn\n'
                    'Hãy trả về khoảng 30–80 mục nếu phù hợp.'
                )
                raw = generate_text(GOOGLE_API_KEY, GEMINI_MODEL, prompt_list, mime="application/json")
                data = parse_json_or_repair(raw, GOOGLE_API_KEY, GEMINI_MODEL)
                items = data.get("items", [])
                st.session_state["t2_items"] = items
                st.success(f"Đã gợi ý {len(items)} bài.")
            except Exception as e:
                st.error("Không sinh được danh sách. Kiểm tra lỗi dưới:")
                st.exception(e)
                st.code(raw if 'raw' in locals() else "No response", language="json")

    items = st.session_state.get("t2_items", [])

    if not items:
        st.info("Chưa có danh sách. Nhập 'Đề bài' và bấm **Gợi ý danh sách bài**.")
    else:
        df = pd.DataFrame(items)
        st.dataframe(df, use_container_width=True)

        titles = [f"{i+1:02d}. {x.get('title','(không tiêu đề)')} — ({x.get('keyword','')})" for i, x in enumerate(items)]
        picks = st.multiselect(
            "Chọn bài để lên lịch đăng",
            options=list(range(len(items))),
            format_func=lambda i: titles[i],
            key="t2_picks"
        )

        mode = st.radio("Chế độ đặt lịch", ["Một thời điểm chung", "Nhiều thời điểm (mỗi bài 1 thời điểm)"], horizontal=True)

        tz_now = dt.datetime.now(tz)
        default_date = tz_now.date()
        default_time = dt.time(5, 0)
        schedule_inputs = {}

        if mode == "Một thời điểm chung":
            date_all = st.date_input("Ngày đăng (áp dụng cho TẤT CẢ bài đã chọn)", value=default_date, key="t2_date_all")
            time_all = st.time_input("Giờ đăng (áp dụng cho TẤT CẢ bài đã chọn)", value=default_time, step=dt.timedelta(minutes=1), key="t2_time_all")
        else:
            st.info("Chọn thời điểm đăng RIÊNG cho từng bài (mỗi bài 1 datetime).")
            for idx in picks:
                st.markdown(f"**{titles[idx]}**")
                d = st.date_input(f"Ngày đăng — {titles[idx]}", value=default_date, key=f"t2_date_{idx}")
                t = st.time_input(f"Giờ đăng — {titles[idx]}", value=default_time, step=dt.timedelta(minutes=1), key=f"t2_time_{idx}")
                schedule_inputs[idx] = (d, t)

        auto_image2 = st.checkbox("Tự thêm ảnh featured cho từng bài", value=True, key="t2_auto_img")
        inline2 = st.checkbox("Chèn ảnh AI vào nội dung mỗi bài", value=True, key="t2_inline_img")
        inline2_count = st.number_input("Số ảnh inline/bài (0–4)", 0, 4, 1, key="t2_inline_count")

        # Chọn post type & categories cho batch
        post_type2 = st.text_input("Post type (mặc định: posts)", value="posts", key="t2_post_type")

        st.markdown("**Danh mục đăng bài (áp dụng cho batch)**")
        col_reload2, _ = st.columns([1,3])
        with col_reload2:
            if st.button("🔄 Reload danh mục (Tab 2)", key="t2_reload_cats"):
                load_wp_categories_cached.clear()
        try:
            cats2 = load_wp_categories_cached()
            if cats2:
                options2 = list(range(len(cats2)))
                selected_cat_idx2 = st.multiselect(
                    "Chọn category có sẵn",
                    options=options2,
                    format_func=lambda i: f"{cats2[i]['name']} ({cats2[i]['slug']})",
                    key="t2_existing_cats"
                )
                selected_cat_ids2 = [cats2[i]["id"] for i in selected_cat_idx2]
            else:
                st.info("Không có category sẵn (WP).")
                selected_cat_ids2 = []
        except Exception as ex:
            st.warning(f"Không load được danh mục: {ex}")
            cats2 = []
            selected_cat_ids2 = []

        new_cat_slugs2 = st.text_input(
            "Thêm category mới theo slug (phân tách bằng dấu phẩy) — batch",
            value="",
            placeholder="vd: tin-tuc, phong-thuy",
            key="t2_new_cat_slugs"
        )

        if st.button("Lên lịch viết & đăng cho bài đã chọn", key="t2_schedule"):
            if not picks:
                st.warning("Vui lòng chọn ít nhất 1 bài.")
            elif not (WP_SITE and WP_USER and WP_APP_PASSWORD):
                st.error("Cần cấu hình WordPress trong sidebar trước.")
            else:
                # Resolve batch categories
                category_ids_batch = list(selected_cat_ids2)
                if new_cat_slugs2.strip():
                    slugs2 = [s.strip().lower() for s in new_cat_slugs2.split(",") if s.strip()]
                    try:
                        created_ids2 = wp_ensure_categories(slugs2, create_missing=True)
                        category_ids_batch = list(dict.fromkeys(category_ids_batch + created_ids2))
                    except Exception as ex:
                        st.warning(f"Không thể đảm bảo categories từ slugs (Tab 2): {ex}")

                count = 0
                for idx in picks:
                    item = items[idx]

                    if mode == "Một thời điểm chung":
                        run_dt = tz.localize(dt.datetime.combine(date_all, time_all))
                    else:
                        if idx not in schedule_inputs:
                            st.warning(f"Thiếu thời điểm cho bài idx={idx}. Bỏ qua.")
                            continue
                        d, t = schedule_inputs[idx]
                        run_dt = tz.localize(dt.datetime.combine(d, t))

                    def job_func(_item=item, _topic=topic):
                        try:
                            infer_kw_prompt, article_prompt = build_prompt_article(
                                _item.get("keyword", ""), _item.get("title", ""), 1200, "", auto_kw=True
                            )
                            kw_final = _item.get("keyword", "")
                            if not kw_final:
                                raw_kw = generate_text(GOOGLE_API_KEY, GEMINI_MODEL, infer_kw_prompt, mime="application/json")
                                kw_final = parse_json_or_repair(raw_kw, GOOGLE_API_KEY, GEMINI_MODEL).get("keyword", "")

                            article_prompt_resolved = article_prompt.replace(
                                f'Từ khóa chính: "{_item.get("keyword","")}".',
                                f'Từ khóa chính: "{kw_final}".'
                            )
                            raw_local = generate_text(GOOGLE_API_KEY, GEMINI_MODEL, article_prompt_resolved, mime="application/json")
                            try:
                                data_local = parse_json_or_repair(raw_local, GOOGLE_API_KEY, GEMINI_MODEL)
                            except Exception:
                                data_local = minimal_article(title_hint=_item.get("title","Bài viết"), keyword=kw_final)

                            title_local = data_local["meta"]["title"] or _item.get("title", "Bài viết")
                            content_md_local = data_local["content_markdown"]
                            slug_local = data_local["meta"]["slug"] or slugify(title_local)

                            # ensure FAQ
                            data_local = ensure_faq(
                                data_local, fallback_prompt_fn=generate_text,
                                api_key=GOOGLE_API_KEY, model=GEMINI_MODEL,
                                content_text=content_md_local, keyword=kw_final or title_local
                            )

                            # strip H1 + humanize
                            brand_name = get_brand()
                            content_md_local = md_to_html(content_md_local, title_local)
                            content_md_local = humanize_text(content_md_local, brand_name)
                            title_local = humanize_text(title_local, brand_name)

                            # featured
                            featured_media_id = None
                            img_info = None
                            if auto_image2:
                                try:
                                    ai_img = generate_ai_images(
                                        f"Ảnh minh hoạ featured, tự nhiên, không watermark cho chủ đề: {title_local} — {kw_final}",
                                        n=1, size=os.getenv("WHOMEAI_DEFAULT_SIZE", "1024x1024")
                                    )
                                    if ai_img:
                                        media = wp_upload_media_from_bytes(ai_img[0]["bytes"], ai_img[0]["filename"], ai_img[0]["mime"])
                                        featured_media_id = media.get("id")
                                    else:
                                        raise RuntimeError("WhomeAI không trả ảnh")
                                except Exception:
                                    img_info = get_feature_image(kw_final, _item.get("title",""), title_local, ai_first=False)
                                    media = wp_upload_media_from_bytes(img_info["bytes"], img_info["filename"], img_info["mime"])
                                    featured_media_id = media.get("id")

                            # inline
                            uploaded_inline_urls = []
                            if inline2 and inline2_count > 0:
                                try:
                                    inline_imgs = generate_ai_images(
                                        f"Ảnh minh hoạ đẹp, tự nhiên, không watermark cho chủ đề: {title_local} — {kw_final}",
                                        n=int(inline2_count),
                                        size=os.getenv("WHOMEAI_DEFAULT_SIZE", "1024x1024")
                                    )
                                    for im in inline_imgs:
                                        m = wp_upload_media_from_bytes(im["bytes"], im["filename"], im["mime"])
                                        if "source_url" in m:
                                            uploaded_inline_urls.append(m["source_url"])
                                except Exception as ex:
                                    logger.warning(f"Inline AI image error: {ex}")

                            content_md_final = inject_inline_images_html(content_md_local, uploaded_inline_urls)
                            content_html_body = md_to_html(content_md_final)
                            content_html_body += faq_block_html(data_local.get("faq", []))
                            content_html = f"<div class='entry-content'>\n{content_html_body}\n</div>"
                            wp_res = wp_post(
                                title_local, content_html, status="publish",
                                featured_media=featured_media_id,
                                post_type=post_type2 or "posts",
                                categories=(category_ids_batch or None)
                            )

                            record = {
                                "ts": dt.datetime.now(tz).isoformat(),
                                "mode": "tab2",
                                "base_topic": _topic,
                                "meta": data_local.get("meta", {}),
                                "primary_keyword": data_local.get("primary_keyword", kw_final),
                                "secondary_keywords": data_local.get("secondary_keywords", []),
                                "faq": data_local.get("faq", []),
                                "schema": data_local.get("schema", {}),
                                "content_markdown": content_md_final,
                                "slug": slug_local,
                                "wp_response": wp_res,
                                "image_source": (img_info or {}).get("source") if auto_image2 else None,
                                "featured_media_id": featured_media_id,
                                "inline_image_urls": uploaded_inline_urls,
                                "post_type": post_type2,
                                "categories": category_ids_batch,
                            }
                            save_record(slug_local, record)
                        except Exception as ex:
                            logger.exception(ex)

                    st.session_state.scheduler.add_job(job_func, run_date=run_dt)
                    jid = str(uuid.uuid4())
                    st.session_state.jobs[jid] = {
                        "time": run_dt.isoformat(),
                        "func": "tab2_job_func",
                        "args": [],
                        "kwargs": {"title": item.get("title","")},
                        "status": "scheduled",
                    }
                    count += 1

                st.success(f"Đã lên lịch {count} bài. (App phải đang chạy để job thực thi đúng giờ.)")

# ====== TAB 3 ======
with tab3:
    st.subheader("Ý tưởng lặp hằng ngày & đăng tự động (tự chèn ngày)")
    st.caption("Ví dụ: Tử vi hôm nay (5:00 sáng mỗi ngày). {dmy}=25/10/2025, {ymd}=2025-10-25")

    cA, cB = st.columns(2)
    with cA:
        template_title = st.text_input("Template tiêu đề", value="Tử vi ngày {dmy}", key="t3_title_tpl")
        template_hint  = st.text_area("Gợi ý nội dung", value="Tổng quan tử vi hôm nay theo 12 cung hoàng đạo...", key="t3_hint")
        template_keyword = st.text_input("Từ khóa chính (để trống sẽ suy ra)", key="t3_kw")
        hour = st.number_input("Giờ chạy (0-23)", 0, 23, 5, key="t3_hour")
        minute = st.number_input("Phút (0-59)", 0, 59, 0, key="t3_minute")
        auto_img3 = st.checkbox("Tự thêm ảnh featured", value=True, key="t3_autoimg")
        inline3   = st.checkbox("Chèn ảnh AI vào nội dung", value=True, key="t3_inline")
        inline3_count = st.number_input("Số ảnh inline (0–4)", 0, 4, 1, key="t3_inline_count")
    with cB:
        run_today = st.checkbox("Chạy thêm 1 lần ngay (test nhanh)", value=True, key="t3_runtoday")
        brand3 = st.text_input("Brand (CTA)", value="", key="t3_brand")
        words3 = st.number_input("Độ dài (từ)", 400, 4000, 1000, step=100, key="t3_words")

        post_type3 = st.text_input("Post type (mặc định: posts)", value="posts", key="t3_post_type")

        st.markdown("**Danh mục đăng bài (Tab 3)**")
        col_reload3, _ = st.columns([1,3])
        with col_reload3:
            if st.button("🔄 Reload danh mục (Tab 3)", key="t3_reload_cats"):
                load_wp_categories_cached.clear()
        try:
            cats3 = load_wp_categories_cached()
            if cats3:
                options3 = list(range(len(cats3)))
                selected_cat_idx3 = st.multiselect(
                    "Chọn category có sẵn",
                    options=options3,
                    format_func=lambda i: f"{cats3[i]['name']} ({cats3[i]['slug']})",
                    key="t3_existing_cats"
                )
                selected_cat_ids3 = [cats3[i]["id"] for i in selected_cat_idx3]
            else:
                st.info("Không có category sẵn (WP).")
                selected_cat_ids3 = []
        except Exception as ex:
            st.warning(f"Không load được danh mục: {ex}")
            cats3 = []
            selected_cat_ids3 = []

        new_cat_slugs3 = st.text_input(
            "Thêm category mới theo slug (phân tách bằng dấu phẩy) — Tab 3",
            value="",
            placeholder="vd: tin-tuc, phong-thuy",
            key="t3_new_cat_slugs"
        )

    if st.button("Tạo lịch chạy hằng ngày", key="t3_makecron"):
        # Resolve cat IDs trước để dùng trong job
        category_ids3 = list(selected_cat_ids3)
        if new_cat_slugs3.strip():
            slugs3 = [s.strip().lower() for s in new_cat_slugs3.split(",") if s.strip()]
            try:
                created_ids3 = wp_ensure_categories(slugs3, create_missing=True)
                category_ids3 = list(dict.fromkeys(category_ids3 + created_ids3))
            except Exception as ex:
                st.warning(f"Không thể đảm bảo categories (Tab 3): {ex}")

        def job_daily():
            now_local = dt.datetime.now(tz)
            dmy = now_local.strftime("%d/%m/%Y")
            ymd = now_local.strftime("%Y-%m-%d")
            title = template_title.format(dmy=dmy, ymd=ymd)

            infer_kw_prompt, article_prompt = build_prompt_article(template_keyword, template_hint, int(words3), brand3, auto_kw=True)
            try:
                kw = (template_keyword or "").strip()
                if (not kw) and (template_hint or "").strip():
                    raw_kw = generate_text(GOOGLE_API_KEY, GEMINI_MODEL, infer_kw_prompt, mime="application/json")
                    kw = parse_json_or_repair(raw_kw, GOOGLE_API_KEY, GEMINI_MODEL).get("keyword", "")

                article_prompt_resolved = article_prompt.replace(
                    f'Từ khóa chính: "{template_keyword}".', f'Từ khóa chính: "{kw}".'
                )
                raw = generate_text(GOOGLE_API_KEY, GEMINI_MODEL, article_prompt_resolved, mime="application/json")
                try:
                    data = parse_json_or_repair(raw, GOOGLE_API_KEY, GEMINI_MODEL)
                except Exception:
                    data = minimal_article(title_hint=title, keyword=kw)

                content_md = data["content_markdown"]
                slug = data["meta"]["slug"] or slugify(title)

                # ensure FAQ
                data = ensure_faq(
                    data, fallback_prompt_fn=generate_text,
                    api_key=GOOGLE_API_KEY, model=GEMINI_MODEL,
                    content_text=content_md, keyword=kw or title
                )

                # strip H1 + humanize
                brand_name = get_brand()
                content_md = md_to_html(content_md, title)
                content_md = humanize_text(content_md, brand_name)
                title = humanize_text(title, brand_name)

                # featured
                featured_media_id = None
                img_info = None
                if auto_img3:
                    try:
                        ai_img = generate_ai_images(
                            f"Ảnh minh hoạ featured, tự nhiên, không watermark cho chủ đề: {title} — {kw}",
                            n=1, size=os.getenv("WHOMEAI_DEFAULT_SIZE","1024x1024")
                        )
                        if ai_img:
                            media = wp_upload_media_from_bytes(ai_img[0]["bytes"], ai_img[0]["filename"], ai_img[0]["mime"])
                            featured_media_id = media.get("id")
                        else:
                            raise RuntimeError("WhomeAI không trả ảnh")
                    except Exception:
                        img_info = get_feature_image(kw, template_hint, title, ai_first=False)
                        media = wp_upload_media_from_bytes(img_info["bytes"], img_info["filename"], img_info["mime"])
                        featured_media_id = media.get("id")

                # inline
                uploaded_inline_urls = []
                if inline3 and inline3_count > 0:
                    try:
                        inline_imgs = generate_ai_images(
                            f"Ảnh minh hoạ đẹp, tự nhiên, không watermark cho chủ đề: {title} — {kw}",
                            n=int(inline3_count),
                            size=os.getenv("WHOMEAI_DEFAULT_SIZE", "1024x1024")
                        )
                        for im in inline_imgs:
                            m = wp_upload_media_from_bytes(im["bytes"], im["filename"], im["mime"])
                            if "source_url" in m:
                                uploaded_inline_urls.append(m["source_url"])
                    except Exception as ex:
                        logger.warning(f"Inline AI image (tab3) error: {ex}")

                content_md_final = inject_inline_images_html(content_md, uploaded_inline_urls)
                content_html_body = md_to_html(content_md_final)
                content_html_body += faq_block_html(data.get("faq", []))
                content_html = f"<div class='entry-content'>\n{content_html_body}\n</div>"
                wp_res = wp_post(
                    title, content_html, status="publish",
                    featured_media=featured_media_id,
                    post_type=post_type3 or "posts",
                    categories=(category_ids3 or None)
                )

                record = {
                    "ts": dt.datetime.now(tz).isoformat(),
                    "mode": "tab3",
                    "template_title": template_title,
                    "meta": data.get("meta", {}),
                    "primary_keyword": data.get("primary_keyword", kw),
                    "secondary_keywords": data.get("secondary_keywords", []),
                    "faq": data.get("faq", []),
                    "schema": data.get("schema", {}),
                    "content_markdown": content_md_final,
                    "slug": slug,
                    "wp_response": wp_res,
                    "featured_media_id": featured_media_id,
                    "inline_image_urls": uploaded_inline_urls,
                    "post_type": post_type3,
                    "categories": category_ids3,
                }
                save_record(slug, record)
            except Exception as e:
                logger.exception(e)

        trigger = CronTrigger(hour=int(hour), minute=int(minute), timezone=tz)
        st.session_state.scheduler.add_job(job_daily, trigger, id=f"daily-{uuid.uuid4()}", replace_existing=False)
        if run_today:
            st.session_state.scheduler.add_job(job_daily, run_date=dt.datetime.now(tz) + dt.timedelta(seconds=3))
        st.success(f"Đã tạo lịch chạy hằng ngày lúc {int(hour):02d}:{int(minute):02d}. App cần chạy để job thực thi.")

# ----- Monitor jobs -----
st.divider()
st.subheader("📋 Jobs đã lên lịch (trong phiên)")
jobs = st.session_state.jobs
if jobs:
    for jid, meta in jobs.items():
        st.write(f"- [{meta.get('status','scheduled')}] {meta.get('func')} @ {meta.get('time','')} — id={jid}")
else:
    st.write("Chưa có job.")
