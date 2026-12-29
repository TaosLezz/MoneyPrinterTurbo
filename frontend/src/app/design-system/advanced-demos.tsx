"use client";
import * as React from "react";
import { Combobox, DataTable, DataTableCell, DataTableHead, DataTableHeaderCell, DataTableRow, Disclosure, Meter, MultiSelect, NumberField, Pagination, Panel, Popover, PopoverContent, PopoverTrigger, RadioCards, SecretField, SegmentedControl, Slider, TagInput, TimecodeText, Button, Toolbar, FilterBar, Input, CommandMenu, type CommandItem } from "@/components/ui";

const provinces = [
  { value: "hn", label: "Hà Nội", group: "Miền Bắc" },
  { value: "hp", label: "Hải Phòng", group: "Miền Bắc" },
  { value: "dn", label: "Đà Nẵng", group: "Miền Trung" },
  { value: "hue", label: "Huế", group: "Miền Trung" },
  { value: "hcm", label: "TP. Hồ Chí Minh", group: "Miền Nam" },
  { value: "ct", label: "Cần Thơ", group: "Miền Nam" },
];

const many = Array.from({ length: 1500 }, (_, i) => ({ value: `v${i}`, label: `Giọng đọc số ${i + 1}`, group: i % 2 ? "Nữ" : "Nam" }));

export function AdvancedDemos() {
  const [seg, setSeg] = React.useState("916");
  const [radio, setRadio] = React.useState("ocean");
  const [city, setCity] = React.useState<string | null>(null);
  const [big, setBig] = React.useState<string | null>(null);
  const [tags, setTags] = React.useState<string[]>(["biển", "rác nhựa"]);
  const [multi, setMulti] = React.useState<string[]>(["a"]);
  const [num, setNum] = React.useState<number | null>(15);
  const [vol, setVol] = React.useState(70);
  const [page, setPage] = React.useState(2);
  const [secret, setSecret] = React.useState<string | null>("sk-…abcd");
  const [cmd, setCmd] = React.useState(false);
  return (
    <div className="flex flex-col gap-6">
      <Panel className="gap-4 p-4">
        <h2 className="text-base font-semibold">Chọn và nhập liệu nâng cao</h2>
        <div className="grid gap-4 md:grid-cols-2">
          <SecretField id="secret" maskedValue={secret} onSave={(v) => setSecret(`${v.slice(0, 3)}…${v.slice(-4)}`)} onClear={() => setSecret(null)} />
          <div className="flex flex-col gap-2">
            <span className="text-sm font-medium text-secondary-foreground">Tỷ lệ khung hình</span>
            <SegmentedControl label="Tỷ lệ khung hình" value={seg} onValueChange={setSeg} options={[{ value: "916", label: "9:16" }, { value: "169", label: "16:9" }, { value: "11", label: "1:1" }]} />
          </div>
          <div className="flex flex-col gap-2">
            <span className="text-sm font-medium text-secondary-foreground">Thành phố (tìm không cần dấu)</span>
            <Combobox id="city" label="Thành phố" options={provinces} value={city} onValueChange={setCity} placeholder="Chọn thành phố" />
          </div>
          <div className="flex flex-col gap-2">
            <span className="text-sm font-medium text-secondary-foreground">Giọng đọc (1.500 mục, cuộn ảo)</span>
            <Combobox id="big" label="Giọng đọc" options={many} value={big} onValueChange={setBig} placeholder="Chọn giọng" />
          </div>
          <div className="flex flex-col gap-2">
            <span className="text-sm font-medium text-secondary-foreground">Thẻ</span>
            <TagInput id="tags" label="Thẻ" value={tags} onValueChange={setTags} placeholder="Nhập thẻ rồi nhấn Enter" />
          </div>
          <div className="flex flex-col gap-2">
            <span className="text-sm font-medium text-secondary-foreground">Nhiều lựa chọn</span>
            <MultiSelect id="multi" label="Kênh" value={multi} onValueChange={setMulti} options={[{ value: "a", label: "YouTube" }, { value: "b", label: "TikTok", description: "Dọc 9:16" }]} />
          </div>
          <div className="flex flex-col gap-2">
            <span className="text-sm font-medium text-secondary-foreground">Số</span>
            <NumberField id="num" value={num} onValueChange={setNum} min={5} max={120} step={5} unit="giây" />
          </div>
          <Slider label="Âm lượng nhạc nền" value={vol} onValueChange={setVol} min={0} max={100} format={(v) => `${v}%`} />
          <Popover>
            <PopoverTrigger asChild><Button variant="secondary">Mở bảng nổi</Button></PopoverTrigger>
            <PopoverContent><p className="text-sm">Nội dung bảng nổi.</p></PopoverContent>
          </Popover>
        </div>
      </Panel>
      <RadioCards label="Phong cách" value={radio} onValueChange={setRadio} columns={3} options={[
        { value: "ocean", title: "Đại dương", description: "Cảnh quay biển, chữ lớn" },
        { value: "news", title: "Tin tức", description: "Dẫn dắt theo bản tin", disabled: true, disabledReason: "Cần khóa API của nhà cung cấp" },
        { value: "anim", title: "Hoạt hình", description: "Nhân vật vẽ tay" },
      ]} />
      <Disclosure title="Tùy chỉnh thêm" description="Tốc độ đọc, nhạc nền, phụ đề">
        <p className="text-sm text-muted-foreground">Các tùy chọn nâng cao nằm ở đây.</p>
      </Disclosure>
      <Panel className="gap-4 p-4">
        <h2 className="text-base font-semibold">Bảng, phân trang, số liệu</h2>
        <Toolbar label="Công cụ bảng">
          <Button size="sm" variant="secondary">Làm mới</Button>
          <Button size="sm" variant="danger">Xóa đã chọn</Button>
        </Toolbar>
        <FilterBar count={3} countLabel="3 video">
          <Input size="sm" placeholder="Tìm video" className="max-w-56" />
        </FilterBar>
        <DataTable caption="Danh sách video">
          <DataTableHead>
            <tr><DataTableHeaderCell>Tên</DataTableHeaderCell><DataTableHeaderCell numeric>Thời lượng</DataTableHeaderCell><DataTableHeaderCell>Trạng thái</DataTableHeaderCell></tr>
          </DataTableHead>
          <tbody>
            <DataTableRow selected><DataTableCell>Đại dương xanh</DataTableCell><DataTableCell numeric><TimecodeText seconds={32} /></DataTableCell><DataTableCell>Xong</DataTableCell></DataTableRow>
            <DataTableRow><DataTableCell>Rác nhựa</DataTableCell><DataTableCell numeric><TimecodeText seconds={75} tenths /></DataTableCell><DataTableCell>Đang chạy</DataTableCell></DataTableRow>
          </tbody>
        </DataTable>
        <Pagination page={page} pageCount={5} onPageChange={setPage} labels={{ previous: "Trước", next: "Sau", navLabel: "Phân trang", summary: (p, t) => `Trang ${p} / ${t}` }} />
        <div className="grid gap-4 md:grid-cols-2">
          <Meter label="Ổ đĩa" value={412} max={500} unit="GB" />
          <Meter label="VRAM" value={7.2} max={8} unit="GB" />
        </div>
      </Panel>
      <Button variant="secondary" onClick={() => setCmd(true)}>Mở bảng lệnh</Button>
      <CommandMenu open={cmd} onOpenChange={setCmd} title="Bảng lệnh" placeholder="Gõ lệnh" emptyLabel="Không có lệnh phù hợp" items={[
        { id: "new", label: "Tạo video mới", group: "Tạo", onSelect: () => {} },
        { id: "set", label: "Cài đặt", group: "Chung", keywords: "cấu hình", onSelect: () => {} },
      ] as CommandItem[]} />
    </div>
  );
}
