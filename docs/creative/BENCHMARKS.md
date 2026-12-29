# Số đo hiệu năng

Máy: Mac mini M4, 16 GB RAM, macOS 27, Blender 4.5.18, FFmpeg 9.1. Đo ngày 29/12/2026. **Chưa đo trên Windows hay NVIDIA.**

## Mỗi khung hình

| Việc | Cỡ | Giây mỗi khung |
|---|---|---|
| `stick_figure` | 1080×1920 | 0,05 |
| `infographic` | 1080×1920 | 0,06–0,11 |
| Phụ đề và số đếm | 1080×1920 | 0,003–0,02 |
| `globe`, 2 tiến trình | 540×960 | khoảng 0,6 (thời gian thật của cả hai) |
| `model_stage` (rừng, mưa, bầy đàn), 1 tiến trình | 1080×1920 | 1,8–2,4 (khi có phim khác cùng chạy) |
| Cảnh Blender đơn giản, EEVEE | 1080×1920 | 0,45 |
| Cảnh Blender đơn giản, Cycles | 1080×1920 | 4,6–5 |

Cycles chậm khoảng 10 lần, nên mọi kit dùng EEVEE.

## Cả video

| Video | Cỡ | Dài | Thời gian dựng |
|---|---|---|---|
| `drained-ocean`, bản nháp | 540×960 | 39,4 s | 15 phút 42 giây |
| `hunters-hunted` (mẫu `.glb`), 2 tiến trình | 1080×1920 | 24,8 s | 16 phút 32 giây |

Kiểm tra chất lượng bản nháp trên: 9,7 giây.
