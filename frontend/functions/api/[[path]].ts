type PagesFunction<E> = (context: { request: Request; env: E }) => Promise<Response>;

interface Env {
  TIRS_API_ORIGIN?: string;
}

export const onRequest: PagesFunction<Env> = async ({ request, env }) => {
  const configuredOrigin = env.TIRS_API_ORIGIN?.trim();
  if (!configuredOrigin) {
    return Response.json(
      { detail: "The API origin is not configured for this deployment." },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }

  let apiOrigin: URL;
  try {
    apiOrigin = new URL(configuredOrigin);
  } catch {
    return Response.json(
      { detail: "The configured API origin is invalid." },
      { status: 500, headers: { "Cache-Control": "no-store" } },
    );
  }

  if (
    !["https:", "http:"].includes(apiOrigin.protocol) ||
    apiOrigin.username ||
    apiOrigin.password ||
    apiOrigin.pathname !== "/" ||
    apiOrigin.search ||
    apiOrigin.hash
  ) {
    return Response.json(
      { detail: "TIRS_API_ORIGIN must be an HTTP(S) origin without credentials or a path." },
      { status: 500, headers: { "Cache-Control": "no-store" } },
    );
  }

  const incomingUrl = new URL(request.url);
  // The public Pages API keeps its /api prefix, while FastAPI exposes
  // liveness/readiness at /health and /health/ready.
  const upstreamPath =
    incomingUrl.pathname === "/api/health"
      ? "/health"
      : incomingUrl.pathname === "/api/health/ready"
        ? "/health/ready"
        : incomingUrl.pathname;
  const upstreamUrl = new URL(
    upstreamPath + incomingUrl.search,
    apiOrigin.origin,
  );
  const headers = new Headers(request.headers);
  headers.delete("host");
  headers.set("X-Forwarded-Host", incomingUrl.host);
  headers.set("X-Forwarded-Proto", incomingUrl.protocol.slice(0, -1));

  const upstreamRequest = new Request(upstreamUrl, {
    method: request.method,
    headers,
    body: request.method === "GET" || request.method === "HEAD" ? undefined : request.body,
    redirect: "manual",
  });

  return fetch(upstreamRequest);
};
