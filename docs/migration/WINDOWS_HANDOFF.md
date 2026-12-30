# Bàn giao Studio mới cho Windows (Codex và chủ dự án)

Tài liệu này dành cho Codex trên máy Windows có GPU và cho chủ dự án. Các lệnh dùng PowerShell.

## Trạng thái

Nhánh `main`. Mã đã kiểm tra: `c2caab2`. Các commit sau đó đổi tài liệu, test, CI và phông phụ đề dự phòng trong `vn/studio.py` (Windows dựng lại bộ nhớ đệm cảnh quay một lần). Xem [kết quả trên Mac](TEST_REPORT.md) và mục 9.

## 1. Tóm tắt

- `python -m vn.launch` và các tệp khởi động Studio mặc định mở giao diện mới. Next.js dùng cổng 8517 và FastAPI dùng cổng 8518.
- `vn/launch.py` xét lần lượt `--legacy`, `--next`, biến `MPT_STUDIO_UI` (`legacy` hoặc `next`), rồi `DEFAULT_UI = "next"`. Nếu có cả hai cờ thì `--legacy` thắng.
- Khi dùng mặc định, nếu thiếu Node.js, gói giao diện hoặc bản dựng dùng được, trình khởi động báo lý do. Khi nhận mã 3, `vn.launch` mở Streamlit trên cổng 8517. Nếu đã chọn rõ `--next` hoặc `MPT_STUDIO_UI=next`, chương trình dừng khi gặp lỗi.
- Khi cần dựng lại tự động, máy phải có `pnpm` trên PATH. Nếu thiếu, hãy xem thông báo về bản dựng và chạy `.\studio.bat build`. Bản dựng còn mới có thể chạy mà không cần pnpm.
- `studio.bat` và `studio.ps1` gọi thẳng `app.studio.launcher`. Hai tệp này không tự chuyển sang Streamlit. Dùng `.\studio.bat legacy` để mở riêng trang cũ.

## 2. Yêu cầu

| Thành phần | Phiên bản | Ghi chú |
|---|---|---|
| Python | 3.11 trở lên | Môi trường `.venv` ở thư mục gốc dự án |
| uv | mới nhất | Dùng để tạo `.venv` từ `uv.lock` |
| Node.js | 20.19 trở lên | Đã thử với 24.15 trên macOS |
| pnpm | 12.21.0 | Có thể bật qua `corepack enable` |
| FFmpeg | có trên PATH | Thiếu thì chỉ có cảnh báo, không xuất được video |
| GPU NVIDIA | tùy chọn | Chỉ cần cho các tính năng GPU (xem mục 7). Không có GPU thì dùng CPU |

Lệnh dựng thủ công có thể dùng Corepack hoặc npx nếu thiếu pnpm.

## 3. Cài đặt (một lần)

Mở PowerShell tại thư mục gốc của dự án.

```powershell
git checkout main
git pull
uv sync --frozen
corepack enable             # nếu dùng Corepack
Set-Location frontend
pnpm install --frozen-lockfile
Set-Location ..
```

Không sao chép `storage/`, `config.toml`, mô hình hay khóa API từ máy khác. Mỗi máy tự có dữ liệu riêng.

## 4. Chạy

```powershell
.\studio.bat                 # khởi động cả API và giao diện trong một cửa sổ
.\studio.bat build           # dựng giao diện (lệnh khởi động cũng tự dựng lại khi mã frontend đã đổi)
.\studio.bat status          # xem thiếu gì, cổng nào đang bận
.\studio.bat stop            # dừng Studio do launcher này khởi chạy
.\studio.bat legacy          # giao diện Streamlit cũ trên cổng 8517 (đường lùi)
.\studio.bat --dev           # chế độ phát triển: next dev và uvicorn --reload
.\studio.bat --no-browser    # không mở trình duyệt
.\studio.bat --legacy        # Studio mới trên 8517 và Streamlit trên 8519
```

`studio.ps1` nhận các tham số giống hệt: `.\studio.ps1 status`.

Mở `http://127.0.0.1:8517/`. Nhấn Ctrl+C để yêu cầu dừng Studio.
Phần giọng nói chạy bằng Python đã gọi `vn.launch`. Nếu mở bằng `studio.bat` mà các gói giọng (VieNeu, F5, CTranslate2) nằm ở Python khác `.venv`, đặt `MPT_VN_PYTHON` trỏ tới Python đó trước khi mở.
Nếu cổng bận, xem thông báo và chọn cổng khác, ví dụ `.\studio.bat --web-port 8527`.

Nhật ký nằm trong `storage\studio\` gồm `api.log`, `web.log` và `legacy.log` khi chạy kèm Streamlit.
Loại bỏ thông tin riêng tư trước khi chia sẻ.

## 5. Dựng và kiểm thử bằng PowerShell

Chạy từng lệnh khi Studio đang tắt. Sửa các mục FAIL trước khi tiếp tục.
Mục UNVERIFIED cần kiểm tra riêng. Mã thoát 0 của bước kiểm tra máy vẫn có thể đi kèm UNVERIFIED.

```powershell
.\studio.bat build
$py = ".\.venv\Scripts\python.exe"
& $py -X utf8 scripts\verify_windows_studio.py
& $py -X utf8 -m pytest -q test\studio
Set-Location frontend
pnpm typecheck
pnpm lint
pnpm check:i18n
pnpm i18n:packs --check
pnpm test
Set-Location ..
& $py -X utf8 scripts\studio_e2e.py
```

Playwright dùng Chrome nếu tìm thấy. Nếu máy chưa có Chrome hoặc Chromium của Playwright, chạy `pnpm exec playwright install chromium` trong `frontend` trước khi kiểm thử.
`studio_e2e.py` tự mở Studio với dữ liệu tạm và bộ dựng giả.

Để thử thật, dùng thư mục dự án riêng cho kiểm thử. Mở `.\studio.bat` trong cửa sổ thứ hai.
Trong cửa sổ đã đặt `$py`, chạy lần lượt hai lệnh sau.

```powershell
& $py -X utf8 scripts\studio_real_check.py --dry-run
& $py -X utf8 scripts\studio_real_check.py
```

Lệnh đầu chỉ in kế hoạch. Lệnh sau gọi Studio qua cổng 8517. Đọc kế hoạch và chỉ nhập `co` hoặc `yes` khi đồng ý dựng thật.
Giữ nguyên chế độ miễn phí. Chương trình dừng nếu phát hiện dịch vụ trả phí hoặc không đọc được thông tin trình viết.
Không dùng `--allow-paid` khi chưa được phép chi tiền.

Bài 02 tạo một video tự động. Bài 03 sửa một câu và kiểm tra câu đó trong tập phim. Bài 04 dựng năm video bằng Creative Engine.
Xem `studio-real-check.json`, mở video và nghe lại từng giọng. Kiểm tra riêng thao tác trên trang chủ và việc chọn ba giọng.

## 6. Cổng và đường dẫn

| Thành phần | Cổng mặc định | Thay đổi |
|---|---|---|
| Giao diện Studio mới | 8517 | `--web-port` |
| API | 8518 | `--api-port` |
| Streamlit cũ (khi bật `--legacy`) | 8519 | `--legacy-port` |
| Streamlit cũ (`studio.bat legacy`) | 8517 | Cố định trong `vn/launch.py` |

`MPT_HOME` chọn thư mục dữ liệu của phần dựng cổ điển. Studio Việt có đường dẫn riêng trong `vn/paths.py`.

### Dừng video đang dựng

Trong hàng đợi, chọn video rồi nhấn **Dừng**. Với video cổ điển, Studio tạo tệp `.stop-request` trong `storage/tasks/<task_id>/`.
Video đang chờ có thể dừng ngay. Video đang dựng sẽ dừng ở điểm an toàn tiếp theo.
Nếu đã gửi yêu cầu trả phí, Studio không ngắt giữa chừng khi đang nhận kết quả. Nút Dừng không hủy khoản phí đã phát sinh.

Với các bộ dựng chạy riêng, Studio dừng cả cây tiến trình của video. Trên Windows, kiểm tra cả tiến trình con và bộ nhớ GPU.
Lệnh `.\studio.bat stop` dùng để dừng Studio. Muốn dừng một video, dùng nút trong hàng đợi.

## 7. Tính năng GPU cần kiểm tra trên Windows

Lấy từ `docs/migration/parity/studio.md` và `classic.md`. Mỗi mục cần ghi PASS, FAIL hoặc UNVERIFIED kèm bằng chứng.

1. Xem số liệu GPU trên trang Tổng quan. Kiểm tra cả trường hợp thiếu `nvidia-smi`.
2. Khởi chạy hai video. Theo `app/studio/heavy.py`, video thứ hai phải hiện “Đang chờ video khác dựng xong” rồi tự chạy.
3. Nhấn **Dừng** trong Studio Việt. Kiểm tra `vn.jobs`, tiến trình con và bộ nhớ GPU. Nhấn **Chạy lại** để tạo video mới. Thử tắt ngang `vn.jobs` trong Trình quản lý tác vụ và xem hàng đợi có báo gián đoạn không.
4. Kiểm tra phiên CUDA và thời gian chờ trong `vn/jobs.py`. Biến `MPT_VN_IDLE_SECONDS` mặc định là 600 giây nếu không đặt riêng.
5. Nghe thử và so sánh giọng VieNeu/F5 trên GPU với giọng từ dịch vụ trực tuyến.
6. Tách nhạc và giọng từ đoạn âm thanh mẫu.
7. Dùng Ollama viết lời thoại cho phim ba nhân vật. Kiểm tra từng giọng trong phim.
8. Thử tìm Blender và dựng một cảnh 3D.
9. Quét thư viện trong khi GPU đang dựng phim. Kiểm tra giao diện còn phản hồi.
10. Trên máy không có NVIDIA, thử các chức năng dùng CPU.

## 8. Các điểm chưa kiểm chứng trên Windows (UNVERIFIED)

- Đóng cửa sổ `studio.bat` hoặc nhấn Ctrl+C: API và giao diện có dừng, và cổng 8517/8518 có trống sau đó không.
- Video đang xuất có tiếp tục khi launcher bị đóng không. Kiểm tra riêng trên Windows.
- `taskkill` khi `stop` có dừng đúng tiến trình đã ghi trong `launcher-state.json` không.
- `netstat` có nhận ra tiến trình đang giữ cổng để báo tên không.
- Đường dẫn dài (Windows long paths) và ký tự Unicode trong đường dẫn thư mục dự án.
- `studio.bat` với UTF-8 (`chcp 65001`) trên terminal mặc định của Windows 10 và 11.
- Dựng frontend (`pnpm build`) trên Windows: thời gian và lỗi file lock của Next.js.
- FFmpeg trên PATH và việc `imageio-ffmpeg` làm phương án dự phòng.

## 9. Vấn đề còn mở

- MISSING. Ứng dụng máy tính Tauri trong `desktop/` vẫn mở Streamlit (C-216).
- UNVERIFIED. [Bảng đối chiếu](FEATURE_PARITY.md) còn 63 dòng. Các nhóm gồm viết kịch bản bằng Ollama hoặc dịch vụ khác, giọng VieNeu/F5, so sánh và tách giọng bằng GPU, phim nhiều tập, quảng cáo, hoạt hình và cảnh 3D bằng Blender. Các nhóm khác gồm dịch vụ ảnh, video và giọng nói trả phí, LoomLoom, đăng video, quét YouTube, đăng nhập, cập nhật và thư mục lưu trên máy tính.
- Docker vẫn khởi động Streamlit.
- Chưa thử bằng tay trên Windows hoặc Linux.

## 10. Quay lại giao diện cũ

1. Dừng Studio mới bằng `.\studio.bat stop`. Kiểm tra cổng 8517 đã trống.
2. Chạy `.\studio.bat legacy` hoặc `python -X utf8 -m vn.launch --legacy`.
3. Giữ nguyên dữ liệu, cấu hình và video.
4. Để `vn.launch` mặc định mở trang cũ, đặt `$env:MPT_STUDIO_UI = "legacy"` trong phiên PowerShell. Để giữ lựa chọn cho những lần sau, đặt biến người dùng `MPT_STUDIO_UI=legacy` hoặc đổi thành `DEFAULT_UI = "legacy"` trong `vn/launch.py`.

## 11. Danh sách kiểm tra cho Codex trên Windows

1. Chuyển sang `main`, chạy `git pull` và ghi lại mã bản đang thử.
2. Cài các thành phần theo mục 2 và 3. Kiểm tra Chrome hoặc Chromium.
3. Dựng giao diện bằng `.\studio.bat build`.
4. Chạy `verify_windows_studio.py` khi các cổng còn trống.
5. Chạy các bài kiểm thử Python và giao diện ở mục 5.
6. Chạy `studio_e2e.py`. Ghi số bài đạt, lỗi và bỏ qua.
7. Mở Studio trên dữ liệu thử riêng và chạy `studio_real_check.py --dry-run`.
8. Khi đã xác nhận chi phí, chạy `studio_real_check.py` và kiểm tra từng kết quả.
9. Thử dừng video theo mục 6 và kiểm tra từng mục GPU ở mục 7.
10. Kiểm tra mục 8 và thử quay lại trang cũ theo mục 10.
11. Ghi PASS, FAIL hoặc UNVERIFIED cho từng mục vào `docs/migration/TEST_REPORT.md`. Kèm phiên bản, lệnh, số liệu và bằng chứng đã loại bỏ thông tin riêng tư.
