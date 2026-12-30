# Xử lý lỗi thường gặp

Khi một video lỗi, mở [Hàng đợi](hang-doi-va-lich-su.md) hoặc Lịch sử, bấm vào việc đó và đọc **Nguyên nhân** cùng **Cách xử lý** trước.

## Không mở được Studio

| Hiện tượng | Cách xử lý |
|---|---|
| Trình duyệt báo không kết nối được | Cửa sổ chạy Studio đã đóng. Chạy lại `studio.bat` hoặc `./studio.sh` |
| Báo thiếu Node.js hoặc Python | Chạy lệnh `status` để xem còn thiếu gì |
| Cổng 8517 đang bận | Dừng Studio đang chạy bằng lệnh `stop`, hoặc mở cổng khác: `./studio.sh --web-port 8527` |
| **Chưa kết nối được máy chủ xử lý video** | Chờ vài giây để tự kết nối lại. Nếu không được, dừng rồi mở lại Studio |
| Lần mở đầu tiên lâu | Máy đang dựng giao diện, mất một đến hai phút |

## Không bấm được nút tạo

Đọc mục **Còn thiếu** ở cột bên phải.

| Thông báo | Cách xử lý |
|---|---|
| Chưa có khóa API | Mở [Cài đặt](cai-dat.md#nhà-cung-cấp-ai), dán khóa rồi bấm **Lưu** |
| Ollama chưa chạy trên máy này | Mở Ollama, kiểm tra mô hình đã tải, rồi tải lại trang |
| Chưa cài giọng đọc tiếng Việt VieNeu | Cài theo [hướng dẫn](../../vn/HUONG-DAN.md), hoặc dùng Video từ nhiều nguồn với giọng Edge |
| Không thấy GPU NVIDIA | Chức năng đó cần máy khác. Trên Mac, dùng Video từ nhiều nguồn, Phim hoạt hình AI hoặc Quảng cáo từ ảnh |
| Cần Blender 4.5 LTS | Cài Blender 4.5 rồi mở lại Studio |
| Cần đồng ý | Đánh dấu ô đồng ý sau khi đọc tên dịch vụ |

## Video chờ mãi không chạy

Máy chỉ dựng một video nặng mỗi lúc. Mở Hàng đợi để xem việc nào đang giữ lượt. Giao diện cũ hoặc lệnh dựng chạy ở cửa sổ khác cũng tính.

## Video lỗi giữa chừng

| Nguyên nhân | Cách xử lý |
|---|---|
| Hết dung lượng | Studio cảnh báo ở góc dưới bên trái khi ổ đĩa còn ít. Dọn chỗ trống hoặc xóa bộ nhớ đệm trong **Cài đặt → Hiệu năng** |
| Dịch vụ từ chối, hết hạn mức | Kiểm tra số dư và khóa trên trang của dịch vụ. Chạy lại sau |
| Không tìm thấy cảnh phù hợp | Đổi **Từ khóa tìm hình** sang từ tiếng Anh đơn giản hơn |
| Lỗi giọng đọc Edge | Kiểm tra mạng rồi bấm **Chạy lại** |
| **Bị gián đoạn** | Studio hoặc máy đã tắt lúc đang chạy. Bấm **Chạy lại** |

Với dịch vụ trả phí, kiểm tra trên trang của họ xem yêu cầu cũ đã chạy chưa trước khi chạy lại.

## Kết quả chưa ưng

| Vấn đề | Thử |
|---|---|
| Hình không khớp lời | Sửa từ khóa, bật **Khớp clip với kịch bản** |
| Giọng đọc sai chữ | Viết số và từ viết tắt thành chữ, rồi nghe thử đoạn đầu |
| Nhạc át lời | Giảm âm lượng nhạc ở bước Nhạc |
| Phụ đề che hình | Đổi vị trí hoặc giảm cỡ chữ |
| Con vật 3D xấu | Dùng [mẫu `.glb`](phim-hoat-hinh-ai.md#mô-hình-3d) của họa sĩ |

## Gửi thông tin nhờ hỗ trợ

1. Mở việc bị lỗi, bấm **Sao chép nhật ký**.
2. Ghi lại bạn đã chọn gì và đang dùng Windows hay macOS.
3. Xóa khóa API, tên và đường dẫn cá nhân trước khi gửi.

Nhật ký của Studio nằm ở `storage/studio/api.log` và `web.log`.

## Quay lại giao diện cũ

Chạy `.\studio.bat stop` rồi `.\studio.bat legacy` (macOS: `./studio.sh`). Dữ liệu dùng chung nên không mất gì.
