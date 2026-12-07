// Декларации о доходах: синтетические данные и гипотезы расхождений.
// Расхождения — повод запросить пояснения, не юридический вывод.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { primarySource } from "../data/sources";
import type { DeclarationFinding, DeclarationRow } from "../data/types";

const money = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });

const SEVERITY_LABELS: Record<string, string> = {
  high: "Высокая степень",
  medium: "Средняя степень",
};
const SEVERITY_CLASS: Record<string, string> = { high: "high", medium: "medium" };

export default function DeclarationsPanel() {
  const [q, setQ] = useState("");
  const [year, setYear] = useState("");

  const { data: meta } = useQuery({
    queryKey: ["meta"],
    queryFn: () => primarySource().getMeta(),
  });
  const { data, isLoading, error } = useQuery({
    queryKey: ["declarations", q, year],
    queryFn: () => primarySource().getDeclarations({
      q: q.trim() || undefined,
      year: year ? Number(year) : undefined,
    }),
    placeholderData: (prev) => prev,
  });

  const source = meta?.sources.find((item) => item.id === "declarations_mock");
  const rows = data ?? [];

  return (
    <div>
      <div className="card">
        <h3>Декларации о доходах</h3>
        <p className="muted">
          Синтетический макет декларационной базы. Система сравнивает доход,
          расходы, имущество и обязательства за год и показывает расхождения
          как гипотезы. Это не обвинение и не юридическая квалификация:
          решение принимает человек после проверки документов.
        </p>
        <div className="filters-row">
          <input
            className="input"
            placeholder="ФИО или идентификатор декларации…"
            value={q}
            onChange={(event) => setQ(event.target.value)}
          />
          <input
            className="input"
            type="number"
            min={2000}
            max={2100}
            placeholder="Год"
            value={year}
            onChange={(event) => setYear(event.target.value)}
          />
        </div>
        <p className="muted small">
          Источник: {source ? (source.enabled ? "включён" : "выключен") : "неизвестен"}.
          {" "}Реальная декларационная база не подключена.
          Расхождения требуют проверки человеком.
        </p>
      </div>

      {isLoading && <div className="card skeleton">Загружаем декларации…</div>}
      {error && (
        <div className="card">
          <p className="rejected-note">Ошибка загрузки деклараций: {String(error)}</p>
        </div>
      )}
      {!isLoading && !error && rows.length === 0 && (
        <div className="card">
          {source && !source.enabled ? (
            <p>
              Источник деклараций выключен. Для демонстрации синтетических данных
              включите его: <code className="mono">APP_ENABLED_SOURCES=procurement_mock,tenders_mock,declarations_mock</code>.
              Реальную базу без правового основания и оценки 152-ФЗ не подключать.
            </p>
          ) : (
            <p className="muted">По выбранным фильтрам деклараций нет.</p>
          )}
        </div>
      )}
      {rows.map((row) => <DeclarationCard key={row.id} row={row} />)}
    </div>
  );
}

function DeclarationCard({ row }: { row: DeclarationRow }) {
  return (
    <div className="card">
      <div className="signal-head">
        <b>{row.person_name}</b>
        <span className="badge low">{row.year}</span>
        <span className="muted small">
          {row.attributes.position || "должность не указана"}
          {row.attributes.org_name ? ` · ${row.attributes.org_name}` : ""}
        </span>
      </div>
      <p className="muted small mono">
        {row.person_external_id} · источник: {row.data_source}
        {row.attributes.synthetic ? " · синтетика" : ""}
      </p>

      <div className="declaration-grid">
        <Amount label="Доход" value={row.income_total} />
        <Amount label="Расходы" value={row.expenses_total} />
        <Amount label="Имущество" value={row.property_value} />
        <Amount label="Обязательства" value={row.liabilities_total} />
      </div>

      {(row.attributes.relatives?.length ?? 0) > 0 && (
        <p className="muted small">
          Родственники: {row.attributes.relatives?.map((relative) =>
            `${relative.name} (${relative.relation})`).join("; ")}
        </p>
      )}

      {row.findings.length === 0 ? (
        <p className="muted small">Расхождений по эвристикам не выявлено.</p>
      ) : (
        row.findings.map((finding) => (
          <Finding key={`${row.id}-${finding.code}`} finding={finding} />
        ))
      )}
    </div>
  );
}

function Amount({ label, value }: { label: string; value: number }) {
  return (
    <div className="declaration-amount">
      <span className="muted small">{label}</span>
      <b>{money.format(value)} ₽</b>
    </div>
  );
}

function Finding({ finding }: { finding: DeclarationFinding }) {
  return (
    <div className={`declaration-finding ${finding.severity}`}>
      <div className="signal-head">
        <span className={`badge ${SEVERITY_CLASS[finding.severity] ?? "medium"}`}>
          {SEVERITY_LABELS[finding.severity] ?? finding.severity}
        </span>
        <b>{finding.code}. {finding.title}</b>
      </div>
      <p>{finding.description}</p>
      <p className="muted small">Что сделать: {finding.action}</p>
      <p className="muted small">
        Нормы: {finding.law_refs.join(", ")}. {finding.methodology}
      </p>
    </div>
  );
}
