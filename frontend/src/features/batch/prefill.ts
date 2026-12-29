/** What the home page hands over when several videos need ideas first: /create/batch with the form filled in. */
export type BatchPrefill = {
  topic?: string;
  count?: number;
  seconds?: number;
  ratio?: string;
  style?: string;
  engine?: string;
};

/** Home style name → batch engine (the batch engines are named after the way of making the video). */
const ENGINE_OF_STYLE: Record<string, string> = { local: "local", sitcom: "sitcom", stock: "classic", creative: "creative" };

export function batchEngineOf(style: string): string | undefined {
  return ENGINE_OF_STYLE[style];
}

export function batchPrefillHref(prefill: BatchPrefill): string {
  const params = new URLSearchParams();
  if (prefill.topic) params.set("topic", prefill.topic);
  if (prefill.count) params.set("count", String(prefill.count));
  if (prefill.seconds) params.set("seconds", String(prefill.seconds));
  if (prefill.ratio) params.set("ratio", prefill.ratio);
  if (prefill.style) params.set("style", prefill.style);
  if (prefill.engine) params.set("engine", prefill.engine);
  return `/create/batch?${params.toString()}`;
}

/** Reads the same keys from URL search params (strings); anything not recognised is dropped. */
export function prefillFromParams(raw: Record<string, string | string[] | undefined>): BatchPrefill {
  const one = (key: string) => (typeof raw[key] === "string" ? (raw[key] as string) : undefined);
  const num = (key: string) => {
    const value = Number(one(key));
    return Number.isInteger(value) && value > 0 ? value : undefined;
  };
  const engine = one("engine");
  return {
    topic: one("topic")?.slice(0, 300),
    count: num("count") !== undefined ? Math.min(10, num("count") as number) : undefined,
    seconds: num("seconds"),
    ratio: ["9:16", "16:9", "1:1"].includes(one("ratio") ?? "") ? one("ratio") : undefined,
    style: one("style")?.slice(0, 200),
    engine: ["creative", "local", "sitcom", "classic"].includes(engine ?? "") ? engine : undefined,
  };
}
