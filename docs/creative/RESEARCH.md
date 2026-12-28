# Nghiên cứu video và công nghệ

Dữ liệu gốc nằm trong [research/](research). File này tóm tắt và nói rõ phần nào chưa biết.

## Đọc trước khi dùng

| Loại | Có gì |
|---|---|
| **Đã xác minh** | 163 trong 176 link được YouTube oEmbed xác nhận là tồn tại và đúng tên. |
| **Đọc từ bên thứ ba** | Lượt xem lấy từ trang thống kê (168), bài báo (5), đoạn trích tìm kiếm (2) và Wikipedia (1). Mỗi dòng có `evidence_url`. |
| **Quan sát từ xem thật** | **Không có.** Chưa ai xem các video này. |
| **Suy luận** | Các mẫu ở mục 2, đánh dấu riêng trong [content_patterns.json](research/content_patterns.json). |
| **Không truy cập được** | Retention, tỷ lệ xem hết, nhịp cắt, âm thanh. TikTok và Reels gần như không có số liệu công khai: chỉ 2 video TikTok. |

Mẫu gồm các video nhiều lượt xem nhất của một số kênh đã biết, không phải mẫu ngẫu nhiên. Vì vậy **không được** dùng nó để kết luận định dạng nào dễ nhiều lượt xem hơn.

176 video đều có từ 1 triệu lượt xem. 128 video thuộc nhóm chắc chắn là hoạt hình hoặc giải thích bằng hoạt hình, xét theo kênh và tiêu đề. 48 video còn lại (đua bi, vòng lặp, mô phỏng vật lý, một số Shorts) có thể là cảnh quay thật.

## 1. Đếm được từ tiêu đề

| | Giải thích (107) | Trình diễn (54) |
|---|---|---|
| Tiêu đề là câu hỏi | 62 | 1 |
| Có "what if" hoặc "could" | 14 | 0 |
| Có con số | 14 | 10 |
| Số từ, trung vị | 7 | 6 |

## 2. Giả thuyết đã dùng cho 5 video đầu

| Giả thuyết | Căn cứ | Dùng ở |
|---|---|---|
| Câu hỏi có đáp án nhìn thấy được | Phần lớn tiêu đề giải thích là câu hỏi | Video 1, 2 |
| Chuyển động liên tục, chưa biết kết cục | Đua bi, mô phỏng, clip chạy ngược chiếm nhiều chỗ trong nhóm trên 50 triệu | Video 1 (mực nước), 3 (độ sâu) |
| Kể bằng hành động, ít lời | Alan Becker, Simon's Cat | Video 4 |
| Đổi số lớn thành thứ quen thuộc | Kinh nghiệm biên tập, không có số liệu | Video 1, 2 |
| Khung cuối nối về khung đầu | Đặc điểm của clip lặp; tác dụng chưa được đo | Video 1, 5 |

Cách kiểm chứng: đăng video rồi so tỷ lệ giữ chân trong YouTube Studio. Trước lúc đó, đây vẫn là giả thuyết.

## 3. Mười một định dạng

[format_analysis.json](research/format_analysis.json) ghi cấu trúc và trạng thái từng định dạng. Phần cấu trúc là thiết kế của dự án, không phải kết quả phân tích từng video.

## 4. Công nghệ

[technology_index.json](research/technology_index.json) so sánh 40 repo: giấy phép, lần cập nhật cuối, chạy nền được không, cần GPU không. Lựa chọn và lý do ở [ARCHITECTURE_PROPOSAL.md](ARCHITECTURE_PROPOSAL.md).

Giấy phép cần nhớ:

- **skia-python**: BSD-3. **Blender**: phần mềm là GPL, hình render ra thuộc về người dùng. Chưa xác minh code Python gọi `bpy` có phải theo GPL khi phân phối hay không. Cần hỏi người có chuyên môn trước khi bán phần mềm.
- **Remotion**: chỉ miễn phí cho tổ chức tối đa 3 người, nên không dùng.
- **Giọng Edge**: chưa tìm thấy văn bản nào của Microsoft cho phép dùng trong video kiếm tiền. Người dùng đã chọn tiếp tục dùng Edge; phương án thay thế ở [SOUND.md](SOUND.md).
- **Dữ liệu địa hình và ảnh vệ tinh** (NOAA ETOPO 2022, NASA Blue Marble, USGS SRTM): dùng được, cần ghi nguồn. Storyboard có trường `credits`.
