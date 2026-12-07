// Адрес API. В Tauri порт выбирает sidecar, поэтому база задаётся в рантайме.
const DEFAULT_API_BASE = "http://127.0.0.1:8000/api/v1";

let runtimeBase: string | null = null;

/** Привести origin или базу к виду `http://host:port/api/v1`. */
export function normalizeApiBase(value: string): string {
  const trimmed = value.replace(/\/+$/, "");
  return trimmed.endsWith("/api/v1") ? trimmed : `${trimmed}/api/v1`;
}

/** Переопределить базу API в рантайме (sidecar выбрал порт). */
export function setApiBase(value: string | null): void {
  runtimeBase = value ? normalizeApiBase(value) : null;
}

export function apiBase(): string {
  return runtimeBase ?? import.meta.env.VITE_API_BASE ?? DEFAULT_API_BASE;
}

export function apiOrigin(): string {
  return apiBase().replace(/\/api\/v1\/?$/, "");
}
