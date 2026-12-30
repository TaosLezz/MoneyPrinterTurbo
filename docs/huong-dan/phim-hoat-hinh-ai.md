# Phim hoạt hình AI

Biến một chủ đề thành phim hoạt hình ngắn. AI viết kịch bản, chia cảnh. Hình do máy bạn vẽ bằng bộ dựng 2D và Blender, không dùng dịch vụ tạo video.

Trang có ba thẻ: **Phim từ chủ đề**, **Phân cảnh** và **Mô hình 3D**.

## Cần có

- Một AI viết kịch bản trong [Cài đặt](cai-dat.md#nhà-cung-cấp-ai).
- FFmpeg. Cảnh 3D cần thêm Blender 4.5. Xem trạng thái ở **Cài đặt → Mô hình và công cụ**.
- Mạng Internet cho giọng có sẵn (Microsoft Edge, miễn phí). Lời đọc được gửi tới Microsoft để tạo tiếng.

## Phim từ chủ đề

![Thẻ Phim từ chủ đề](anh/phim-hoat-hinh.webp)

1. Nhập **Chủ đề**.
2. Chọn số phim (1 đến 50, mỗi phim một ý), độ dài, khung hình và giọng.
3. **Phong cách** có thể để trống cho máy tự chọn.
4. Đánh dấu **Dựng bản nháp ngay** nếu muốn có phim luôn. Bỏ trống thì máy chỉ viết kịch bản để bạn đọc trước. Nên bỏ trống khi thử chủ đề mới, vì dựng hình lâu hơn viết nhiều.
5. Với AI trả phí, đánh dấu ô đồng ý. Dưới nút có số lần gọi dự kiến, ví dụ 7–15 lần cho một phim.
6. Bấm **Bắt đầu viết**.

**Giới hạn chi tiêu** hiện ra khi dùng AI trả phí. Mục này dừng việc viết khi chạm số tiền bạn đặt. Bạn phải nhập giá đọc vào và giá viết ra của dịch vụ, vì Studio không có bảng giá. Để 0 là không giới hạn.

Kết quả nằm ở **Các lần viết**. Mở một dòng để đọc ý tưởng, kịch bản, điểm chấm và chi phí ước tính. Nếu lượt viết dừng giữa chừng, bấm **Làm tiếp phần còn thiếu**. Phần đã viết được giữ lại.

### Loạt 5 phim ngắn

Làm năm tập dọc 9:16 từ một chủ đề, mỗi tập tự thử giọng. Tính năng này chỉ dùng AI viết chạy trên máy như Ollama. Nếu đang chọn AI trả phí, loạt phim sẽ báo lỗi thay vì tính tiền. Phần giọng cần bộ giọng tiếng Việt như [Hoạt hình ba nhân vật](ba-nhan-vat.md).

## Phân cảnh

![Thẻ Phân cảnh](anh/phan-canh.webp)

Mở một kịch bản đã viết, hoặc một mẫu trong **Mẫu có sẵn**.

1. Chọn cảnh ở cột trái.
2. Sửa **Lời đọc** và **Độ dài cảnh** ở cột phải.
3. Xem mục **Kiểm tra**. Có lỗi thì chưa dựng được.
4. Bấm **Lưu thành bản mới**. Bản gốc luôn được giữ.
5. Bấm **Dựng bản nháp** (nửa cỡ) để xem thử, ưng rồi mới **Dựng bản đầy đủ**.

Sau khi lưu, trang cho biết cảnh nào phải vẽ lại, cảnh nào chỉ đổi lời. Chỉ đổi lời thì nhanh hơn.

## Mô hình 3D

![Thẻ Mô hình 3D](anh/mo-hinh-3d.webp)

Dùng con vật, nhân vật do họa sĩ làm sẵn. Kết quả đẹp hơn để máy tự nặn hình.

1. Bấm **Tải bộ mẫu khởi đầu** để thử với bốn khủng long miễn phí, hoặc thêm file `.glb` của bạn (tối đa 100 MB trên trang này).
2. Ghi chiều cao thật tính bằng mét. Máy dùng số này để giữ đúng tỷ lệ giữa các con vật.
3. Chọn đúng **Giấy phép** và ghi tên người tạo. Mẫu CC BY bắt buộc ghi công khi đăng.
4. Ở **Thử mẫu trong một cảnh**, chọn mẫu, khung cảnh, thời điểm rồi bấm **Tạo video thử**. Bước này chỉ viết kịch bản thử. Mở nó ở thẻ Phân cảnh để dựng.

Con vật chỉ làm được động tác có sẵn trong file. Nơi tìm mẫu và cách viết cảnh nâng cao: [Dùng mẫu 3D có sẵn](../creative/MODELS_3D.md).

## Mất bao lâu

Số đo trên Mac mini M4, 16 GB RAM, cho các phim có nhiều cảnh 3D:

| Phim | Thời gian dựng |
|---|---|
| Bản nháp nửa cỡ, 39 giây | khoảng 16 phút |
| Bản đầy đủ, 25 giây, mẫu `.glb` | khoảng 17 phút |
| Bản đầy đủ, 24–44 giây, cảnh biển | 22 đến 88 phút |

Phim 2D nhanh hơn nhiều. Chi tiết: [Số đo hiệu năng](../creative/BENCHMARKS.md).

## Điểm chất lượng

Mỗi phim có thể có điểm nội bộ trên 100 và danh sách lỗi theo thời điểm. Đây là số đo của máy, giúp tìm chỗ cần xem lại. Điểm này không nói lên phim sẽ có nhiều lượt xem hay không. Số liệu ghi **Chưa kiểm chứng** cần được bạn tra lại trước khi đăng.
