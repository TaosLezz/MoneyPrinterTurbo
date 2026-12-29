# Nối Creative Engine vào phần còn lại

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
```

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

Còn thiếu trên trang: ô nhập chủ đề (chờ có LLM thật), nút sửa từng cảnh.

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
