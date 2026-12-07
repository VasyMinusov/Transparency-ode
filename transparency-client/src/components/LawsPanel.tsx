// Нормативная база: акты и статьи + поиск по описанию нарушения.
// Корпус — конспекты статей; официальные тексты в систему не входят.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { primarySource } from "../data/sources";

export default function LawsPanel() {
  const [tab, setTab] = useState<"acts" | "search">("acts");
  const [q, setQ] = useState("");
  const [act, setAct] = useState("");
  const [openAct, setOpenAct] = useState<string | null>(null);

  const { data: laws, isLoading } = useQuery({
    queryKey: ["laws"],
    queryFn: () => primarySource().getLaws(),
  });
  const { data: corpus } = useQuery({
    queryKey: ["legal-acts"],
    queryFn: () => primarySource().getLegalActs(),
  });
  const { data: providers } = useQuery({
    queryKey: ["legal-providers"],
    queryFn: () => primarySource().getLegalProviders(),
  });
  const { data: search, isFetching: searching } = useQuery({
    queryKey: ["legal-search", q, act],
    queryFn: () => primarySource().getLegalSearch(q.trim(), act || undefined),
    enabled: q.trim().length >= 2,
    placeholderData: (prev) => prev,
  });

  if (isLoading) return <div className="card skeleton">Загружаем нормативную базу…</div>;

  return (
    <div>
      <div className="card">
        <h3>Нормативная база</h3>
        <p className="muted">
          Экспертная система ссылается на конкретные статьи. Корпус содержит
          конспекты норм; актуальную редакцию проверяйте в официальном источнике.
        </p>
        <div className="tabs-row">
          <button className={`tab ${tab === "acts" ? "active" : ""}`}
                  onClick={() => setTab("acts")}>Акты</button>
          <button className={`tab ${tab === "search" ? "active" : ""}`}
                  onClick={() => setTab("search")}>Поиск по статьям</button>
        </div>
        {providers?.providers.map((provider) => (
          <p className="muted small" key={provider.id}>
            <span className={`badge ${provider.status === "active" ? "low" : "medium"}`}>
              {provider.status === "active" ? "активен" : "точка входа"}
            </span>{" "}
            {provider.title}: {provider.detail}
          </p>
        ))}
        <p className="muted small">
          Корпус содержит конспекты норм. Официальные тексты актов в систему не входят.
        </p>
      </div>

      {tab === "acts" && (
        <>
          <div className="card">
            <p className="muted small">
              Актов: {laws?.length ?? 0} · статей в корпусе: {corpus?.grouped.reduce(
                (sum, group) => sum + group.articles.length, 0) ?? 0}
            </p>
          </div>
          {laws?.map((law) => {
            const group = corpus?.grouped.find((item) =>
              law.title.toLowerCase().includes(item.act.toLowerCase())
              || item.act_title.toLowerCase() === law.title.toLowerCase());
            return (
              <div className="card" key={law.id}>
                <h3>{law.title}</h3>
                <p className="muted">{law.annotation}</p>
                <p className="mono muted small">идентификатор: {law.id}</p>
                {group && (
                  <>
                    <button className="link small-link"
                            onClick={() => setOpenAct(openAct === group.act ? null : group.act)}>
                      {openAct === group.act ? "▾" : "▸"} Статьи корпуса ({group.articles.length})
                    </button>
                    {openAct === group.act && (
                      <div className="articles-list">
                        {group.articles.map((article) => (
                          <div className="article-card" key={article.id}>
                            <div className="article-head">
                              <b>{article.article} «{article.title}»</b>
                              <span className="mono muted small">{article.id}</span>
                            </div>
                            <p className="muted small">{article.excerpt}</p>
                          </div>
                        ))}
                      </div>
                    )}
                  </>
                )}
              </div>
            );
          })}
        </>
      )}

      {tab === "search" && (
        <>
          <div className="card">
            <div className="filters-row">
              <input
                className="input"
                placeholder="Опишите нарушение: «дача взятки посредник», «дробление закупок»…"
                value={q}
                onChange={(e) => setQ(e.target.value)}
              />
              <select className="input" value={act} onChange={(e) => setAct(e.target.value)}>
                <option value="">Все акты</option>
                {corpus?.grouped.map((group) => (
                  <option value={group.act} key={group.act}>{group.act_title}</option>
                ))}
              </select>
            </div>
            <p className="muted small">
              {q.trim().length < 2
                ? "Введите не менее 2 символов."
                : searching ? "Ищем статьи…" : `Найдено статей: ${search?.results.length ?? 0}.`}
            </p>
          </div>
          {search?.results.map((article) => (
            <div className="card" key={article.id}>
              <div className="article-head">
                <b>{article.act}, {article.article} «{article.title}»</b>
                <span className="mono muted small">
                  релевантность {(article.score * 100).toFixed(0)}%
                </span>
              </div>
              <p className="muted">{article.excerpt}</p>
              <p className="muted small">
                Конспект нормы. Не является официальным текстом акта.
              </p>
            </div>
          ))}
          {q.trim().length >= 2 && !searching && search?.results.length === 0 && (
            <div className="card">По запросу ничего не найдено. Попробуйте другую формулировку.</div>
          )}
        </>
      )}
    </div>
  );
}
