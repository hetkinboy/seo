from __future__ import annotations
import os, re, json
import google.generativeai as genai
from tenacity import retry, wait_exponential, stop_after_attempt
from typing import Dict, List

# ---------- Gemini base ----------
def ensure_faq(data: Dict, fallback_prompt_fn, api_key: str, model: str, content_text: str, keyword: str) -> Dict:
    """
    Nếu data['faq'] rỗng hoặc không hợp lệ → gọi 1 prompt ngắn để sinh 3–5 FAQ.
    fallback_prompt_fn: hàm generate_text(api_key, model, prompt, mime)
    """
    faq = data.get("faq") or []
    if isinstance(faq, list) and len(faq) >= 3 and isinstance(faq[0], dict) and {"q","a"}.issubset(faq[0].keys()):
        return data  # OK

    prompt_faq = f"""
Sinh 4 câu hỏi thường gặp (FAQ) cho bài viết, tiếng Việt, bám sát từ khóa "{keyword}".
Dựa vào nội dung sau (trích lược):
\"\"\"{content_text[:2000]}\"\"\"
Trả về JSON duy nhất dạng:
{{"faq":[{{"q":"...","a":"..."}}, {{...}}]}}
"""
    raw = fallback_prompt_fn(api_key, model, prompt_faq, mime="application/json")
    try:
        fixed = parse_json_or_repair(raw, api_key, model)
        if "faq" in fixed and isinstance(fixed["faq"], list) and fixed["faq"]:
            data["faq"] = fixed["faq"][:5]
    except Exception:
        # last-resort default
        data["faq"] = [
            {"q": f"{keyword} là gì?", "a": f"{keyword} là chủ đề được quan tâm; xem nội dung chi tiết ở trên."},
            {"q": f"Có nên trải nghiệm {keyword} không?", "a": "Phụ thuộc nhu cầu cá nhân; bài viết đã liệt kê ưu/nhược điểm để bạn cân nhắc."},
            {"q": f"{keyword} có lưu ý gì?", "a": "Hãy đọc mục lưu ý và kinh nghiệm thực tế trong bài để chuẩn bị tốt hơn."},
            {"q": f"{keyword} chi phí khoảng bao nhiêu?", "a": "Giá/chi phí thay đổi theo thời điểm; tham khảo bảng và mục chi phí trong bài."},
        ]
    return data

def _cfg(api_key: str):
    if not api_key:
        raise RuntimeError("Thiếu GOOGLE_API_KEY trong .env")
    genai.configure(api_key=api_key)

def gemini_model(api_key: str, model: str, mime: str = "application/json"):
    _cfg(api_key)
    return genai.GenerativeModel(
        model,
        generation_config={
            "temperature": 0.7,
            "top_p": 0.9,
            "top_k": 40,
            "max_output_tokens": 8192,
            "response_mime_type": mime,
        },
    )

@retry(wait=wait_exponential(multiplier=1, min=2, max=20), stop=stop_after_attempt(5))
def generate_text(api_key: str, model: str, prompt: str, mime: str = "application/json") -> str:
    m = gemini_model(api_key, model, mime=mime)
    resp = m.generate_content(prompt)
    return resp.text

# ---------- Prompt builders ----------

def build_prompt_article(keyword: str, hint: str, words: int, brand: str, auto_kw: bool):
    infer_kw = ""
    if auto_kw and (not (keyword or "").strip()) and (hint or "").strip():
        infer_kw = (
            'Chỉ trả về JSON hợp lệ: {"keyword":"..." }.\n'
            f'Suy 1 từ khóa chính tiếng Việt từ gợi ý: "{hint}".'
        )
# - Thêm 1–2 đoạn CTA nhẹ theo brand: "{brand}" 
    article_task = f"""
Bạn là chuyên gia SEO. Viết 1 bài CHUẨN SEO (~{words} từ ±15%), tiếng Việt:
- Meta title/description (độ dài hợp lý), slug
- Cấu trúc H1–H3 rõ ràng, có bullet và BẢNG (Markdown table chuẩn)
- Tuyệt đối KHÔNG thêm năm (như 2024, 2025...) vào tiêu đề hoặc nội dung trừ khi từ khóa gốc có năm.
- **BẮT BUỘC** có mục FAQ **tối thiểu 3 câu hỏi** liên quan trực tiếp tới từ khóa chính
- Sơ đồ cấu trúc dữ liệu Schema.org dạng:
- JSON-LD Article + FAQPage
- Sử dụng từ khoá chính và phụ hợp lý, tự nhiên trong bài.
- Sử dụng giọng văn thân thiện, dễ đọc, tránh cứng nhắc. 
- Sử dụng các từ đồng nghĩa, biến thể từ khoá để tăng tính tự nhiên.
- Chia bài thành các phần với tiêu đề phụ rõ ràng (H2, H3).
- Tối ưu cho tìm kiếm giọng nói (voice search) với các câu hỏi tự nhiên.
- Đảm bảo nội dung không trùng lặp, duy nhất và có giá trị cho người đọc.


Từ khóa chính: "{keyword}". Nếu trống, hãy tự chọn theo gợi ý.

CHỈ TRẢ VỀ JSON (application/json) theo mẫu:
{{
  "meta": {{"title":"","description":"","slug":""}},
  "content_markdown": "## ...",
  "faq": [{{"q":"","a":""}}],
  "schema": {{"@context":"https://schema.org","@graph":[]}},
  "primary_keyword": "",
  "secondary_keywords": []
}}
""".strip()
    return infer_kw, article_task

# ---------- Robust JSON parsing ----------

def _strip_code_fences(s: str) -> str:
    import re
    s = s.strip()
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.I)
    s = re.sub(r"\s*```$", "", s)
    return s.strip()

def _extract_balanced_json(s: str) -> str | None:
    start = None
    depth = 0
    for i, ch in enumerate(s):
        if ch == '{':
            if depth == 0:
                start = i
            depth += 1
        elif ch == '}':
            if depth > 0:
                depth -= 1
                if depth == 0 and start is not None:
                    return s[start:i+1]
    return None

def parse_json_strict(raw: str) -> dict:
    try:
        return json.loads(raw)
    except Exception:
        pass
    s = _strip_code_fences(raw)
    try:
        return json.loads(s)
    except Exception:
        pass
    candidate = _extract_balanced_json(s)
    if candidate:
        return json.loads(candidate)
    raise ValueError("JSON không hợp lệ từ model.")

def parse_json_or_repair(raw: str, api_key: str, model: str) -> dict:
    try:
        return parse_json_strict(raw)
    except Exception:
        repair_prompt = (
            "Nhiệm vụ: CHỈ trả về JSON hợp lệ (application/json), không thêm markdown/chú thích.\n"
            f"Chuẩn hoá nội dung sau thành JSON thuần:\n{raw}"
        )
        fixed = generate_text(api_key, model, repair_prompt, mime="application/json")
        return parse_json_strict(fixed)

def minimal_article(title_hint: str = "Bài viết", keyword: str = "") -> dict:
    t = title_hint or (keyword or "Bài viết")
    return {
        "meta": {"title": t, "description": t, "slug": ""},
        "content_markdown": f"## Tổng quan\n\nBài viết về **{keyword or t}** sẽ được cập nhật.",
        "faq": [],
        "schema": {"@context": "https://schema.org", "@graph": []},
        "primary_keyword": keyword or "",
        "secondary_keywords": []
    }
