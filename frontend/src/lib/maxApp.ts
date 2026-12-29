const MAX_WEBAPP_HASH_RE = /(?:^|[&#])(?:WebAppData|WebAppPlatform|WebAppVersion)=/i;
const MAX_INIT_DATA_KEY = "glosix-max-init-data";

const MAX_WEBAPP_WAIT_MS = 5000;
const MAX_WEBAPP_POLL_MS = 50;

/** MAX passes init data in the location hash; fragment is not sent to the server. */
export function hasMaxWebAppHashInUrl(urlLike?: string | URL): boolean {
  if (typeof urlLike === "string") return MAX_WEBAPP_HASH_RE.test(urlLike);
  if (urlLike instanceof URL) {
    const hash = urlLike.hash ?? "";
    const search = urlLike.search ?? "";
    return MAX_WEBAPP_HASH_RE.test(`${search}${hash}`);
  }
  if (typeof window === "undefined") return false;
  return MAX_WEBAPP_HASH_RE.test(`${window.location.search}${window.location.hash}`);
}

function readCachedMaxInitData(): string {
  try {
    const fromSession =
      typeof sessionStorage !== "undefined"
        ? sessionStorage.getItem(MAX_INIT_DATA_KEY)?.trim() ?? ""
        : "";
    if (fromSession) return fromSession;
    return typeof localStorage !== "undefined"
      ? localStorage.getItem(MAX_INIT_DATA_KEY)?.trim() ?? ""
      : "";
  } catch {
    return "";
  }
}

function rememberMaxInitData(value: string): void {
  const data = value.trim();
  if (!data) return;
  try {
    sessionStorage?.setItem(MAX_INIT_DATA_KEY, data);
  } catch {
    /* ignore */
  }
  try {
    localStorage?.setItem(MAX_INIT_DATA_KEY, data);
  } catch {
    /* ignore */
  }
}

function parseMaxInitDataFromHash(): string {
  if (typeof window === "undefined") return "";
  const hash = window.location.hash ?? "";
  if (!hash || !hasMaxWebAppHashInUrl(hash)) return "";
  const body = hash.startsWith("#") ? hash.slice(1) : hash;
  try {
    return new URLSearchParams(body).get("WebAppData")?.trim() ?? "";
  } catch {
    return "";
  }
}

/** Persist initData from bridge or URL before the hash is stripped on reload. */
export function captureMaxInitDataFromUrl(): void {
  const fromBridge = window.WebApp?.initData?.trim() ?? "";
  const fromHash = parseMaxInitDataFromHash();
  const data = fromBridge || fromHash || readCachedMaxInitData();
  if (data) rememberMaxInitData(data);
}

/** Wait until MAX WebApp bridge exposes initData (reload may populate it asynchronously). */
export async function waitForMaxWebApp(timeoutMs = MAX_WEBAPP_WAIT_MS): Promise<void> {
  if (typeof window === "undefined") return;
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    captureMaxInitDataFromUrl();
    const bridge = window.WebApp;
    if (bridge?.initData?.trim() || bridge?.platform?.trim()) return;
    if (readCachedMaxInitData()) return;
    if (hasMaxWebAppHashInUrl()) return;
    await new Promise((r) => setTimeout(r, MAX_WEBAPP_POLL_MS));
  }
  captureMaxInitDataFromUrl();
}

/** Remove sensitive WebApp hash from the address bar after initData has been captured. */
export function stripMaxWebAppHashFromUrl(): void {
  if (typeof window === "undefined") return;
  captureMaxInitDataFromUrl();
  const { pathname, search, hash } = window.location;
  if (!hash || !hasMaxWebAppHashInUrl(`${search}${hash}`)) return;
  window.history.replaceState(window.history.state, "", `${pathname}${search}`);
}

/** True when opened inside MAX miniapp (WebApp bridge present). */
export function isMaxWebApp(): boolean {
  if (typeof window === "undefined") return false;
  if (readCachedMaxInitData()) return true;
  if (hasMaxWebAppHashInUrl()) return true;
  const bridge = window.WebApp;
  if (!bridge) return false;
  return Boolean(bridge.initData?.trim() || bridge.platform?.trim());
}

let maxFetchPatched = false;

/** Mini-app requests carry initData so a closed website does not block MAX. */
export function installMaxInitDataFetchHeader(): void {
  if (maxFetchPatched || typeof window === "undefined" || typeof window.fetch !== "function") return;
  maxFetchPatched = true;
  const originalFetch = window.fetch.bind(window);
  window.fetch = (input: RequestInfo | URL, init?: RequestInit) => {
    const initData = getMaxInitData();
    if (!initData) return originalFetch(input, init);
    const headers = new Headers(init?.headers ?? (input instanceof Request ? input.headers : undefined));
    if (!headers.has("X-Max-Init-Data")) headers.set("X-Max-Init-Data", initData);
    return originalFetch(input, { ...init, headers });
  };
}

/** MAX client platform: ios | android | desktop | web */
export function getMaxPlatform(): string {
  return window.WebApp?.platform?.trim().toLowerCase() ?? "";
}

export function isIosLikeDevice(): boolean {
  if (typeof navigator === "undefined") return false;
  return /iPad|iPhone|iPod/i.test(navigator.userAgent);
}

export function getMaxInitData(): string {
  const fromBridge = window.WebApp?.initData?.trim() ?? "";
  if (fromBridge) {
    rememberMaxInitData(fromBridge);
    return fromBridge;
  }
  const fromHash = parseMaxInitDataFromHash();
  if (fromHash) {
    rememberMaxInitData(fromHash);
    return fromHash;
  }
  return readCachedMaxInitData();
}

const BIND_START_PREFIX = "bind_";

/** startapp / WebAppStartParam from deeplink (?startapp=bind_…). */
export function getMaxStartParam(): string {
  if (typeof window === "undefined") return "";
  const fromBridge = window.WebApp?.initDataUnsafe?.start_param?.trim();
  if (fromBridge) return fromBridge;
  const params = new URLSearchParams(window.location.search);
  return params.get("WebAppStartParam")?.trim() ?? "";
}

export function parseMaxBindToken(startParam: string): string | null {
  const raw = startParam.trim();
  if (!raw.startsWith(BIND_START_PREFIX)) return null;
  const token = raw.slice(BIND_START_PREFIX.length).trim();
  return token || null;
}

/** Базовый URL бота без query (VITE_MAX_BOT_URL). */
export function getMaxBotBaseUrl(): string {
  const url = import.meta.env.VITE_MAX_BOT_URL?.trim();
  if (!url) return "";
  return url.split("?")[0]?.replace(/\/$/, "") ?? "";
}

/** Deeplink на бота / миниапп MAX: https://max.ru/<bot>?startapp=<payload> */
export function buildMaxDeepLink(startapp: string): string {
  const base = getMaxBotBaseUrl();
  const payload = startapp.trim();
  if (!base) return payload ? `https://max.ru?startapp=${encodeURIComponent(payload)}` : "https://max.ru";
  if (!payload) return base;
  return `${base}?startapp=${encodeURIComponent(payload)}`;
}

/** Ссылка на бота без параметров (fallback). */
export function getMaxBotUrl(): string {
  const base = getMaxBotBaseUrl();
  return base || "https://max.ru";
}

export const MAX_BIND_ERROR_KEY = "glosix-max-bind-error";
export const MAX_LOGIN_ERROR_KEY = "glosix-max-login-error";

export function setMaxBindError(message: string): void {
  try {
    sessionStorage.setItem(MAX_BIND_ERROR_KEY, message);
  } catch {
    /* ignore */
  }
}

export function takeMaxBindError(): string | null {
  try {
    const msg = sessionStorage.getItem(MAX_BIND_ERROR_KEY);
    if (msg) sessionStorage.removeItem(MAX_BIND_ERROR_KEY);
    return msg;
  } catch {
    return null;
  }
}

export function setMaxLoginError(message: string): void {
  try {
    sessionStorage.setItem(MAX_LOGIN_ERROR_KEY, message);
  } catch {
    /* ignore */
  }
}

export function takeMaxLoginError(): string | null {
  try {
    const msg = sessionStorage.getItem(MAX_LOGIN_ERROR_KEY);
    if (msg) sessionStorage.removeItem(MAX_LOGIN_ERROR_KEY);
    return msg;
  } catch {
    return null;
  }
}
