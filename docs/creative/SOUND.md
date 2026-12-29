# Âm thanh: lời đọc, nhạc và tiếng động

Từ một `Storyboard` ra một file tiếng đã trộn, dài đúng bằng số khung hình.
Nhạc và tiếng động tạo bằng phép tính trong `app/creative/sound/`, không dùng file mẫu nào, nên không vướng bản quyền. Chỉ cần numpy và FFmpeg, chạy bằng CPU trên macOS, Windows và Linux.

## Nghe thử

```
python -m app.creative.sound --list
python -m app.creative.sound --try impact --out thu_muc
python -m app.creative.sound --try curious --seconds 20 --seed 4 --out thu_muc
python -m app.creative.sound board.json --out thu_muc
```

## Gọi từ code

**1. Đo lời trước khi chia thời lượng cảnh**

```python
from app.creative.sound import voice
lines = voice.measure(["Nước rút đi.", "Gió nổi lên."], voice="", language="vi")
lines[0].seconds  # độ dài lời, đã bỏ khoảng lặng hai đầu
lines[0].words    # [{"text": "Nước", "start": 0.02, "end": 0.21}, ...], giữ dấu câu
```

Kết quả nằm trong cache `storage/creative/voice`. Bước trộn dùng lại đúng file đó nếu lời và giọng không đổi.

**2. Trộn**

```python
from app.creative.sound.mix import mix, SoundError
result = mix(board, folder)
```

| File | Nội dung |
|---|---|
| `mix.wav` | Bản hoàn chỉnh, 48 kHz stereo, -14 LUFS, đỉnh tối đa -1,5 dBTP |
| `voice.wav`, `background.wav` | Lời và nền tách riêng. Cộng lại đúng bằng `mix.wav` |
| `words.json` | Mốc từng từ tính theo giây toàn video, cho phụ đề |
| `sound.json` | Số đo, cảnh báo, mức lời so với nền của từng cảnh |

`SoundError` liệt kê mọi lỗi trong một lần. Tên âm thanh sai được báo trước khi gọi dịch vụ đọc. Lời dài hơn cảnh thì lỗi ghi rõ thiếu bao nhiêu giây; module không tự đọc nhanh hay cắt lời.

**3. Ghép vào video**

```
ffmpeg -i hinh.mp4 -i mix.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -movflags +faststart xong.mp4
```

Không đưa `mix.wav` vào ô `bgm` của `VideoProject`. Ô đó phát lặp file, nên khoảng 0,2 giây đầu bị phát lại ở cuối video.

## Điền storyboard

**`Storyboard.music`**: `curious` (giải thích, câu hỏi), `wonder` (cảnh lớn, chậm, đẹp), `tension` (nguy hiểm, bí ẩn), `playful` (hài, nhân vật nhỏ), `drift` (cảnh lặp, êm).
`Storyboard.seed` đổi giọng nhạc, giai điệu và cách rải nốt, nên hai video cùng tâm trạng không trùng nhạc.

**`Cue.sound`**

| Loại | Tên |
|---|---|
| Nền, kéo dài hết cảnh nếu không ghi `duration` | `ocean_surface`, `underwater`, `dry_wind`, `deep_rumble`, `space_drone`, `bubbles`, `water_drain`, `shimmer`, `rain`, `jungle`, `crickets` |
| Một lần, có sẵn độ dài | `whoosh`, `impact`, `riser` (3 giây, kết thúc đúng lúc chuyển cảnh), `whale_call`, `sonar_ping`, `tick`, `thunder`, `heavy_step`, `roar` |

`gain_db` bằng 0 là mức hợp lý khi có lời. Tiếng một lần được phép ngân sang cảnh sau.

Cảnh `model_stage` tự thêm `heavy_step` cho từng bước chân của con vật lớn. Cảnh đã ghi `heavy_step` thì không thêm nữa.

**`Shot.music_cue`** phải bắt đầu bằng một trong bốn từ. Viết khác thì bị bỏ qua và có cảnh báo.

| Từ | Tác dụng |
|---|---|
| `silence` | Tắt nhạc trong cảnh, giữ tiếng động |
| `soft` | Nhạc nhỏ đi trong cảnh |
| `swell` | Nhạc lớn dần đến cuối cảnh |
| `drop` | Gần như lặng 0,7 giây ngay trước cảnh. Hợp với câu kết |

**Video lặp:** đặt `loop: true`. Nhạc và phần ngân nối liền từ cuối về đầu. Tiếng nền muốn liền mạch thì đặt ở `at: 0` của cảnh đầu với `duration` bằng cả video.

## Giọng đọc

| Giọng | Chi phí | Dùng cho video kiếm tiền |
|---|---|---|
| Edge `vi-VN-NamMinhNeural`, `vi-VN-HoaiMyNeural` (mặc định) | Miễn phí | **Chưa rõ.** Không có văn bản nào của Microsoft cho phép [1] |
| VieNeu v3 Turbo, giọng có sẵn | Miễn phí, chạy trên máy | Có, Apache-2.0 [2]. Chưa nối vào module này |
| Piper `vais1000` | Miễn phí, chạy trên máy | Model card ghi dữ liệu theo CC BY 4.0, phải ghi nguồn [3] |

**Giọng Việt của Edge hay từ chối câu mới.** Đo ngày 29/12/2026 với câu chưa từng gửi, mỗi câu gọi một lần:

| Giọng | Đọc được |
|---|---|
| `vi-VN-NamMinhNeural` | 1/6 |
| `vi-VN-HoaiMyNeural` | 0/6 |
| `en-US-AvaMultilingualNeural`, đọc tiếng Việt | 6/6 |
| `en-US-AndrewMultilingualNeural`, đọc tiếng Việt | 3/6 |
| `en-US-AriaNeural`, đọc tiếng Anh | 6/6 |

Câu đã đọc được một lần thì các lần sau luôn được, có vẻ do máy chủ lưu lại. Vì vậy đừng đo độ ổn định bằng một câu lặp lại. Lỗi không do `rate` hay dấu câu.
Lần gọi đầu chạy ba câu song song. Câu bị từ chối thì thử lại lần lượt, mỗi lúc một câu, tối đa 24 vòng (khoảng 4 phút gọi). Nhiều câu cùng bị từ chối thì tổng thời gian cộng dồn, nên hãy thu lời trước khi dựng hình. Nếu vẫn còn câu lỗi thì chạy lại lệnh: câu đã xong nằm trong cache.

Giọng của nhà cung cấp có thể tính tiền bị từ chối, trừ khi gọi với `allow_paid=True` sau khi người dùng đồng ý. Khi đó mỗi câu chỉ gọi một lần, không tự thử lại.

## Giới hạn

- Tiếng động là âm thiết kế, không phải thu âm thật. `whale_call` không phải tiếng cá voi thật.
- Số đo không cho biết nhạc hay hay dở. Cần người nghe trước khi đăng.
- Phát âm chưa được kiểm tra ở đây.

[1]: https://learn.microsoft.com/answers/a/12839267
[2]: https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Turbo
[3]: https://huggingface.co/rhasspy/piper-voices/raw/main/vi/vi_VN/vais1000/medium/MODEL_CARD
