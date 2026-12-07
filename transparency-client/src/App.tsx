// Каркас приложения: статус сервера → меню разделов → рабочая область.
import { Component, lazy, Suspense, useEffect, useRef, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { invoke } from "@tauri-apps/api/core";
import NavSidebar, { type View } from "./components/NavSidebar";
import SearchPanel from "./components/SearchPanel";
import ReportView from "./components/ReportView";
import Landing from "./components/Landing";
import JournalPanel from "./components/JournalPanel";
import { primarySource } from "./data/sources";
import { apiOrigin } from "./data/config";

// Тяжёлые разделы грузятся по требованию: стартовый экран остаётся быстрым.
const SignalsPanel = lazy(() => import("./components/SignalsPanel"));
const ContractsPanel = lazy(() => import("./components/ContractsPanel"));
const DeclarationsPanel = lazy(() => import("./components/DeclarationsPanel"));
const DocumentsPanel = lazy(() => import("./components/DocumentsPanel"));
const TendersPanel = lazy(() => import("./components/TendersPanel"));
const LawsPanel = lazy(() => import("./components/LawsPanel"));
const ModelsPanel = lazy(() => import("./components/ModelsPanel"));
const RegistryPanel = lazy(() => import("./components/RegistryPanel"));
const NetworkGraph = lazy(() => import("./components/NetworkGraph"));

async function checkBackend(): Promise<boolean> {
  try {
    await invoke("backend_status");
    return true;
  } catch {
    try {
      const response = await fetch(`${apiOrigin()}/health`);
      return response.ok;
    } catch {
      return false;
    }
  }
}

class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  render() {
    if (this.state.error) {
      return (
        <div className="gate">
          <h1>Что-то пошло не так</h1>
          <p className="muted">Раздел упал, но данные не потеряны. Обновите страницу.</p>
          <button className="btn" onClick={() => window.location.reload()}>Обновить</button>
          <p className="mono muted small">{String(this.state.error)}</p>
        </div>
      );
    }
    return this.props.children;
  }
}

function BackendGate() {
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");
  const start = async () => {
    setStarting(true);
    setError("");
    try {
      await invoke("start_backend");
    } catch {
      setError("Запустите вручную: cd transparency-api && uv run uvicorn app.main:app --port 8000");
    } finally {
      setStarting(false);
    }
  };
  return (
    <div className="gate">
      <div className="logo large">КП</div>
      <h1>Код прозрачности</h1>
      <p className="muted">Сервер данных недоступен по адресу 127.0.0.1:8000</p>
      <button className="btn" onClick={start} disabled={starting}>
        {starting ? "Запускаем… подождите несколько секунд" : "Запустить сервер данных"}
      </button>
      {error && <p className="rejected-note">{error}</p>}
    </div>
  );
}

export default function App() {
  const backend = useQuery({
    queryKey: ["backend"],
    queryFn: checkBackend,
    refetchInterval: 3000,
    retry: false,
  });
  const [view, setView] = useState<View>("check");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [showMethod, setShowMethod] = useState(false);

  const signalsQuery = useQuery({
    queryKey: ["signals-nav"],
    queryFn: () => primarySource().getSignals({ limit: 500 }),
    enabled: backend.data === true,
    refetchInterval: 60000,
  });
  const metaQuery = useQuery({
    queryKey: ["meta"],
    queryFn: () => primarySource().getMeta(),
    enabled: backend.data === true,
  });
  const signals = signalsQuery.data ?? [];
  const meta = metaQuery.data;
  const prevHigh = useRef(0);

  useEffect(() => {
    const high = signals.filter((signal) => signal.severity === "high").length;
    if (high > prevHigh.current && prevHigh.current > 0 && "Notification" in window) {
      if (Notification.permission === "granted") {
        new Notification("Код прозрачности", {
          body: `Новые сигналы высокой степени: ${high}. Требуется проверка.`,
        });
      } else if (Notification.permission !== "denied") {
        Notification.requestPermission();
      }
    }
    prevHigh.current = Math.max(prevHigh.current, high);
  }, [signals]);

  const openEntity = (id: number) => {
    setSelectedId(id);
    setView("check");
  };

  if (backend.isLoading) return <div className="gate">Проверка сервера данных…</div>;
  if (!backend.data) return <BackendGate />;

  return (
    <ErrorBoundary>
      <div className="app">
        <div className="synthetic-banner" role="status">
          <span className="badge medium">Демо-данные</span>
          <span>
            Синтетический набор{meta ? `, версия ${meta.data_version}` : ""}.{" "}
            {meta ? `Сущностей: ${meta.counts.entities}, связей: ${meta.counts.relations}.` : ""}
            Оценки — сигналы для проверки человеком, не обвинение.
          </span>
          <button className="link small-link" onClick={() => setShowMethod((value) => !value)}>
            {showMethod ? "скрыть методику" : "показать методику"}
          </button>
        </div>
        {showMethod && (
          <div className="method-banner">
            <p>
              Правила экспертной системы детерминированы: одинаковые данные дают одинаковый
              результат. Модель риска обучена на синтетике и не является юридическим выводом.
              Итоговое решение фиксирует сотрудник в журнале.
            </p>
            {meta && (
              <p className="muted small">
                Версия приложения {meta.app_version} · модель {meta.model.name}/{meta.model.version} ·
                корпус НПА: {meta.legal_corpus.articles} статей из {meta.legal_corpus.acts} актов ·
                источники: {meta.sources.filter((source) => source.enabled).map((source) => source.title).join(", ")}
              </p>
            )}
          </div>
        )}
        <div className="shell">
          <NavSidebar view={view} onView={setView} signals={signals} />
          <main className="content">
            <Suspense fallback={<div className="card skeleton">Загружаем раздел…</div>}>
            {view === "check" && (
              <div className="check-layout">
                <aside className="col-left">
                  <SearchPanel onSelect={setSelectedId} />
                </aside>
                <div className="col-main">
                  {selectedId !== null ? (
                    <ReportView id={selectedId} onSelect={openEntity} />
                  ) : (
                    <Landing
                      signals={signals}
                      onOpenEntity={openEntity}
                      onGoSignals={() => setView("signals")}
                    />
                  )}
                </div>
              </div>
            )}
            {view === "signals" && <SignalsPanel onOpenEntity={openEntity} />}
            {view === "tenders" && <TendersPanel onOpenEntity={openEntity} />}
            {view === "contracts" && <ContractsPanel onOpenEntity={openEntity} />}
            {view === "registries" && <RegistryPanel />}
            {view === "documents" && <DocumentsPanel />}
            {view === "declarations" && <DeclarationsPanel />}
            {view === "network" && <NetworkGraph onOpenEntity={openEntity} />}
            {view === "laws" && <LawsPanel />}
            {view === "models" && <ModelsPanel />}
            </Suspense>
          </main>
          <aside className="col-right">
            <JournalPanel />
          </aside>
        </div>
      </div>
    </ErrorBoundary>
  );
}
