# 🎬 Stickman Shorts Studio v2.0 (100% Free Edition)

Ứng dụng Web Studio kéo-thả hiện đại giúp sản xuất video hoạt hình người que 3D **"What If"** chuẩn YouTube Shorts / TikTok (`1080×1920`) với chi phí **0 đồng**.

---

## ✨ Điểm nổi bật của bản v2.0

- **🖥️ Giao diện Web Studio Kéo-Thả (Bỏ Streamlit):** Mượt như phần mềm dựng phim thật, tự động lưu mọi dự án xuống ổ cứng (`projects/`), bấm F5 hay tắt máy mở lại vẫn còn nguyên.
- **🤖 Kịch bản AI Đa luồng (Không lo lỗi 429 hay treo mạng):** Tự động kết nối IPv4 tốc độ cao và xoay vòng qua 6 model Gemini Free + dự phòng *Pollinations AI* (chạy được ngay cả khi không nhập API key).
- **🎙️ Đồng bộ Giọng đọc & Phụ đề chuẩn từng mili-giây:** Dùng `Edge TTS` tạo giọng đọc riêng cho từng cảnh + bắt trực tiếp `WordBoundary` để đóng phụ đề nhảy **2–3 từ kiểu CapCut/TikTok** ngay vùng an toàn của Shorts (không cần tải Whisper nặng máy).
- **🎨 Chế độ Hình ảnh Lai (Hybrid 2.5D + 3D Video):**
  - **Tự động 100% (Free):** Vẽ đồng loạt ảnh Stickman 3D tỉ lệ `9:16` bằng *Pollinations Flux* kèm hiệu ứng chuyển động Camera (`Zoom Nhanh`, `Zoom Mượt`, `Pan`, `Rung Lắc Shake`).
  - **Kéo-Thả Clip 3D tùy chọn:** Kéo thả trực tiếp file `.mp4` từ *Google Flow* hoặc *Kling AI* vào bất kỳ cảnh đắt giá nào (như cảnh Hook 3 giây đầu).
- **💥 Tích hợp sẵn FFmpeg & Sound Effects:** Không cần cài FFmpeg thủ công ra Windows PATH; tự động chèn tiếng *Whoosh / Pop / Impact Boom* ngay điểm chuyển cảnh + trộn nhạc nền.

---

## 🚀 Cách mở Tool (Chỉ 1 cú click)

### Cách 1: Click đúp file `start.bat`
Mở thư mục `d:\Tools\Money\stickman-tool` và click đúp vào **`start.bat`** — trình duyệt sẽ tự động mở Studio tại `http://localhost:8502`.

### Cách 2: Chạy bằng PowerShell
```powershell
cd d:\Tools\Money\stickman-tool
.\venv\Scripts\python.exe server.py
```

---

## 🎯 Quy trình làm 1 Video Shorts trong 3 phút

1. **Bước 1 (Ý tưởng):** Bấm **🎲 Gợi ý 6 Chủ đề dễ Viral** (hoặc tự gõ câu hỏi *What If*), chọn giọng đọc (`Guy US` / `Ryan UK`) rồi bấm:
   - **⚡ Tạo Một Mạch Từ Chủ Đề ➔ Xuất MP4 Luôn!** *(nếu muốn tự động A–Z)*, hoặc
   - **🚀 Bước 1: Tạo Kịch Bản & Phân Cảnh Storyboard** *(nếu muốn duyệt và chỉnh sửa từng cảnh trước)*.
2. **Bước 2 (Kéo-Thả Storyboard):**
   - Kéo biểu tượng `⠿` bên trái thẻ cảnh (hoặc kéo trên thanh **Timeline**) để đảo thứ tự các cảnh.
   - Bấm **🔄 Vẽ 3D** ở cảnh nào muốn đổi góc vẽ mới, hoặc **kéo thả file `.mp4`** từ Google Flow / Kling AI thẳng vào khung dọc `9:16` của Cảnh 1 (Hook).
3. **Bước 3 (Xuất MP4):** Chỉnh màu phụ đề ở cột phải, kéo thả nhạc nền (tùy chọn) và bấm **🎬 Xuất Video MP4 (1080×1920)**.
