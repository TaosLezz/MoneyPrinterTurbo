# Nối Creative Engine vào phần còn lại

## Tạo loạt năm phim tiếng Việt trên máy

Mở Studio bằng lệnh `python -m vn.launch --no-browser` từ môi trường giọng Việt. Chọn **Phim hoạt hình AI → Loạt 5 phim ngắn · Local**. Nhập **Bí ẩn đại dương** rồi chọn **Tạo 5 phim local**. Giữ trang mở trong lúc tạo. Mỗi tập có nút tải riêng.

- Bộ viết lời gọi Qwen 3.5 4B qua Ollama ở 127.0.0.1 cổng 11434, dùng hợp đồng CreativeRequest cùng kiểm tra JSON, bộ nhớ đệm và sổ chi phí của planner. Không thay đổi cấu hình model của các tính năng khác.
- Mỗi tập có một người kể chuyện. Bộ thử giọng trong vn.sitcom so sánh hai preset V3 trên toàn bộ lời của tập đó. Nếu thiếu model V3, app dùng bộ giọng chuẩn. Môi trường MPT_VN_PYTHON cần chạy được giọng Việt, CUDA, vi-ctc, NumPy, SciPy, Pillow và FFmpeg.
- Đây là chế độ phim dọc 2D riêng, 720 × 1280, 24 fps. Năm bố cục biển có sẵn gồm ánh sáng, cá cần câu, rùa, đàn cá và sứa. Các chủ đề khác sử dụng chữ và đồ họa chuyển động. Mục viết storyboard đa định dạng bên dưới vẫn dùng cấu hình LLM riêng.
- Mỗi lần chạy có một thư mục series-* trong storage/creative/videos. plan.json ghi chủ đề và các lần gọi model chưa có trong cache. Các thư mục 0 đến 4 chứa story.json, cast.json và film.mp4. Giọng và khung hình trung gian được dọn sau khi tác vụ kết thúc.
- Kiểm tra nội dung trước khi đăng. Quy tắc lọc một số câu lệch cảnh không xác minh mọi dữ kiện. Giọng được chấm theo độ khớp lời, tốc độ và cao độ, không đánh giá đầy đủ cảm xúc.


## Dòng lệnh

```
uv sync --extra creative
python -m app.creative app/creative/examples/ocean/drained_ocean.json --check
python -m app.creative app/creative/examples/ocean/drained_ocean.json --out storage/creative/videos/drained-ocean --draft
```

`--draft` render nửa cỡ. Bỏ đi để có 1080×1920. Chạy lại cùng lệnh thì cảnh đã xong được lấy từ cache.

Từ một chủ đề, cần LLM đã cấu hình:

```
python -m app.creative --request request.json --out storage/creative/videos/ten-video
python -m app.creative --request request.json --out storage/creative/videos/ten-video --write-only
```

`--write-only` dừng ở storyboard để người đọc trước. Chạy lại không có cờ đó thì dựng tiếp từ các storyboard đã viết. Câu trả lời của LLM được giữ lại, nên lượt chạy sau không gọi lại phần đã xong.

Thư viện mẫu 3D: `python -m app.creative.models --help`, hướng dẫn ở [MODELS_3D.md](MODELS_3D.md).

## Python

```python
from app.creative import pipeline
from app.creative.contracts import Storyboard, load

board = load(Storyboard, "board.json")
problems = pipeline.check(board)          # rỗng là dựng được
result = pipeline.build(board, "out", scale=50)
result.video, result.words, result.warnings
```

`scale` là phần trăm cỡ khung: 25, 50, 67 hoặc 100. Render trong Blender chạy ở tiến trình riêng, nên không chặn vòng lặp sự kiện.

## Studio

Trang **Phim hoạt hình AI** nằm ở [webui/features/creative.py](../../webui/features/creative.py), đăng ký trong `PAGES` của `webui/features/studio.py`. Trang chạy lệnh trên trong tiến trình riêng: đóng trình duyệt không làm dừng việc dựng.

Mở Studio trên Mac hoặc Linux:

```
MPT_UNIFIED=1 python -m streamlit run webui/Main.py --server.address 127.0.0.1
```

| File | Phần |
|---|---|
| `creative.py` | Danh sách kịch bản, dựng video, xem kết quả |
| `creative_topic.py` | Ô nhập chủ đề, báo AI nào sẽ viết và có tính phí không, viết tiếp khi hỏng giữa chừng |
| `creative_models.py` | Thư viện mẫu 3D |
| `creative_jobs.py` | Tiến trình chạy nền, tiến độ tự cập nhật mỗi 3 giây |

Một yêu cầu nằm ở `videos/<chủ-đề>-<mã>/`: `request.json`, `job.log`, `errors.json` và mỗi ý tưởng một thư mục con có `directed.json`. Cùng một yêu cầu luôn vào cùng thư mục.

LLM trả phí cần người dùng tích đồng ý **cho từng lượt viết**. Khi đó `allow_paid_api` mới bật.

Còn thiếu trên trang: sửa lời hoặc hình của từng cảnh trước khi dựng.

## Windows

- **Blender**: `render.blender()` tìm theo thứ tự biến `MPT_BLENDER`, bản đi kèm trong `storage/vn/work/blender`, rồi `PATH`.
- **FFmpeg**: đọc từ `PATH`.
- **GPU**: EEVEE Next dùng GPU qua OpenGL, không cần CUDA. 8 GB VRAM được dự kiến là đủ cho 2 tiến trình ở 1080×1920, nhưng **chưa đo trên Windows**. Nếu hết bộ nhớ, dùng `--workers 1`.
- Chưa chạy thử trên Windows. Việc cần thử đầu tiên: `python -m pytest -q test/services/test_creative_core.py`, rồi một bản `--draft`.

## Nối với VideoProject

File MP4 đã có phụ đề, lời, nhạc và tiếng động. Thêm nó như một clip hoàn chỉnh. **Không** đưa `sound/mix.wav` vào trường `bgm` của VideoProject, vì trong đó đã có lời đọc; `sound/` có từng track riêng nếu cần trộn lại.

## Biến môi trường

| Biến | Dùng để |
|---|---|
| `MPT_CREATIVE_HOME` | Đổi nơi lưu clip, giọng và video |
| `MPT_BLENDER` | Đường dẫn Blender |
| `MPT_UNIFIED=1` | Mở Studio thống nhất |
