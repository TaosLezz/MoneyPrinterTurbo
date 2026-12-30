import { useId, type ComponentProps } from "react";
import { Input } from "@/components/ui";
import { useT } from "@/i18n";
import { messages } from "./messages";

// Match the server's whitespace cleanup and Unicode character count.
export function checkIdea(engine: string, value: string) {
  const limit = engine === "sitcom" ? 80 : engine === "local" ? 200 : 300;
  const text = value.trim().replace(/\s+/g, " ");
  const count = Array.from(text).length;
  return { text, count, limit, invalid: !count || count > limit };
}

export function IdeaInput({ engine, value, duplicate, optional, ...props }: ComponentProps<typeof Input> & {
  engine: string;
  value: string;
  duplicate?: number;
  optional?: boolean;
}) {
  const t = useT(messages);
  const id = useId();
  const { count, limit, invalid } = checkIdea(engine, value);
  const issue = !count ? (optional ? "" : t("ideaEmpty")) : invalid ? t("ideaLong", { n: limit })
    : duplicate ? t("ideaSame", { n: duplicate }) : "";
  return (
    <div className="min-w-0 basis-full sm:flex-1">
      <Input {...props} value={value} invalid={Boolean(issue)} aria-describedby={id} />
      <div id={id} className="mt-1 flex justify-between gap-2 text-xs text-muted-foreground">
        <span className="text-warning">{issue}</span>
        <span className="font-mono">{count}/{limit}</span>
      </div>
    </div>
  );
}
