import { useEffect, useState } from "react";
import { useAuthStore } from "../store/authStore";

/** Есть ли хотя бы один видимый шаблон агента, в том числе без входа. */
export function useAgentsAvailable(): boolean {
  const token = useAuthStore((s) => s.token);
  const [available, setAvailable] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const load = () => {
      fetch("/api/agent/templates", {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      })
        .then((r) => (r.ok ? r.json() : Promise.reject()))
        .then((list: unknown) => {
          if (!cancelled) setAvailable(Array.isArray(list) && list.length > 0);
        })
        .catch(() => {
          if (!cancelled) setAvailable(false);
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
