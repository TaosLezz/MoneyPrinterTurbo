"use client";
import { useTheme } from "next-themes";
import { Button } from "@/components/ui";

/** Static label and no theme-dependent attributes, so server and client HTML match. */
export function ThemeToggle() {
  const { resolvedTheme, setTheme } = useTheme();
  const dark = resolvedTheme !== "light";
  return (
    <Button size="sm" variant="secondary" onClick={() => setTheme(dark ? "light" : "dark")}>
      Đổi giao diện
    </Button>
  );
}
