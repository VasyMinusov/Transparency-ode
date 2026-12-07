// Токен API: в Tauri — защищённое хранилище ОС, в браузере — только память сессии.
// Никогда не пишем токен в localStorage, sessionStorage или логи.
import { invoke } from "@tauri-apps/api/core";

let sessionToken: string | null = null;

export function getApiToken(): string | undefined {
  return sessionToken ?? import.meta.env.VITE_API_TOKEN ?? undefined;
}

export function hasSessionToken(): boolean {
  return sessionToken !== null;
}

export interface TokenSaveResult {
  /** true — токен сохранён в хранилище ОС; false — только в памяти сессии. */
  secure: boolean;
  detail: string;
}

export async function saveApiToken(token: string): Promise<TokenSaveResult> {
  const value = token.trim();
  if (!value) throw new Error("Токен пуст");
  sessionToken = value;
  try {
    const detail = await invoke<string>("save_api_token", { token: value });
    return { secure: true, detail };
  } catch {
    return {
      secure: false,
      detail: "Хранилище ОС недоступно: токен действует только в этой сессии.",
    };
  }
}

export async function clearApiToken(): Promise<void> {
  sessionToken = null;
  try {
    await invoke("clear_api_token");
  } catch {
    /* браузер или хранилище недоступно — токен уже удалён из памяти */
  }
}

export async function loadApiToken(): Promise<boolean> {
  try {
    const token = await invoke<string | null>("load_api_token");
    if (token) {
      sessionToken = token;
      return true;
    }
  } catch {
    /* браузер или хранилище недоступно */
  }
  return false;
}
