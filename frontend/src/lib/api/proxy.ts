import "server-only";
import { libMessages } from "../messages";

/**
 * Same-origin door to the Python backend. The browser only ever talks to this
 * server; the backend address and the shared launch token stay on the server.
 */

const LOOPBACK = ["127.0.0.1", "localhost", "[::1]"];

// Meaningful for one connection only, or recomputed by the next hop.
const HOP_BY_HOP = [
  "connection",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "te",
  "trailer",
  "transfer-encoding",
  "upgrade",
  "expect",
];

function backend() {
  return (process.env.MPT_API_URL ?? "http://127.0.0.1:8518").replace(/\/+$/, "");
}

/** `example.com:8517` → `example.com`, `[::1]:8517` → `[::1]`, `[::1]` → `[::1]`. */
export function hostname(authority: string) {
  const value = authority.trim().toLowerCase();
  if (value.startsWith("[")) {
    const end = value.indexOf("]");
    return end === -1 ? value : value.slice(0, end + 1);
  }
  const colons = value.split(":").length - 1;
  // A bare IPv6 literal has several colons and no port.
  if (colons > 1) return value;
  return value.replace(/:\d*$/, "");
}

function allowedHosts() {
  const extra = (process.env.MPT_ALLOWED_HOSTS ?? "").split(",");
  return new Set([...LOOPBACK, ...extra.map((h) => hostname(h.trim())).filter(Boolean)]);
}

function refuse(status: number, code: string, message: string) {
  return Response.json({ status, message, data: { code } }, { status });
}

/** Stops DNS rebinding (foreign Host) and requests that other websites send. */
export function untrusted(request: Request): string | null {
  const host = request.headers.get("host") ?? "";
  if (!allowedHosts().has(hostname(host))) return "host";
  const site = request.headers.get("sec-fetch-site");
  if (site && site !== "same-origin" && site !== "none") return "site";
  const origin = request.headers.get("origin");
  // Browsers always send Origin or Sec-Fetch-Site on a state-changing request. When both are
  // missing, the request was built by hand: it must carry a header that a plain HTML form or
  // a cross-site fetch cannot send without a CORS preflight.
  const changes = !["GET", "HEAD"].includes(request.method.toUpperCase());
  if (changes && !origin && !site && request.headers.get("x-requested-with") !== "studio") {
    return "csrf";
  }
  if (origin && origin !== "null") {
    try {
      if (new URL(origin).host.toLowerCase() !== host.toLowerCase()) return "origin";
    } catch {
      return "origin";
    }
  } else if (origin === "null") {
    return "origin";
  }
  return null;
}

/**
 * Refuses paths that could reach something other than the API: dot segments
 * (raw or percent-encoded), encoded slashes or backslashes, empty segments
 * (`//`) and control characters. Browsers normalise most of these before they
 * are sent, so a request that still carries one was built by hand.
 */
/** The path exactly as sent, without query, or null when the URL has no path. */
export function rawPath(url: string): string | null {
  const match = /^[a-z][a-z0-9+.-]*:\/\/[^/?#]*([^?#]*)/i.exec(url);
  return match ? match[1] : null;
}

export function isSafePath(pathname: string): boolean {
  if (/[\u0000-\u001f\u007f\\]/.test(pathname)) return false;
  if (/%(2e|2f|5c|00|0a|0d)/i.test(pathname)) return false;
  if (pathname.includes("//")) return false;
  return !pathname.split("/").some((segment) => segment === "." || segment === "..");
}

export async function proxy(request: Request): Promise<Response> {
  if (untrusted(request)) {
    return refuse(403, "untrusted_origin", libMessages.vi.untrustedOrigin);
  }
  const { pathname, search } = new URL(request.url);
  // WHATWG URL already resolves `..` and `%2e%2e`, so the check reads the raw path.
  const raw = rawPath(request.url);
  if (!pathname.startsWith("/api/v1/") || !raw || !isSafePath(raw)) {
    return refuse(404, "not_found", libMessages.vi.noAddress);
  }

  const headers = new Headers(request.headers);
  const STRIPPED = [
    ...HOP_BY_HOP,
    "host", "origin", "referer", "cookie", "content-length",
    "forwarded", "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "x-real-ip",
  ];
  for (const name of STRIPPED) {
    headers.delete(name);
  }
  // Media is already compressed, and a re-encoded body would break ranges.
  headers.set("accept-encoding", "identity");
  headers.delete("x-studio-token");
  if (process.env.MPT_STUDIO_TOKEN) headers.set("x-studio-token", process.env.MPT_STUDIO_TOKEN);

  const hasBody = request.method !== "GET" && request.method !== "HEAD" && request.body;
  let upstream: Response;
  try {
    upstream = await fetch(backend() + pathname + search, {
      method: request.method,
      headers,
      body: hasBody ? request.body : undefined,
      // Uploads are streamed, never held in memory.
      ...(hasBody ? { duplex: "half" } : {}),
      redirect: "manual",
      cache: "no-store",
      signal: request.signal,
    } as RequestInit);
  } catch (error) {
    if (request.signal.aborted) return new Response(null, { status: 499 });
    const timeout = (error as { cause?: { code?: string } })?.cause?.code?.includes("TIMEOUT");
    return timeout
      ? refuse(504, "backend_timeout", libMessages.vi.backendTimeout)
      : refuse(503, "backend_offline", libMessages.vi.backendOffline);
  }

  const reply = new Headers(upstream.headers);
  for (const name of [...HOP_BY_HOP, "content-encoding", "server"]) reply.delete(name);
  // Next.js would gzip a live event stream and hold the events back until a block is full.
  if (reply.get("content-type")?.startsWith("text/event-stream")) reply.set("cache-control", "no-cache, no-transform");
  return new Response(request.method === "HEAD" ? null : upstream.body, {
    status: upstream.status,
    headers: reply,
  });
}
