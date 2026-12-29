# Hệ thống thiết kế (Design system)

Nguồn: `frontend/src/app/globals.css` (token), `frontend/src/components/ui/` (thành phần).
Trang xem thử nội bộ: `/design-system` (noindex, không nằm trong menu sản phẩm).

## Nguyên tắc
- Phòng dựng: tối, yên tĩnh, dày vừa phải. Nội dung và bản xem trước có nhiều chỗ nhất.
- Màu trung tính trước. Tím là màu nhấn duy nhất, dùng cho "bạn đang ở đây".
- Không gradient trang trí, không phát sáng, không kính mờ, không thẻ trong thẻ.
- Thời gian luôn dùng Geist Mono, số cách đều (`tabular-nums`): `00:32`, `9:16`, `1080p`.
- Mọi trạng thái có chữ, không chỉ bằng màu.

## Token màu (đo tỷ lệ tương phản WCAG)

| Token | Tối | Sáng | Ghi chú |
|---|---|---|---|
| background | #09090b | #fafafa | |
| surface / elevated | #151518 / #1c1c21 | #ffffff / #ffffff | |
| foreground | #fafafa (19.1:1) | #09090b (19.1:1) | |
| muted-foreground | #a1a1aa (7.8:1 trên nền, 7.1:1 trên surface) | #54545e (7.2:1) | Chữ phụ >= 4.5:1 |
| input-border | #6b6b78 (3.5:1 trên surface) | #8a8a96 (3.4:1) | Viền ô nhập >= 3:1 |
| accent-strong (nền nút) | #7c3aed + chữ trắng (5.7:1) | #5b21b6 + chữ trắng (9.0:1) | |
| accent (chữ, vạch) | #8b5cf6 | #6d28d9 (6.8:1 trên nền) | |
| danger | #f87171 (7.2:1) | #b91c1c (6.2:1) | |
| success | #34d399 (10.4:1) | #047857 (5.3:1) | |
| warning | #fbbf24 (11.9:1) | #92400e (6.8:1) | |

Ghi chú: viền thường (`border`) là trang trí, không cần 3:1. Ô nhập và các điều khiển dùng `input-border`.

## Kiểu chữ và khoảng cách
- Font: `font-sans` = Geist, `font-mono` = Geist Mono (biến `--font-geist-sans`, `--font-geist-mono`, đặt ở layout).
- Cỡ chữ: xs 12, sm 14, base 16, lg 18, xl 22, 2xl 28. Chiều cao dòng luôn lớn hơn cỡ chữ để dấu tiếng Việt (Ậ, Ễ, Ộ) không bị cắt.
- Khoảng cách theo bội số 4 / 8. Bán kính: xs 4, sm 6, md 8, lg 12, xl 16.
- Tầng nổi (popover, dialog) mới có bóng `shadow-popover`. Không đổ bóng cho thẻ thường.
- Z-index: dropdown 40, popover 50, tooltip 60, overlay 70, dialog 80, toast 90.

## Chuyển động
- Thời lượng: 150 ms (nhỏ), 200 ms (vừa), 250 ms (lớn). Easing: `--ease-standard`, `--ease-emphasis`.
- `prefers-reduced-motion: reduce` tắt animation và transition trong `globals.css`.
- Skeleton và progress không trạng thái bất định dùng xung nhẹ, tắt khi giảm chuyển động.

## Dấu "playhead"
- Vạch accent 2 px có đầu (cap), dùng cho: mục điều hướng đang chọn, tab đang chọn, vị trí trên thanh tiến trình, cảnh hiện tại.
- Thanh tiến trình là thước có vạch chia (`Progress`), không phải thanh bo tròn dày.
- Chỉ một playhead tại một thời điểm trong cùng một khung.

## Thành phần
| Thành phần | Props chính | Dùng khi | Không dùng khi |
|---|---|---|---|
| `Button` | variant primary/secondary/outline/ghost/danger, size sm/md/lg/icon, loading, icon | Hành động | Liên kết điều hướng (dùng thẻ `a`) |
| `IconButton` | label (bắt buộc), tooltip | Hành động chỉ có biểu tượng | Không có `label` |
| `Input`, `Textarea` | invalid, size, mono; Textarea: autoGrow, maxLength | Nhập chữ | Nhập số lớn (dùng NumberField, chưa có) |
| `Field` | id, label, hint, error, required; children là hàm nhận `{id, describedBy, invalid}` | Mọi ô có nhãn | Nhãn không gắn `htmlFor` |
| `Select` | options / groups, value, onValueChange | Chọn một trong danh sách ngắn | Danh sách rất dài (cần Combobox, chưa có) |
| `Switch`, `Checkbox` | checked, onCheckedChange | Bật/tắt, chọn nhiều | Chọn một trong nhiều (dùng Select) |
| `Dialog` / `DialogContent` | title (bắt buộc), footer, closeLabel | Hỏi hoặc nhập ngắn | Nội dung dài (dùng Sheet) |
| `ConfirmDialog` | title nêu rõ đối tượng, confirmLabel, danger | Xác nhận hành động | Thao tác có thể hoàn tác dễ dàng |
| `Sheet` | title, footer | Panel phụ bên phải; dưới màn hình điện thoại | Thông báo ngắn (dùng Toaster) |
| `DropdownMenu` | DropdownMenuItem, destructive | Menu hành động của một mục | Chọn giá trị (dùng Select) |
| `Tabs` | TabsList, TabsTrigger, TabsContent | Chuyển giữa các khu cùng cấp | Lựa chọn có tác dụng ngay lập tức |
| `Tooltip` | content | Giải thích ngắn cho biểu tượng | Thông tin quan trọng (đưa vào chữ) |
| `Badge`, `StatusBadge` | tone; state queued/running/done/failed/cancelled | Nhãn, trạng thái công việc | Chứa câu dài |
| `Progress` | value (null = không xác định), stage, label | Tiến trình do engine báo | Phần trăm tự bịa |
| `EmptyState` / `ErrorState` / `InlineAlert` | title, cause, hint, onRetry | Trạng thái rỗng, lỗi, thông báo tại chỗ | Lỗi kỹ thuật, dấu vết lỗi tiếng Anh |
| `Skeleton`, `Spinner` | className, label | Đang tải (hình dạng giống nội dung) | Thay cho trạng thái lỗi |
| `Panel`, `PanelHeader`, `PageHeader` | title, description, actions | Nhóm nội dung | Panel lồng trong panel |
| `Kbd`, `Separator`, `ScrollArea`, `Toaster` | | Phím tắt, ngăn cách, cuộn, thông báo | |

Thêm (đã có mã nguồn, có test ở chỗ có logic):

| Thành phần | Props chính | Quy tắc |
|---|---|---|
| `SecretField` | maskedValue, onSave, onClear, busy | Ba trạng thái: chưa có / đã lưu (chỉ hiện dạng che "sk-…abcd") / đang thay. Thay và xóa là hai nút riêng. Giá trị gõ vào bị xóa ngay sau khi lưu. |
| `Combobox` | options (group, keywords), value, onQueryChange, loading | Tìm không dấu. Bàn phím: mũi tên, Home/End, Enter, Escape. Trên 80 dòng thì cuộn cửa sổ (chỉ dựng các dòng gần khung nhìn). |
| `NumberField` | value, min, max, step, precision, unit | Mũi tên lên/xuống theo bước; kẹp giá trị khi rời ô; nhận dấu phẩy và dấu chấm. |
| `Slider` | label (bắt buộc), format | Giá trị hiện ở góc phải, Geist Mono. |
| `SegmentedControl` | options, value | Chọn một trong các lựa chọn ngắn; mũi tên trái/phải đổi lựa chọn. |
| `RadioCards` | thumbnail, description, disabled + disabledReason | Lý do bị khóa hiện dưới thẻ bằng chữ màu cảnh báo. |
| `TagInput`, `MultiSelect` | | Thẻ tự do (Enter hoặc dấu phẩy); nhiều lựa chọn trong bảng nổi có hộp kiểm. |
| `Popover`, `ContextMenu`, `Disclosure` | title | Disclosure đóng sẵn, dùng cho "Tùy chỉnh thêm". |
| `DataTable` | caption | Đầu bảng dính, bảng tự cuộn trong khung. |
| `Pagination`, `Toolbar`, `FilterBar`, `CommandMenu` | | `CommandMenu` dùng cmdk, lọc không dấu. |
| `TimecodeText`, `formatTimecode`, `Meter` | | Thời gian dạng Geist Mono; Meter hiện số và thanh (vàng khi từ 75%, đỏ khi từ 90%). |

Chưa có (nằm trong phần `media/` của đợt sau, không thuộc thư viện này): AudioPlayer, VideoPlayer, MediaCard, Thumbnail, FileDrop, StageList, Timeline. Chưa có: Table có sắp xếp, Sheet chi tiết, Accordion nhiều mục.

## Viết chữ tiếng Việt trên giao diện
- Câu ngắn, viết hoa chữ cái đầu, không dấu chấm than, không biểu tượng cảm xúc, không gạch ngang dài.
- Nút: động từ cụ thể ("Tạo video", "Lưu nháp", "Xóa video «Biển Đông»").
- Lỗi: nguyên nhân, việc cần làm, nút thử lại. Không đưa dấu vết lỗi hoặc tiếng Anh làm thông báo chính.
- Không dùng "AI-powered", "siêu nhanh". Không hiển thị đường dẫn tuyệt đối.

## Kiểm thử
- Gallery `/design-system`: mọi thành phần ở các trạng thái chính, có nút chuyển giao diện tối/sáng (qua next-themes).
- Unit test (vitest, 10 ca, đạt): SecretField, Combobox (không dấu, bàn phím), NumberField, ConfirmDialog, SegmentedControl, search-text. Lệnh: `pnpm test`.
- Ảnh chụp Playwright (Chrome channel, headless): `ui/shots/design/`. Đã xem: tối 1440, sáng 1440, sáng 390. Chưa xem lại sau thay đổi cuối: tối 390 (UNVERIFIED).
- Chưa thử thao tác chuột/bàn phím trên trình duyệt thật cho Combobox và SecretField: UNVERIFIED (có test jsdom).
- Nhãn "1 Issue" ở góc trang là huy hiệu của Next dev, do một tài nguyên 404 trong môi trường dev; không thuộc thư viện.

## Vòng duyệt thiết kế đã làm
- Hover nút trung tính đổi từ tím sang nền bề mặt; tím chỉ dành cho lựa chọn và nút chính.
- Hover nút nguy hiểm trước là chữ trắng trên đỏ (không đạt 4.5:1). Nay là nền đỏ 20% và viền đỏ.
- Bỏ `font-feature-settings` (chưa kiểm chứng trên Geist tiếng Việt).
- Dấu playhead: vạch 2 px và đầu 6 px (`.playhead::before/::after`), dùng cho một mục hiện tại trong mỗi khung. Tab dùng vạch dưới cùng kiểu.
- Nút đổi giao diện trong gallery không còn nhãn động (tránh lỗi hydrate).
- Bảng lệnh, popover, bảng dữ liệu dùng biến z-index và thời lượng trong token.
