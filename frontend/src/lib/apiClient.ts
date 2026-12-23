export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function parseDetail(body: unknown): string | null {
  if (typeof body !== "object" || body === null || !("detail" in body)) {
    return null;
  }

  const detail = body.detail;
  if (typeof detail === "string") {
    return detail;
  }

  if (Array.isArray(detail)) {
    const items: unknown[] = detail;
    const messages: string[] = [];
    for (const item of items) {
      if (typeof item !== "object" || item === null) {
        continue;
      }
      const message: unknown = "msg" in item ? item.msg : null;
      if (typeof message !== "string") {
        continue;
      }
      const rawLocation: unknown = "loc" in item ? item.loc : null;
      const location = Array.isArray(rawLocation)
        ? rawLocation
            .filter((part: unknown): part is string => typeof part === "string")
            .join(".")
        : "";
      messages.push(location.length > 0 ? `${location}: ${message}` : message);
    }
    return messages.length > 0 ? messages.join("; ") : null;
  }

  return null;
}

async function send(path: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(path, {
      credentials: "same-origin",
      ...init,
    });
  } catch {
    throw new ApiError(0, "Cannot reach the Kumido API");
  }
}

async function ensureOk(response: Response): Promise<void> {
  if (response.ok) {
    return;
  }

  const body: unknown = await response.json().catch(() => null);
  const detail = parseDetail(body);
  throw new ApiError(response.status, detail ?? `Request failed with status ${response.status}`);
}

const jsonHeaders = { "Content-Type": "application/json" } as const;

export const api = {
  async get<T>(path: string): Promise<T> {
    const response = await send(path, { method: "GET" });
    await ensureOk(response);
    const data: unknown = await response.json();
    return data as T;
  },

  async post<T>(path: string, body?: unknown): Promise<T> {
    const init: RequestInit = { method: "POST" };
    if (body !== undefined) {
      init.headers = jsonHeaders;
      init.body = JSON.stringify(body);
    }
    const response = await send(path, init);
    await ensureOk(response);
    const data: unknown = await response.json();
    return data as T;
  },

  async postNoContent(path: string): Promise<void> {
    const response = await send(path, {
      method: "POST",
      headers: jsonHeaders,
    });
    await ensureOk(response);
  },

  async patch<T>(path: string, body: unknown): Promise<T> {
    const response = await send(path, {
      method: "PATCH",
      headers: jsonHeaders,
      body: JSON.stringify(body),
    });
    await ensureOk(response);
    const data: unknown = await response.json();
    return data as T;
  },
};

export function errorMessage(error: unknown): string {
  if (error instanceof Error && error.message.length > 0) {
    return error.message;
  }
  return "Request failed";
}
