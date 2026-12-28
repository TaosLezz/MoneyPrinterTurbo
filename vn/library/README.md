# Thư viện MoneyPrinterTurbo tiếng Việt

Chạy `python -X utf8 -m vn.launch` từ gốc dự án. Mở **Thư viện** cạnh **Tạo video**. Tính năng đọc đường dẫn máy chủ chỉ bật khi chạy Studio nội bộ với địa chỉ loopback. Máy chủ đã mở từ bản cũ cần khởi động lại sau khi xuất xong để nhận mã mới.

## Xem và tìm

- **Theo ngày** xếp mới trước theo lần sửa tệp gần nhất. Mỗi nội dung có một thẻ xem trước. **Theo chủ đề** nhóm theo tên chủ đề đã lưu, cho xem các bản khác ngày, giọng hoặc thời lượng. Nếu hai lần xuất có cùng dữ liệu MP4 thì cả hai hồ sơ xuất nằm trong cùng một mục.
- Mặc định chỉ hiện video thành phẩm. Chọn **Tất cả** hoặc một trong tám nhóm. Tìm không dấu theo tiêu đề, tên tệp, mã lượt xuất, thẻ hoặc lời đọc. Tìm nhiều từ và chọn nhiều thẻ yêu cầu khớp tất cả. Phần lọc mở rộng có nút xóa bộ lọc.
- **Mở chi tiết** để phát, nghe, đọc, tải và xem các vị trí lưu. Tệp trên 250 MB có đường dẫn để mở trực tiếp. JSON kịch bản tác vụ chỉ cho tải lời kể vì tham số có thể chứa cấu hình riêng.
- Mở liên kết từng cảnh để phân biệt B-roll gốc, cảnh đã dựng và đoạn giọng đã căn thời lượng. Từ tài nguyên, chọn video đã dùng nó để đi ngược lại. Với tệp chỉ có một phần hồ sơ, các liên kết chưa xác định sẽ được để trống. Báo cáo nhận dạng có thể nhầm nên các câu cần nghe lại được hiển thị riêng.
- **Thêm thẻ** nhận nhiều nhãn ngăn bằng dấu phẩy. Để đổi tên, gỡ nhãn cũ và thêm nhãn mới trong cùng lượt lưu. Nhãn bị gỡ vẫn bị ẩn sau lần quét tiếp theo. Thêm lại để khôi phục. Thẻ thủ công được ưu tiên khi trùng với nhãn máy.

## Nguồn và lưu trữ

Nguồn mặc định đọc các đường dẫn trong `vn/paths.py` và `storage/vn-local.json`, tác vụ, kho clip, ảnh, nhạc trong dự án và thư mục làm việc của Studio. Không quét mã phụ thuộc hoặc toàn bộ cache trung gian. **Nguồn dữ liệu và tác vụ nền** nhận đường dẫn tuyệt đối tới thư mục tư liệu tin cậy. Thư mục ngoài mặc định coi video là B-roll, trừ tên thành phẩm dạng `Video-YYYYMMDD-HHMMSS-xxxxxx.mp4` hoặc `final-*.mp4`. Tên tệp âm thanh có voice, tts, narration, speech hoặc giọng được nhận diện là lời đọc. Gỡ theo dõi chỉ ẩn đường dẫn thuộc nguồn đó. Nguồn cha còn theo dõi vẫn có thể tìm thấy tệp. Ổ bị ngắt giữ lại thông tin, khi kết nối lại hãy quét lại.

Chỉ mục dùng SHA-256 theo từng nội dung, tách vị trí lưu và lượt xuất. Các bản mã hóa khác nhau có thể là các mục riêng. Tệp không đổi được đối chiếu theo kích thước và dấu thời gian. Chỉ mục SQLite, ảnh thu nhỏ và văn bản trích nằm tại `WORK/library`. Lời cuối và SRT được trích khi có đủ dữ liệu. Hồ sơ `WORK/web_jobs/<mã>.library.json` gắn MP4 với mã bản dựng, lựa chọn cảnh và nhạc. Giữ các thư mục này nếu di chuyển dự án. Tệp nguồn được đọc tại chỗ.

## AI và GPU

Máy chủ chạy một hàng đợi bền vững ngay cả khi đóng tab. Quét khoảng hai phút một lần và sau lượt xuất. Chọn **Làm mới** để xem thay đổi ngay trên màn hình. **Tạm dừng** dừng nhận việc nền, **Tiếp tục** mở lại. Dùng **Ưu tiên phân tích** trong chi tiết để đưa mục lên đầu hàng đợi khi GPU rảnh. **Phân tích lại** cho phép thử lại mục lỗi hoặc chưa phân loại.

- Cần FFmpeg, FFprobe, NVIDIA-SMI và Ollama nội bộ tại `127.0.0.1:11434` với Qwen 3.5 4B hỗ trợ ảnh và BGE-M3. Khi thiếu GPU phù hợp, tìm kiếm, xem và chỉnh thẻ vẫn dùng được. Khi thiếu Ollama, hãy mở Ollama và thử lại các mục lỗi. Cấu hình API viết kịch bản không được dùng cho phân loại.
- Nội dung chữ dùng Qwen và đối chiếu các chủ đề đã có bằng BGE-M3. Ảnh và B-roll dùng một ảnh đại diện nên kết quả có thể bỏ sót diễn biến. Đoạn giọng ưu tiên lời gốc, khi thiếu mới dùng Whisper Turbo cục bộ để nhận dạng một đoạn. Nhạc và hiệu ứng chỉ dùng thông tin nguồn, chưa nhận biết thể loại bằng âm thanh.
- Khi bắt đầu xuất, hệ thống ngắt phân tích, yêu cầu Ollama nhả mô hình và dành GPU cho lượt xuất. Một tiến trình còn giữ VRAM có thể làm thời gian chờ tăng. Nếu nhiều Studio dùng cùng thư mục làm việc, khóa `WORK/render.lock` tuần tự hóa các lượt dựng. Hàng đợi phân loại tự thử lại tối đa ba lần khi có lỗi, tiếp tục mục dở dang sau khi khởi động lại.
- Để cô lập lỗi, đặt `$env:MPT_LIBRARY_OFF = "1"` trước khi khởi động lại máy chủ. Để bật lại, chạy `Remove-Item Env:MPT_LIBRARY_OFF` trong cùng cửa sổ PowerShell rồi mở lại máy chủ.

## Sao lưu và khôi phục

Bấm **Sao lưu chỉ mục** để tạo `WORK/library/backup.sqlite3` bằng SQLite Backup. Chép bản này ra vị trí an toàn nếu muốn giữ nhiều mốc. Khi cần phục hồi, chờ xuất xong và tắt các máy chủ Studio dùng chung thư mục. Đổi tên thư mục `library` cũ để giữ cả các tệp WAL, tạo thư mục `library` mới, chép bản sao lưu vào đó với tên `library.sqlite3` rồi khởi động lại và quét lại. Có thể tạo chỉ mục trống bằng cách bỏ qua bước chép, nhưng lúc đó cần nhập lại nguồn ngoài và các thẻ thủ công. Quét lại có thể tạo lại ảnh đại diện và tệp trích, không phục hồi tệp gốc đã mất.
