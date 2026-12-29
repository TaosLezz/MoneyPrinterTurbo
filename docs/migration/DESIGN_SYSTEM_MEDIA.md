# Hệ thống thiết kế: Media

Nguồn: `frontend/src/components/ui/media/` (barrel `index.ts`, đã nối vào `src/components/ui/index.ts`).
Trang xem thử nội bộ: `/design-system/media` (noindex).

## Thành phần
| Thành phần | Props chính | Ghi chú |
|---|---|---|
| `AudioPlayer` | media, variant row/full, group, labels | preload none; sóng từ peaks route, không có thì hiện thanh tiến trình |
| `WaveformRegion` | peaks, duration, value, onChange, minLength, maxLength, onPreview | Chọn đoạn; phím ←→ 0,1 s (Shift 1 s); ô số |
| `Waveform` | peaks, progress, onSeek | SVG, không tự bịa hình sóng |
| `VideoPlayer` | media, poster, tracks, markers, onTime, fps (30), unloadOffscreen, group, ref | Khung hình , . ; J K L; mũi tên; phụ đề; PiP; toàn màn hình; lỗi có nút thử lại |
| `CompareVideos` | items {id,label,media,facts}, driftTolerance | 2–4 video; phát/tua đồng bộ; một bản được nghe |
| `Thumbnail` | src, kind, aspect, priority | Ảnh lazy; lỗi hoặc thiếu ảnh thì hiện biểu tượng theo loại |
| `MediaCard` | title, kind, previewSrc, duration, aspectLabel, state, selectable, actions, variant card/row | Xem trước sau 250 ms hover/focus, tắt, không trên màn hình cảm ứng |
| `FileDrop` | label, rules {accept, maxBytes}, upload, value, onUploaded, onCancel | Kéo, chọn, dán; kiểm tra trước khi tải; hủy; thử lại |
| `StageList` | stages, label | Thước ngang (rộng) / danh sách dọc (hẹp); % chỉ khi engine đo |
| `JobProgress` | job, variant compact/full | Thời gian đếm từ started_at; aria-live chỉ báo đổi bước |
| `SceneStrip` | scenes {id,label,duration}, currentTime, onSeek | Khối theo thời lượng; cuộn ngang; ←→ đổi cảnh |

Tiện ích: `playback` (một âm thanh tại một thời điểm, nhóm để đồng bộ), `keys` (ánh xạ phím), `time` (parseTime, formatDuration, aspectLabel), `peaks` (peaksUrl, fetchPeaks).

## Kiểm thử
- Vitest: `src/components/ui/media/media.test.tsx` (21 test: bộ điều khiển phát, phím, thời gian, kiểm tra file, lazy preview, cảm ứng, StageList, JobProgress, SceneStrip).
- Trình duyệt (Playwright, Chrome): thử khung hình (+1/30 s), mũi tên phải (+5 s), một âm thanh tại một thời điểm, không có video trong thẻ trước khi di chuột, không tràn ngang ở 390 px.
- UNVERIFIED: ảnh chụp chế độ sáng và các trạng thái lỗi; kéo thả thật; WaveformRegion trong trình duyệt; PiP và toàn màn hình; 9:16 thật.
