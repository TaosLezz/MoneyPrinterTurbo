# Hợp đồng dữ liệu 1.0

Nguồn chuẩn là [`app/creative/contracts.py`](../../app/creative/contracts.py). In JSON Schema:

```
python -m app.creative.contracts
```

## Đầu vào: `CreativeRequest`

```json
{
  "contract_version": "1.0",
  "topic": "Bí ẩn đại dương",
  "count": 5,
  "language": "vi",
  "duration": 30,
  "aspect_ratio": "9:16",
  "style": "auto",
  "quality": "high",
  "allow_live_action": false,
  "allow_paid_api": false,
  "budget_usd": 0,
  "seed": 1
}
```

- `quality: "preview"` render nửa cỡ.
- `budget_usd` chỉ hợp lệ khi `allow_paid_api` bật. **Hiện chưa cắt được theo ngân sách**, vì dự án chưa có bảng giá LLM.

## Tài liệu trung gian

| Kiểu | Ý chính |
|---|---|
| `Fact` | Khẳng định loại `fact` hoặc `estimate` phải có `sources` hoặc `check` (phép tính). `fiction` thì không |
| `Script` | Ít nhất 3 hook, các beat có `purpose` |
| `Storyboard` | Cảnh có `kit`, `params`, `camera`, `sounds`, `hud`, `narration`, `transition` |
| `Character` | Hồ sơ nhân vật cố định qua mọi cảnh |

`Storyboard.frames()` là nguồn duy nhất cho ranh giới cảnh. Hình, tiếng và phụ đề đều dùng nó.

### Chữ trên hình: `Shot.hud`

| `kind` | Dùng để | Trường quan trọng |
|---|---|---|
| `title` | Tên video. Ký tự xuống dòng trong `text` luôn ngắt dòng, để không cắt đôi một cụm từ | `text`, `start`, `end` |
| `counter` | Số chạy (độ sâu, chiều dài, mực nước) | `values` là các cặp [giây, giá trị], `unit` |
| `label` | Nhãn có đường chỉ tới một điểm trên hình | `x`, `y` là điểm được chỉ, từ 0 tới 1. `path` là các bộ [giây, x, y] khi điểm đó trôi trên hình |
| `milestone` | Vạch mốc trôi ngược lên khi máy quay rơi qua một độ sâu. `icon` (`ship`, `mountain`) vẽ thêm hình và dồn mốc sang nửa trái | `text`, `icon`, `start`, `end` |

Engine không tự biết vật nằm ở đâu trên hình. Nếu máy quay đứng yên, chọn một điểm nằm trên vật trong suốt thời gian nhãn hiện. Nếu máy quay chạy, tính trước đường đi của điểm và đưa vào `path`. Luôn xem thử cả khung đầu và khung cuối.

`Shot.caption_y` (0,25–0,9, mặc định bỏ trống) dời phụ đề của một cảnh khi chỗ thường lệ che mất nhân vật. Phụ đề luôn tắt đúng lúc cắt cảnh.

### Kit `abyss`: bùn, mốc khổng lồ và đốm sáng

| `params` | Dùng để |
|---|---|
| `dust` | Bùn bung lên lúc một vật chạm đáy: `t`, `at` (x, y), `reach` (mét). Cần cảnh có đáy, không dùng với `loop` |
| `landmarks` | Vật khổng lồ lướt qua: `wreck_bow` (mũi tàu Titanic) hoặc `mountain` (núi mờ để so độ cao). Có `size`, `path`, `heading`, `light` |
| `creatures[].lamps`, `lamps_keys` | Đèn của con vật hoặc con tàu rọi mạnh tới đâu lên vật xung quanh. Giảm xuống khi đèn ở sát đáy để mặt bùn không cháy trắng |
| `creatures[].gaze_from`, `startle` | Chỉ cho `diver`: lúc nào mới quay nhìn vật ở `gaze`, và lúc nào giật mình (giơ tay, co chân, ngừng đạp) |
| `shade_keys` | Phần ánh sáng mất đi khi một vật khổng lồ lướt qua đầu. Khác `daylight`: nước giữ nguyên màu |
| `creatures[].hide_keys` | 1 là thân tan vào nước, 0 là hiện rõ. Bóng đèn của cá cần câu vẫn sáng, nên có thể chỉ thấy một đốm sáng rồi con cá mới hiện ra |
| `clearings` | Các chỗ không để cây, đá mọc lên che: `at`, `radius`. Bỏ trống thì engine tự tránh máy quay và con vật, nên mỗi cảnh một kiểu vườn. Hai cảnh ghi cùng `clearings`, `floor`, `scale`, `visibility`, `density` sẽ có chung một khu vườn |
| `sparks_keys` | Độ sáng của đốm phát quang theo thời gian, ví dụ chỉ rực lên sau khi tàu tắt đèn |

`transition`: `cut` và `match` là cắt thẳng, `dissolve` hòa 0,4 giây với phần kéo dài thật của cảnh trước.

## Đầu ra: `CreativeResult`

`videos[]` gồm `storyboard`, đường dẫn `video`, `quality`, `error`. `costs[]` ghi mỗi lần gọi mô hình; `estimated: true` nghĩa là có thể mất tiền nhưng chưa biết giá.

`QualityReport.passed` chỉ đúng khi: đủ 9 mục điểm, tổng từ 85, có người chấm, đã xem ít nhất 12 khung và không có lỗi `blocker`.

## Đổi phiên bản

- Thêm trường có giá trị mặc định: giữ `1.0`.
- Bỏ trường, đổi nghĩa hoặc siết giới hạn: tăng số chính và viết hàm chuyển đổi.
- Mọi kiểu đều cấm trường lạ, nên bên gửi phải cập nhật sau bên nhận.

Trường các mô-đun đang muốn có thêm: `Shot.beat_id`, `CreativeResult.scripts`, `Storyboard.accent`, `QualityReport.listened`.
