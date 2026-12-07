// Журнал решений сотрудника: статус, автор, привязка к сигналу, экспорт.
import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { primarySource } from "../data/sources";
import type { Decision } from "../data/types";
import { formatDateTime } from "../ui/format";

const STATUS_LABELS: Record<string, string> = {
  new: "Новый",
  in_review: "В работе",
  confirmed: "Подтверждён",
  rejected: "Отклонён",
};
const STATUS_CLASS: Record<string, string> = {
  new: "low",
  in_review: "medium",
  confirmed: "high",
  rejected: "low",
};

function exportCsv(rows: Decision[]) {
  const header = ["id", "date", "entity_id", "signal_key", "rule", "author", "status", "comment"];
  const body = rows.map((row) => [
    row.id, row.created_at, row.entity_id, row.signal_key, row.rule,
    row.author, row.status, row.comment,
  ]);
  const csv = [header, ...body]
    .map((line) => line.map((cell) => `"${String(cell).replaceAll('"', '""')}"`).join(";"))
    .join("\n");
  const blob = new Blob([`\ufeff${csv}`], { type: "text/csv;charset=utf-8" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "журнал_решений.csv";
  link.click();
  URL.revokeObjectURL(link.href);
}

export default function JournalPanel() {
  const [status, setStatus] = useState("");
  const { data, error } = useQuery({
    queryKey: ["decisions", status],
    queryFn: () => primarySource().listDecisions({
      status: (status || undefined) as Decision["status"] | undefined,
      limit: 500,
    }),
    refetchInterval: 15000,
  });

  const authors = useMemo(
    () => [...new Set((data ?? []).map((item) => item.author).filter(Boolean))],
    [data],
  );

  return (
    <div className="panel">
      <h3>Журнал решений</h3>
      <p className="muted">Решение о конкретном сигнале принимает человек.</p>
      <div className="journal-filters">
        <select className="input" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">Все статусы</option>
          <option value="new">Новые</option>
          <option value="in_review">В работе</option>
          <option value="confirmed">Подтверждены</option>
          <option value="rejected">Отклонены</option>
        </select>
        <button className="link small-link" disabled={!data?.length}
                onClick={() => exportCsv(data ?? [])}>
          CSV
        </button>
      </div>
      {authors.length > 0 && (
        <p className="muted small">Авторы: {authors.join(", ")}</p>
      )}
      {error && <p className="rejected-note">Ошибка журнала: {String(error)}</p>}
      {!data?.length && !error && <p className="muted">Записей пока нет.</p>}
      <div className="journal-list">
        {data?.map((item) => (
          <div className="journal-item" key={item.id}>
            <div className="journal-head">
              <span className={`badge ${STATUS_CLASS[item.status] ?? "low"}`}>
                {STATUS_LABELS[item.status] ?? item.status}
              </span>
              <span className="mono muted">сущность #{item.entity_id}</span>
            </div>
            <div className="muted small">
              {item.rule ? `правило ${item.rule} · ` : ""}
              {item.signal_key ? item.signal_key.split(":").slice(0, 2).join(":") : "без привязки к сигналу"}
            </div>
            {item.comment && <div className="journal-comment">{item.comment}</div>}
            <div className="muted small">
              {item.author || "автор не указан"} · {formatDateTime(item.updated_at || item.created_at)}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
