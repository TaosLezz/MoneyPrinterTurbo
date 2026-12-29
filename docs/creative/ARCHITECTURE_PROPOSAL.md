# Các phương án đã cân nhắc

Tài liệu này ghi **vì sao** chọn kiến trúc hiện tại. Cách nó hoạt động nằm ở [ARCHITECTURE.md](ARCHITECTURE.md).

## 1. Dựng hình bằng gì

| Phương án | Ưu | Nhược | Quyết định |
|---|---|---|---|
| **Blender 4.5 LTS, EEVEE, chạy nền** | 3D thật, API Python, chạy trên Mac và Windows, không cần CUDA | Tải khoảng 800 MB; 0,5–1,5 giây mỗi khung | **Chọn cho 3D** |
| **skia-python** | Vector sắc nét, nhanh (dưới 0,1 giây mỗi khung), BSD-3 | Tự viết chuyển động | **Chọn cho 2D, phụ đề, số đếm** |
| Remotion | Hệ sinh thái React mạnh | Chỉ miễn phí cho tổ chức tối đa 3 người; thêm Node | Loại |
| Three.js, Babylon.js | Miễn phí, nhiều ví dụ | Cần trình duyệt chạy nền, kết quả lệ thuộc driver | Để dành |
| Motion Canvas, Revideo | Tốt cho đồ họa giải thích | Thêm Node, trùng vai với skia | Để dành |
| Manim | Rất tốt cho toán | Phong cách dễ nhận ra, hợp ít chủ đề | Để dành |
| MuJoCo, Rapier | Vật lý thật, Apache-2.0 | Chưa cần cho 5 video đầu | Dùng khi làm đua bi |
| Video AI cục bộ (Wan 2.2, LTX) | Hình phong phú | Cần CUDA; máy Mac không chạy nổi | Để Codex thử |
| Video AI trả phí | Nhân vật và cảnh khó | Tốn tiền, khó giữ nhất quán | Chờ người dùng cho phép |

Bảng đầy đủ 40 repo: [technology_index.json](research/technology_index.json).

## 2. LLM được phép viết gì

Bản mẫu [GPT-code-video-skills](https://github.com/zhenbai123/GPT-code-video-skills) để AI viết code dựng từng video. Kết quả linh hoạt, nhưng mỗi lần chạy là một chương trình lạ trên máy người dùng.

**Chọn:** LLM chỉ viết **JSON**. JSON gọi tên một *kit* trong danh sách cho phép, và mọi tham số có giới hạn. Code dựng hình do người và AI phát triển viết trước, có test. Đổi lại, muốn kiểu hình mới phải viết kit mới.

Ba nguyên tắc lấy từ bản mẫu (mã MIT, không chép code): hình là hàm của số khung, duyệt khung chính trước khi render cả video, tiếng khớp theo khung. Nhánh `case-sanxiang` dùng lại nhân vật của phim gốc, nên không lấy tài sản nào từ đó.

## 3. Đặt code ở đâu

- **`app/creative/`**: được chọn. CI kiểm tra thư mục `app`, và phần lõi không phụ thuộc Windows hay CUDA.
- `vn/`: gắn với tiếng Việt, Windows và CUDA. Creative Engine dùng lại bản Blender của nó.
- Ứng dụng riêng: loại, vì sẽ trùng giọng đọc, LLM, cấu hình và hàng đợi.

## 4. Giữ nhân vật nhất quán

Nhân vật là lưới 3D có xương hoặc hình vector có khớp, nên giống hệt nhau ở mọi cảnh. Ảnh AI tách lớp bị loại: nó dễ thành trình chiếu ảnh và không cho cơ thể cử động thật.
