import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("server-only", () => ({}));

import { isSafePath, proxy, rawPath, untrusted } from "./proxy";

function req(url: string, init: RequestInit & { headers?: Record<string, string> } = {}) {
  return new Request(url, init);
}

const base = "http://127.0.0.1:8517/api/v1/studio/jobs";

describe("proxy: who may call the API", () => {
  it("allows same-origin GET", () => {
    expect(untrusted(req(base, { headers: { host: "127.0.0.1:8517" } }))).toBeNull();
  });

  it("refuses a foreign Host (DNS rebinding)", () => {
    expect(untrusted(req(base, { headers: { host: "evil.example:8517" } }))).toBe("host");
  });

  it("refuses duplicate Host headers combined by the runtime", () => {
    expect(untrusted(req(base, { headers: { host: "127.0.0.1:8517, evil.example" } }))).toBe("host");
  });

  it("refuses a foreign Origin", () => {
    const r = req(base, { method: "POST", headers: { host: "127.0.0.1:8517", origin: "https://evil.example" } });
    expect(untrusted(r)).toBe("origin");
  });

  it("refuses Origin: null", () => {
    const r = req(base, { method: "POST", headers: { host: "127.0.0.1:8517", origin: "null" } });
    expect(untrusted(r)).toBe("origin");
  });

  it("refuses cross-site Sec-Fetch-Site", () => {
    const r = req(base, { method: "POST", headers: { host: "127.0.0.1:8517", "sec-fetch-site": "cross-site" } });
    expect(untrusted(r)).toBe("site");
  });

  it.each(["text/plain", "application/x-www-form-urlencoded", "multipart/form-data; boundary=x"])(
    "refuses a form-style POST (%s) without Origin or Sec-Fetch-Site",
    (type) => {
      const r = req(base, { method: "POST", headers: { host: "127.0.0.1:8517", "content-type": type } });
      expect(untrusted(r)).toBe("csrf");
    },
  );

  it("accepts a state-changing request that carries x-requested-with: studio", () => {
    const r = req(base, {
      method: "POST",
      headers: { host: "127.0.0.1:8517", "x-requested-with": "studio", "content-type": "text/plain" },
    });
    expect(untrusted(r)).toBeNull();
  });

  it("accepts same-origin POST with Origin", () => {
    const r = req(base, { method: "POST", headers: { host: "127.0.0.1:8517", origin: "http://127.0.0.1:8517" } });
    expect(untrusted(r)).toBeNull();
  });

  it("ignores X-Forwarded-Host: only Host decides", () => {
    const r = req(base, { headers: { host: "evil.example", "x-forwarded-host": "127.0.0.1:8517" } });
    expect(untrusted(r)).toBe("host");
  });
});

describe("proxy: path shape", () => {
  it("rejects encoded traversal and dot segments", () => {
    expect(isSafePath("/api/v1/%2e%2e/x")).toBe(false);
    expect(isSafePath("/api/v1/a/%2F/b")).toBe(false);
    expect(isSafePath("/api/v1/a/../b")).toBe(false);
    expect(isSafePath("/api/v1/a\\b")).toBe(false);
  });

  it("reads the raw path of an absolute-URI request", () => {
    expect(rawPath("http://127.0.0.1:8517/api/v1/x/%2e%2e/y?q=1")).toBe("/api/v1/x/%2e%2e/y");
    expect(isSafePath(rawPath("http://127.0.0.1:8517/api/v1/x/%2e%2e/y") ?? "")).toBe(false);
  });
});

describe("proxy: reply headers", () => {
  afterEach(() => vi.unstubAllGlobals());

  const reply = async (headers: Record<string, string>) => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("data: 1\n\n", { headers })));
    return proxy(req(base, { headers: { host: "127.0.0.1:8517" } }));
  };

  it("keeps a live event stream out of the gzip buffer of Next.js", async () => {
    const live = await reply({ "content-type": "text/event-stream; charset=utf-8", "cache-control": "no-cache" });
    expect(live.headers.get("cache-control")).toBe("no-cache, no-transform");
  });

  it("leaves the cache rules of every other answer alone", async () => {
    const plain = await reply({ "content-type": "application/json", "cache-control": "private, max-age=60" });
    expect(plain.headers.get("cache-control")).toBe("private, max-age=60");
  });
});
