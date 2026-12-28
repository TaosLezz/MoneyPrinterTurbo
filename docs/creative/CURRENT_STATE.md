# Hiện trạng trước khi có Creative Engine

Khảo sát ngày 28–29/12/2026 trên `main` (`cdb5a14`). Trạng thái mới nhất nằm ở [PROGRESS.md](PROGRESS.md).

## Repo đang có gì

| Phần | Làm được | Giới hạn với mục tiêu mới |
|---|---|---|
| `app/services/`, `app/providers/` | Viết lời bằng LLM, giọng đọc nhiều nhà cung cấp, phụ đề, ghép clip stock, API và WebUI | Hình là footage tìm theo từ khóa, không có đạo diễn hình |
| `app/services/video_project.py` | Dự án video sửa được, xuất bằng FFmpeg | Dùng cho clip có sẵn |
| `vn/anime.py`, `vn/anime_worker.py` | Ảnh AI và hoạt hình cục bộ trên CUDA | Cần GPU NVIDIA; không chạy trên máy Mac này |
| `vn/cinema.py`, `vn/blender_scene.py` | Cảnh Blender dựng sẵn | Ít cảnh, gắn với font và đường dẫn Windows |
| `vn/footage.py`, `vn/review.py`, `vn/plan.py` | Tìm footage, chấm lời, lập kế hoạch cảnh tiếng Việt | Phục vụ video B-roll |
| `webui/features/studio.py` | Điều hướng các trang studio | Chưa có trang cho Creative Engine |

## Creative Engine dùng lại

- Giọng đọc: `app.services.voice`.
- LLM: `app.services.llm` và bảng nhà cung cấp trong `app.models.llm_provider`.
- Blender: cùng bản portable ở `storage/vn/work/blender` với `vn/cinema.py`.
- Font phụ đề Be Vietnam Pro trong `resource/fonts`.

## Kiểm thử trước khi thêm code (máy Mac, FFmpeg 9.1)

- Nhóm test Việt và quảng cáo sản phẩm: 32 và 52 bài qua.
- `test_vietnamese_footage.py`, `test_vietnamese_local.py` không nạp được vì thiếu `scipy`.
- `test_video_project.py`: 62 qua, 2 hỏng (`test_scene_cover_preserves_display_aspect_ratio[2/1-...]`, `test_dash_external_segments_cannot_escape_source_snapshot`), khác biệt do FFmpeg 9.1.

Bốn lỗi này có sẵn từ trước, không do Creative Engine.

## Máy dùng để phát triển

Mac mini M4, 16 GB RAM, GPU 10 nhân, không có CUDA. Codex làm trên Windows với GPU NVIDIA 8 GB.
