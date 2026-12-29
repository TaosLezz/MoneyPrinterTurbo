"use client";
import { Button, Badge, StatusBadge, Input, Textarea, Field, Select, Switch, Checkbox, Tabs, TabsList, TabsTrigger, TabsContent, Skeleton, Spinner, Kbd, Progress, Panel, PanelHeader, PageHeader, EmptyState, ErrorState, InlineAlert, Separator } from "@/components/ui";
import { ThemeToggle } from "./theme-toggle";
import { AdvancedDemos } from "./advanced-demos";


const section = (title: string, children: React.ReactNode) => (
  <Panel className="gap-4 p-4">
    <h2 className="text-base font-semibold">{title}</h2>
    {children}
  </Panel>
);

export function DesignSystemContent() {
  return (
    <main className="mx-auto flex max-w-5xl flex-col gap-6 p-4 sm:p-8">
      <PageHeader title="Thư viện thiết kế" description="Trang nội bộ. Xem mọi thành phần ở mọi trạng thái, không hiện trong menu sản phẩm." actions={<ThemeToggle />} />
      <AdvancedDemos />
      {section("Nút", (
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="primary">Tạo video</Button>
          <Button variant="secondary">Lưu nháp</Button>
          <Button variant="outline">Xem trước</Button>
          <Button variant="ghost">Bỏ qua</Button>
          <Button variant="danger">Xóa video</Button>
          <Button variant="primary" loading>Đang lưu</Button>
          <Button variant="primary" disabled>Không khả dụng</Button>
          <Button variant="secondary" size="sm">Nhỏ</Button>
          <Button variant="secondary" size="lg">Lớn</Button>
        </div>
      ))}
      {section("Ô nhập liệu", (
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="topic" label="Chủ đề" hint="Ví dụ: Đại dương và rác nhựa">
            {(p) => <Input id={p.id} invalid={p.invalid} aria-describedby={p.describedBy} placeholder="Nhập chủ đề" />}
          </Field>
          <Field id="topic-err" label="Thời lượng" error="Vui lòng nhập từ 15 đến 120 giây">
            {(p) => <Input id={p.id} aria-describedby={p.describedBy} invalid defaultValue="5" mono />}
          </Field>
          <Field id="script" label="Kịch bản" hint="Tối đa 500 ký tự">
            {(p) => <Textarea id={p.id} aria-describedby={p.describedBy} maxLength={500} autoGrow placeholder="Viết vài câu..." />}
          </Field>
          <Field id="voice" label="Giọng đọc">
            {(p) => (
              <Select id={p.id} aria-describedby={p.describedBy} defaultValue="hn" options={[{ value: "hn", label: "Nữ miền Bắc" }, { value: "hcm", label: "Nam miền Nam", description: "Giọng trung tính" }]} />
            )}
          </Field>
        </div>
      ))}
      {section("Lựa chọn, nhãn và trạng thái", (
        <div className="flex flex-wrap items-center gap-4">
          <label className="flex items-center gap-2 text-sm"><Checkbox defaultChecked /> Thêm phụ đề</label>
          <label className="flex items-center gap-2 text-sm"><Switch /> Tự động tải nhạc</label>
          <Badge tone="accent">Mới</Badge>
          <Badge tone="success">Đã xác minh</Badge>
          <Badge tone="warning">Cần chú ý</Badge>
          <Badge tone="danger">Lỗi</Badge>
          <StatusBadge state="queued" />
          <StatusBadge state="running" />
          <StatusBadge state="done" />
          <StatusBadge state="failed" />
          <StatusBadge state="cancelled" />
          <Kbd>Ctrl</Kbd>
          <Spinner label="Đang tải" />
        </div>
      ))}
      {section("Tiến trình", (
        <div className="flex flex-col gap-4">
          <Progress label="Dựng video" value={62} stage="Ghép cảnh 3 / 5" />
          <Progress label="Chuẩn bị" value={null} stage="Đang chờ phản hồi từ máy chủ" />
        </div>
      ))}
      {section("Tab", (
        <Tabs defaultValue="a">
          <TabsList>
            <TabsTrigger value="a">Kịch bản</TabsTrigger>
            <TabsTrigger value="b">Giọng đọc</TabsTrigger>
            <TabsTrigger value="c">Xuất bản</TabsTrigger>
          </TabsList>
          <TabsContent value="a" className="pt-4 text-sm text-muted-foreground">Nội dung tab kịch bản.</TabsContent>
        </Tabs>
      ))}
      {section("Trạng thái", (
        <div className="grid gap-4 md:grid-cols-2">
          <Skeleton className="h-24 w-full" />
          <EmptyState title="Chưa có video nào" description="Tạo video đầu tiên để bắt đầu." action={<Button variant="primary" size="sm">Tạo video</Button>} />
          <ErrorState title="Không tải được danh sách" cause="Máy chủ không phản hồi." hint="Kiểm tra kết nối rồi thử lại." onRetry={() => {}} />
          <div className="flex flex-col gap-3">
            <InlineAlert tone="info">Video sẽ được lưu trong thư mục đầu ra.</InlineAlert>
            <InlineAlert tone="success" title="Đã lưu">Cấu hình mới đã được áp dụng.</InlineAlert>
            <InlineAlert tone="warning" title="Chưa có khóa API">Chọn nhà cung cấp khác hoặc nhập khóa trong Cài đặt.</InlineAlert>
          </div>
        </div>
      ))}
      <Separator />
      <Panel>
        <PanelHeader title="Bảng điều khiển" description="Ví dụ khung nội dung" actions={<Button size="sm" variant="secondary">Làm mới</Button>} />
        <div className="p-4 text-sm text-muted-foreground">Nội dung của khung.</div>
      </Panel>
    </main>
  );
}
