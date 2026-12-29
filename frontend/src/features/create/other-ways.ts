import { Clapperboard, Film, Images, Layers, MonitorPlay, Sparkles, Users, type LucideIcon } from "lucide-react";

/**
 * The special creators. `style` links a row to its readiness in /create/options;
 * `null` means the creator is not in the start path yet and says so.
 */
export const OTHER_WAYS: { href: string; label: string; line: string; style: string | null; icon: LucideIcon }[] = [
  { href: "/create/local", label: "Studio Việt", line: "Giọng tiếng Việt, cảnh lấy từ thư viện trên máy.", style: "local", icon: Clapperboard },
  { href: "/create/sources", label: "Nguồn và dịch vụ gốc", line: "Tư liệu và dịch vụ bạn đã cấu hình.", style: "stock", icon: Layers },
  { href: "/create/creative", label: "Phim hoạt hình AI", line: "Kịch bản và phim hoạt hình ngắn từ một chủ đề.", style: "creative", icon: Film },
  { href: "/create/batch", label: "Một chủ đề, nhiều video", line: "Nhiều phiên bản của cùng một chủ đề.", style: null, icon: Images },
  { href: "/create/sitcom", label: "Hoạt hình ba nhân vật", line: "Tình huống sitcom với ba nhân vật cố định.", style: "sitcom", icon: Users },
  { href: "/create/product", label: "Quảng cáo từ ảnh", line: "Quảng cáo ngắn từ ảnh sản phẩm.", style: null, icon: MonitorPlay },
  { href: "/create/anime", label: "Anime", line: "Video theo phong cách hoạt hình anime.", style: null, icon: Sparkles },
];
