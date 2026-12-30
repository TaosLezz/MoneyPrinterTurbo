# Cài đặt

Mở từ góc dưới bên trái. Ô **Tìm trong cài đặt** tìm theo tên mục.

Thay đổi chỉ được ghi khi bấm **Lưu**. Nếu đang dựng video, giá trị mới được lưu sau khi video xong.

## Nhà cung cấp AI

Dịch vụ viết kịch bản, ý tưởng và từ khóa.

![Mục Nhà cung cấp AI](anh/cai-dat-ai.webp)

1. Chọn một dịch vụ ở cột giữa. Nhóm **Miễn phí hoặc trên máy** nằm gần đầu danh sách.
2. Bấm **Lấy khóa ở đâu** để mở trang tạo khóa, rồi dán khóa vào ô.
3. Kiểm tra **Tên mô hình**. **Xem danh sách model** lấy danh sách từ dịch vụ.
4. Bấm **Dùng nhà cung cấp này**, sau đó **Lưu**.
5. Bấm **Kiểm tra** để thử kết nối. Bước này gửi một câu ngắn và có thể tính phí.

Muốn miễn phí hoàn toàn, cài [Ollama](https://ollama.com), tải một mô hình rồi chọn **Ollama**. Vài dịch vụ dùng đăng nhập thay cho khóa, xem [ChatGPT](../chatgpt-provider.md) và [Codex](../codex-provider.md).

Chỉ các ký tự đầu và cuối của khóa đã lưu hiện trên màn hình. **Đổi khóa** thay khóa, **Xóa khóa** bỏ khóa.

## Tư liệu hình ảnh và video

![Mục Tư liệu hình ảnh và video](anh/cai-dat-tu-lieu.webp)

Pexels, Pixabay và Coverr miễn phí nhưng cần khóa. Có thể lưu nhiều khóa cho một kho, mỗi dòng một khóa. Các dịch vụ tạo video và ảnh bằng AI thường tính phí theo từng cảnh.

## Giọng đọc

Microsoft Edge TTS không cần khóa. Chatterbox và Kokoro cần địa chỉ máy chủ giọng chạy trên máy bạn. Các dịch vụ khác cần khóa.

## Mô hình và công cụ

![Mục Mô hình và công cụ](anh/cai-dat-may.webp)

Cho biết FFmpeg, Blender, card đồ họa, Ollama và các bộ giọng đã sẵn sàng chưa. Phần này chỉ để xem. Hãy mở mục này đầu tiên khi một chức năng báo thiếu điều kiện.

## Hiệu năng

| Mục | Gợi ý |
|---|---|
| **Số video chạy cùng lúc** | Giữ 1. Studio mới vẫn dựng từng video một, mục này chủ yếu dành cho giao diện cũ |
| **Số tải tư liệu cùng lúc** | 1, 2, 4, 6 hoặc 8. Cao quá có thể bị kho video giới hạn |
| **Số đoạn xử lý cùng lúc** | Tăng thì nhanh hơn nhưng tốn CPU và RAM |
| **Bộ mã hóa video** | `libx264` chạy trên mọi máy. Chọn bộ mã hóa phần cứng nếu máy có |

**Bộ nhớ đệm** xóa clip tải về và kết quả tìm kiếm cũ. Video, dự án, mô hình, hồ sơ giọng và cài đặt không bị xóa.

## Đăng tải

![Mục Đăng tải](anh/cai-dat-dang-tai.webp)

Đăng video lên TikTok, Instagram, YouTube qua dịch vụ Upload-Post.

1. Tạo khóa và người dùng đăng trên Upload-Post, rồi kết nối mạng xã hội ở đó.
2. Dán khóa và **Tên hồ sơ Upload-Post** (không phải email).
3. Chọn các mạng và bật **Bật đăng tải qua Upload-Post**.
4. Chỉ bật **Tự đăng sau khi tạo video** khi đã chắc chắn. Video được đăng công khai ngay và không thu hồi được từ Studio.

## Riêng tư và nhật ký

Bật ghi nhật ký yêu cầu API khi cần tìm lỗi. Nhật ký không chứa khóa. Mức nhật ký mới có hiệu lực sau khi khởi động lại.

## Sao lưu và khôi phục

![Mục Sao lưu và khôi phục](anh/cai-dat-sao-luu.webp)

- **Xuất cài đặt (không có khóa)** an toàn để chuyển sang máy khác.
- **Xuất cả khóa** tạo tệp chứa khóa API. Không gửi qua chat, không đưa lên Git.
- **Chọn tệp để xem trước** hiện từng mục sẽ đổi. Chỉ mục bạn chọn mới được áp dụng.

Phần này không sao lưu video. Hãy chép thư mục `storage` nếu cần giữ video.

## Chung và Nâng cao

**Chung** có giao diện sáng tối, ngôn ngữ và giọng mặc định. **Nâng cao** có khóa bảo vệ API và một lựa chọn chỉ dành cho giao diện cũ.
