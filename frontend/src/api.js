// The only place that talks to the server.

export class ApiError extends Error {
  constructor(status, code, message) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

const csrfToken = () => document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1];

async function request(method, path, body, extraHeaders) {
  const headers = { ...extraHeaders };
  if (method !== "GET") {
    if (!csrfToken()) await fetch("/api/v1/auth/csrf");
    headers["X-CSRFToken"] = csrfToken();
  }
  if (body !== undefined) headers["Content-Type"] = "application/json";

  let response;
  try {
    response = await fetch(`/api/v1${path}`, { method, headers, body: body && JSON.stringify(body) });
  } catch {
    throw new ApiError(0, "network", "Can't reach the server. Is it running?");
  }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(response.status, data?.code, data?.message ?? `Request failed (${response.status}).`);
  }
  return data;
}

const NO_ANSWER = [0, 502, 503, 504];
const RETRY_DELAYS_MS = [500, 1500];

/** POST that is safe to repeat. If no answer arrives, try again: the server runs the action only once per key. */
async function postOnce(path, body) {
  // Not crypto.randomUUID(): browsers only offer it over HTTPS or on localhost.
  const key = Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
  for (let attempt = 0; ; attempt += 1) {
    try {
      return await request("POST", path, body, { "Idempotency-Key": key });
    } catch (e) {
      if (!NO_ANSWER.includes(e.status) || attempt >= RETRY_DELAYS_MS.length) throw e;
      await new Promise((resolve) => setTimeout(resolve, RETRY_DELAYS_MS[attempt]));
    }
  }
}

export const api = {
  get: (path) => request("GET", path),
  post: (path, body) => request("POST", path, body),
  postOnce,
  del: (path) => request("DELETE", path),
};
