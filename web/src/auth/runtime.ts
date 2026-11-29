export const appBase = import.meta.env.BASE_URL;
export const accountsEnabled = import.meta.env.VITE_ROAMSYNC_ACCOUNTS === "true";

export function publicPath(path: string) {
  return path.startsWith("/") && !path.startsWith("//") ? appBase + path.slice(1) : path;
}

let session: { csrf: string; abort: AbortController; onExpired: () => void } | undefined;

export function setRequestSession(csrf?: string, onExpired?: () => void) {
  session?.abort.abort();
  session = csrf && onExpired ? { csrf, abort: new AbortController(), onExpired } : undefined;
}

export async function apiFetch(path: string, init?: RequestInit) {
  const url = publicPath(path);
  if (!accountsEnabled) return fetch(url, init);
  const apiPrefix = publicPath("/api/v1/");
  if (!path.startsWith("/api/v1/") || path.includes("\\")
    || !new URL(url, window.location.origin).pathname.startsWith(apiPrefix)) throw Error("无法识别的 RoamSync 请求地址。");
  const activeSession = session;
  const auth = path.startsWith("/api/v1/auth/");
  const method = init?.method?.toUpperCase() ?? "GET";
  const headers = new Headers(init?.headers);
  if (activeSession && !["GET", "HEAD", "OPTIONS"].includes(method)) {
    headers.set("X-CSRF-Token", activeSession.csrf);
  }
  const signal = !auth && activeSession ? (init?.signal
    ? AbortSignal.any([init.signal, activeSession.abort.signal]) : activeSession.abort.signal) : init?.signal;
  const response = await fetch(url, { ...init, signal, headers, credentials: "same-origin", cache: "no-store", redirect: "error" });
  if ((!auth || path === "/api/v1/auth/clear-data") && activeSession && activeSession === session && response.status === 401) activeSession.onExpired();
  return response;
}

export function requestScope() { return session; }

// The shared-host test app keeps trip, map, conversation and intent state in memory.
// The controlled local build retains its existing storage behavior.
const memory = new Map<string, string>();
export function appStorage(area: "local" | "session") {
  if (!accountsEnabled) return area === "local" ? window.localStorage : window.sessionStorage;
  return {
    getItem: (key: string) => memory.get(key) ?? null,
    setItem: (key: string, value: string) => memory.set(key, value),
    removeItem: (key: string) => memory.delete(key),
  };
}

export function appStorageKeys(area: "local" | "session") {
  return accountsEnabled ? [...memory.keys()] : Object.keys(appStorage(area));
}

export function clearPrivateState() { memory.clear(); }
