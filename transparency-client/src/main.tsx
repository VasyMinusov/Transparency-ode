import React from "react";
import ReactDOM from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { invoke } from "@tauri-apps/api/core";
import App from "./App";
import { loadApiToken } from "./data/auth";
import { normalizeApiBase, setApiBase } from "./data/config";
import "./styles.css";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      refetchOnWindowFocus: false,
      retry: 1,
    },
  },
});

async function bootstrap() {
  // В Tauri порт backend выбирает sidecar: узнаём адрес до первых запросов.
  try {
    const url = await invoke<string | null>("backend_url");
    if (url) setApiBase(normalizeApiBase(url));
  } catch {
    /* браузер или backend ещё не стартовал — остаётся адрес по умолчанию */
  }
  // В Tauri токен читается из защищённого хранилища ОС до первых запросов.
  await loadApiToken();
  ReactDOM.createRoot(document.getElementById("root")!).render(
    <React.StrictMode>
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>
    </React.StrictMode>
  );
}

void bootstrap();
