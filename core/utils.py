# core/utils.py
from __future__ import annotations
import re
from html import escape
from typing import List, Tuple, Optional

def ensure_headings(md_text: str) -> str:
    if not md_text:
        return "## Tổng quan\n\n"
    if "## " not in md_text:
        md_text = "## Tổng quan\n\n" + md_text
    return md_text

def build_wp_image_block(url: str, media_id: Optional[int], alt: str,
                         size_slug: str = "full",
                         width: Optional[int] = None, height: Optional[int] = None) -> str:
    if not url:
        return ""
    import json
    attrs = {}
    if media_id: attrs["id"] = media_id
    attrs["sizeSlug"] = size_slug
    attrs_json = json.dumps(attrs, ensure_ascii=False)
    alt_ = escape(alt or "")
    w = f' width="{int(width)}"' if width else ""
    h = f' height="{int(height)}"' if height else ""
    return (
        f'<!-- wp:image {attrs_json} -->\n'
        f'<figure class="wp-block-image size-{size_slug}">'
        f'<img src="{escape(url)}" alt="{alt_}" loading="lazy"{w}{h} />'
        f'</figure>\n'
        f'<!-- /wp:image -->'
    )

_DASH_PAT = re.compile(r'^\s*[-–—]+\s*$', flags=re.UNICODE)
_PIPE_ROW_PAT = re.compile(r'.*\|.*\|.*')

def _is_pipe_row(line: str) -> bool:
    s = line.strip()
    if not s: return False
    if _DASH_PAT.match(s): return False
    return bool(_PIPE_ROW_PAT.match(s))

def _split_cells(line: str) -> List[str]:
    s = line.strip()
    if s.startswith("|"): s = s[1:]
    if s.endswith("|"): s = s[:-1]
    cells = [c.strip() for c in s.split("|")]
    cells = [c for c in cells if not _DASH_PAT.match(c)]
    return cells

def _consume_table_block(lines: List[str], start: int) -> Tuple[str, int]:
    rows: List[List[str]] = []
    i = start
    while i < len(lines) and (_is_pipe_row(lines[i]) or _DASH_PAT.match(lines[i].strip())):
        if _is_pipe_row(lines[i]):
            cells = _split_cells(lines[i])
            if cells: rows.append(cells)
        i += 1
    if not rows:
        return lines[start], start + 1
    header = rows[0]
    body = rows[1:] if len(rows) > 1 else []
    def _fit(r: List[str]) -> List[str]:
        if len(r) < len(header): return r + [""] * (len(header) - len(r))
        if len(r) > len(header): return r[:len(header)]
        return r
    html = ['<!-- wp:table -->', '<figure class="wp-block-table"><table>']
    if header:
        html.append("<thead><tr>" + "".join(f"<th>{escape(c)}</th>" for c in header) + "</tr></thead>")
    if body:
        html.append("<tbody>")
        for r in body:
            r = _fit(r)
            html.append("<tr>" + "".join(f"<td>{escape(c)}</td>" for c in r) + "</tr>")
        html.append("</tbody>")
    html.append("</table></figure>")
    html.append('<!-- /wp:table -->')
    return "\n".join(html), i

_LIST_ITEM_PAT = re.compile(r'^\s*[-*]\s+(.+)$')

def _consume_list_block(lines: List[str], start: int) -> Tuple[str, int]:
    items = []
    i = start
    while i < len(lines):
        m = _LIST_ITEM_PAT.match(lines[i])
        if not m: break
        items.append(m.group(1).strip())
        i += 1
    if not items:
        return lines[start], start + 1
    html = ['<!-- wp:list -->', '<ul>']
    for it in items: html.append(f"<li>{escape(it)}</li>")
    html.append('</ul>')
    html.append('<!-- /wp:list -->')
    return "\n".join(html), i

def _heading_level(line: str) -> int:
    if line.startswith("### "): return 3
    if line.startswith("## "): return 2
    if line.startswith("# "): return 1
    return 0

def _build_heading_block(text: str, level: int) -> str:
    text_ = escape(text.strip())
    return (
        f'<!-- wp:heading {{"level":{level}}} -->\n'
        f'<h{level}>{text_}</h{level}>\n'
        f'<!-- /wp:heading -->'
    )

def _build_paragraph_block(html_or_text: str) -> str:
    if not html_or_text: return ""
    return (
        f'<!-- wp:paragraph -->\n'
        f'<p>{escape(html_or_text.strip())}</p>\n'
        f'<!-- /wp:paragraph -->'
    )

def convert_markdownish_to_blocks_with_images(
    md_text: str,
    inline_images: List[tuple[str, Optional[int]]],
    alt_prefix: str = ""
) -> str:
    lines = (md_text or "").splitlines()
    out: List[str] = []
    img_it = iter(inline_images)
    i = 0
    while i < len(lines):
        ln = lines[i]
        if _is_pipe_row(ln):
            table_html, ni = _consume_table_block(lines, i)
            out.append(table_html); i = ni; continue
        if _LIST_ITEM_PAT.match(ln):
            list_html, ni = _consume_list_block(lines, i)
            out.append(list_html); i = ni; continue
        lvl = _heading_level(ln)
        if lvl:
            text = ln[lvl+1:].strip()
            out.append(_build_heading_block(text, lvl))
            if lvl == 2:
                try:
                    url, mid = next(img_it)
                    out.append(build_wp_image_block(url, mid, f"{alt_prefix} - minh hoạ"))
                except StopIteration:
                    pass
            i += 1; continue
        if ln.strip() == "":
            out.append(""); i += 1; continue
        # paragraph
        para_lines = [ln]; j = i + 1
        while j < len(lines):
            nxt = lines[j]
            if not nxt.strip(): break
            if _heading_level(nxt) or _LIST_ITEM_PAT.match(nxt) or _is_pipe_row(nxt) or _DASH_PAT.match(nxt.strip()):
                break
            para_lines.append(nxt); j += 1
        paragraph = " ".join(s.strip() for s in para_lines)
        out.append(_build_paragraph_block(paragraph))
        i = j
    for (url, mid) in img_it:
        out.append(build_wp_image_block(url, mid, f"{alt_prefix} - minh hoạ"))
    cleaned, prev_blank = [], False
    for line in out:
        is_blank = (line.strip() == "")
        if is_blank and prev_blank: continue
        cleaned.append(line); prev_blank = is_blank
    return "\n".join(cleaned).strip() + "\n"
