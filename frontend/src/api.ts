export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly code?: string) {
    super(message);
  }
}

export async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
  headers: Record<string, string> = {},
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetch("/api" + path, {
    method,
    headers: { "Content-Type": "application/json", ...headers },
    body: body === undefined ? undefined : JSON.stringify(body),
    ...(signal ? { signal } : {}),
  });
  if (!response.ok) {
    let message = `HTTP ${response.status}`;
    let code: string | undefined;
    try {
      const data = await response.json();
      message = data.message ?? message;
      code = data.code;
    } catch {}
    throw new ApiError(message, response.status, code);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export function observeGrantChanges(points: { runId: string; after: number }[], invalidate: () => void) {
  if (typeof EventSource === "undefined") return () => {};
  const streams = points.map(point => {
    const stream = new EventSource("/api/runs/" + encodeURIComponent(point.runId) + "/stream?after=" + point.after);
    stream.addEventListener("simulation", event => {
      try {
        const row = JSON.parse(event.data);
        if (row.runId === point.runId && row.sequence > point.after
            && ["WORLD_EXPANDED", "EXTERNAL_GRANT_REVOKED"].includes(row.eventType)) invalidate();
      } catch {}
    });
    return stream;
  });
  return () => streams.forEach(stream => stream.close());
}
