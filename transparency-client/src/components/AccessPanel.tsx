// Доступ к API: токен хранится в защищённом хранилище ОС и не попадает в localStorage.
// В браузере токен живёт только в памяти текущей сессии.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import {
  clearApiToken,
  getApiToken,
  saveApiToken,
} from "../data/auth";
import { primarySource } from "../data/sources";

const PERMISSION_LABELS: Record<string, string> = {
  read: "чтение",
  decisions: "решения",
  documents: "документы",
  imports: "импорт реестров",
  "registries.manage": "управление форматами",
  settings: "настройки",
  audit: "аудит",
  load: "загрузка данных",
};

export default function AccessPanel() {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [token, setToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [secure, setSecure] = useState<boolean | null>(null);
  const [active, setActive] = useState(() => Boolean(getApiToken()));

  const authQuery = useQuery({
    queryKey: ["auth-me"],
    queryFn: () => primarySource().getAuthMe(),
    staleTime: 30_000,
  });
  const rolesQuery = useQuery({
    queryKey: ["auth-roles"],
    queryFn: () => primarySource().getAuthRoles(),
    staleTime: 5 * 60_000,
  });

  const profile = authQuery.data;
  const recognized = Boolean(profile?.role);
  const badgeLabel = profile?.local_mode
    ? "локальный режим"
    : recognized
      ? profile?.label ?? "роль определена"
      : active
        ? "токен не распознан"
        : "токен не задан";

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    try {
      const result = await saveApiToken(token);
      setSecure(result.secure);
      setMessage(result.detail);
      setActive(true);
      setToken("");
      await qc.invalidateQueries({ queryKey: ["auth-me"] });
    } catch (error) {
      setMessage(String(error));
    } finally {
      setBusy(false);
    }
  };

  const clear = async () => {
    setBusy(true);
    setMessage("");
    await clearApiToken();
    setActive(false);
    setSecure(null);
    setMessage("Токен удалён из памяти и хранилища ОС.");
    await qc.invalidateQueries({ queryKey: ["auth-me"] });
    setBusy(false);
  };

  return (
    <div className="access-panel">
      <button
        className="link small-link"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
      >
        {open ? "▾" : "▸"} Доступ к API
      </button>
      <span className={`badge ${recognized || profile?.local_mode ? "low" : "medium"}`}>
        {badgeLabel}
      </span>

      {open && (
        <form className="access-form" onSubmit={save}>
          <p className="muted small">
            Токен нужен, если сервер включает роли. Хранится в защищённом
            хранилище ОС, не в браузере.
          </p>
          {rolesQuery.data && (
            <div className="access-roles">
              <p className="muted small">Три роли:</p>
              <ul className="muted small">
                {rolesQuery.data.roles.map((role) => (
                  <li key={role.id}>
                    <b>{role.label}</b>:{" "}
                    {role.permissions
                      .map((item) => PERMISSION_LABELS[item] ?? item)
                      .join(", ")}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <input
            className="input"
            type="password"
            autoComplete="off"
            aria-label="Токен API"
            placeholder="Токен специалиста, старшего специалиста или администратора"
            value={token}
            onChange={(event) => setToken(event.target.value)}
          />
          <div className="btn-row">
            <button className="btn" type="submit" disabled={busy || !token.trim()}>
              Сохранить
            </button>
            <button className="btn ghost" type="button" disabled={busy || !active}
                    onClick={clear}>
              Удалить
            </button>
          </div>
          {message && (
            <p className={`small ${secure === false ? "rejected-note" : "muted"}`}>
              {message}
            </p>
          )}
          {authQuery.error && (
            <p className="rejected-note small">
              Роль не определена: {String(authQuery.error)}
            </p>
          )}
        </form>
      )}
    </div>
  );
}
