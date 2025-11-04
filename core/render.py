from __future__ import annotations
import markdown as md
import re

def md_to_html(markdown_text: str,title: str | None = None) -> str:
    """
    Loại bỏ H1 trong nội dung để tránh trùng với H1 (title) của WP.
    - Bỏ H1 markdown đầu bài nếu có: '# .....'
    - Bỏ mọi thẻ HTML <h1>...</h1> nếu có
    - (Tuỳ chọn) nếu H1 đầu bài trùng title, cũng gỡ
    - Convert Markdown (có bảng, danh sách, heading) sang HTML5.
    - Giữ nguyên các khối HTML đã chèn (figure/img) trong nội dung.
    """
    # 1) Cắt H1 markdown ở ngay đầu (nếu có)
    #    Ví dụ: "# Tiêu đề\n" hoặc "# Tiêu đề\r\n"
    s = markdown_text or ""
    # 2) Cắt các thẻ <h1>...</h1> ở bất kỳ đâu (an toàn hơn)
    s = re.sub(r'<h1[^>]*>.*?</h1>\s*', '', s, flags=re.IGNORECASE | re.DOTALL)

    # 3) Nếu vẫn còn H1 markdown nằm giữa bài (hiếm), hạ nó xuống H2
    #    Lưu ý: làm “nhẹ tay” để tránh đụng code fences
    s = re.sub(r'(^|\n)\s*#\s+(?=[^\n]+)', r'\1## ', s)
    return md.markdown(
        s or "",
        output_format="html5",
        extensions=[
            "extra",        # tổng hợp nhiều tiện ích (emphasis, code, footnotes…)
            "tables",       # hỗ trợ bảng Markdown | a | b |
            "sane_lists",   # danh sách ổn định
            "toc",          # (tùy) table of contents nếu có
            "smarty",       # dấu câu đẹp (“ ” …)
        ],
    )
def faq_block_html(faq_list):
    if not faq_list: 
        return ""
    html = ['<section class="faq-block"><h2>Câu hỏi thường gặp (FAQ)</h2><dl>']
    for qa in faq_list:
        q = (qa.get("q","")).strip()
        a = (qa.get("a","")).strip()
        if q and a:
            html.append(f"<dt>{q}</dt><dd>{a}</dd>")
    html.append("</dl></section>")
    return "\n".join(html)
