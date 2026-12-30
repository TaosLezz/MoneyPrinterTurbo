# Phân tích video mẫu

Đo số cảnh, nhịp cắt và âm thanh của một video. Dùng để học cách dựng của video mẫu hoặc kiểm tra video của mình. Máy xử lý bằng FFmpeg, không gọi dịch vụ nào.

![Báo cáo phân tích](anh/phan-tich.webp)

## Các bước

1. Chọn **Từ thư viện** hoặc **Tải video lên**.
2. Chọn video: MP4 H.264, từ 0,5 đến 120 giây, tối đa 150 MB và 4K.
3. Bấm **Phân tích video**.

## Đọc báo cáo

| Mục | Ý nghĩa |
|---|---|
| **Số cảnh** | Số đoạn hình tách được theo thay đổi của hình |
| **Trung bình mỗi cảnh** | Số nhỏ là cắt nhanh |
| **Lần cắt mỗi phút** | So nhịp giữa các video dài ngắn khác nhau |
| Sóng âm | Vạch cam là điểm chuyển cảnh |
| **Điểm cần xem lại** | Cảnh máy thấy bất thường |
| **Âm thanh** | Mức to nhỏ, khoảng lặng, nhịp ước tính |

Máy không hiểu lời nói và không đánh giá nội dung. Cảnh chuyển mờ dần có thể bị bỏ sót.

## Lưu

Tải HTML hoặc PDF để xem lại, JSON để lấy số liệu. HTML và PDF có ảnh trích từ video, nên chỉ chia sẻ khi bạn có quyền với video đó.
