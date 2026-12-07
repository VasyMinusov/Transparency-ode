// Боковое меню разделов. Значок у «Сигналов» — число сигналов высокой степени.
import { getSources } from "../data/sources";
import { SOURCE_LABELS } from "../data/types";
import type { Signal } from "../data/types";
import AccessPanel from "./AccessPanel";

export type View = "check" | "signals" | "tenders" | "contracts" | "registries" | "documents" | "declarations" | "network" | "laws" | "models";

const MENU: { key: View; label: string; tip: string }[] = [
  { key: "check", label: "Проверка сущностей", tip: "Поиск организации и аналитический отчёт с экспертным вердиктом" },
  { key: "signals", label: "Сигналы", tip: "Лента выявленных признаков коррупционных схем по всем сущностям" },
  { key: "tenders", label: "Процедуры", tip: "Конкурентные процедуры и индикаторы сговора C1–C4, заявки и допуск" },
  { key: "contracts", label: "Контракты", tip: "Реестр контрактов: риск сторон и проверка конкретного контракта" },
  { key: "registries", label: "Реестры", tip: "Техническое управление: JSON-схемы форматов, обработка JSON, файловый импорт и история" },
  { key: "documents", label: "Документы", tip: "Загрузка TXT/DOCX/PDF, извлечение фактов и ручная проверка перед графом" },
  { key: "declarations", label: "Декларации", tip: "Синтетические доходы, расходы, имущество и обязательства; расхождения — гипотезы" },
  { key: "laws", label: "Нормативная база", tip: "Нормативно-правовые акты, на которые ссылается экспертная система" },
  { key: "models", label: "Модели", tip: "Управление локальными моделями (Ollama) и выбор способа озвучивания агента" },
  { key: "network", label: "Сеть", tip: "Интерактивный граф всех сущностей и связей с оценками риска" },
];

export default function NavSidebar({
  view, onView, signals,
}: { view: View; onView: (v: View) => void; signals: Signal[] }) {
  const highCount = signals.filter((s) => s.severity === "high").length;
  return (
    <nav className="nav">
      {MENU.map((item) => (
        <button
          key={item.key}
          className={`nav-item ${view === item.key ? "active" : ""}`}
          onClick={() => onView(item.key)}
          aria-current={view === item.key ? "page" : undefined}
        >
          <span data-tip={item.tip}>{item.label}</span>
          {item.key === "signals" && highCount > 0 && (
            <span className="nav-badge" data-tip="Сигналов высокой степени, требующих проверки">
              {highCount}
            </span>
          )}
        </button>
      ))}
      <div className="nav-sources">
        <div className="muted small" data-tip="Источники, подключённые через единый слой данных">Источники данных</div>
        {getSources().map((s) => (
          <span className="chip" key={s.id}>{SOURCE_LABELS[s.id] ?? s.title}</span>
        ))}
      </div>
      <AccessPanel />
    </nav>
  );
}
