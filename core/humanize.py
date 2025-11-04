# core/humanize.py
import re, random

def extract_brand_from_domain(domain: str) -> str:
    """Lấy tên thương hiệu từ domain"""
    if not domain:
        return "Brand"
    base = re.sub(r"https?://", "", domain)
    base = base.split("/")[0]
    base = base.split(".")[0]
    # ví dụ limousinevn.vn -> Limousinevn -> chuẩn lại
    if base.lower() == "limousinevn":
        return "LimousineVN"
    return base.capitalize()

def humanize_text(text: str, brand: str) -> str:
    """
    Làm mềm câu, cá nhân hoá thương hiệu, thêm biến thể 'người thật'.
    - Thay 'tôi/chúng tôi' -> brand
    - Chèn 1 câu nối tự nhiên
    - Biến thiên độ dài câu để tránh đều tăm tắp
    - Thêm CTA nhẹ (xác suất)
    """
    if not text:
        return text

    # 1) cá nhân hoá xưng hô
    replacements = {
        r"\bTôi\b": brand,
        r"\bTôi,\b": f"{brand},",
        r"\bChúng tôi\b": brand,
        r"\bChúng ta\b": brand,
        r"\bWebsite của chúng tôi\b": brand,
        r"\bCông ty\b": brand,
        r"\bđội ngũ của chúng tôi\b": f"đội ngũ {brand}",
    }
    for k, v in replacements.items():
        text = re.sub(k, v, text, flags=re.IGNORECASE)

    # 2) chèn 1 câu nối tự nhiên ngẫu nhiên
    expressions = [
        "Thú thật,", "Thực ra mà nói,", "Theo trải nghiệm của " + brand + ",",
        "Một kinh nghiệm nhỏ,", "Điều thú vị là,"
    ]
    sentences = re.split(r'(?<=[.!?]) +', text)
    if len(sentences) > 3: 
        insert_pos = random.randint(1, max(1, len(sentences)//2))
        sentences.insert(insert_pos, random.choice(expressions))
        text = " ".join(sentences)

    # 3) làm câu bớt đều (đổi vài dấu phẩy thành dấu chấm)
    parts = text.split(". ")
    for i, s in enumerate(parts):
        if len(s.split()) > 20 and random.random() > 0.5:
            parts[i] = s.replace(",", ".")
    text = ". ".join(parts)

    # 4) CTA nhẹ nhàng (đôi khi)
    if random.random() > 0.65 and not re.search(r"liên hệ|xem thêm", text, re.I):
        text += f"\n\n👉 Bạn có thể xem thêm tại {brand} để cập nhật chi tiết mới nhất."
    return text.strip()
