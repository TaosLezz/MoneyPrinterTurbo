import {
  Clapperboard,
  FolderKanban,
  History,
  Library,
  ListTodo,
  Mic,
  ScanSearch,
  ScrollText,
  Settings,
  TrendingUp,
  Users,
  type LucideIcon,
} from "lucide-react";

export type NavItem = {
  href: string;
  label: string;
  icon: LucideIcon;
  /** Shows a count of running and queued jobs. */
  badge?: "queue";
};

export const PRIMARY_NAV: NavItem[] = [
  { href: "/", label: "Tạo video", icon: Clapperboard },
  { href: "/projects", label: "Dự án", icon: FolderKanban },
  { href: "/scripts", label: "Kịch bản", icon: ScrollText },
  { href: "/characters", label: "Nhân vật", icon: Users },
  { href: "/voices", label: "Giọng nói", icon: Mic },
  { href: "/library", label: "Thư viện", icon: Library },
  { href: "/queue", label: "Hàng đợi", icon: ListTodo, badge: "queue" },
  { href: "/history", label: "Lịch sử", icon: History },
];

export const EXPLORE_NAV: NavItem[] = [
  { href: "/analysis", label: "Phân tích video mẫu", icon: ScanSearch },
  { href: "/trends", label: "Xu hướng", icon: TrendingUp },
];

export const SETTINGS_NAV: NavItem = { href: "/settings", label: "Cài đặt", icon: Settings };

export const CREATE_MODES: { href: string; label: string; hint: string }[] = [
  { href: "/create/local", label: "Studio Việt", hint: "B-roll trên máy" },
  { href: "/create/sources", label: "Nguồn và dịch vụ gốc", hint: "Video từ nguồn trực tuyến" },
  { href: "/create/creative", label: "Phim hoạt hình AI", hint: "Creative Engine" },
  { href: "/create/batch", label: "Nhiều video từ một chủ đề", hint: "Hàng loạt" },
  { href: "/create/sitcom", label: "Sitcom", hint: "Nhân vật và tình huống" },
  { href: "/create/product", label: "Quảng cáo từ ảnh", hint: "Sản phẩm" },
  { href: "/create/anime", label: "Anime", hint: "Phong cách hoạt hình" },
];

/** Title shown in the top bar for a path. Longest prefix wins. */
export function titleForPath(pathname: string): string {
  const all = [...PRIMARY_NAV, ...EXPLORE_NAV, SETTINGS_NAV, ...CREATE_MODES.map((m) => ({ href: m.href, label: m.label }))];
  const match = all
    .filter((item) => item.href === "/" ? pathname === "/" : pathname === item.href || pathname.startsWith(`${item.href}/`))
    .sort((a, b) => b.href.length - a.href.length)[0];
  if (pathname.startsWith("/projects/")) return "Dự án";
  return match?.label ?? "MoneyPrinter Studio";
}

/** Old Streamlit `?view=` values and the route each one moved to. */
export const LEGACY_VIEWS: Record<string, string> = {
  overview: "/",
  quick: "/create/local",
  product: "/create/product",
  advanced: "/create/sources",
  script: "/scripts",
  voice: "/voices",
  library: "/library",
  analysis: "/analysis",
  animation: "/create/anime",
  creative: "/create/creative",
  tasks: "/queue",
  settings: "/settings",
};
