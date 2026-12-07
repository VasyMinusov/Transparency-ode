// Раздел «Процедуры»: тендеры, индикаторы C1–C4, заявки и переход к сущностям.
import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { primarySource } from "../data/sources";
import type { Tender, TenderFilters } from "../data/types";
import { formatMoney } from "../ui/format";

const PAGE = 20;

const SEVERITY: Record<string, { label: string; cls: string }> = {
  high: { label: "Высокая", cls: "high" },
  medium: { label: "Средняя", cls: "medium" },
  none: { label: "Нет флагов", cls: "low" },
};

function flagClass(flag: string): string {
  return flag.startsWith("C3") ? "high" : "medium";
}

function exportCsv(rows: Tender[]) {
  const header = ["id", "date", "subject", "procedure", "customer", "start_price",
    "bids", "winner", "flags"];
  const lines = rows.map((row) => [
    row.id, row.date, row.subject, row.procedure, row.customer.name,
    row.start_price, row.bids_count, row.winner?.name ?? "", row.flags.join("; "),
  ]);
  const csv = [header, ...lines]
    .map((line) => line.map((cell) => `"${String(cell).replaceAll('"', '""')}"`).join(";"))
    .join("\n");
  const blob = new Blob([`\ufeff${csv}`], { type: "text/csv;charset=utf-8" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "процедуры.csv";
  link.click();
  URL.revokeObjectURL(link.href);
}

export default function TendersPanel({ onOpenEntity }: { onOpenEntity: (id: number) => void }) {
  const [severity, setSeverity] = useState("");
  const [flag, setFlag] = useState("");
  const [q, setQ] = useState("");
  const [sort, setSort] = useState("date_desc");
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<number | null>(null);

  const filters: TenderFilters = {
    severity: severity || undefined,
    flag: flag || undefined,
    q: q.trim() || undefined,
    sort,
    limit: PAGE,
    offset,
  };

  const { data: rows, isLoading, error } = useQuery({
    queryKey: ["tenders", filters],
    queryFn: () => primarySource().getTenders(filters),
    placeholderData: (prev) => prev,
  });

  const { data: detail, isLoading: detailLoading } = useQuery({
    queryKey: ["tender", selected],
    queryFn: () => primarySource().getTender(selected as number),
    enabled: selected !== null,
  });

  const totals = useMemo(() => {
    const list = rows ?? [];
    return {
      all: list.length,
      flagged: list.filter((row) => row.flags.length > 0).length,
      high: list.filter((row) => row.severity === "high").length,
    };
  }, [rows]);

  const resetPage = () => setOffset(0);

  return (
    <div>
      <div className="card">
        <div className="landing-section-head">
          <h3>Процедуры закупок</h3>
          <button className="btn ghost" disabled={!rows?.length} onClick={() => exportCsv(rows ?? [])}>
            Экспорт CSV
          </button>
        </div>
        <p className="muted">
          Процедурный слой: конкурентные процедуры и признаки сговора C1–C4.
          Каждый флаг — основание для проверки, а не вывод о нарушении.
        </p>
        <div className="filters-row">
          <input
            className="input"
            placeholder="Предмет, способ или заказчик…"
            value={q}
            onChange={(e) => { setQ(e.target.value); resetPage(); }}
          />
          <select className="input" value={flag}
                  onChange={(e) => { setFlag(e.target.value); resetPage(); }}>
            <option value="">Все флаги</option>
            <option value="C1">C1 — единственный участник</option>
            <option value="C2">C2 — идентичные цены</option>
            <option value="C3">C3 — постоянный победитель</option>
            <option value="C4">C4 — отсечение конкурентов</option>
          </select>
          <select className="input" value={severity}
                  onChange={(e) => { setSeverity(e.target.value); resetPage(); }}>
            <option value="">Любая степень</option>
            <option value="high">Высокая</option>
            <option value="medium">Средняя</option>
            <option value="none">Без флагов</option>
          </select>
          <select className="input" value={sort}
                  onChange={(e) => { setSort(e.target.value); resetPage(); }}>
            <option value="date_desc">Сначала новые</option>
            <option value="date_asc">Сначала старые</option>
            <option value="price_desc">Дорогие сначала</option>
            <option value="price_asc">Дешёвые сначала</option>
          </select>
        </div>
        <p className="muted small">
          На странице: {totals.all} · с флагами: {totals.flagged} · высокой степени: {totals.high}.
          Всего в выборке может быть больше — используйте страницы.
        </p>
      </div>

      {isLoading && <div className="card skeleton">Загружаем процедуры…</div>}
      {error && (
        <div className="card">
          <p className="rejected-note">Не удалось загрузить процедуры: {String(error)}</p>
        </div>
      )}

      {!isLoading && !error && (
        <div className="card">
          <table className="table">
            <thead>
              <tr>
                <th>Дата</th><th>Предмет</th><th>Способ</th><th>Заказчик</th>
                <th className="num">НМЦК</th><th className="num">Заявок</th>
                <th>Победитель</th><th>Флаги</th>
              </tr>
            </thead>
            <tbody>
              {rows?.map((row) => (
                <tr key={row.id} className="clickable-row" onClick={() => setSelected(row.id)}>
                  <td className="mono">{row.date}</td>
                  <td>{row.subject}</td>
                  <td>{row.procedure}</td>
                  <td>
                    <button className="link" onClick={(e) => {
                      e.stopPropagation();
                      onOpenEntity(row.customer.id);
                    }}>{row.customer.name}</button>
                  </td>
                  <td className="num">{formatMoney(row.start_price)}</td>
                  <td className="num">{row.bids_count}</td>
                  <td>{row.winner?.name ?? "—"}</td>
                  <td>
                    {row.flags.length === 0 && <span className="badge low">нет</span>}
                    {row.flags.map((item) => (
                      <span className={`badge ${flagClass(item)} flag-badge`}
                            key={item} title={item}>
                        {item.split(":")[0]}
                      </span>
                    ))}
                  </td>
                </tr>
              ))}
              {rows?.length === 0 && (
                <tr><td colSpan={8} className="muted">По выбранным фильтрам процедур нет.</td></tr>
              )}
            </tbody>
          </table>
          <div className="pager">
            <button className="btn ghost" disabled={offset === 0}
                    onClick={() => setOffset(Math.max(0, offset - PAGE))}>
              Назад
            </button>
            <span className="muted small">Строки {offset + 1}–{offset + (rows?.length ?? 0)}</span>
            <button className="btn ghost" disabled={(rows?.length ?? 0) < PAGE}
                    onClick={() => setOffset(offset + PAGE)}>
              Вперёд
            </button>
          </div>
        </div>
      )}

      {selected !== null && (
        <div className="card">
          <div className="landing-section-head">
            <h3>Процедура #{selected}</h3>
            <button className="link" onClick={() => setSelected(null)}>закрыть</button>
          </div>
          {detailLoading && <p className="muted">Загружаем карточку…</p>}
          {detail && (
            <>
              <p><b>{detail.subject}</b> · {detail.procedure} · {detail.date}</p>
              <p className="muted">
                Заказчик:{" "}
                <button className="link" onClick={() => onOpenEntity(detail.customer.id)}>
                  {detail.customer.name}
                </button>
                {" · "}НМЦК: {formatMoney(detail.start_price)}
                {" · "}срок подачи: {detail.submission_days} дн.
              </p>
              <div className="chips-row">
                {detail.flags.length === 0 && <span className="badge low">флагов нет</span>}
                {detail.flags.map((item) => (
                  <span className={`chip ${flagClass(item)}`} key={item}>{item}</span>
                ))}
              </div>
              <table className="table">
                <thead>
                  <tr><th>Участник</th><th className="num">Цена</th><th>Допуск</th><th>Итог</th></tr>
                </thead>
                <tbody>
                  {detail.bids.map((bid) => (
                    <tr key={bid.id}>
                      <td>
                        <button className="link" onClick={() => onOpenEntity(bid.supplier.id)}>
                          {bid.supplier.name}
                        </button>
                      </td>
                      <td className="num">{formatMoney(bid.price)}</td>
                      <td>
                        <span className={`badge ${bid.admitted ? "low" : "high"}`}>
                          {bid.admitted ? "допущен" : "отклонён"}
                        </span>
                      </td>
                      <td>{bid.is_winner ? "победитель" : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
        </div>
      )}
    </div>
  );
}
