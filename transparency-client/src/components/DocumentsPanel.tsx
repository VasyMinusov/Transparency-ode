// Документы: загрузка, локальное извлечение фактов и проверка человеком.
// В граф попадают только факты, подтверждённые сотрудником.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { primarySource } from "../data/sources";
import type { DocumentFact, DocumentRow } from "../data/types";

const FACT_LABELS: Record<string, string> = {
  organization: "Организация",
  inn: "ИНН",
  person: "ФИО",
  amount: "Сумма",
  date: "Дата",
  contract_number: "Номер контракта",
};
const STATUS_LABELS: Record<string, string> = {
  pending: "Ждёт проверки",
  approved: "Подтверждён",
  rejected: "Отклонён",
};
const STATUS_CLASS: Record<string, string> = {
  pending: "medium",
  approved: "low",
  rejected: "high",
};

function factLabel(fact: DocumentFact): string {
  return FACT_LABELS[fact.type] ?? fact.type;
}

export default function DocumentsPanel() {
  const qc = useQueryClient();
  const [status, setStatus] = useState("");
  const [file, setFile] = useState<File | null>(null);

  const { data: documents, isLoading, error } = useQuery({
    queryKey: ["documents", status],
    queryFn: () => primarySource().listDocuments(status || undefined),
    refetchInterval: 30000,
  });

  const upload = useMutation({
    mutationFn: (payload: File) => primarySource().uploadDocument(payload),
    onSuccess: () => {
      setFile(null);
      qc.invalidateQueries({ queryKey: ["documents"] });
    },
  });

  return (
    <div>
      <div className="card">
        <h3>Документы и очередь проверки</h3>
        <p className="muted">
          Файл разбирается локально: без OCR, облака и внешних сервисов.
          Извлечённые факты — черновик. В граф попадают только факты, которые
          сотрудник подтвердил вручную. Ложные срабатывания видны и отклоняются.
        </p>
        <div className="filters-row">
          <input
            className="input"
            type="file"
            accept=".txt,.pdf,.docx"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            aria-label="Файл документа"
          />
          <button
            className="btn"
            disabled={!file || upload.isPending}
            onClick={() => file && upload.mutate(file)}
          >
            {upload.isPending ? "Разбираем…" : "Загрузить документ"}
          </button>
          <select className="input" value={status}
                  onChange={(event) => setStatus(event.target.value)}>
            <option value="">Все статусы</option>
            <option value="pending">Ждут проверки</option>
            <option value="approved">Подтверждены</option>
            <option value="rejected">Отклонены</option>
          </select>
        </div>
        <p className="muted small">
          Поддерживаются TXT, DOCX и PDF до 10 МБ. PDF-текст извлекается без OCR:
          сканы нужно распознать отдельно.
        </p>
        {upload.error && (
          <p className="rejected-note">Не удалось загрузить: {String(upload.error)}</p>
        )}
      </div>

      {isLoading && <div className="card skeleton">Загружаем документы…</div>}
      {error && (
        <div className="card">
          <p className="rejected-note">Ошибка загрузки списка: {String(error)}</p>
        </div>
      )}
      {!isLoading && !error && documents?.length === 0 && (
        <div className="card">Документов пока нет. Загрузите TXT, DOCX или PDF.</div>
      )}
      {documents?.map((document) => (
        <DocumentCard key={document.id} document={document} />
      ))}
    </div>
  );
}

function DocumentCard({ document }: { document: DocumentRow }) {
  const qc = useQueryClient();
  const [accepted, setAccepted] = useState<Set<number>>(
    () => new Set(document.facts.map((_, index) => index)),
  );
  const [note, setNote] = useState(document.note ?? "");
  const [expanded, setExpanded] = useState(document.status === "pending");

  const review = useMutation({
    mutationFn: (next: "approved" | "rejected") =>
      primarySource().reviewDocument(document.id, {
        status: next,
        note,
        accepted_indexes: next === "approved" ? [...accepted].sort((a, b) => a - b) : undefined,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["documents"] });
      qc.invalidateQueries({ queryKey: ["meta"] });
      qc.invalidateQueries({ queryKey: ["graph"] });
      qc.invalidateQueries({ queryKey: ["signals"] });
    },
  });

  const toggle = (index: number) => {
    setAccepted((prev) => {
      const next = new Set(prev);
      if (next.has(index)) next.delete(index);
      else next.add(index);
      return next;
    });
  };

  return (
    <div className="card">
      <div className="signal-head">
        <span className={`badge ${STATUS_CLASS[document.status] ?? "low"}`}>
          {STATUS_LABELS[document.status] ?? document.status}
        </span>
        <b>{document.filename}</b>
        <span className="mono muted small">{(document.size / 1024).toFixed(1)} КБ</span>
        <button className="link" onClick={() => setExpanded((value) => !value)}>
          {expanded ? "свернуть" : "показать факты"}
        </button>
      </div>

      <p className="muted small mono">
        sha256: {document.sha256.slice(0, 16)}… · фактов: {document.facts.length}
        {document.reviewer ? ` · проверил: ${document.reviewer}` : ""}
        {document.entity_ids.length > 0
          ? ` · сущностей создано: ${document.entity_ids.length}`
          : ""}
      </p>

      {expanded && (
        <>
          {document.facts.length === 0 ? (
            <p className="muted">Факты не найдены. Проверьте формат или загрузите другой файл.</p>
          ) : (
            <table className="table">
              <thead>
                <tr>
                  {document.status === "pending" && <th>В граф</th>}
                  <th>Тип</th><th>Значение</th><th>Источник</th>
                </tr>
              </thead>
              <tbody>
                {document.facts.map((fact, index) => (
                  <tr key={`${fact.type}-${fact.value}-${index}`}>
                    {document.status === "pending" && (
                      <td>
                        <input
                          type="checkbox"
                          checked={accepted.has(index)}
                          onChange={() => toggle(index)}
                          aria-label={`Подтвердить факт ${factLabel(fact)}`}
                        />
                      </td>
                    )}
                    <td>{factLabel(fact)}</td>
                    <td className="mono">{fact.value}</td>
                    <td className="muted small">{fact.source}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          {document.text_excerpt && (
            <details>
              <summary className="muted small">Фрагмент распознанного текста</summary>
              <pre className="mono small text-excerpt">{document.text_excerpt}</pre>
            </details>
          )}

          {document.status === "pending" ? (
            <>
              <textarea
                className="input"
                rows={2}
                placeholder="Комментарий проверяющего (необязательно)"
                value={note}
                onChange={(event) => setNote(event.target.value)}
              />
              <div className="filters-row">
                <button className="btn" disabled={review.isPending}
                        onClick={() => review.mutate("approved")}>
                  Подтвердить выбранные факты
                </button>
                <button className="btn ghost" disabled={review.isPending}
                        onClick={() => review.mutate("rejected")}>
                  Отклонить документ
                </button>
              </div>
              {review.error && (
                <p className="rejected-note">Не удалось сохранить решение: {String(review.error)}</p>
              )}
            </>
          ) : (
            <p className="muted small">
              Решение зафиксировано в журнале. {document.note ?? ""}
            </p>
          )}
        </>
      )}
    </div>
  );
}
