export type ApiErrorPayload = {
  detail?: string | { msg?: string; loc?: (string | number)[] }[];
};

export class ApiError extends Error {
  readonly status: number;
  readonly payload: unknown;

  constructor(status: number, message: string, payload?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.payload = payload;
  }
}

export const SESSION_EXPIRED_EVENT = "pinkant:session-expired";

type ApiRequestOptions = Omit<RequestInit, "body"> & {
  body?: unknown;
  token?: string | null;
};

function errorMessage(status: number, payload: unknown): string {
  if (status >= 500) return "PinkAnt is having trouble right now. Please try again.";

  const fallback: Record<number, string> = {
    401: "Your session may have expired. Please sign in again.",
    403: "You do not have permission to do that.",
    404: "The requested item could not be found.",
    409: "This action conflicts with the latest information. Review and try again.",
    422: "Please check the information and try again.",
    429: "Too many attempts. Please wait a little before trying again.",
  };

  if (payload && typeof payload === "object" && "detail" in payload) {
    const detail = (payload as ApiErrorPayload).detail;
    if (typeof detail === "string" && detail.trim()) return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      return detail
        .map((issue) => {
          const field = issue.loc?.filter((part) => part !== "body").join(".");
          return field ? `${field}: ${issue.msg ?? "Invalid value."}` : issue.msg;
        })
        .filter((message): message is string => Boolean(message))
        .join(" ");
    }
  }

  return fallback[status] ?? "The request could not be completed. Please try again.";
}

async function readPayload(response: Response): Promise<unknown> {
  if (response.status === 204) return undefined;
  const contentType = response.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) return undefined;
  try {
    return await response.json();
  } catch {
    return undefined;
  }
}

export async function apiRequest<T>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  const baseUrl = import.meta.env.VITE_API_BASE_URL?.replace(/\/+$/, "");
  if (!baseUrl) {
    throw new ApiError(0, "The API base URL is not configured for this frontend.");
  }
  if (!path.startsWith("/")) {
    throw new ApiError(0, "API paths must start with a slash.");
  }

  const headers = new Headers(options.headers);
  headers.set("Accept", "application/json");
  if (options.body !== undefined) headers.set("Content-Type", "application/json");
  if (options.token) headers.set("Authorization", `Bearer ${options.token}`);
  else headers.delete("Authorization");

  const { body, token: _token, ...requestInit } = options;
  let response: Response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      ...requestInit,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      credentials: "omit",
    });
  } catch {
    throw new ApiError(0, "PinkAnt could not reach the API. Check your connection and try again.");
  }

  const payload = await readPayload(response);
  if (!response.ok) {
    if (response.status === 401 && typeof window !== "undefined") {
      window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
    }
    throw new ApiError(response.status, errorMessage(response.status, payload), payload);
  }
  return payload as T;
}
