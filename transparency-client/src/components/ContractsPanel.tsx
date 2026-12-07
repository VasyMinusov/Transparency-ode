// Реестр контрактов: риск сторон и проверка конкретного контракта — раздельно.
// Риск сторон отвечает «кто участник», contract_flags — «что видно в самом контракте».
import { useQuery } from "@tanstack/react-query";
import { Fragment, useMemo, useState } from "react";
import { primarySource } from "../data/sources";
import { SOURCE_LABELS, type ContractFilters, type ContractRow } from "../data/types";
import { formatMoney } from "../ui/format";

const PAGE = 20;

const SIDE_LABEL: Record<string, string> = {
  high: "Высокая", medium: "Средняя", none: "В норме",
};
const CHECK_LABEL: Record<string, string> = {
  high: "Есть замечания", medium: "Требует внимания", none: "В норме",
};

function exportCsv(rows: ContractRow[]) {
  const header = ["id", "number", "date", "customer", "supplier", "subject",
    "amount", "party_severity", "contract_flags", "source"];
  const body = rows.map((row) => [
    row.id, row.contract_number, row.date, row.customer.name, row.supplier.name,
    row.subject, row.amount, row.party_severity,
    row.contract_flags.map((flag) => flag.label).join("; "), row.source,
  ]);
  const csv = [header, ...body]
    .map((line) => line.map((cell) => `"${String(cell).replaceAll('"', '""')}"`).join(";"))
    .join("\n");
  const blob = new Blob([`\ufeff${csv}`], { type: "text/csv;charset=utf-8" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "контракты.csv";
  link.click();
  URL.revokeObjectURL(link.href);
}

export default function ContractsPanel({ onOpenEntity }: { onOpenEntity: (id: number) => void }) {
  const [severity, setSeverity] = useState("");
  const [q, setQ] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [sort, setSort] = useState("amount_desc");
  const [offset, setOffset] = useState(0);
  const [expanded, setExpanded] = useState<number | null>(null);

  const filters: ContractFilters = {
    severity: severity || undefined,
    q: q.trim() || undefined,
    date_from: dateFrom || undefined,
    date_to: dateTo || undefined,
    sort,
    limit: 1000,
  };

  const { data: contracts, isLoading, error } = useQuery({
    queryKey: ["contracts", filters],
    queryFn: () => primarySource().getContracts(filters),
    placeholderData: (prev) => prev,
  });

  const all = contracts ?? [];
  const page = useMemo(() => all.slice(offset, offset + PAGE), [all, offset]);
  const counts = useMemo(() => {
    const result = { high: 0, medium: 0, none: 0 };
    all.forEach((row) => { result[row.severity] += 1; });
    return result;
  }, [all]);
  const flagged = all.filter((row) => row.contract_flags.length > 0).length;

  const resetPage = () => setOffset(0);

  return (
    <div>
      <div className="card">
        <div className="landing-section-head">
          <h3>Реестр контрактов</h3>
          <button className="btn ghost" disabled={!all.length} onClick={() => exportCsv(all)}>
            Экспорт CSV
          </button>
        </div>
        <p className="muted">
          «Риск сторон» — агрегат по заказчику и поставщику. «Проверка контракта» —
          признаки самого контракта: аванс, аномальная сумма, конец года,
          единственный контракт поставщика.
          {contracts && <> Найдено: {all.length} · с замечаниями: {flagged} · высокая: {counts.high} · средняя: {counts.medium} · в норме: {counts.none}.</>}
        </p>
        <div className="filters-row">
          <input className="input" placeholder="Номер, предмет, заказчик, поставщик…"
                 value={q} onChange={(e) => { setQ(e.target.value); resetPage(); }} />
          <select className="input" value={severity}
                  onChange={(e) => { setSeverity(e.target.value); resetPage(); }}>
            <option value="">Любая проверка</option>
            <option value="high">Есть замечания</option>
            <option value="medium">Требует внимания</option>
            <option value="none">В норме</option>
          </select>
          <input className="input" type="date" value={dateFrom}
                 onChange={(e) => { setDateFrom(e.target.value); resetPage(); }} />
          <input className="input" type="date" value={dateTo}
                 onChange={(e) => { setDateTo(e.target.value); resetPage(); }} />
          <select className="input" value={sort}
                  onChange={(e) => { setSort(e.target.value); resetPage(); }}>
            <option value="amount_desc">Сумма: сначала большие</option>
            <option value="amount_asc">Сумма: сначала малые</option>
            <option value="date_desc">Дата: сначала новые</option>
            <option value="date_asc">Дата: сначала старые</option>
            <option value="check">Сначала с замечаниями</option>
          </select>
        </div>
      </div>

      {isLoading && <div className="card skeleton">Загружаем реестр контрактов…</div>}
      {error && <div className="card"><p className="rejected-note">Ошибка загрузки: {String(error)}</p></div>}

      {!isLoading && !error && (
        <div className="card">
          <table className="table">
            <thead>
              <tr>
                <th>Номер</th><th>Дата</th><th>Заказчик</th><th>Поставщик</th>
                <th>Предмет</th><th className="num">Сумма</th>
                <th>Риск сторон</th><th>Проверка контракта</th>
              </tr>
            </thead>
            <tbody>
              {page.map((row) => (
                <Fragment key={row.id}>
                  <tr className="clickable-row" onClick={() => setExpanded(
                    expanded === row.id ? null : row.id)}>
                    <td className="mono">{row.contract_number}</td>
                    <td className="mono">{row.date}</td>
                    <td>
                      <button className="link" onClick={(e) => {
                        e.stopPropagation();
                        onOpenEntity(row.customer.id);
                      }}>{row.customer.name}</button>
                    </td>
                    <td>
                      <button className="link" onClick={(e) => {
                        e.stopPropagation();
                        onOpenEntity(row.supplier.id);
                      }}>{row.supplier.name}</button>
                    </td>
                    <td>{row.subject}</td>
                    <td className="num">{formatMoney(row.amount)}</td>
                    <td>
                      <span className={`badge ${row.party_severity}`}>
                        {SIDE_LABEL[row.party_severity]}
                      </span>
                    </td>
                    <td>
                      <span className={`badge ${row.severity}`}>
                        {CHECK_LABEL[row.severity]}
                      </span>
                      {row.contract_flags.length > 0 && (
                        <span className="mono muted small"> · {row.contract_flags.length}</span>
                      )}
                    </td>
                  </tr>
                  {expanded === row.id && (
                    <tr>
                      <td colSpan={8}>
                        <div className="contract-detail">
                          <div className="muted small">
                            Источник: {SOURCE_LABELS[row.source] ?? row.source}
                            {" · "}риск сторон: {SIDE_LABEL[row.party_severity].toLowerCase()}
                          </div>
                          {row.contract_flags.length === 0 && (
                            <p className="muted">Проверка контракта замечаний не выявила.</p>
                          )}
                          {row.contract_flags.map((flag) => (
                            <p key={flag.code}>
                              <span className={`badge ${flag.severity}`}>{flag.code}</span>{" "}
                              {flag.label}
                            </p>
                          ))}
                        </div>
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
              {!all.length && (
                <tr><td colSpan={8} className="muted">По выбранным фильтрам контрактов нет.</td></tr>
              )}
            </tbody>
          </table>
          <div className="pager">
            <button className="btn ghost" disabled={offset === 0}
                    onClick={() => setOffset(Math.max(0, offset - PAGE))}>Назад</button>
            <span className="muted small">Строки {offset + 1}–{offset + page.length}</span>
            <button className="btn ghost" disabled={offset + PAGE >= all.length}
                    onClick={() => setOffset(offset + PAGE)}>Вперёд</button>
          </div>
        </div>
      )}
    </div>
  );
}
