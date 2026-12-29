# Tiến độ

Cập nhật ngày 29/12/2026. Nhánh `claude/creative-engine`.

## Theo giai đoạn của yêu cầu

| Giai đoạn | Trạng thái |
|---|---|
| 1. Khảo sát | Xong: [CURRENT_STATE.md](CURRENT_STATE.md), [ARCHITECTURE_PROPOSAL.md](ARCHITECTURE_PROPOSAL.md) |
| 2. Nghiên cứu video | 176 video từ 1 triệu lượt xem, 163 link đã xác nhận. **Chưa ai xem chúng** |
| 3. So sánh công nghệ | 40 repo |
| 4. Creative Engine | Đủ thành phần, từ ô nhập chủ đề tới video. Đã bấm dựng thật trên trang ba phim (2D nháp, 2D đủ cỡ, 3D từ mẫu `.glb`). Phần viết kịch bản mới chạy với LLM giả |
| 5. Thư viện mẫu | 8 kit, trong đó `model_stage` nhận mẫu `.glb` của người dùng: [MODELS_3D.md](MODELS_3D.md). Mục tiêu 20–30: [ROADMAP.md](ROADMAP.md) |
| 6. Nhiều mô hình | Có lớp trừu tượng, thử lại, cache, sổ chi phí, mức chi tối đa theo giá người dùng nhập. Chưa so với hóa đơn thật |
| 7. Năm video | Xem bảng dưới |
| 8. Bàn giao | [HANDOFF_TO_CODEX.md](HANDOFF_TO_CODEX.md) |

## Năm video

Kết quả chấm và lỗi theo từng giây: [QUALITY_REPORT.md](QUALITY_REPORT.md).

Mốc cần đạt là 85/100. **Chưa video nào đạt.** Cả năm đã có bản 1080×1920.

- **Video 1, 2, 3:** điểm dưới đây là của bản mới nhất. Lỗi xác tàu nháy sáng và ô tối chớp trên cá nhà táng (video 3) đã hết, người chấm xem từng khung hình.
- **Video 4, 5:** storyboard đã sửa sau vòng 4 nhưng **chưa render và chưa chấm lại**. Người dùng yêu cầu dừng render tối 29/12/2026; chỉ render tiếp khi được yêu cầu.
- **Lỗi bóng đổ còn lại ở video 1:** vách vực Mariana có mảng bóng vuông cạnh, 23,3–23,9 s. Chưa tìm nguyên nhân.

| # | Storyboard | Ý tưởng | Điểm gần nhất |
|---|---|---|---|
| 1 | `drained_ocean.json` | Rút cạn đại dương, dùng địa hình đo thật | 79 (vòng 4) |
| 2 | `what_passed_over.json` | Câu đố: con gì vừa bơi qua đầu người thợ lặn | 68,5 (vòng 4) |
| 3 | `fall_to_the_abyss.json` | Rơi từ mặt biển xuống 10.935 m | 75,75 (vòng 5) |
| 4 | `lumo_glowing_world.json` | Cá Lumo tìm thấy khu vườn phát sáng | 71,5 (vòng 4) |
| 5 | `reef_day_loop.json` | 24 giờ dưới rạn san hô, lặp không vết nối | 72,5 (vòng 4) |

Ngoài năm video trên còn phim khủng long `hunters_hunted.json`, dựng từ mẫu `.glb` miễn phí. Phim này chưa được chấm.

## Kiểm thử gần nhất

Máy Mac, 29/12/2026:

| Nhóm | Kết quả |
|---|---|
| planner, director, motion2d | 48, 247, 59 qua |
| core, studio, page, sea | 71, 7, 14, 32 qua |
| sound, quality, models | 63, 51, 34 qua |
| Sau khi nhận `main` (`aabfe23`): planner, studio, page, sound, quality, local_series, sitcom, tiếng Việt | 292 qua. `test_vietnamese_footage`, `_local`, `_profiles` không nạp được vì máy này thiếu `scipy` |
| `ruff check app cli.py main.py webui test docs/skill` | 10 lỗi kiểu viết: 3 có từ trước, 7 đến cùng `aabfe23` (phần loạt phim local và sitcom) |

Toàn bộ test chạy không cần mạng và không gọi LLM thật.

## Nhật ký quyết định

- **Nhận mẫu `.glb` của người dùng.** Người dùng thấy con vật tự dựng bằng khối hình còn xấu. Mẫu do họa sĩ làm đẹp hơn hẳn, nên máy chuyển sang lo phần cảnh, đường đi, ánh sáng, tiếng và máy quay.
- **Đo bước chân thay vì hỏi người dùng tốc độ.** Mỗi file có tốc độ đi khác nhau. App đo từ bàn chân đang chạm đất, nên chân không trượt với cả sáu mẫu đã thử.
- **Tiếng bước chân do cảnh ghi lại.** Đặt tay từng tiếng vừa lâu vừa lệch. Cảnh biết chính xác lúc chân chạm đất nên tự báo cho bước trộn.
- **Mực nước −40 m → −80 m (video 1).** Tính trên địa hình thật: ở −40 m, đường bộ từ Cà Mau sang Borneo phải vòng 3.308 km. Ở −80 m chỉ còn 1.161 km, gần như đi thẳng.
- **Everest (video 1).** Bản nháp đầu làm đỉnh núi trông như chạm mặt nước. Đã nâng máy quay và thêm thước đo 2.086 m.
- **Núi Everest theo địa hình đo (video 1).** Bản trước là hình nón phủ vân đá. Giờ giữ nguyên các đỉnh, sống núi và thung lũng đã đo của cả khối Everest – Lhotse – Nuptse, chỉ hạ phần nền cao nguyên xuống mực nước biển.
- **Lát cắt đất là sơ đồ (video 1).** Mặt đáy biển là số đo thật. Các tầng đá và mảng chui xuống bên dưới vẽ theo hiểu biết chung, không phải số đo.
- **San hô ở đáy vực (video 3).** Đáy Challenger Deep là bùn mịn, nên đã bỏ hết san hô và đá.
- **Sứa không nghiêng theo đường bơi (kit `abyss`).** Trước đây sứa đổi hướng nghiêng tới 50 độ trong 0,9 giây khi đường bơi uốn cong. Giờ thân giữ hướng, chỉ nghiêng tối đa 15 độ và đổi từ từ.
- **Đêm nhìn từ dưới lên, trưa nhìn từ trên xuống (video 5).** Một góc ngang suốt 24 giây làm hai vòng chấm liền trừ điểm máy quay.
- **Cây dưới đường nhìn mọc thấp thay vì bị bỏ (video 4, 5).** Trước đây tiền cảnh thành bãi cát trống, hai vòng chấm đều trừ điểm.
- **Cá nhám voi lướt qua lúc trưa (video 5).** Người chấm nói cả vòng lặp không có gì để chờ.
- **Đọc nhật ký Blender sau mỗi cảnh.** Khi hết bộ nhớ bóng đổ, Blender bỏ trống từng ô ánh sáng vuông ở vài khung rồi vẫn báo thành công. Bộ nhớ này nay tăng gấp đôi; nếu vẫn tràn, cả cảnh được dựng lại với bóng thô hơn. Các bản render trước ngày 29/12, 21 giờ có thể dính lỗi này.
- **Luồng đèn tàu lặn dừng ở vật nó chiếu vào.** Trước đây hình nón sáng xuyên qua cá voi và để lại viền tròn trên da.
- **Đèn rọi vật mốc chỉ nhận bóng của chính vật mốc (video 3).** Đèn nằm sát đuôi tàu lặn, cánh quạt quay che đèn từng khung hình nên cả con tàu Titanic nháy tắt. Bộ đo `flicker` bắt được lỗi này, xem ảnh tĩnh thì không thấy.
- **Chỉ thấy mồi sáng trước chữ "răng" (video 4).** Hai vòng chấm đều bắt lỗi hàm răng lộ sớm. Thân cá giờ tan vào nước tối, chỉ còn bóng đèn, rồi hiện ra đúng chữ.
- **Một khu vườn cho hai cảnh (video 4).** Cây tự tránh máy quay nên mỗi cảnh một kiểu vườn. Thêm `clearings` để cảnh tối và cảnh bừng sáng là cùng một chỗ.
- **Người lái là một nhân vật (kit `abyss`).** Bản trước chỉ là hình tròn đặt trên hình bầu dục. Giờ có mặt, mũ, tai nghe, tay đặt lên bảng điều khiển, biết thở và quay đầu về phía con vật ghi ở `gaze`.
- **Everest tan vào màu nước, không dùng điểm ảnh trong suốt (video 3).** Cách cũ làm sườn núi vỡ thành hạt.
- **Bóng đen không lộ vây (video 2).** Hai chiếc vây làm người xem đoán ra cá voi trước khi câu đố bắt đầu. Giờ bóng có mặt từ khung đầu và kết thúc bằng cả màn hình tối đen.
- **Thước đo chạy dọc lưng cá voi (video 2).** Cảnh nhìn từ trên xuống bắt đầu ở đuôi rồi kéo ra tới hết thân, trên nền cát thay cho nền xanh trống.
- **Everest rộng gấp 2,2 lần thật (video 1).** Chiều cao được phóng 4 lần cho cả vực lẫn núi, nên giữ đúng bề ngang thì núi thành cây kim. Chiều cao và 2.086 m nước trên đỉnh vẫn đúng tỉ lệ.
- **Bay trong lòng vực Mariana (kit `globe`).** Thêm `height` để máy quay xuống thấp hơn mặt biển và `close` để làm mịn địa hình quanh đó. Lưới đo có một điểm mỗi 1,8 km; đá vụn giữa các điểm là vẽ thêm, không phải số đo.
- **Khí quyển nhìn được từ bên trong (kit `globe`).** Trước đây máy quay xuống thấp thì bầu trời đen kịt. Giờ mặt đất và bầu trời dùng chung một phép tính nên không có vạch nối.
- **Giới hạn chi phí theo giá người dùng nhập.** App không có bảng giá và không tự đoán. Mỗi lượt gọi bị tính ở mức xấu nhất trước khi gửi, nên app dừng trước khi vượt mức chứ không phải sau.
- **24 mẫu thay vì 48.** Lệch trung bình 0,13/255, nhanh gần gấp đôi.
