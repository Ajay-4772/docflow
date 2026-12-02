const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

function getCsrfToken(): string | null {
  if (typeof window === "undefined") return null;
  const stored = window.sessionStorage.getItem("docflow_csrf");
  if (stored) return stored;
  const match = document.cookie
    .split("; ")
    .find((row) => row.startsWith("docflow_csrf="));
  return match ? decodeURIComponent(match.split("=")[1] ?? "") : null;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  const method = (options.method ?? "GET").toUpperCase();
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const csrf = getCsrfToken();
    if (csrf) {
      headers.set("X-CSRF-Token", csrf);
    }
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
    credentials: "include",
    cache: "no-store",
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const err = (await res.json()) as { detail?: string };
      if (err.detail) detail = err.detail;
    } catch {
      // ignore non-JSON error bodies
    }
    throw new Error(detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  const data = (await res.json()) as T;
  if (
    typeof window !== "undefined" &&
    data &&
    typeof data === "object" &&
    "csrf_token" in data &&
    typeof (data as { csrf_token?: unknown }).csrf_token === "string"
  ) {
    window.sessionStorage.setItem(
      "docflow_csrf",
      (data as { csrf_token: string }).csrf_token,
    );
  }
  return data;
}
