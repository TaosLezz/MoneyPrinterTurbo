# Bàn giao Studio mới cho Windows (Codex và chủ dự án)

Tài liệu này dành cho Codex trên máy Windows có GPU và cho chủ dự án. Các lệnh dùng PowerShell.

Trạng thái: `<<COMMIT>>`
Vấn đề còn mở: `<<OPEN ISSUES>>`

## 1. Tóm tắt

- Studio mới gồm hai tiến trình: API FastAPI (cổng 8518) và giao diện Next.js (cổng 8517). Trình khởi động `studio.bat` chạy cả hai.
- Giao diện cũ Streamlit vẫn còn. Nó chạy trên cổng 8517 khi bật chế độ cũ, hoặc trên 8519 cùng lúc với `--legacy`.
- `<<DEFAULT UI>>`
- Máy chưa có Node.js hoặc chưa cài gói giao diện: launcher nói rõ còn thiếu gì, rồi `vn/launch.py` tự mở giao diện cũ.
- Các engine (render, GPU, FFmpeg, giọng nói) không đổi.

## 2. Yêu cầu

| Thành phần | Phiên bản | Ghi chú |
|---|---|---|
| Python | 3.11 trở lên | Môi trường `.venv` ở thư mục gốc dự án |
| uv | mới nhất | Dùng để tạo `.venv` từ `uv.lock` |
| Node.js | 20.19 trở lên | Đã thử với 24.15 trên macOS |
| pnpm | 12.21.0 | Có thể bật qua `corepack enable` |
| FFmpeg | có trên PATH | Thiếu thì chỉ có cảnh báo, không xuất được video |
| GPU NVIDIA | tùy chọn | Chỉ cần cho các tính năng GPU (xem mục 7). Không có GPU thì dùng CPU |

Launcher không tự cài gì. Nó chỉ báo thiếu gì và lệnh cần chạy.

## 3. Cài đặt (một lần)

```powershell
cd <thư mục MoneyPrinterTurbo>
git checkout claude/nextjs-studio      # hoặc nhánh tích hợp đã được chủ dự án chỉ định
git pull
uv sync --frozen
corepack enable
cd frontend
pnpm install --frozen-lockfile
cd ..
```

Không sao chép `storage/`, `config.toml`, model hay khóa API từ máy khác. Mỗi máy tự có dữ liệu riêng.

## 4. Chạy

```powershell
.\studio.bat                 # khởi động cả API và giao diện trong một cửa sổ
.\studio.bat build           # dựng giao diện (lệnh khởi động cũng tự dựng lại khi mã frontend đã đổi)
.\studio.bat status          # xem thiếu gì, cổng nào đang bận
.\studio.bat stop            # dừng Studio do launcher này khởi chạy
.\studio.bat legacy          # giao diện Streamlit cũ trên cổng 8517 (đường lùi)
.\studio.bat --dev           # chế độ phát triển: next dev và uvicorn --reload
.\studio.bat --no-browser    # không mở trình duyệt
.\studio.bat --legacy        # Studio mới và Streamlit cũ trên cổng 8519
```

`studio.ps1` nhận các tham số giống hệt: `.\studio.ps1 status`.

Mở trình duyệt tại `http://127.0.0.1:8517/`. Đóng cửa sổ hoặc nhấn Ctrl+C để dừng Studio.

Cổng bận: launcher nói rõ cổng nào, tiến trình nào giữ cổng nếu biết, và gợi ý cổng khác (ví dụ `--web-port 8527`). Launcher không bao giờ tắt tiến trình không phải của nó.

Nhật ký nằm trong `storage\studio\` (api.log, web.log, legacy.log). Nhật ký không chứa khóa API hay token.

## 5. Dựng và kiểm thử (PowerShell)

```powershell
# Dựng giao diện
.\studio.bat build

# Kiểm tra máy có đủ điều kiện không
.\.venv\Scripts\python.exe -X utf8 scripts\verify_windows_studio.py

# Test launcher (không cần Node, không cần GPU)
.\.venv\Scripts\python.exe -X utf8 -m pytest -q test\studio\test_launcher.py

# Test API Studio
.\.venv\Scripts\python.exe -X utf8 -m pytest -q test\studio

# Kiểm tra frontend
cd frontend
pnpm typecheck
pnpm lint
pnpm test
pnpm build
cd ..
```

Kiểm tra dựng video thật (bài 02, 03, 04 của đề bài). Mở Studio trước, script gọi qua cổng 8517:

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts\studio_real_check.py --dry-run    # chỉ in kế hoạch
.\.venv\Scripts\python.exe -X utf8 scripts\studio_real_check.py              # dựng 1 video, 1 tập ba nhân vật, 1 lô 5 video
```

Script chỉ dùng nguồn miễn phí hoặc chạy trên máy. Có nguồn trả phí thì nó dừng, trừ khi thêm `--allow-paid`.

Kết quả `verify_windows_studio.py` có ba mức: PASS, FAIL, UNVERIFIED. FAIL phải sửa. UNVERIFIED phải kiểm tra bằng tay và ghi lại kết quả.

## 6. Cổng và đường dẫn

| Thành phần | Cổng mặc định | Thay đổi |
|---|---|---|
| Giao diện Studio mới | 8517 | `--web-port` |
| API | 8518 | `--api-port` |
| Streamlit cũ (khi bật `--legacy`) | 8519 | `--legacy-port` |
| Streamlit cũ (`studio.bat legacy`) | 8517 | Như `vn/launch.py` hôm nay |

Không hardcode đường dẫn. Thư mục dữ liệu lấy từ `MPT_HOME` (nếu có) hoặc thư mục dự án. Đường dẫn có dấu tiếng Việt và khoảng trắng được hỗ trợ.

## 7. Tính năng GPU cần kiểm tra trên Windows

Lấy từ `docs/migration/parity/studio.md` và `classic.md`. Mỗi mục cần ghi PASS, FAIL hoặc UNVERIFIED kèm bằng chứng.

1. Số liệu GPU trên màn Tổng quan (`nvidia-smi`, timeout 4 giây). Không có `nvidia-smi` phải hiện "Chưa đọc được số liệu GPU", không lỗi.
2. Hàng đợi: khi một video đang dựng, video tiếp theo phải hiện "Đang chờ video khác dựng xong" rồi tự chạy. Chỉ một việc nặng chạy một lúc
   (Creative Engine, Studio Việt, phim nhiều tập, anime, video tự động). Quy tắc nằm ở đầu tệp `app/studio/heavy.py`.
3. Video Studio Việt: "Dừng" phải tắt cả tiến trình `vn.jobs` lẫn tiến trình GPU con (`taskkill /T /F`), GPU phải nhả bộ nhớ; "Chạy lại" tạo
   video mới từ cùng yêu cầu. Tắt ngang tiến trình `vn.jobs` trong Task Manager: hàng đợi phải báo "Bị ngắt" trong vài giây. Trên macOS đã kiểm chứng
   bằng tiến trình giả, trên Windows chưa.
4. Phiên CUDA ấm (`vn.cuda_session`), thời gian chờ `MPT_VN_IDLE_SECONDS` (mặc định 600).
5. Tạo giọng nghe thử và so sánh A/B (`vn.cuda_session`, timeout 150 giây).
6. Tách nhạc và giọng (`trends.separate`, 40 giây đầu).
7. Phim hoạt hình (`vn.sitcom`): Ollama viết hội thoại, bước giọng, chọn giọng theo ASR.
8. Render Blender cho cảnh 3D (cần Blender 4.5 LTS trên PATH hoặc đường dẫn cấu hình).
9. Thư viện: quét nền không làm treo giao diện khi job GPU đang chạy.
10. Không có NVIDIA: toàn bộ luồng CPU vẫn chạy, và UI không hiện lỗi.

## 8. Các điểm chưa kiểm chứng trên Windows (UNVERIFIED)

- Đóng cửa sổ `studio.bat` hoặc nhấn Ctrl+C: API và giao diện có dừng, và cổng 8517/8518 có trống sau đó không.
- Video đang xuất có tiếp tục khi launcher bị đóng không. Trên POSIX thì có, trên Windows chưa kiểm chứng.
- `taskkill` khi `stop` có dừng đúng tiến trình đã ghi trong `launcher-state.json` không.
- `netstat` có nhận ra tiến trình đang giữ cổng để báo tên không.
- Đường dẫn dài (Windows long paths) và ký tự Unicode trong đường dẫn thư mục dự án.
- `studio.bat` với UTF-8 (`chcp 65001`) trên terminal mặc định của Windows 10 và 11.
- Dựng frontend (`pnpm build`) trên Windows: thời gian và lỗi file lock của Next.js.
- FFmpeg trên PATH và việc `imageio-ffmpeg` làm phương án dự phòng.

## 9. Lỗi đã biết

- Mặc định vẫn là giao diện cũ. Muốn dùng giao diện mới, thêm `--next` hoặc đặt `MPT_STUDIO_UI=next`.
- Docker vẫn khởi động Streamlit. Chưa có image Docker cho giao diện mới.
- `<<OPEN ISSUES>>`

## 10. Đường lùi (rollback)

Nếu giao diện mới có lỗi trên máy Windows:

1. Dừng Studio mới: `.\studio.bat stop` hoặc đóng cửa sổ.
2. Chạy lại giao diện cũ: `.\studio.bat legacy` hoặc `python -X utf8 -m vn.launch --legacy`.
3. Không cần xóa gì. Dữ liệu, cấu hình và video nằm nguyên trong `storage`.
4. Nếu muốn `vn\launch.py` mở giao diện cũ mặc định, đảm bảo `DEFAULT_UI = "legacy"` trong `vn/launch.py`.

Không có thao tác nào của launcher xóa dữ liệu người dùng.

## 11. Có thể phát triển tiếp

- Thêm phần kiểm tra `studio.bat` ở CI trên `windows-latest`, chạy `status` và `stop` (không cần Node).
- Thêm Docker cho giao diện mới.
- Kiểm tra Playwright E2E trên Windows với trình duyệt thật.

## 12. Thông tin cho người nhận

Không có đường dẫn máy cá nhân, tên người dùng, khóa hay dữ liệu cá nhân trong tài liệu này. Khi báo lỗi, gửi nội dung `storage\studio\*.log` sau khi đã xóa mọi giá trị nhạy cảm nếu có.
