import { describe, expect, it } from "vitest";

import { hostname, isSafePath, rawPath, untrusted } from "@/lib/api/proxy";

const req = (url: string, headers: Record<string, string> = {}) =>
  new Request(url, { headers: { host: new URL(url).host, ...headers } });

describe("untrusted", () => {
  it("allows the loopback host", () => {
    expect(untrusted(req("http://127.0.0.1:8517/api/v1/x"))).toBeNull();
    expect(untrusted(req("http://localhost:8517/api/v1/x"))).toBeNull();
  });

  it("refuses a foreign Host (DNS rebinding)", () => {
    expect(untrusted(req("http://evil.example:8517/api/v1/x"))).toBe("host");
  });

  it("refuses cross-site requests by Sec-Fetch-Site", () => {
    expect(untrusted(req("http://127.0.0.1:8517/api/v1/x", { "sec-fetch-site": "cross-site" }))).toBe("site");
    expect(untrusted(req("http://127.0.0.1:8517/api/v1/x", { "sec-fetch-site": "same-site" }))).toBe("site");
  });

  it("accepts same-origin and direct navigation", () => {
    expect(untrusted(req("http://127.0.0.1:8517/api/v1/x", { "sec-fetch-site": "same-origin" }))).toBeNull();
    expect(untrusted(req("http://127.0.0.1:8517/api/v1/x", { "sec-fetch-site": "none" }))).toBeNull();
  });

  it("refuses a foreign Origin and the literal null origin", () => {
    expect(untrusted(req("http://127.0.0.1:8517/api/v1/x", { origin: "https://evil.example" }))).toBe("origin");
    expect(untrusted(req("http://127.0.0.1:8517/api/v1/x", { origin: "null" }))).toBe("origin");
    expect(untrusted(req("http://127.0.0.1:8517/api/v1/x", { origin: "http://127.0.0.1:8517" }))).toBeNull();
  });

  it("refuses a Host with a foreign name that only looks like loopback", () => {
    expect(untrusted(req("http://127.0.0.1.evil.example:8517/api/v1/x"))).toBe("host");
  });
});

describe("hostname", () => {
  it("strips ports and keeps IPv6 brackets", () => {
    expect(hostname("Example.COM:8517")).toBe("example.com");
    expect(hostname("[::1]:8517")).toBe("[::1]");
    expect(hostname("[::1]")).toBe("[::1]");
    expect(hostname("::1")).toBe("::1");
    expect(hostname("localhost")).toBe("localhost");
  });
});

describe("path safety", () => {
  it("reads the raw path before URL normalisation", () => {
    expect(rawPath("http://127.0.0.1:8517/api/v1/a/%2e%2e/b?x=1")).toBe("/api/v1/a/%2e%2e/b");
    expect(rawPath("http://[::1]:8517/api/v1/a")).toBe("/api/v1/a");
  });

  it("refuses dot segments, raw and encoded", () => {
    expect(isSafePath("/api/v1/../secret")).toBe(false);
    expect(isSafePath("/api/v1/%2e%2e/secret")).toBe(false);
    expect(isSafePath("/api/v1/./x")).toBe(false);
  });

  it("refuses encoded slashes, backslashes, empty segments and control characters", () => {
    expect(isSafePath("/api/v1/a%2Fb")).toBe(false);
    expect(isSafePath("/api/v1/a%5Cb")).toBe(false);
    expect(isSafePath("/api/v1/a\\b")).toBe(false);
    expect(isSafePath("/api/v1//x")).toBe(false);
    expect(isSafePath("/api/v1/a%0ab")).toBe(false);
  });

  it("accepts ordinary API paths, including dots inside names", () => {
    expect(isSafePath("/api/v1/studio/jobs/job.1/cancel")).toBe(true);
    expect(isSafePath("/api/v1/studio/media/file.mp4")).toBe(true);
    expect(isSafePath("/api/v1/studio/voices")).toBe(true);
  });
});
