from core.ai_images import generate_ai_images

imgs = generate_ai_images("Con mèo ngồi trên mặt trăng", n=1, size="1024x1792")
print(f"Tạo được {len(imgs)} ảnh.")
with open("test.jpg", "wb") as f:
    f.write(imgs[0]["bytes"])
print("Đã lưu test.jpg")
