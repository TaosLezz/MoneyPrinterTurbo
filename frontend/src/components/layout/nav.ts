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

import { pick, type Locale } from "@/i18n";

export type NavLabel = { label: string; en: string };

export type NavItem = NavLabel & {
  href: string;
  icon: LucideIcon;
  /** Shows a count of running and queued jobs. */
  badge?: "queue";
};

export const PRIMARY_NAV: NavItem[] = [
  { href: "/", label: "Tạo video", en: "Create", icon: Clapperboard },
  { href: "/projects", label: "Dự án", en: "Projects", icon: FolderKanban },
  { href: "/scripts", label: "Kịch bản", en: "Scripts", icon: ScrollText },
  { href: "/characters", label: "Nhân vật", en: "Characters", icon: Users },
  { href: "/voices", label: "Giọng nói", en: "Voices", icon: Mic },
  { href: "/library", label: "Thư viện", en: "Library", icon: Library },
  { href: "/queue", label: "Hàng đợi", en: "Queue", icon: ListTodo, badge: "queue" },
  { href: "/history", label: "Lịch sử", en: "History", icon: History },
];

export const EXPLORE_NAV: NavItem[] = [
  { href: "/analysis", label: "Phân tích video mẫu", en: "Analyse a sample video", icon: ScanSearch },
  { href: "/trends", label: "Xu hướng", en: "Trends", icon: TrendingUp },
];

export const SETTINGS_NAV: NavItem = { href: "/settings", label: "Cài đặt", en: "Settings", icon: Settings };

export const CREATE_MODES: (NavLabel & { href: string; hint: string; hintEn: string })[] = [
  { href: "/create/local", label: "Studio Việt", en: "Vietnamese studio", hint: "Giọng Việt, cảnh từ thư viện trên máy", hintEn: "Vietnamese voice, footage from your library" },
  { href: "/create/sources", label: "Video từ nhiều nguồn", en: "Video from many sources", hint: "Kho video, dịch vụ AI, tệp của bạn", hintEn: "Stock footage, AI services, your files" },
  { href: "/create/creative", label: "Phim hoạt hình AI", en: "AI animated film", hint: "Viết kịch bản và dựng phim ngắn", hintEn: "Writes the script and builds a short film" },
  { href: "/create/batch", label: "Một chủ đề, nhiều video", en: "One topic, several videos", hint: "Nhiều ý tưởng, làm lần lượt", hintEn: "Several ideas, one after another" },
  { href: "/create/sitcom", label: "Hoạt hình ba nhân vật", en: "Three-character cartoon", hint: "Tình huống hài, mỗi người một giọng", hintEn: "Sitcom scenes, one voice each" },
  { href: "/create/product", label: "Quảng cáo từ ảnh", en: "Ad from pictures", hint: "Ảnh sản phẩm thành video ngắn", hintEn: "Product pictures become a short video" },
  { href: "/create/anime", label: "Anime", en: "Anime", hint: "Phim ngắn phong cách anime", hintEn: "Short film in anime style" },
];

export function navLabel(item: NavLabel, locale: Locale): string {
  return pick(item.label, item.en, locale);
}

/** Title shown in the top bar for a path. Longest prefix wins. */
export function titleForPath(pathname: string, locale: Locale = "vi"): string {
  const all: (NavLabel & { href: string })[] = [...PRIMARY_NAV, ...EXPLORE_NAV, SETTINGS_NAV, ...CREATE_MODES];
  const match = all
    .filter((item) => (item.href === "/" ? pathname === "/" : pathname === item.href || pathname.startsWith(`${item.href}/`)))
    .sort((a, b) => b.href.length - a.href.length)[0];
  return match ? navLabel(match, locale) : "MoneyPrinter Studio";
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
