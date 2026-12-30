# Dựng video tiếng Việt với MoneyPrinterTurbo

Chạy từ thư mục gốc MoneyPrinterTurbo trên Windows bằng PowerShell.

Mở **Thư viện** trên thanh điều hướng để xem lại các lần xuất, tìm tài nguyên và chỉnh thẻ. Xem [hướng dẫn nguồn dữ liệu, phân loại và sao lưu](library/README.md).

## Giao diện mới

Giao diện mới chạy bằng Next.js, dùng chung bộ dựng, dự án, thư viện và `config.toml` với giao diện cũ. Cần thêm [Node.js](https://nodejs.org) 20.19 trở lên. Cài gói giao diện một lần:

```powershell
cd frontend
corepack enable
pnpm install --frozen-lockfile
cd ..
```

Sau đó chạy `.\studio.bat` (macOS và Linux: `./studio.sh`) rồi mở http://127.0.0.1:8517/. Lần đầu máy dựng giao diện, mất một đến hai phút. Đóng cửa sổ hoặc bấm Ctrl+C để dừng.

Lệnh quen `python -X utf8 -m vn.launch` giờ cũng mở giao diện này và dùng chính Python vừa gọi lệnh cho phần giọng nói. Nếu mở bằng `studio.bat` mà các gói giọng nằm ở Python khác `.venv`, đặt biến môi trường `MPT_VN_PYTHON` trỏ tới Python đó. Máy chưa có Node.js thì lệnh báo còn thiếu gì rồi mở giao diện cũ.

Hướng dẫn từng trang có ảnh: [Hướng dẫn dùng MoneyPrinter Studio](../docs/huong-dan/README.md).

| Muốn làm | Vào trang |
|---|---|
| Gõ một chủ đề rồi có video | **Tạo video** |
| Giọng Việt với B-roll trong máy | **Tạo video → Studio Việt** |
| Kho video, dịch vụ AI, tệp của bạn | **Tạo video → Video từ nhiều nguồn** |
| Phim hoạt hình, mô hình 3D | **Tạo video → Phim hoạt hình AI** |
| Nhiều video từ một chủ đề | **Tạo video → Một chủ đề, nhiều video** |
| Nghe, so sánh, tạo hồ sơ giọng | **Giọng nói** |
| Xem tiến độ, dừng, chạy lại | **Hàng đợi** |
| Xem, tải, so sánh bản dựng | **Dự án** |

`.\studio.bat status` báo máy còn thiếu gì. `.\studio.bat legacy` mở giao diện cũ mô tả bên dưới; dữ liệu dùng chung nên đổi qua lại không mất gì.

## Studio hợp nhất (giao diện cũ)

Chạy `python -X utf8 -m vn.launch --legacy` bằng Python đã cấu hình cho giọng Việt. Khi có môi trường `.venv` đầy đủ của MoneyPrinterTurbo tại gốc repo, máy chủ dùng môi trường này cho giao diện. Tiến trình giọng và Whisper dùng Python khởi chạy, có thể chỉ định bằng biến môi trường `MPT_VN_PYTHON`. Nếu thiếu .venv, trình khởi động giữ giao diện tiếng Việt cũ. Sau khi thay đổi mã cần khởi động lại máy chủ khi hoàn tất các lượt xuất.

- **Tổng quan** hiển thị GPU, dung lượng và video gần nhất. **Thư viện** dùng chung tệp và chỉ mục với các bản trước.
- **Tạo video nhanh** dùng quy trình tiếng Việt. **Tạo video nâng cao** mở đầy đủ giao diện gốc, gồm tư liệu, giọng, nhạc, phụ đề và kết xuất. Các nhà cung cấp trực tuyến cần cấu hình riêng và có thể tính phí.
- **Kịch bản AI** chia sẻ chủ đề, kịch bản và từ khóa với trang nâng cao. **Studio giọng đọc** cho nghe thử VieNeu và cấu hình âm thanh của trình nâng cao.
- **Phân tích video mẫu** đọc MP4 trên máy. **Hoạt hình** có cảnh 2D và Blender 3D.
- **Quản lý tác vụ** hiển thị lịch sử tạo nhanh và bảng tác vụ gốc. **Cài đặt** mở cấu hình gốc, trạng thái mô hình và quản lý thư viện.

## Dựng nâng cao với giọng Việt

Chọn **Tạo video nâng cao → Studio Việt · B-roll local → Review phim**. Mặc định của Review phim là Quỳnh Anh V3 Turbo. Chọn thời lượng rồi mở **Kịch bản, B-roll và âm thanh**. Trang nhanh và nâng cao dùng chung cấu hình Studio Việt trong phiên hiện tại, gồm giọng theo phong cách, chủ đề, thời lượng, nguồn viết, lựa chọn cache, lời đọc, clip, phụ đề, nhạc và chuyển cảnh.

- **AI viết theo chủ đề** tự tạo lời. **Dùng kịch bản có sẵn** giữ nguyên văn, mỗi 5 giây cần một dòng cho một cảnh. Với 30 giây, nhập sáu dòng. Mỗi dòng nên có khoảng 18–22 tiếng.
- Để tự tìm cảnh theo lời, chọn **Kho local**. Để tự chỉ định, chọn **Thư viện local** rồi chọn đủ clip theo thứ tự. Phụ đề có thể ẩn và nhạc có thể đặt về 0%.
- **Nguồn và dịch vụ gốc** giữ trình dựng MoneyPrinterTurbo. Nút **Dựng lời này với VieNeu và B-roll local** chuyển chủ đề và kịch bản sang Studio Việt. Các tùy chọn riêng của nhà cung cấp gốc không áp dụng cho bộ dựng Việt dọc 720 × 1280.

## Tạo MP4 trên WebUI

1. Chạy `python -X utf8 -m vn.launch --legacy` và mở [Studio tiếng Việt](http://127.0.0.1:8517/).
2. Chọn nguồn viết kịch bản, nhập chủ đề và chọn giọng. Ngoài các giọng cũ, bản V3 Turbo có Quỳnh Anh, Ngọc Linh và Trúc Ly. Chọn từ 10 đến 60 giây theo bước 5 giây. Mặc định là Ly và 20 giây.
3. Bấm **Tạo video MP4** một lần. Trang hiển thị tiến độ và kiểm tra từng câu. Máy có thể mất vài phút để nạp mô hình và dựng video mới. Có thể tải lại trang trong lúc chờ.
4. Xem trong khung bên phải và bấm **Tải MP4**. File gốc có tên Video-ngày-giờ-mã.mp4 trong outputs. Mỗi lượt tạo tên riêng. Nếu có cảnh cần nghe lại, trang sẽ báo số cảnh.

### Nguồn viết kịch bản

Ollama dùng Qwen 3.5 và BGE-M3 cục bộ. Để dành bộ nhớ đồ họa cho giọng và nhận dạng, Qwen sửa câu trên CPU. Nếu máy chủ Ollama trả HTTP 500, 502, 503 hoặc 504, ứng dụng thử lại một lần trên CPU.

Để viết lời bằng API, chọn **OpenAI / API tương thích ChatGPT**. Điền **Base URL** (ví dụ `https://api.openai.com/v1`), tên model hỗ trợ JSON và khóa dành riêng cho máy chủ đó. Giao diện dùng Chat Completions, không sử dụng đăng nhập ChatGPT. Sau khi bạn xác nhận chi phí, Review phim gửi tối đa ba yêu cầu để viết kịch bản, rà mâu thuẫn và sửa câu khó đọc nếu cần. Chế độ Tiêu chuẩn gửi tối đa hai yêu cầu. Chủ đề, mô tả cảnh và lời cần sửa có thể được gửi đến máy chủ đã chọn. Chọn cảnh và kiểm tra câu thay thế dùng TF-IDF trên máy. Không cần Ollama cho chế độ API. Khóa đi qua môi trường tiến trình, không ghi vào lệnh, tệp cấu hình hoặc nhật ký. Không tự đổi nhà cung cấp khi lỗi.

### Review phim · Nhịp B

Giọng mặc định là **Quỳnh Anh V3 Turbo** khi có đủ mô hình. Bạn có thể chọn giọng khác trong WebUI hoặc bằng `--voice`. Tiêu chuẩn và máy thiếu V3 dùng Ly làm mặc định.

Với Ollama, hệ thống lập riêng phần nguyên nhân và kết quả trước khi viết. Với API, hai phần được lập trong cùng yêu cầu viết kịch bản. Cả hai chế độ chỉ tìm cảnh minh họa sau khi chốt lời. Sau khi căn thời lượng, mô hình rà lại toàn bộ lời kể, chỉ ra từng cặp câu mâu thuẫn và đề xuất sửa tại chỗ. Hệ thống kiểm tra lại độ dài, từ khóa kết, lặp câu, chuyển động và ngôi kể. Nếu bản sửa không đạt, Ollama có thể viết lại trong giới hạn ba bản nháp. Xem phần **Rà soát kịch bản** để so sánh các câu đã sửa trong bản được chọn. Bước này không kiểm chứng sự thật bên ngoài kịch bản.

V3 thử lần lượt các cặp cảnh kề nhau theo lô trên GPU trước khi quyết định đọc lại. Cùng một cảnh có thể có hai ngữ cảnh. Khi cần sửa, mỗi đợt thử tối đa hai lượt bổ sung mỗi cụm. Điểm nối vượt ngưỡng sẽ bị trừ điểm. Phần mềm kiểm tra vị trí từ khóa lời giải trong kịch bản sau khi căn độ dài, nhưng không tự xác minh các dữ kiện.

Các giọng V3 dựa trên [VieNeu-TTS v3 Turbo](https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Turbo) của pnnbao-ump và [MOSS Audio Tokenizer Nano](https://huggingface.co/OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano). Trên máy này, `vn/turbo.py` dùng SDK VieNeu 3.9.1 và CUDA trong môi trường giọng hiện có. Âm thanh 48 kHz được chuyển về 24 kHz để xử lý và ghép theo cùng hệ thống mốc thời gian. Có thể chuẩn bị trọng số từ thư mục MoneyPrinterTurbo bằng các lệnh sau.

```powershell
hf download pnnbao-ump/VieNeu-TTS-v3-Turbo --include "update/*" --include "*.json" --include "LICENSE" --include "NOTICE" --local-dir storage/vn/work/v3turbo
hf download OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano --local-dir storage/vn/work/moss-nano
```

Chế độ này tự thử đọc từng cặp cảnh trong cùng một lượt VieNeu, tối đa 56 tiếng. Mỗi cặp chỉ được tách khi có cả khoảng lặng và mốc từ khớp với lời gốc. Nếu không đủ bằng chứng, phần mềm dùng các lượt đọc ngắn. Câu hỏi, câu mở đầu, ý chuyển hướng và câu kết có nhịp, độ nhấn và cao độ riêng. Phần đầu cảnh được điều chỉnh nhẹ theo mẫu giọng cuối cảnh trước. Mỗi lần chọn giọng xét toàn bộ chuỗi, ưu tiên tránh lỗi âm thanh và lệch chữ trước khi so sánh độ mượt ở điểm nối.

Mở **Đối chiếu lời đọc** để xem số đoạn lấy từ lượt đọc dài và các điểm nối cần nghe lại. Cảnh báo xuất hiện nếu chênh lệch vượt 4,5 bán âm, 5 dB hoặc 1,15 tiếng/giây giữa hai cụm, hoặc khi không đủ âm hữu thanh để đo. Đây là các ngưỡng thử nghiệm. Có thể có thay đổi cố ý khi kể chuyện. Phần mềm chưa thể xác định cảm xúc của người đọc chỉ từ các phép đo này.

Để so sánh trên cùng một kịch bản, có thể dùng `python -m vn.run --review --story ./ban-thu.story.json --seconds 30 --voice Ly` với tệp kịch bản Review phim đã xuất. Chế độ này giữ nguyên lời và không tự viết lại câu.

Chọn **Phong cách kể → Review phim**, giọng và thời lượng. **Tiêu chuẩn** giữ cách đọc từng câu như trước. **Tạo mới, không dùng cache** khởi động tiến trình riêng, dùng thư mục mới trong `work/runs`, bỏ qua ghi chú biên tập và kết quả các lượt trước. Các mô hình và kho B-roll vẫn dùng tại máy. Các bước trong cùng một lượt có thể dùng lại đoạn đã kiểm tra.

Ví dụ chạy chế độ này trong cửa sổ PowerShell ở thư mục MoneyPrinterTurbo.

```powershell
python -X utf8 -m vn.run --topic "Vì sao bầu trời đổi màu lúc hoàng hôn?" --voice Ly --seconds 30 --review --out ../HoangHon.mp4
```

- Video 30 giây có 110–130 tiếng, tính theo các đơn vị tách bằng dấu cách sau chuẩn hóa. Qwen viết câu ngắn, hệ thống ghép 2–3 câu cho một lần đọc. Nếu không đủ câu phù hợp sau các lần thử, chương trình dừng và báo lỗi.
- Máy dò khoảng lặng và đối chiếu với mốc nhận dạng tiếng Việt. Máy rút ngắn chỗ ngắt bất thường và giữ nhịp nghỉ cho ranh giới câu. Câu hỏi có thêm thời gian. Câu hành động hoặc câu dài có thể nhanh hơn. FFmpeg điều chỉnh tốc độ và cao độ riêng cho từng đoạn.
- Thời lượng cảnh dựa trên lời đọc, số tiếng và chỗ nghỉ. Phụ đề chuyển từng câu trong cùng cảnh. Nếu không nhận ra khoảng ngắt, máy giữ liền tiếng và ước lượng mốc phụ đề.
- Điểm nhịp trong **Đối chiếu lời đọc** dùng tốc độ và khoảng ngắt để so sánh các lượt đọc sau khi xét độ khớp và cảnh báo. Điểm này không đo cảm xúc hay mức thu hút khán giả. Nên nghe lại, kiểm tra nội dung và dữ kiện trước khi đăng.

### Tự sửa lời đọc

Khi nhập chủ đề, bạn có thể giữ giọng và thời lượng mặc định. Sau các lượt đọc thử, hệ thống kiểm tra cả âm thanh trong MP4. Nếu bản ghép vẫn còn câu chưa rõ, chương trình thử các lượt đọc dự phòng đã đạt cả trước và sau khi căn thời lượng trong cùng lần xuất. Qwen chỉ viết lại những câu còn lỗi, tối đa ba cách diễn đạt cho từng câu hoặc hai cách khi phải sửa từ ba câu trở lên. Chương trình lọc các câu thay đổi số liệu, phủ định, tên riêng hoặc có độ tương đồng thấp rồi thử đọc các câu còn lại. Bộ lọc có giới hạn nên vẫn cần xem lại dữ kiện quan trọng trước khi đăng.

Mỗi lần thử giữ nguyên các mốc cảnh, thay lời và phụ đề cùng nhau. Chương trình chỉ nhận bản ghép khi câu đã sửa qua kiểm tra và không phát sinh cảnh báo mới ở câu khác. Nếu hết phương án phù hợp, WebUI vẫn xuất bản tốt nhất kèm cảnh báo. Mở **Đối chiếu lời đọc** để xem lời ban đầu, lời mới và bản chép từ MP4. Các câu đã sửa thành công được dùng lại cho cùng kịch bản, giọng và thời lượng. Kịch bản gốc không bị ghi đè.

Tính năng này có sẵn trên WebUI và lệnh `--topic`. Khi dùng `--story` hoặc `--junior`, lời dẫn được giữ nguyên văn.

WebUI này chạy bằng webui/Main.py trên cổng 8517, chỉ nhận kết nối từ chính máy. Khi dùng bản đầy đủ với các phụ thuộc gốc đã cài, nút Video tiếng Việt trên thanh trên cùng cũng dẫn đến trang này. CLI hỗ trợ --voice Ly và --seconds 20. Nếu bỏ --seconds, thời lượng theo nhịp đọc như trước.

Hệ thống chia thời lượng theo độ dài từng câu, điều chỉnh nhịp đọc mà không đổi cao độ và dành khoảng nghỉ. Cảnh cho chủ đề mới được chọn từ 120 video, nên kiểm tra độ liên quan khi chủ đề rộng hoặc thời lượng dài.

## Hình ảnh và hiệu năng

Video mới phủ kín màn hình, không đánh số cảnh. Để xem ví dụ theo mạch kể có sẵn, nhập **Video lịch sử** và chọn **30 giây**. Mẫu này dùng kịch bản khảo cổ dưới biển trong storage/vn/assets/history.json và sáu cảnh NOAA Ocean Exploration. Chủ đề khác do Qwen viết, ưu tiên một câu chuyện và xếp hạng hình theo cả chủ đề lẫn từng câu. Kho có giới hạn nên kiểm tra hình khi chọn đề tài mới.

Trên WebUI, VieNeu và Whisper dùng chung tiến trình CUDA giữa các lần xuất. Các mô hình đã nạp được giữ trên GPU trong 10 phút kể từ khi xong việc gần nhất. Đặt biến môi trường `MPT_VN_IDLE_SECONDS` trước khi khởi động máy chủ để đổi thời gian này. Giá trị 0 sẽ giải phóng sau mỗi lượt. Mỗi lần gọi CLI độc lập vẫn đóng tiến trình khi hoàn tất.

Whisper dùng FP16. FFmpeg thử NVENC, nếu không khởi tạo được thì chọn libx264. Đặt MPT_VN_ENCODER=cpu trước khi khởi động để ép dùng CPU cho mã hóa. Với WAV đơn kênh PCM 16 bit, chương trình đọc mẫu trực tiếp bằng NumPy, chỉ đổi tần số lấy mẫu khi cần. Định dạng khác dùng FFmpeg.

Bảng **Thời gian xử lý** dưới video hiển thị từng công đoạn. Nhật ký nằm ở `work/web_jobs/*.log`. Dòng STAGE đo một công đoạn, TIME đo từng phần bên trong. Không cộng lại hai nhóm vì có thời gian trùng nhau. TIME load_voice có thể chạy song song với bước viết kịch bản. Tổng trên WebUI được đo trong tiến trình dựng, chưa tính thời gian mở tiến trình và chờ trang cập nhật.

## Chạy bằng dòng lệnh

Dựng lại bản Junior theo bảy cảnh và các lượt đọc Ly đã chọn.

```powershell
python -X utf8 cli.py vn --junior
```

Tạo video khác từ một chủ đề. Dùng tên đầu ra mới nếu cần giữ bản cũ. Khi các bước kiểm tra đồng bộ thành công, chương trình sẽ thay thế tệp đích nếu đã tồn tại.

```powershell
python -X utf8 cli.py vn --topic "Robot hút bụi tìm đường thế nào?" --scenes 4 --out ../Robot.mp4
```

Thêm `--plan-only` để xem kịch bản và điểm chọn cảnh trước khi tạo giọng đọc. Số cảnh cho một chủ đề từ 2 đến 12. Mặc định là 5. Thời lượng đi theo lời đọc. Với kịch bản riêng, sao chép `storage/vn/assets/junior.json` thành tệp mới và sửa title, label, visual, narration. Nên dùng một câu 8–14 từ mỗi cảnh, viết số thành chữ và giữ đủ dấu. Các trường art và seconds của mẫu cũ không bắt buộc. Chế độ --story tự tìm cảnh trong danh mục. Dùng --junior để giữ đúng hình và lời mẫu gốc.

```powershell
python -X utf8 cli.py vn --story ./cau-chuyen.json --out ../Phim.mp4
node vn/studio.cjs render storage/vn/assets/junior.json ../JuniorAI-01.mp4
node vn/studio.cjs topic "Robot hút bụi tìm đường thế nào?" --scenes 4 --out ../Robot.mp4
```

## Quy trình

1. Qwen 3.5 4B qua Ollama viết kịch bản tiếng Việt từ chủ đề và thông tin của những cảnh gần nhất. Mỗi chủ đề và số cảnh dùng lại bản nháp đã lưu. Muốn chỉnh câu, dùng --story với bản JSON mới.
2. BGE-M3 tính độ gần nghĩa giữa lời dẫn, mô tả và 120 clip ở AI25Next/Danh-muc-120.csv. Nếu chủ đề trùng tên nhóm hoặc có một nhóm dẫn đầu rõ rệt, hệ thống giới hạn các cảnh trong nhóm đó. Khi đã dùng hết clip trong nhóm, chương trình có thể dùng lại clip với khung hình gần hơn và tránh lặp liền nhau nếu có ít nhất hai clip. Hệ thống kiểm tra SHA-256, loại clip trùng byte. Điểm gần nghĩa không bảo đảm mọi hình đều đúng, nhất là với chủ đề ngoài kho. Xem lại nội dung và dữ kiện trước khi phát hành.
3. VieNeu-TTS 0.3B tạo lời đọc, mặc định dùng giọng Ly. Whisper Large v3 Turbo chạy FP16 với một phương án giải mã trên GPU. Chỉ khi bản chép lệch lời gốc mới kiểm tra chéo với Whisper Small. Nếu thiếu trọng số Turbo ở `storage/vn/work/whisper-large-v3-turbo`, chương trình dùng Small. Cả hai chỉ nhận âm thanh, không nhận trước kịch bản. Các bản chép được lưu theo nội dung âm thanh và mô hình.
   - Phép so sánh giữ dấu tiếng Việt, chuẩn hóa chữ hoa, dấu câu, số nguyên từ 0 đến 9999 và ký hiệu %. WER là tổng số lần thêm, xóa hoặc thay từ chia cho số từ gốc, tính theo khoảng trắng.
   - Câu lệch chữ, kể cả gần âm, thiếu tiếng, ngắt trên 0,84 giây hoặc nghi bị cắt cuối sẽ được thử lại. Khi chọn thời lượng, chương trình chia tối đa tám lượt đọc thử cho các câu cần sửa trong mỗi đợt, tối đa bốn lượt cho một câu. Nếu có hơn tám câu cần sửa, mỗi câu vẫn được thử một lần và hệ thống chia thành nhiều đợt trên GPU. Chỉ những câu chưa đạt mới được thử lại ở vòng hai. Lời gốc và phụ đề giữ nguyên. Câu đã khớp cả trước và sau khi ghép nhạc được lưu để tái sử dụng với cùng giọng và lời dẫn. Bản Junior mặc định dùng bảy lượt đọc đã duyệt.
   - Khi có thời lượng đích, chương trình đối chiếu âm thanh gốc với kịch bản. Chỉ các lượt đạt mới được căn theo thời lượng dự kiến và kiểm tra thêm lần nữa. Chương trình ưu tiên bản không có lỗi âm thanh, khớp nhiều từ hơn, rồi xét kết quả kiểm tra chéo và độ dài khoảng ngắt.
   - Mở **Đối chiếu lời đọc** dưới video để xem lượt được chọn và bản chép từ âm thanh MP4 sau khi ghép nhạc. Hãy nghe lại những câu còn cảnh báo để phân biệt lỗi nhận dạng và phát âm. Kết quả từng video được lưu ở `storage/vn/work/web_jobs/*.qc.json`.
4. Dựng toàn khung dọc, nối chuyển động trong 8 khung hình, đặt phụ đề trực tiếp lên hình. MoneyPrinterTurbo VideoProject lưu phiên bản và cache cảnh theo nội dung. FFmpeg trộn WAV liên tục với nhạc, hiệu ứng rồi mã hóa AAC một lần. Đích là 720 × 1280, 30 fps, H.264, −16 LUFS. Nhạc nền dài 36 giây và lặp khi cần.
5. Chương trình giải mã toàn bộ tệp, kiểm tra luồng và đối chiếu từng đoạn thoại sau khi phối. Độ lệch trên 60 ms hoặc tương quan thấp sẽ dừng trước khi thay bản đích. Xem danh sách câu cần nghe lại trên màn hình và trong báo cáo.

## Tài nguyên trên máy

Dữ liệu riêng nằm ngoài mã nguồn. Tạo `storage/vn-local.json` nếu muốn đổi các đường dẫn mặc định. Các khóa nhận đường dẫn tuyệt đối hoặc tương đối với thư mục gốc dự án.

- `storage/vn/work/model` chứa VieNeu. `storage/vn/work/studio` chứa cache, kịch bản *.story.json và báo cáo *.qc.json. Báo cáo Junior nằm ở `storage/vn/work/studio/junior.qc.json`. Các WAV đã duyệt cho Junior nằm ở `storage/vn/work`.
- `home` mặc định là `storage/vn`, chứa `work` và `outputs`. Các thư mục sau tính từ `home` nếu không cấu hình. `speech` là `work/speech` chứa localrun.py và các thư viện GPU. `source` là `source` chứa AI25Next và video-studio. `history` là `history` chứa NZ-Catalog.csv. `assets` là `assets` chứa junior.json, history.json và audio/bed.wav, audio/tap.wav, audio/done.wav. Cung cấp riêng các mô hình, tệp mẫu và tư liệu này trên máy.
- Cần Python 3.12 trên máy này, CUDA, FFmpeg, FFprobe và phông Segoe UI. Cấu hình mặc định dùng Ollama qua địa chỉ loopback với hai model qwen3.5:4b và bge-m3.
- Giọng Ly do pnnbao-ump cung cấp. Theo metadata của [voices.json](https://huggingface.co/pnnbao-ump/VieNeu-TTS-0.3B/blob/main/voices.json), chỉ dùng phi thương mại, có ghi công theo [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Video ghi công trong hình và metadata. Kiểm tra riêng quyền sử dụng nếu thay kho hình hoặc giọng.





### Nghe lại theo âm vị

Trình kiểm tra dùng hai bộ trọng số cục bộ. Từ thư mục gốc MoneyPrinterTurbo, chuẩn bị bằng lệnh sau nếu cài máy mới.

```powershell
hf download nguyenvulebinh/wav2vec2-base-vi-vlsp2020 config.json preprocessor_config.json vocab.json pytorch_model.bin --local-dir storage/vn/work/vi-ctc
hf download facebook/wav2vec2-xlsr-53-espeak-cv-ft config.json preprocessor_config.json vocab.json pytorch_model.bin --local-dir storage/vn/work/phone-ipa
```

Xem điều khoản [mô hình tiếng Việt](https://huggingface.co/nguyenvulebinh/wav2vec2-base-vi-vlsp2020) và [mô hình âm vị](https://huggingface.co/facebook/wav2vec2-xlsr-53-espeak-cv-ft) trước khi sử dụng. Khi thiếu trọng số, chương trình chỉ đối chiếu bằng Whisper và kiểm tra tín hiệu như trước.

Hai mô hình nghe độc lập với văn bản gốc. Hệ thống căn từng tiếng Việt và âm IPA theo khung 20 mili giây, rồi so với lời cần đọc. Khi phát hiện dấu hiệu mất hoặc thay phụ âm đầu, hoặc hai mô hình cùng nhận ra một âm cuối khác, chương trình thử đọc lại và lưu cảnh báo kèm thời điểm tính từ đầu câu. Sai khác vần và thanh điệu từ nhận dạng tiếng Việt chỉ góp điểm khi chọn lượt đọc. Đây là kiểm tra tự động có thể bỏ sót hoặc báo nhầm, nhất là với tên riêng và từ nước ngoài. Xem mục **Đối chiếu lời đọc** để biết số tiếng đã đối chiếu và các âm cần nghe lại.

### Ghi chú biên tập cho một lượt chạy

Khi gọi CLI với `--topic`, có thể đặt biến môi trường `MPT_VN_BRIEF` riêng cho tiến trình để bổ sung chỉ dẫn cho Qwen, chẳng hạn cách diễn đạt lại một câu khó đọc. Nội dung này được đưa vào khóa lưu kịch bản để tránh dùng lại bản trước khi sửa. Đây là gợi ý cho mô hình. Dùng `--story` nếu cần giữ nguyên từng chữ.

### Codex CLI trong Studio Việt

Trong Tạo video nhanh hoặc Tạo video nâng cao, chọn **Codex CLI** làm nguồn viết kịch bản và xác nhận dùng tài khoản CLI đã đăng nhập trên máy. Lệnh chạy trong thư mục tạm, chế độ chỉ đọc. Chủ đề, mô tả cảnh và lời kể có thể được gửi đến dịch vụ Codex để viết, rà mâu thuẫn và sửa lời. File video và âm thanh được xử lý trên máy. Tìm cảnh theo nghĩa vẫn cần Ollama với BGE-M3. Nếu dùng kịch bản có sẵn, hệ thống bỏ qua bước viết bằng CLI.

Ở chế độ nâng cao, mở **Gợi ý chủ đề từ kho B-roll local** để xem số clip theo nhóm của danh mục AI25Next. Các chủ đề kết hợp được đề xuất theo cặp định sẵn khi có đủ cả hai nguồn. Chọn **Dùng chủ đề này**, **Review phim**, thời lượng và **Tạo mới, không dùng cache** để chạy từ đầu. Khi số cảnh vượt số clip khác nhau có sẵn, một số clip có thể lặp. Thay đổi nhịp câu kết dựa trên khoảng nghỉ đo được trong bản thu.

### Hermes Agent và kiểm tra GPU

Trong Studio Việt, bật **Hermes Agent** khi dùng AI viết lời. Hermes lập đề cương bằng Qwen 3.5 4B qua Ollama trên máy, sau đó chuyển gợi ý cho nguồn viết đã chọn. Khi dùng Codex hoặc API ngoài, gợi ý này cũng được gửi cho dịch vụ đó. Kịch bản nhập tay bỏ qua Hermes. Cài Hermes trước và chạy Ollama trên cổng 11434. Nếu cần chọn môi trường cụ thể, đặt MPT_HERMES_PYTHON là đường dẫn tới python.exe trong môi trường đã cài run_agent. Mỗi lượt dùng thư mục tạm, tắt công cụ và bộ nhớ cá nhân của Hermes.

Các lượt Studio Việt dùng chung khóa render.lock. Chế độ Hermes kiểm tra GPU 0 trước khi lập đề cương và trước khi bắt đầu quy trình sản xuất. Hai lần lấy mẫu liên tiếp phải có ít nhất 6200 MiB VRAM trống, tải tối đa 15% và không có tiến trình tính toán khác. Mỗi đợt đợi tối đa 30 phút. Phần mềm khác vẫn có thể dùng GPU sau khi kiểm tra. Hệ thống không dừng tiến trình khác.

Trong work/web_jobs, tệp .quality.json lưu số cảnh lặp, cảnh báo từng đoạn và số lỗi nhận dạng trên bản phối. Bản ghi cũ được tổng hợp từ .library.json và .qc.json. Hermes xem thống kê của tối đa 12 video gần nhất cùng giọng và phong cách. Tệp .hermes.json lưu đề cương và thống kê đã dùng. Các cảnh báo chỉ mang tính tham khảo. Bật tạo mới vẫn giữ lịch sử chất lượng, không lấy lại giọng, kịch bản và video cũ.

### Độ ổn định giọng kể V3 Turbo

Review phim trên V3 giữ nguyên cao độ bản thu khi căn thời gian. Với video từ sáu cảnh, chương trình thử các nhóm hai hoặc ba cảnh, chỉ tách khi xác định được khoảng lặng và vị trí từ. Nếu nhiều lượt đạt yêu cầu, hệ thống ưu tiên các cảnh liền nhau cùng lượt thu và so sánh cao độ trung vị cùng phân bố năng lượng theo dải tần. Đây là phép ước lượng độ giống âm sắc. Một video vẫn có thể ghép nhiều lượt nếu câu đọc dài bị thiếu hoặc sai lời. Thử nhiều lượt có thể tăng thời gian xử lý.

### Studio giọng đọc · Hồ sơ tham chiếu

Dùng chung bộ cài Studio Việt. Mở **Studio giọng đọc → Thêm giọng từ âm thanh hoặc video**. Chọn một người nói rõ, ít tạp âm, từ 3 đến 12 giây. Có thể chọn thời điểm bắt đầu trong MP4. Nghe đoạn trích, đặt tên, chép đúng lời và xác nhận quyền dùng giọng. Mỗi hồ sơ lưu một mẫu WAV mono 24 kHz và bản chép trong thư mục work/voice-profiles trên máy. Không tải mẫu lên dịch vụ TTS. Giữ riêng thư mục này. Không đưa mẫu giọng vào Git.

Bấm **Nghe so sánh A/B** để nghe một câu bằng hai model. Dùng nút bên dưới giọng muốn chọn để chuyển sang tạo nâng cao. Danh sách trong tạo nhanh và nâng cao cũng có các hồ sơ này. Chọn Review phim để hệ thống thử nhiều cách đọc, kiểm tra mẫu và tối ưu các điểm nối. Mỗi hồ sơ tương ứng một người dẫn. Với video nhiều người, cần trích riêng từng hồ sơ. Trang này không tự dịch hoặc tự phân vai.

Studio dùng bộ mã hóa VieNeu V3 ONNX trên CPU, so sánh cosine giữa các vector 192 chiều của mẫu và đoạn kết quả. Đoạn dưới 0,45 bị đánh dấu thử lại. Nếu bản phối vẫn còn đoạn dưới ngưỡng, hệ thống không phát hành MP4 mới. Ngưỡng này là lựa chọn thực nghiệm, không dùng để xác thực danh tính. Nhạc, nhiễu và đoạn quá ngắn có thể làm thay đổi điểm. Điểm không thể hiện độ chính xác phát âm.

Các lệnh dưới đây cài phần bổ sung trong thư mục storage của repo, chạy bằng Python của worker CUDA đã có torch 2.6, torchaudio, einops, librosa, soundfile và VieNeu, khác với Python của giao diện.

```powershell
hf download pnnbao-ump/VieNeu-TTS-v3-Turbo speaker_encoder.onnx --local-dir storage/voice-models/encoder
hf download hynt/F5-TTS-Vietnamese-ViVoice model_last.pt config.json --local-dir storage/voice-models/f5
hf download charactr/vocos-mel-24khz config.yaml pytorch_model.bin --local-dir storage/voice-models/vocos
python -m pip install --target storage/voice-models/ort --no-deps onnxruntime==1.20.1
python -m pip install --target storage/voice-models/lib --no-deps f5-tts==1.2.1 vocos==0.1.0 torchdiffeq==0.2.5 x-transformers==1.42.23 einx==0.4.3 frozendict encodec==0.1.1 pypinyin rjieba loguru win32-setctime platformdirs pooch
```

Xem [F5 ViVoice](https://huggingface.co/hynt/F5-TTS-Vietnamese-ViVoice) và [VieNeu V3 Turbo](https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Turbo) trước khi sử dụng. F5 ViVoice dùng giấy phép CC BY-NC-SA 4.0.

## Voice Trend Agent

Mở Studio giọng đọc trên WebUI local cổng 8517. Quét YouTube lọc kết quả theo tiêu đề hoặc tên kênh, xác minh ngày đăng và lượt xem từng video. Danh sách có tối đa 8 mục, tính 30 ngày gồm ngày chạy. Khi WebUI chạy và GPU rảnh, dịch vụ quét lại sau 7 ngày và thử lại hồ sơ đã duyệt có mẫu không đổi. Tắt bằng công tắc cập nhật tuần.

Chọn nguồn có quyền sử dụng. Tách giọng HDemucs cho tối đa 40 giây đầu, nghe rồi chọn hai khoảng 3–12 giây tách biệt, cùng một người đọc. Nhập đúng lời hoặc để Whisper chép. F5 dùng khoảng thứ nhất làm mẫu và tạo ba bản đọc lời khoảng thứ hai. Xếp hạng theo số lỗi nhận dạng, sau đó xét cosine và độ lệch thời lượng. Điểm cosine phụ thuộc bản thu, không xác nhận danh tính. Kiểm tra lại bằng tai trước khi lưu.

Auto Trending ưu tiên thể loại khớp từ khóa và độ gần giọng của mẫu đã duyệt. Khi chưa có mẫu, dùng Ngọc Lan nếu có hoặc giọng mặc định. Hermes nhận thông số nhịp khi được bật cho công đoạn viết kịch bản. Dữ liệu nằm trong WORK/trends. Danh mục có thể thay đổi nếu YouTube thay đổi kết quả hoặc giới hạn truy cập.

Cài bổ sung từ thư mục dự án trên môi trường đã có F5, Whisper, torchaudio 2.6 và FFmpeg.

```powershell
python -m pip install --target storage/voice-models/trends --no-deps yt-dlp==2026.12.12
curl.exe -fLsS -o storage/voice-models/trends/hdemucs_high_trained.pt https://download.pytorch.org/torchaudio/models/hdemucs_high_trained.pt
```
