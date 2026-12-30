# Hướng dẫn dùng MoneyPrinter Studio

Hướng dẫn cho giao diện mới, mỗi chức năng một trang. Chữ **in đậm** là đúng chữ trên màn hình.

## Mở Studio

Cài đặt lần đầu nằm trong [Dựng video tiếng Việt, mục Giao diện mới](../../vn/HUONG-DAN.md#giao-diện-mới). Khi đã cài xong, chạy lệnh này trong thư mục MoneyPrinterTurbo:

| Máy | Mở | Dừng | Xem còn thiếu gì |
|---|---|---|---|
| Windows | `.\studio.bat` | `.\studio.bat stop` | `.\studio.bat status` |
| macOS, Linux | `./studio.sh` | `./studio.sh stop` | `./studio.sh status` |

Trình duyệt mở http://127.0.0.1:8517. Trang này chỉ mở được trên chính máy đang chạy.

## Làm video đầu tiên

1. Vào [Cài đặt → Nhà cung cấp AI](cai-dat.md#nhà-cung-cấp-ai) và chọn dịch vụ viết kịch bản. Bỏ qua bước này nếu bạn tự viết lời.
2. Vào [Cài đặt → Tư liệu hình ảnh và video](cai-dat.md#tư-liệu-hình-ảnh-và-video) và dán khóa Pexels. Khóa này miễn phí.
3. Mở [Tạo video](tao-video.md), gõ chủ đề, đọc dòng gợi ý cách dựng rồi bấm **Tạo video**.
4. Theo dõi ở [Hàng đợi](hang-doi-va-lich-su.md). Video xong nằm ở [Dự án](du-an.md).

## Chọn trang theo việc cần làm

| Muốn làm | Trang | Cần có |
|---|---|---|
| Gõ một chủ đề, để máy chọn cách dựng | [Tạo video](tao-video.md) | Tùy cách dựng máy chọn |
| Video có cảnh quay thật, tự chỉnh từng phần | [Video từ nhiều nguồn](video-nhieu-nguon.md) | Khóa một kho video, hoặc tệp của bạn |
| Video giọng Việt từ kho cảnh trên máy | [Studio Việt](studio-viet.md) | Bộ giọng VieNeu, kho cảnh |
| Phim hoạt hình 2D, 3D có kịch bản riêng | [Phim hoạt hình AI](phim-hoat-hinh-ai.md) | AI viết kịch bản, Blender 4.5 cho cảnh 3D |
| Nhiều video từ một chủ đề | [Một chủ đề, nhiều video](nhieu-video.md) | Như kiểu dựng bạn chọn |
| Phim hài bố, mẹ, con | [Hoạt hình ba nhân vật](ba-nhan-vat.md) | Ollama, giọng V3, card NVIDIA |
| Quảng cáo 12 giây từ một ảnh | [Quảng cáo từ ảnh](quang-cao-tu-anh.md) | FFmpeg |
| Phim anime ngắn | [Anime](anime.md) | Tùy kiểu, xem trong trang |

## Các trang quản lý

- [Dự án](du-an.md): xem, tải, so sánh, dựng lại video.
- [Kịch bản](kich-ban.md): viết và sửa lời theo từng cảnh.
- [Nhân vật](nhan-vat.md): giữ tên, tính cách và giọng để dùng cho nhiều phim.
- [Giọng nói](giong-noi.md): nghe thử, so sánh, tạo hồ sơ giọng.
- [Thư viện](thu-vien.md): mọi video, hình, âm thanh đã có trên máy.
- [Hàng đợi và Lịch sử](hang-doi-va-lich-su.md): tiến độ, hủy, chạy lại, nhật ký.
- [Phân tích video mẫu](phan-tich-video.md): đo số cảnh, nhịp cắt, âm thanh.
- [Xu hướng](xu-huong.md): tìm video nhiều lượt xem và thử giọng.
- [Cài đặt](cai-dat.md): dịch vụ, khóa, hiệu năng, sao lưu.

Đọc thêm: [Chi phí và riêng tư](chi-phi-va-rieng-tu.md) · [Xử lý lỗi thường gặp](xu-ly-loi.md)

## Cột "Sẽ tạo" và "Còn thiếu"

Các trang tạo video có chung một cột ở bên phải:

- **Sẽ tạo** tóm tắt video sắp dựng. Đọc lại trước khi bấm nút.
- **Còn thiếu** liệt kê điều phải làm trước. Nút tạo chỉ bấm được khi mục này trống.
- Ô đồng ý hiện ra khi nội dung sẽ gửi tới dịch vụ có thể tính phí. Không đánh dấu thì không có gì được gửi.

## Phím tắt

| Phím | Việc |
|---|---|
| Ctrl/⌘ + K | Tìm trang, dự án, lệnh |
| Ctrl/⌘ + Enter | Tạo video từ ô chủ đề |
| ? | Xem danh sách phím tắt |
| Esc | Đóng hộp thoại |

Bấm **?** rồi chọn **Hướng dẫn tạo video** để mở lại phần chuẩn bị ban đầu ngay trong Studio.

## Video và dữ liệu nằm ở đâu

| Nội dung | Thư mục trong MoneyPrinterTurbo |
|---|---|
| Video từ nhiều nguồn | `storage/tasks` |
| Studio Việt, phim ba nhân vật | `storage/vn/outputs` |
| Phim hoạt hình AI | `storage/creative/videos` |
| Mẫu 3D | `storage/creative/models` |
| Kịch bản | `storage/studio/scripts` |
| Hồ sơ giọng | `storage/vn/work/voice-profiles` |
| Cài đặt và khóa API | `config.toml` |

Đây là vị trí mặc định. Nếu máy có `storage/vn-local.json` thì các thư mục `vn` theo tệp đó. Không đưa `storage` và `config.toml` lên Git.

Ảnh trong bộ hướng dẫn dùng dữ liệu mẫu và khóa giả.
