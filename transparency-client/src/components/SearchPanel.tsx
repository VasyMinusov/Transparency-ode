// Поиск сущностей по названию / ИНН.
// Debounce 250 мс, клавиатура, история последних запросов, подсказки по типу.
import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { primarySource } from "../data/sources";

const HISTORY_KEY = "kp.search.history";

function loadHistory(): string[] {
  try {
    return JSON.parse(localStorage.getItem(HISTORY_KEY) ?? "[]").slice(0, 5);
  } catch {
    return [];
  }
}

export default function SearchPanel({ onSelect }: { onSelect: (id: number) => void }) {
  const [query, setQuery] = useState("");
  const [debounced, setDebounced] = useState("");
  const [active, setActive] = useState(0);
  const [history, setHistory] = useState<string[]>(loadHistory);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const timer = setTimeout(() => setDebounced(query.trim()), 250);
    return () => clearTimeout(timer);
  }, [query]);

  const { data, isFetching, error } = useQuery({
    queryKey: ["search", debounced],
    queryFn: () => primarySource().searchEntities(debounced),
    enabled: debounced.length > 1,
    placeholderData: (prev) => prev,
  });

  useEffect(() => { setActive(0); }, [data]);

  const remember = (value: string) => {
    const next = [value, ...history.filter((item) => item !== value)].slice(0, 5);
    setHistory(next);
    try { localStorage.setItem(HISTORY_KEY, JSON.stringify(next)); } catch { /* ignore */ }
  };

  const choose = (id: number) => {
    if (debounced) remember(debounced);
    onSelect(id);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    const items = data ?? [];
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((value) => Math.min(value + 1, Math.max(0, items.length - 1)));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((value) => Math.max(0, value - 1));
    } else if (event.key === "Enter" && items[active]) {
      event.preventDefault();
      choose(items[active].id);
    } else if (event.key === "Escape") {
      setQuery("");
      setDebounced("");
    }
  };

  return (
    <div className="panel">
      <h3>Поиск сущности</h3>
      <div className="search-input-row">
        <input
          ref={inputRef}
          className="input"
          placeholder="Название или ИНН…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={onKeyDown}
          aria-label="Поиск организации по названию или ИНН"
        />
        {query && (
          <button className="link" onClick={() => { setQuery(""); setDebounced(""); inputRef.current?.focus(); }}>
            очистить
          </button>
        )}
      </div>
      <div className="search-results" role="listbox" aria-label="Результаты поиска">
        {debounced.length <= 1 && (
          <>
            <p className="muted">Введите не менее 2 символов. Например: «Поставщик» или «7702».</p>
            {history.length > 0 && (
              <div className="history-row">
                <span className="muted small">Недавние:</span>
                {history.map((item) => (
                  <button className="chip" key={item} onClick={() => setQuery(item)}>{item}</button>
                ))}
              </div>
            )}
          </>
        )}
        {isFetching && <p className="muted">Поиск…</p>}
        {error && <p className="rejected-note">Ошибка поиска: {String(error)}</p>}
        {data?.length === 0 && !isFetching && <p className="muted">Ничего не найдено.</p>}
        {data?.map((entity, index) => (
          <button
            className={`search-item ${index === active ? "active" : ""}`}
            key={entity.id}
            role="option"
            aria-selected={index === active}
            onMouseEnter={() => setActive(index)}
            onClick={() => choose(entity.id)}
          >
            <span className="search-item-name">{entity.name}</span>
            <span className="search-item-meta">
              <span className={`badge ${entity.entity_type === "org" ? "low" : "medium"}`}>
                {entity.entity_type === "org" ? "организация" : "физическое лицо"}
              </span>
              <span className="mono muted">{entity.external_id ?? "ИНН нет"}</span>
            </span>
          </button>
        ))}
      </div>
    </div>
  );
}
