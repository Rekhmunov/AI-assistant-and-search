import { isMaxWebApp } from "./maxApp";

/** Внутренний путь, на который можно вернуть человека после регистрации. */
export function safeNextPath(raw: string | null | undefined): string | null {
  if (!raw) return null;
  if (!raw.startsWith("/") || raw.startsWith("//") || raw.startsWith("/login")) return null;
  return raw;
}

/** Куда отправить незарегистрированного пользователя. В MAX вход идёт через профиль. */
export function authRequiredPath(next?: string): string {
  if (isMaxWebApp()) return "/profile";
  const params = new URLSearchParams();
  params.set("mode", "register");
  const safe = safeNextPath(next);
  if (safe) params.set("next", safe);
  return `/login?${params.toString()}`;
}
