/**
 * Cloudflare Pages Function: Edge proxy for /api/* -> BACKEND_API_URL.
 * Keeps browser requests same-origin (no CORS issues) while preserving
 * Authorization headers, Idempotency-Key headers, and multipart audio uploads.
 */
interface Env {
  BACKEND_API_URL?: string;
}

export const onRequest = async (context: { request: Request; env: Env }): Promise<Response> => {
  const { request, env } = context;
  const backendBase = (env.BACKEND_API_URL || "").replace(/\/$/, "");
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

  const headers = new Headers(request.headers);
  headers.delete("host");

  const init: RequestInit = {
    method: request.method,
    headers,
    redirect: "manual",
  };
  if (request.method !== "GET" && request.method !== "HEAD") {
    init.body = request.body;
  }

  const upstream = await fetch(targetUrl, init);
  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: upstream.headers,
  });
};
