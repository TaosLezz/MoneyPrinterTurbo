# Kiến trúc Creative Engine

Lý do chọn: [ARCHITECTURE_PROPOSAL.md](ARCHITECTURE_PROPOSAL.md). Định dạng dữ liệu: [API_CONTRACT.md](API_CONTRACT.md).

```
request.json
   │
   ▼
planner/   nghiên cứu → 20–50 ý tưởng → bỏ trùng → chọn → kịch bản → phê bình (tối đa 2 vòng)
   │       Script, Fact có nguồn
   ▼
sound/voice.py   đọc thật từng câu, đo thời lượng
   │
   ▼
director/  chia thời lượng theo giọng → storyboard JSON → kiểm tra bằng luật
   │       Storyboard
   ▼
pipeline.py
   ├─ sound/mix.py        lời + nhạc + tiếng động, dài đúng số khung
   ├─ render.py           từng cảnh → clip (có cache, một việc nặng mỗi lúc)
   │    ├─ blender/       3D, chạy trong Blender
   │    └─ motion2d/      2D, skia
   └─ overlay.py          phụ đề từng từ, số đếm, nhãn
   │
   ▼
quality/   đo khung hình và âm thanh → người hoặc AI xem → chấm /100 → đạt hay sửa
```

`studio.make()` chạy cả chuỗi. `pipeline.build()` chạy từ storyboard.

## Quy tắc

- **Storyboard là dữ liệu, không phải code.** `kits/__init__.py` giữ danh sách kit được phép. Mọi tham số qua pydantic với giới hạn, cấm trường lạ.
- **Hình là hàm của số khung.** `build(ctx)` trả về `update(frame, t)`, không giữ trạng thái. Nhờ vậy render song song, dừng giữa chừng rồi chạy tiếp, và cho kết quả giống nhau với cùng `seed`.
- **Tiếng dẫn hình.** Giọng được đo trước, cảnh dài theo lời.
- **Cache theo nội dung.** Tên clip chứa hash của tham số và toàn bộ code trong `blender/` hoặc `motion2d/`. Sửa một cảnh chỉ render lại cảnh đó; sửa code dùng chung thì render lại hết.
- **Một việc nặng mỗi lúc.** `storage/creative/render.lock`.
- **Dữ liệu tạo ra nằm ngoài git**, trong `storage/creative` (đổi bằng `MPT_CREATIVE_HOME`).

## Thêm một kit

1. `kits/ten.py`: `SUMMARY` (LLM đọc để chọn), `METHOD`, `ASSETS`, `Params` có giới hạn cho mọi trường.
2. `blender/ten.py` hoặc `motion2d/ten.py`: hàm `build(ctx)`.
3. Thêm tên vào `KITS`.
4. Thêm storyboard ví dụ trong `examples/`; `test_creative_core.py` tự kiểm tra nó.

Xem thử một cảnh, không cần render cả video:

```
python -m app.creative.render board.json --shot ten_canh --at 0.5 2 --scale 40 --out thu_muc
```

Dùng chung cho cảnh 3D: `planet.py` (địa hình đo thật, dựng node), `motionlib.py` (easing, lò xo, kéo trễ, dáng bơi), `camera.py` (khung hình giữ chủ thể trong vùng an toàn), `oceanlib.py`, `creatures.py`.

## Vai trò trong yêu cầu ban đầu

| Vai trò | Nơi thực hiện |
|---|---|
| Topic Researcher | `planner/research.py` |
| Idea Generator, Format Selector | `planner/ideas.py` |
| Script Writer, Script Critic | `planner/writer.py`, `planner/critic.py`, `planner/checks.py` |
| Storyboard Director | `director/storyboard.py`, `director/timing.py` |
| Character Designer | `director/characters.py` |
| Cinematographer | `blender/camera.py` |
| Animation Director | `blender/motionlib.py`, `motion2d/rig.py`, từng kit |
| Sound Director | `sound/` |
| Quality Reviewer | `quality/` |
