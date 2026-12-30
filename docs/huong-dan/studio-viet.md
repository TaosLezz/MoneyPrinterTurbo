# Studio Việt

Làm video dọc 9:16 (720 × 1280) có lời đọc tiếng Việt, phụ đề và nhạc nền. Cảnh lấy từ kho B-roll trên máy.

![Trang Studio Việt](anh/studio-viet.webp)

## Cần có

- Bộ giọng VieNeu. Cách cài: [Dựng video tiếng Việt](../../vn/HUONG-DAN.md). Bộ giọng được thử trên máy có card NVIDIA.
- Kho cảnh trên máy.
- Một nguồn viết kịch bản, trừ khi bạn tự viết lời.

## Các bước

1. Chọn **AI viết theo chủ đề** rồi nhập chủ đề, hoặc chọn **Dùng kịch bản có sẵn** rồi dán lời.
2. Chọn **Giọng đọc** và **Thời lượng** từ 10 đến 60 giây. Mỗi 5 giây là một cảnh.
3. Chọn **Phong cách kể**.
4. Chọn **Nguồn viết kịch bản**.
5. Xem cột **Sẽ tạo**, đánh dấu ô đồng ý nếu có, rồi bấm **Tạo video**.

Khi dùng kịch bản có sẵn, số dòng phải bằng số cảnh. Video 30 giây cần sáu dòng, mỗi dòng tối đa 320 ký tự. Lời được giữ nguyên và không gửi tới nguồn viết.

## Phong cách kể

| Lựa chọn | Khi nào dùng |
|---|---|
| **Tiêu chuẩn** | Kể theo kịch bản và cảnh đã chọn |
| **Review phim** | Rà mâu thuẫn trong lời trước khi đọc, chọn các lượt đọc ăn khớp nhau. Video 30 giây dùng 110–130 tiếng |

## Nguồn viết kịch bản

| Nguồn | Chi phí | Nội dung gửi đi |
|---|---|---|
| **Ollama · Qwen 3.5** | Miễn phí | Không gửi ra ngoài máy |
| **API tương thích ChatGPT** | Theo giá của dịch vụ, tối đa 3 yêu cầu mỗi video | Chủ đề, mô tả cảnh, lời cần sửa |
| **Codex CLI** | Trừ vào hạn mức tài khoản Codex | Chủ đề, tên cảnh, lời kể |

Khóa API nhập ở trang này chỉ dùng cho lượt đó và không được lưu.

## Tùy chỉnh thêm

| Mục | Ý nghĩa |
|---|---|
| **Hermes Agent** | Lập đề cương và điều phối GPU. Cần Ollama |
| **Tạo mới, không dùng cache** | Làm lại kịch bản, giọng và video từ đầu |
| **Chuyển cảnh mượt** | Hòa hình giữa hai cảnh |
| **Hiện phụ đề trên video** | Bật, tắt phụ đề |
| **Âm lượng nhạc nền** | 0 đến 40%. Đặt 0 để bỏ nhạc |
| **Nguồn cảnh** | Để máy chọn theo lời, hoặc tự chọn từng cảnh theo thứ tự |

## Xem kết quả

Video xong có thêm bảng **Đối chiếu lời đọc**. Whisper chép lại giọng đọc và so với kịch bản. Câu ghi **Cần nghe lại** là câu máy nghe không khớp. Hãy nghe thử câu đó trước khi đăng.
