/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Необязательный токен для мутаций. Задаётся при сборке локального контура. */
  readonly VITE_API_TOKEN?: string;
  /** Базовый URL API. По умолчанию локальный сервер на порту 8000. */
  readonly VITE_API_BASE?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
