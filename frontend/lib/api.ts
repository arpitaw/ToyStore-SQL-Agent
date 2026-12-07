const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
     credentials: "include",
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    cache: "no-store",
  });

  if (!res.ok) {
  if (res.status === 401 && typeof window !== "undefined"
      && !window.location.pathname.startsWith("/admin/login")) {
    window.location.href = "/admin/login";
  }
  const text = await res.text();
  throw new Error(`${res.status}: ${text}`);
}


  // 204 No Content (used by DELETE) has no body, so don't parse it.
  if (res.status === 204) {
    return undefined as T;
  }

  // Read as text first so an empty body doesn't throw "Unexpected end of JSON input".
  const text = await res.text();
  if (!text) {
    return undefined as T;
  }

  return JSON.parse(text) as T;
}
