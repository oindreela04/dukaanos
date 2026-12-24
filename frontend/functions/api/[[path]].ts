/**
 * Cloudflare Pages Function — Single-Origin Reverse Proxy for /api/* -> Render FastAPI Backend.
 *
 * Preserves:
 * - Authorization (Bearer tokens) & Cookie / Set-Cookie headers
 * - Idempotency-Key and custom headers
 * - Multipart/form-data binary audio uploads (/api/voice/transcribe, /api/v1/voice/turn)
 * - Query strings, HTTP methods, and upstream status codes
 */
interface Env {
  BACKEND_API_URL?: string;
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

export const onRequest = async (context: { request: Request; env: Env }): Promise<Response> => {
  const { request, env } = context;
  const backendBase = (env.BACKEND_API_URL || "").trim().replace(/\/$/, "");

  if (!backendBase) {
    return new Response(
      JSON.stringify({
        detail: "BACKEND_API_URL is not configured in Cloudflare Pages environment variables.",
      }),
      { status: 503, headers: { "Content-Type": "application/json" } }
    );
  }

  const incomingUrl = new URL(request.url);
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
    return new Response(
      JSON.stringify({
        detail: `Could not reach DukaanOS backend (${msg}). If hosted on Render free tier, wait a few seconds and retry.`,
      }),
      { status: 502, headers: { "Content-Type": "application/json" } }
    );
  }

  const resHeaders = new Headers();
  upstream.headers.forEach((value, key) => {
    if (!HOP_BY_HOP.has(key.toLowerCase())) {
      resHeaders.append(key, value);
    }
  });

  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: resHeaders,
  });
};
