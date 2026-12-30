# Anime

Trang có ba kiểu phim. Yêu cầu của mỗi kiểu rất khác nhau.

![Trang Anime](anh/anime.webp)

| Kiểu | Kết quả | Cần có |
|---|---|---|
| **Anime từ mô tả** | Ba cảnh do AI vẽ, mỗi cảnh vài giây | Bộ mô hình anime, card NVIDIA, 1,5 GB trống |
| **Cảnh 3D trên cầu** | Phim 3D 18 giây, 36 khung hình mỗi giây | Blender 4.5 LTS, FFmpeg, 2,5 GB trống |
| **Đấu kiếm trên hồ** | Mẫu 2D cố định 18 giây, Full HD | Chỉ cần FFmpeg |

Muốn thử nhanh, chọn **Đấu kiếm trên hồ**.

## Anime từ mô tả

1. Viết **Kịch bản**: nhân vật, nơi chốn, chuyện xảy ra. Tối đa 1.200 ký tự.
2. Chọn cách viết ba cảnh:
   - **Ollama trên máy này**: miễn phí.
   - **ChatGPT qua Codex**: gửi mô tả ra ngoài, trừ vào hạn mức tài khoản. Phải đánh dấu đồng ý.
   - **Tự nhập 3 cảnh**: không cần AI viết.
3. Bấm **Viết 3 cảnh**, rồi đọc và sửa. Mô tả cảnh viết bằng tiếng Anh, từ 8 đến 420 ký tự.
4. Bấm **Dựng phim**.

Khi một nhân vật xuất hiện nhiều cảnh, lặp lại nguyên chi tiết tóc và trang phục. Dù vậy, khuôn mặt vẫn có thể khác nhau. Trong **Tùy chỉnh thêm**, chọn 448 × 256 nếu card đồ họa yếu, và giữ nguyên **Seed** để ra bố cục gần giống lần trước.

Cách cài bộ mô hình: [Anime AI](../../vn/ANIME.md).

## Cảnh 3D trên cầu

1. Viết **Mô tả cảnh**, ví dụ "Trăng tròn, tuyết rơi, kiếm khách áo tím".
2. Bấm **Đọc cảnh**. Máy nhận từ khóa về ánh sáng, thời tiết, màu áo, đòn đánh và góc máy. Phần không nhắc tới dùng mặc định.
3. Xem **Cảnh đã đọc**, đổi từng mục trong **Chỉnh từng mục** nếu cần.
4. Chọn **Xem thử 540p** cho lần đầu, rồi bấm **Dựng phim 3D**.

Blender phải nằm trong PATH hoặc trong `storage/vn/work/blender`. Phần Phim hoạt hình AI có thể tìm thấy Blender ở nơi khác, nên trang này vẫn có khi báo thiếu.

## Đấu kiếm trên hồ

Chọn **Hoàng hôn** hoặc **Đêm trăng**, bấm **Dựng hoạt hình**. Nhân vật và động tác không đổi được.
