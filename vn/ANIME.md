# Anime AI trên Studio tiếng Việt

Mở **Hoạt hình → Anime AI** tại http://127.0.0.1:8517/?view=animation.

1. Viết ba cảnh theo thứ tự mong muốn. Mỗi cảnh nên có một nhân vật trưởng thành, màu tóc, trang phục, hành động và bối cảnh rõ ràng.
2. Chọn **Ollama local** rồi bấm **Viết 3 cảnh**. Qwen chạy qua 127.0.0.1 cổng 11434. Tùy chọn ChatGPT qua Codex gửi nội dung mô tả đến dịch vụ khi bấm nút. Chọn **Tự nhập 3 cảnh** để bỏ qua bước gọi mô hình ngôn ngữ.
3. Đọc và sửa ba mô tả tiếng Anh. Khi cùng một nhân vật xuất hiện nhiều lần, lặp lại các chi tiết ngoại hình. Seed có thể lặp lại bố cục, không bảo đảm khuôn mặt giống nhau giữa các cảnh.
4. Bấm **Dựng anime trên GPU** một lần. Chờ video và ba nút tải ảnh. Chọn 448 × 256 nếu cần giảm tải. MP4 nằm trong thư mục outputs của Studio. Tải ảnh gốc trước khi đóng phiên trình duyệt.

Nếu máy chủ dừng đột ngột và thư mục tạm vẫn còn, chọn **Tự nhập 3 cảnh**, dùng lại đúng ba mô tả tiếng Anh, seed và độ phân giải. Khi dựng lại, ứng dụng kiểm tra các ảnh còn đọc được trong thư mục tác vụ khớp và bỏ qua bước vẽ những ảnh này. Nếu GPU bận, bộ dựng đợi tối đa khoảng 10 phút mỗi lần kiểm tra. Chỉ một tiến trình dựng anime dùng được khóa trong cùng thư mục mô hình.

## Cách dựng

AnyLoRA sinh ba ảnh bằng FP16. Mỗi ảnh được dùng làm điều kiện ban đầu cho 16 khung AnimateDiff. Không có đường dẫn ảnh, video hay nhạc nguồn trong yêu cầu dựng. Ba cảnh dài tổng cộng 8 giây. Đoạn kết 4 giây ghép lại ba cảnh theo dạng chia màn hình. Màu hiệu ứng lần lượt gợi nước, lửa và gió. Nhạc được tổng hợp trên CPU theo seed. FFmpeg nội suy riêng từng cảnh từ 6 lên 24 fps, xuất 1280 × 720 H.264 và AAC. Không phải 288 khung hình độc lập do AI vẽ.

Worker kiểm tra tiến trình tính toán và bộ nhớ GPU trước khi tải mô hình. Nếu GPU bận, đợi tác vụ khác kết thúc. Không tự tắt ứng dụng khác. Không có cơ chế đặt chỗ GPU với ứng dụng bên ngoài. Tránh khởi chạy thêm tác vụ CUDA khi hoạt hình đang dựng.

## Môi trường riêng trên Windows

Thư mục anime nằm dưới WORK của vn.paths. Các trọng số và môi trường chạy nằm ngoài Git. Cần FFmpeg, nvidia-smi, Python 3.12 và GPU CUDA. Bản thử dùng torch 2.6.0+cu124, torchvision 0.21.0+cu124, diffusers 0.32.2, transformers 4.48.3, accelerate 1.3.0, huggingface-hub 0.28.1, safetensors 0.5.3, tokenizers 0.21.4. Đặt môi trường ở anime/env. Dùng Ollama với qwen3.5:4b hoặc Codex đã đăng nhập nếu muốn tự viết phân cảnh.

- [AnyLoRA](https://huggingface.co/Lykon/AnyLoRA/tree/5dac4354b7f5d32f140e1f0fbc849e92b744f347) trong anime/sd. Giữ model_index.json, cấu hình, tokenizer và trọng số fp16.safetensors của text_encoder, unet, vae trong các thư mục tương ứng.
- [AnimateDiff](https://huggingface.co/guoyww/animatediff-motion-adapter-v1-5-2/tree/6167b88ffe39b4441fdf2113e77b99a6f56b7906) trong anime/motion. Giữ config.json và diffusion_pytorch_model.fp16.safetensors.

Bộ dựng dùng Diffusers trực tiếp. Không cần máy chủ ComfyUI. Chưa có kiểm soát tư thế bằng OpenPose hoặc nhận dạng nhân vật xuyên cảnh bằng IP-Adapter.
