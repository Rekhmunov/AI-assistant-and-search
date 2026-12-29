import { useEffect, useState } from "react";
import { useAuthStore } from "../store/authStore";

/** Есть ли у пользователя хотя бы один видимый шаблон агента. */
export function useAgentsAvailable(): boolean {
  const token = useAuthStore((s) => s.token);
  const [available, setAvailable] = useState(!token);

  useEffect(() => {
    if (!token) {
      setAvailable(true);
      return;
    }
    let cancelled = false;
    const load = () => {
      fetch("/api/agent/templates", {
        headers: { Authorization: `Bearer ${token}` },
      })
        .then((r) => (r.ok ? r.json() : Promise.reject()))
        .then((list: unknown) => {
          if (!cancelled) setAvailable(Array.isArray(list) && list.length > 0);
        })
        .catch(() => {
          if (!cancelled) setAvailable(true);
        });
    };
    load();
    window.addEventListener("focus", load);
    return () => {
      cancelled = true;
      window.removeEventListener("focus", load);
    };
  }, [token]);

  return available;
}
