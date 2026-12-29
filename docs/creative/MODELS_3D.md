# Dùng mẫu 3D có sẵn (.glb)

Thay vì để máy tự nặn con vật từ khối hình, đưa vào một mẫu do họa sĩ làm. App đọc các động tác có trong file, cho con vật đi theo đường trong storyboard, rồi dựng cảnh, thời tiết, tiếng động và máy quay quanh nó.

Ví dụ hoàn chỉnh: [hunters_hunted.json](../../app/creative/examples/land/hunters_hunted.json), phim 25 giây với ba loài khủng long.

## Thêm mẫu

**Trên trang Studio:** mở **Phim hoạt hình AI**, phần **Thư viện mẫu 3D**. Thả file, ghi chiều cao thật, chọn giấy phép. Thẻ **Dùng mẫu** tạo ngay một video thử 13 giây.

**Bằng dòng lệnh:**

```
python -m app.creative.models starter                 # 4 khủng long miễn phí, 1,4 MB
python -m app.creative.models add ho.glb --id ho --height 1.1 --licence CC0 --author "Tên tác giả"
python -m app.creative.models list
python -m app.creative.models trial ho --place forest --time golden
```

File chỉ nằm trên máy, trong `storage/creative/models`, không vào git. Máy khác muốn dựng cùng storyboard phải thêm lại mẫu với đúng mã.

## Chọn file nào

- **Đuôi `.glb`**, tối đa 200 MB và 2 triệu tam giác. Từ Blender: File, Export, glTF 2.0, chọn glTF Binary, bật Animation.
- **Có sẵn động tác.** Tốt nhất là đủ `idle`, `walk`, `run`, thêm `attack`, `jump` hay `death`. File không có động tác thì mẫu đứng yên, vẫn dùng làm đạo cụ được.
- **Giấy phép rõ.** CC0 dùng tự do. CC BY phải ghi tên tác giả: app gom sẵn dòng ghi công vào `output.json` và hiện trên trang. "Chưa rõ" thì chỉ nên dựng thử.
- Nơi lấy: [poly.pizza](https://poly.pizza) (lọc CC0), [quaternius.com](https://quaternius.com), [sketchfab.com](https://sketchfab.com) (lọc Downloadable và Animated, xem giấy phép từng mẫu).

Các mẫu trong một phim nên cùng một tác giả hoặc cùng độ chi tiết. Một con hổ tả thực cạnh cây cối khối đơn giản sẽ lệch nhau, vì cảnh nền hiện theo phong cách khối đơn giản.

## Viết trong storyboard

Kit `model_stage`. Trục X sang phải, Y ra xa máy quay, đơn vị mét.

```json
{"kit": "model_stage", "method": "blender", "params": {
  "place": "jungle", "time": "storm", "fall": "rain", "lightning": [0.6],
  "actors": [
    {"id": "king", "model": "trex",
     "path": [{"t": 0, "at": [0, 18, 0]}, {"t": 3.4, "at": [0, 11, 0]}],
     "moves": [{"t": 0, "action": "walk"}, {"t": 2.6, "action": "attack"}]},
    {"id": "pack", "model": "raptor", "count": 4, "spread": [4, 3],
     "path": [{"t": 0, "at": [0, 0, 0]}], "facing": [{"t": 0.7, "heading": -84}, {"t": 1.5, "heading": 78}]}
  ]}}
```

| Trường | Giá trị |
|---|---|
| `place` | `jungle`, `forest`, `grassland`, `desert`, `snow`, `studio` |
| `time` | `day`, `golden`, `night`, `storm` |
| `fall` | `none`, `rain`, `snow`, `ash`. Mưa làm đất ướt và có vũng nước |
| `lightning` | Các giây có sét, cách nhau ít nhất 0,7 giây |
| `visibility` | Số mét mà sương che gần hết. Nhỏ thì bí ẩn, và bóng con vật lớn hiện ra dần |
| `pace` | `natural`: đi đúng tốc độ bước chân của mẫu. `path`: đến đúng điểm đúng giờ, bước chân nhanh chậm theo |
| `camera`, `follow` | Bỏ trống thì máy tự đóng khung theo `Shot.camera`. Tự đặt khi cần góc riêng |

Mọi trường: [kits/model_stage.py](../../app/creative/kits/model_stage.py).

**Mẹo khung hình dọc:** ống kính dài (70–100 mm) đặt xa làm con vật phía sau trông sát và khổng lồ. Ống kính ngắn (22–28 mm) đặt thấp, gần, làm con vật phía trước cao vượt ngọn cây.

## Máy tự làm gì

- **Chân không trượt.** App đo quãng đường bàn chân đang chạm đất đi được trong một chu kỳ, rồi chỉnh tốc độ động tác theo đường đi.
- **Tự tìm mặt trước** của con vật từ hướng nó bước. Sai thì sửa bằng `--turn`.
- **Tự chuyển động tác** giữa đứng, đi và chạy khi storyboard không ghi gì.
- **Tiếng chân khớp hình.** Con vật cao từ 2,2 m: mỗi bước chạm đất có tiếng nặng, to nhỏ theo cỡ, tốc độ và khoảng cách. Ghi `heavy_step` trong `sounds` thì máy dùng đúng những tiếng đó và không tự thêm.
- **Bụi và rung máy** cũng theo từng bước chân.
- **Bầy đàn:** `count` nhân bản, mỗi con lệch nhịp và lệch cỡ một chút.

## Giới hạn

- Con vật chỉ làm được động tác có trong file. Muốn nó cắn cổ con khác hay cầm đồ vật thì file phải có sẵn động tác đó.
- Không có biểu cảm mặt, không có nhép miệng.
- Chưa có vết chân trên đất, chưa quay bánh xe, chưa có đường bay lượn tự nhiên cho chim.
- Mặt đất nơi diễn ra hành động luôn phẳng.
