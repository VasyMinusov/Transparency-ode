// Лента сигналов: фильтры по степени/правилу/тексту и решение по каждому сигналу.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { primarySource, type SignalFilters } from "../data/sources";
import { SEVERITY_LABELS, type Decision, type Signal } from "../data/types";
import Expandable from "./Expandable";
import Markdown from "./Markdown";
import LegalArticles from "./LegalArticles";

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

export default function SignalsPanel({ onOpenEntity }: { onOpenEntity: (id: number) => void }) {
  const [severity, setSeverity] = useState("");
  const [rule, setRule] = useState("");
  const [q, setQ] = useState("");
  const [showNetwork, setShowNetwork] = useState(false);

  const filters: SignalFilters = {
    severity: severity || undefined,
    rule: rule || undefined,
    q: q.trim() || undefined,
    limit: 500,
  };

  const { data: signals, isLoading, error } = useQuery({
    queryKey: ["signals", filters],
    queryFn: () => primarySource().getSignals(filters),
    refetchInterval: 30000,
    placeholderData: (prev) => prev,
  });
  const { data: allSignals } = useQuery({
    queryKey: ["signals", "all-rules"],
    queryFn: () => primarySource().getSignals({ limit: 500 }),
  });
  const { data: overview } = useQuery({
    queryKey: ["agent-overview"],
    queryFn: () => primarySource().getAgentOverview(),
  });
  const { data: decisions } = useQuery({
    queryKey: ["decisions"],
    queryFn: () => primarySource().listDecisions({ limit: 500 }),
  });

  const rules = useMemo(
    () => [...new Set((allSignals ?? []).map((signal) => signal.rule))].sort(),
    [allSignals],
  );
  const bySignal = useMemo(() => {
    const map = new Map<string, Decision>();
    for (const decision of decisions ?? []) {
      if (decision.signal_key && !map.has(decision.signal_key)) {
        map.set(decision.signal_key, decision);
      }
    }
    return map;
  }, [decisions]);

  if (isLoading) return <div className="card skeleton">Формируем ленту сигналов…</div>;
  if (error) return <div className="card"><p className="rejected-note">Ошибка загрузки сигналов: {String(error)}</p></div>;

  return (
    <div>
      <div className="card">
        <h3>Лента сигналов</h3>
        <p className="muted">
          Каждый сигнал — результат срабатывания правила. Решение принимается
          по конкретному сигналу: у одной организации могут быть подтверждены одни
          признаки и отклонены другие.
        </p>
        <div className="filters-row">
          <input className="input" placeholder="Организация, схема или текст…"
                 value={q} onChange={(e) => setQ(e.target.value)} />
          <select className="input" value={severity}
                  onChange={(e) => setSeverity(e.target.value)}>
            <option value="">Любая степень</option>
            <option value="high">Высокая</option>
            <option value="medium">Средняя</option>
          </select>
          <select className="input" value={rule} onChange={(e) => setRule(e.target.value)}>
            <option value="">Все правила</option>
            {rules.map((item) => <option value={item} key={item}>{item}</option>)}
          </select>
        </div>
        <p className="muted small">
          Показано сигналов: {signals?.length ?? 0}.
        </p>
        {overview && (
          <div className="network-summary">
            <button className="link" onClick={() => setShowNetwork((value) => !value)}>
              {showNetwork ? "Скрыть сводку агента по сети" : "Сводка агента по сети: узлы и кластеры риска"}
            </button>
            {showNetwork && (
              <>
                <Markdown className="agent-narrative" text={overview.narrative} />
                <p className="muted small">
                  Сущностей в сети: {overview.entities_count}, связей: {overview.relations_count}.
                  Корреляции — гипотезы для проверки человеком.
                </p>
              </>
            )}
          </div>
        )}
      </div>

      {signals?.length === 0 && (
        <div className="card">По выбранным фильтрам сигналов нет.</div>
      )}
      {signals?.map((signal) => (
        <SignalCard
          key={signal.signal_key || `${signal.entity_id}-${signal.rule}-${signal.description}`}
          signal={signal}
          onOpen={onOpenEntity}
          decision={bySignal.get(signal.signal_key)}
        />
      ))}
      {(decisions?.length ?? 0) > 0 && (
        <p className="muted small">
          Решений в журнале: {decisions?.length}. История решений доступна в правой панели.
        </p>
      )}
    </div>
  );
}

function SignalCard({ signal: s, onOpen, decision }: {
  signal: Signal;
  onOpen: (id: number) => void;
  decision?: Decision;
}) {
  const qc = useQueryClient();
  const { data: laws } = useQuery({ queryKey: ["laws"], queryFn: () => primarySource().getLaws() });
  const [comment, setComment] = useState(decision?.comment ?? "");
  const [showHistory, setShowHistory] = useState(false);
  const { data: history } = useQuery({
    queryKey: ["decisions", "signal", s.signal_key],
    queryFn: () => primarySource().listDecisions({ signal_key: s.signal_key }),
    enabled: showHistory,
  });

  const mutation = useMutation({
    mutationFn: (status: "in_review" | "confirmed" | "rejected") =>
      primarySource().submitDecision({
        entity_id: s.entity_id,
        signal_key: s.signal_key,
        rule: s.rule,
        author: "аналитик",
        status,
        comment,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["decisions"] });
      qc.invalidateQueries({ queryKey: ["decisions", "signal", s.signal_key] });
    },
  });

  const lawTitle = (id: string) => laws?.find((law) => law.id === id)?.title ?? id;
  const status = decision?.status ?? "new";

  return (
    <div className={`card signal ${s.severity === "high" ? "signal-high" : ""}
                    ${status === "rejected" ? "signal-rejected" : ""}`}>
      <div className="signal-head">
        <span className={`badge ${s.severity === "high" ? "high" : "medium"}`}>
          {SEVERITY_LABELS[s.severity]}
        </span>
        <span className={`badge ${STATUS_CLASS[status]}`}>{STATUS_LABELS[status]}</span>
        <span className="mono muted small">{s.rule}</span>
        <button className="link" onClick={() => onOpen(s.entity_id)}
                title="Открыть отчёт и вердикт по сущности">
          {s.entity_name}
        </button>
      </div>
      <div className="signal-scheme">{s.scheme}</div>
      <p className="muted"><Expandable text={s.description} limit={260} /></p>
      <p className="methodology-line">Методическое основание: {s.methodology}</p>
      <LegalArticles articles={s.articles} />
      <div className="chips-row">
        {s.law_refs.map((law) => (
          <span className="chip" key={law} data-tip={lawTitle(law)}>{law}</span>
        ))}
      </div>

      <div className="decision-row">
        <input
          className="input"
          placeholder="Комментарий к решению"
          value={comment}
          onChange={(e) => setComment(e.target.value)}
        />
        <div className="btn-row">
          <button className="btn ghost" disabled={mutation.isPending}
                  onClick={() => mutation.mutate("in_review")}>
            В работу
          </button>
          <button className="btn" disabled={mutation.isPending}
                  onClick={() => mutation.mutate("confirmed")}>
            Подтвердить
          </button>
          <button className="btn ghost" disabled={mutation.isPending}
                  onClick={() => mutation.mutate("rejected")}>
            Отклонить
          </button>
        </div>
      </div>
      {mutation.error && (
        <p className="rejected-note">Не удалось сохранить решение: {String(mutation.error)}</p>
      )}
      {decision && (
        <p className="muted small">
          Текущее решение: {STATUS_LABELS[status]} · {decision.author || "автор не указан"} ·{" "}
          {new Date(decision.updated_at || decision.created_at).toLocaleString("ru-RU")}
          {decision.comment ? ` — «${decision.comment}»` : ""}
          {" · "}
          <button className="link" onClick={() => setShowHistory((value) => !value)}>
            {showHistory ? "скрыть историю" : "история"}
          </button>
        </p>
      )}
      {showHistory && (
        <div className="decision-history">
          {history?.length === 0 && <p className="muted small">Записей нет.</p>}
          {history?.map((item) => (
            <p className="muted small" key={item.id}>
              {new Date(item.created_at).toLocaleString("ru-RU")} · {STATUS_LABELS[item.status]}
              {item.comment ? ` — «${item.comment}»` : ""}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}
