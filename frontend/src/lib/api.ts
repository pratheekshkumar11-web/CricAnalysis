export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/+$/, "") || "http://localhost:8000";

export class ApiClientError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code = "API_ERROR") {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
  }
}

async function parseErrorResponse(response: Response): Promise<never> {
  let message = `Request failed with status ${response.status}`;
  let code = `HTTP_${response.status}`;
  try {
    const errBody = await response.json();
    if (errBody?.error?.message) {
      message = errBody.error.message;
      code = errBody.error.code || code;
    }
  } catch {
    // Fallback to HTTP status message when error body is not JSON.
  }
  throw new ApiClientError(message, response.status, code);
}

export const AUTH_STORAGE_KEY = "cric_auth_session";

function readStoredAuthHeaders(): Record<string, string> {
  if (typeof window === "undefined") {
    return {};
  }
  try {
    const raw = window.sessionStorage.getItem(AUTH_STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as { access_token?: string; csrf_token?: string };
    const headers: Record<string, string> = {};
    if (parsed.access_token) {
      headers.Authorization = `Bearer ${parsed.access_token}`;
    }
    if (parsed.csrf_token) {
      headers["X-CSRF-Token"] = parsed.csrf_token;
    }
    return headers;
  } catch {
    return {};
  }
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`;
  const response = await fetch(url, {
    credentials: "include",
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...readStoredAuthHeaders(),
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });

  if (!response.ok) {
    await parseErrorResponse(response);
  }

  return (await response.json()) as T;
}

export async function apiUpload<T>(
  path: string,
  formData: FormData,
  headers?: HeadersInit
): Promise<T> {
  const url = `${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`;
  const response = await fetch(url, {
    method: "POST",
    credentials: "include",
    headers: {
      ...readStoredAuthHeaders(),
      ...(headers ?? {}),
    },
    body: formData,
    cache: "no-store",
  });

  if (!response.ok) {
    await parseErrorResponse(response);
  }

  return (await response.json()) as T;
}
