/**
 * Cloudflare Worker — Single Public URL entry point for DukaanOS.
 * - Routes /api/* to the Render FastAPI backend (BACKEND_API_URL), preserving
 *   Authorization, Cookies, Idempotency-Key, and multipart audio uploads.
 * - Serves the built React SPA from ./frontend/dist via Workers Static Assets.
 */
interface Env {
  BACKEND_API_URL?: string;
  ASSETS: { fetch: (req: Request) => Promise<Response> };
}

const HOP_BY_HOP = new Set([
  "host",
  "connection",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "te",
  "trailer",
  "transfer-encoding",
  "upgrade",
]);

function withSecurityHeaders(res: Response): Response {
  const headers = new Headers(res.headers);
  headers.set("X-Content-Type-Options", "nosniff");
  headers.set("X-Frame-Options", "DENY");
  headers.set("Referrer-Policy", "strict-origin-when-cross-origin");
  headers.set("Permissions-Policy", "microphone=(self), camera=(), geolocation=()");
  return new Response(res.body, {
    status: res.status,
    statusText: res.statusText,
    headers,
  });
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const incomingUrl = new URL(request.url);

    if (!incomingUrl.pathname.startsWith("/api/")) {
      return withSecurityHeaders(await env.ASSETS.fetch(request));
    }

    const backendBase = (env.BACKEND_API_URL || "").trim().replace(/\/$/, "");
    if (!backendBase) {
      return withSecurityHeaders(
        new Response(
          JSON.stringify({
            detail: "BACKEND_API_URL is not configured in Cloudflare Worker Variables & Secrets.",
          }),
          { status: 503, headers: { "Content-Type": "application/json" } }
        )
      );
    }

    const targetUrl = `${backendBase}${incomingUrl.pathname}${incomingUrl.search}`;
    const reqHeaders = new Headers();
    request.headers.forEach((value, key) => {
      if (!HOP_BY_HOP.has(key.toLowerCase())) {
        reqHeaders.set(key, value);
      }
    });
    reqHeaders.set("x-forwarded-host", incomingUrl.host);
    reqHeaders.set("x-forwarded-proto", incomingUrl.protocol.replace(":", ""));

    const init: RequestInit = {
      method: request.method,
      headers: reqHeaders,
      redirect: "manual",
    };
    if (request.method !== "GET" && request.method !== "HEAD") {
      init.body = request.body;
    }

    let upstream: Response;
    try {
      upstream = await fetch(targetUrl, init);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Upstream unreachable";
      return withSecurityHeaders(
        new Response(
          JSON.stringify({
            detail: `Could not reach DukaanOS backend (${msg}). If hosted on Render free tier, wait a few seconds and retry.`,
          }),
          { status: 502, headers: { "Content-Type": "application/json" } }
        )
      );
    }

    const resHeaders = new Headers();
    upstream.headers.forEach((value, key) => {
      if (!HOP_BY_HOP.has(key.toLowerCase())) {
        resHeaders.append(key, value);
      }
    });

    return withSecurityHeaders(
      new Response(upstream.body, {
        status: upstream.status,
        statusText: upstream.statusText,
        headers: resHeaders,
      })
    );
  },
};
