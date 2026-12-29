# Tiệm bánh nhà Mì

Trong Studio tiếng Việt trên máy, chọn **Hoạt hình**, nhập một chủ đề rồi bấm **Tạo hoạt hình ba nhân vật**. Giữ trang mở tới khi hiện trình xem và nút **Tải phim MP4**. Mục **Xem lời thoại** hiển thị kịch bản theo vai.

Phim ngang 1280 × 720, 25 khung hình mỗi giây. Bố Bình đứng trái, mẹ Ly ở giữa và Vinh đứng phải. Chủ đề thay đổi lời thoại, không thay nhân vật hay phông nền. Thời lượng tính theo giọng đọc. Hãy nghe lại phát âm và kiểm tra thông tin trước khi đăng. Model không tra cứu giá thị trường trực tiếp.

## Điều kiện chạy

- Mở Studio bằng cấu hình local đã có. Trình thông dịch MPT_VN_PYTHON cần chạy được vn.voice, vn.acoustic, Pillow, NumPy, SciPy và filelock.
- Ollama trên 127.0.0.1 cổng 11434 có qwen3.5:4b. Không cần khóa API.
- GPU NVIDIA chạy được bộ giọng VieNeu (Binh, Ly, Vinh) và mô hình vi-ctc. Cần FFmpeg trên PATH và phông Arial Bold hoặc DejaVu Sans Bold.
- Nếu máy đang dựng video khác, chờ tác vụ đó xong rồi thử lại.

## Dữ liệu

Mỗi lần tạo thành công sinh một cặp Sitcom-*.mp4 và Sitcom-*.json trong thư mục outputs của Studio tiếng Việt. JSON lưu chủ đề và các lượt thoại theo thứ tự vai 0, 1, 2 tương ứng bố, mẹ và con. Tệp âm thanh trung gian nằm trong thư mục tạm của WORK và được dọn sau tác vụ. Chỉ tải MP4 nếu không muốn chia sẻ kịch bản riêng.

## Kiểm thử

Chạy python -m pytest -q test/services/test_sitcom.py để kiểm tra kịch bản và cách chấm độ khớp lời thoại khi không có mạng. Để kiểm tra đầy đủ, tạo một phim qua giao diện. Xem lại từng lượt nói, đặc biệt khi chuyển vai, nghe câu kết và kiểm tra hình tiếng có cùng thời lượng.

## Chọn giọng tự động

Nếu đã cài VieNeu V3 Turbo, bộ giải mã Moss và danh mục preset, Studio thử tối đa hai giọng mỗi vai trên lời thoại thật. Câu hỏi, câu cảm thán và từ gợi cảm xúc ảnh hưởng tới danh sách thử và tốc độ mục tiêu. Điểm xếp hạng tính trung bình độ khớp văn bản nhận dạng sau khi trừ sai lệch tốc độ, kèm ưu tiên cao độ theo vai bố hoặc con. Đây là điểm so sánh nội bộ, không phải phần trăm chính xác hay nhận dạng tuổi. Sau khi chọn, mọi lần đọc lại vẫn giữ giọng đã chọn.

Mở **Kết quả thử giọng** dưới video để xem từng ứng viên. Phần tử thứ ba trong JSON phim mới lưu tên giọng, nhịp, cao độ và điểm. Nếu thiếu bộ V3, hệ thống dùng ba giọng chuẩn. Sitcom không tự lấy giọng tham chiếu từ video bên ngoài.
