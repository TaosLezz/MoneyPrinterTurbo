# Bàn giao cho Codex

Đọc theo thứ tự: file này, [PROGRESS.md](PROGRESS.md), [ARCHITECTURE.md](ARCHITECTURE.md), [API_CONTRACT.md](API_CONTRACT.md).

- **Nhánh:** `claude/creative-engine`, tách từ `main` tại `cdb5a14`. Commit mới nhất: `git log -1 origin/claude/creative-engine`.
- **Chưa merge.** Người dùng quyết định khi nào vào `main`.

## Chạy thử trong 5 phút

```
git switch claude/creative-engine
uv sync --extra creative
python -m pytest -q test/services/test_creative_core.py test/services/test_creative_studio.py
python -m app.creative app/creative/examples/flat2d/flag_and_crate.json --out storage/creative/videos/thu --draft
```

Storyboard cuối chỉ dùng 2D, nên không cần Blender hay mạng. Bản `examples/ocean/*.json` cần Blender 4.5 và, ở lần đầu, mạng để đọc giọng và tải dữ liệu địa hình.

## Đã xong

| Phần | File | Mức độ kiểm chứng |
|---|---|---|
| Hợp đồng JSON 1.0 | `app/creative/contracts.py` | Test tương thích |
| Dựng hình, cache, khóa một việc nặng | `render.py`, `pipeline.py` | Đã dựng video thật |
| 8 kit hình | `kits/`, `blender/`, `motion2d/` | Đã xem khung hình của từng kit |
| Mẫu 3D của người dùng (`.glb`) | `models.py`, `kits/model_stage.py`, `blender/` (`model_stage`, `puppets`, `gait`, `landscape`, `plants`), `webui/features/creative_models.py` | Thử với 6 mẫu, đã dựng phim thật. Hướng dẫn: [MODELS_3D.md](MODELS_3D.md) |
| Âm thanh | `sound/` | Đã đo; **chưa có ai nghe** |
| Kiểm tra chất lượng | `quality/` | Chạy trên video thật |
| Trang Studio | `webui/features/creative*.py` | Đã mở trong trình duyệt trên Mac: từ chủ đề tới video, với LLM giả chạy qua HTTP |
| Viết kịch bản và đạo diễn | `planner/`, `director/` | **Chỉ mới chạy với LLM giả** |

## Chưa xong hoặc chưa chắc

1. **Chưa có LLM thật nào chạy qua `planner/`.** Cấu hình hiện tại là nhà cung cấp trả phí nên bị chặn đúng thiết kế. Cần người dùng cho phép, hoặc một model chạy trên máy.
2. **Chưa chạy trên Windows.** Đường dẫn viết bằng `pathlib`, tiến trình con dùng `CREATE_NO_WINDOW`, nút Dừng dùng `taskkill /T`. Tất cả đều chưa thử.
3. **`budget_usd` cắt theo ước tính**, từ giá người dùng nhập trong `prices`. Chưa so với hóa đơn thật lần nào, và không thấy token suy nghĩ ẩn. Giọng đọc trả phí chưa tính vào.
4. **Điểm âm thanh** bị giới hạn ở 5/10 cho tới khi có người nghe (`"listened": true`).
5. Ba lỗi `ruff` và các test hỏng ở `test_vietnamese_*`, `test_video_project.py` có từ trước, xem [CURRENT_STATE.md](CURRENT_STATE.md).

## Việc nên làm tiếp trên máy Windows

1. Chạy bốn lệnh ở trên, sau đó dựng nháp `drained_ocean.json`. Ghi giây mỗi khung vào [BENCHMARKS.md](BENCHMARKS.md).
2. Nếu EEVEE hết VRAM, thử `--workers 1`.
3. Nối `planner/` với LLM mà người dùng chọn. Giao diện nằm ở `planner/llm.py`, đã có thử lại có giới hạn, cache và sổ chi phí.
4. Thêm kit theo bảng trong [ROADMAP.md](ROADMAP.md). Cách thêm: cuối [ARCHITECTURE.md](ARCHITECTURE.md).

## Vùng dễ xung đột

- File cũ bị sửa: `webui/features/studio.py` (thêm một trang), `test/services/test_unified_studio.py` (thêm tên trang), `pyproject.toml` và `uv.lock` (nhóm phụ thuộc `creative`), `docs/README.md` (thêm liên kết). Còn lại đều là file mới.
- Sửa bất kỳ file nào trong `app/creative/blender/` mà một kit dùng sẽ làm mọi clip của kit đó phải render lại. Bốn video 2–5 dùng chung `abyss.py`, `creatures.py`, `oceanlib.py`: gom các sửa đổi rồi mới dựng bản đầy đủ.
- Các file test phải chạy bằng `python -m pytest`. `python -m unittest` báo 0 test mà không báo lỗi.
- Đừng để LLM viết code Python rồi chạy. LLM chỉ viết JSON, kit kiểm tra giới hạn.
- `storage/creative/` không nằm trong git. Muốn có đúng video đã duyệt trên máy khác, chép thư mục `videos/` hoặc dựng lại từ storyboard.

- `model_stage` không dùng `abyss.py` hay `creatures.py`, nên sửa nó không ảnh hưởng clip của năm video đại dương. Chiều ngược lại thì có: `camera.py`, `motionlib.py`, `oceanlib.py` dùng chung.

## Quyết định chính và lý do

| Quyết định | Lý do |
|---|---|
| Blender và skia thay vì video AI | Nhân vật giống hệt nhau giữa các cảnh, không tốn tiền, sửa được từng cảnh |
| JSON thay vì code do LLM viết | An toàn khi chạy, kiểm tra được trước khi render |
| Hình là hàm của số khung | Render song song, dừng rồi chạy tiếp, kết quả lặp lại được |
| Đo giọng trước, dựng hình sau | Hình khớp lời mà không phải kéo giãn |
| EEVEE 24 mẫu | So với 48 mẫu: lệch trung bình 0,13/255, nhanh gần gấp đôi |

## Phụ thuộc

- Python: `skia-python==144.1` trong nhóm `creative`. Còn lại dùng thư viện có sẵn của dự án.
- Ngoài Python: Blender 4.5 LTS, FFmpeg có `libx264`.
- Dữ liệu tải lần đầu, có kiểm tra: NOAA ETOPO 2022, NASA Blue Marble, Terrain Tiles vùng Everest.
