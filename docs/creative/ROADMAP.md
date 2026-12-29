# Lộ trình

Trạng thái chi tiết và số đo nằm ở [PROGRESS.md](PROGRESS.md).

## Đã có

Chuỗi đầy đủ từ JSON tới MP4: hợp đồng dữ liệu, bộ viết kịch bản, đạo diễn storyboard, 8 kit hình, âm thanh, phụ đề, kiểm tra chất lượng và trang trong Studio.

## Bước tiếp theo, theo thứ tự

1. **Chạy bộ viết kịch bản với một LLM thật.** Phần này mới chạy với LLM giả trong test. Cần một model miễn phí hoặc chạy trên máy, hoặc người dùng đồng ý chi phí.
2. **Đăng thử 5 video và đọc số liệu.** Tỷ lệ giữ chân ở 3 giây đầu và tỷ lệ xem hết sẽ cho biết giả thuyết nào trong [RESEARCH.md](RESEARCH.md) đúng.
3. **Giọng đọc.** Người dùng chọn giữ Edge TTS, mặc định `vi-VN-NamMinhNeural`. Edge hay lỗi theo đợt và chưa có văn bản cho phép dùng trong video kiếm tiền, xem [SOUND.md](SOUND.md). VieNeu (Apache-2.0) là phương án dự phòng nếu cần.
4. **Thêm kit**, theo bảng dưới.
5. **Nhà cung cấp video AI** cho cảnh mà 3D thủ tục làm kém (biểu cảm người, đám đông). Đi qua cùng `render.clip`, có báo giá trước và trần chi phí.

## Kit dự kiến

Mỗi kit phải có tham số JSON, `seed`, ví dụ, test và ít nhất một cảnh đã được xem. Hình tròn, chữ chạy và zoom không được tính là một kit.

| Kit | Trạng thái | Định dạng dùng | Công nghệ |
|---|---|---|---|
| `globe` | Xong | Điều gì xảy ra nếu, bản đồ | Blender |
| `trench_section` | Xong | So sánh độ sâu, độ cao | Blender |
| `thin_layers` | Xong | So sánh độ mỏng, độ dày | Blender |
| `abyss` | Xong | Hành trình, truyện, vòng lặp | Blender |
| `creature_lineup` | Xong | So sánh kích thước | Blender |
| `model_stage` | Xong | Truyện và cảnh với mẫu `.glb` của người dùng, xem [MODELS_3D.md](MODELS_3D.md) | Blender |
| `stick_figure` | Xong | Người que hành động | skia |
| `infographic` | Xong | Giải thích, độ sâu | skia |
| `marble_race` | Tiếp theo | Đua bi có kết quả thật | Blender + vật lý |
| `cutaway` | Tiếp theo | Bóc tách máy móc | Blender |
| `solar_system` | Tiếp theo | So sánh hành tinh, điều gì xảy ra nếu | Blender |
| `map_history` | Dự kiến | Ranh giới thay đổi theo năm | `globe` + dữ liệu biên giới |
| `paper_theatre` | Dự kiến | Truyện cổ tích cắt giấy | Blender |
| `isometric_city` | Dự kiến | Hệ thống vận hành thế nào | Blender |
| `kinetic_maze` | Dự kiến | Vòng lặp thỏa mãn | skia |
| `cell` | Dự kiến | Sinh học, y khoa | Blender |
| `timeline_run` | Dự kiến | Tiến hóa, lịch sử | skia |
| `domino` | Dự kiến | Phản ứng dây chuyền | Blender + vật lý |

## Mở rộng `model_stage`

Theo thứ tự có ích: vết chân và nước bắn khi dẫm vũng, bánh xe quay theo quãng đường, đường bay cho chim và thằn lằn bay, cây cối nhập từ `.glb`, nhép miệng cho mẫu có shape key, đất dốc dưới chân con vật.

## Việc nên làm với hợp đồng JSON

Các thay đổi dưới đây chỉ thêm trường tùy chọn, nên file cũ vẫn đọc được: `Shot.beat_id` (nối cảnh với nhịp kịch bản), `Shot.narration_at` (lời bắt đầu muộn trong cảnh), `Shot.screen_direction` (giữ hướng chuyển động giữa hai cảnh), `QualityReport.listened`.
