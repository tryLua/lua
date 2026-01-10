export const loader = async ({ request }: { request: Request }) => {
  const engineUrl = process.env.LUA_ENGINE_URL || "http://localhost:8000";
  const url = new URL(request.url);

  const cookie = request.headers.get("cookie") || "";
  const authorization = request.headers.get("authorization") || "";

  const upstream = await fetch(`${engineUrl}${url.pathname}${url.search}`, {
    method: "GET",
    headers: {
      ...(cookie ? { cookie } : {}),
      ...(authorization ? { authorization } : {}),
    },
  });

  return new Response(upstream.body, {
    status: upstream.status,
    headers: {
      "Content-Type":
        upstream.headers.get("Content-Type") || "application/json",
    },
  });
};

export const action = async ({ request }: { request: Request }) => {
  const engineUrl = process.env.LUA_ENGINE_URL || "http://localhost:8000";
  const url = new URL(request.url);

  const cookie = request.headers.get("cookie") || "";
  const authorization = request.headers.get("authorization") || "";
  const contentType = request.headers.get("content-type") || "application/json";

  const bodyText = await request.text();

  const upstream = await fetch(`${engineUrl}${url.pathname}${url.search}`, {
    method: request.method,
    headers: {
      "Content-Type": contentType,
      ...(cookie ? { cookie } : {}),
      ...(authorization ? { authorization } : {}),
    },
    body: bodyText || undefined,
  });

  return new Response(upstream.body, {
    status: upstream.status,
    headers: {
      "Content-Type":
        upstream.headers.get("Content-Type") || "application/json",
    },
  });
};
