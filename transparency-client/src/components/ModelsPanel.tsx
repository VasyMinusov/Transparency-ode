// Управление локальными моделями: просмотр, скачивание, удаление, выбор активной.
// Провайдеры: детерминированный режим и Ollama. Внешние облака не подключены.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { primarySource } from "../data/sources";
import type { LLMSettings, LocalModel } from "../data/types";

function formatSize(bytes?: number): string {
  if (!bytes) return "—";
  if (bytes >= 1e9) return `${(bytes / 1e9).toFixed(1)} ГБ`;
  return `${(bytes / 1e6).toFixed(0)} МБ`;
}

export default function ModelsPanel() {
  const qc = useQueryClient();
  const { data: settings, isLoading, error: settingsError } = useQuery({
    queryKey: ["llm-settings"],
    queryFn: () => primarySource().getLLMSettings(),
  });
  const { data: models, error: modelsError, isFetching: modelsLoading } = useQuery({
    queryKey: ["local-models"],
    queryFn: () => primarySource().getLocalModels(),
    retry: false,
    refetchInterval: 15000,
  });
  const { data: pulls } = useQuery({
    queryKey: ["model-pulls"],
    queryFn: () => primarySource().getPullStatuses(),
    refetchInterval: 3000,
  });

  const [pullName, setPullName] = useState("");
  const saveMutation = useMutation({
    mutationFn: (s: LLMSettings) => primarySource().setLLMSettings(s),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["llm-settings"] });
      qc.invalidateQueries({ queryKey: ["agent"] });
      qc.invalidateQueries({ queryKey: ["agent-overview"] });
    },
  });
  const pullMutation = useMutation({
    mutationFn: (model: string) => primarySource().pullModel(model),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["model-pulls"] }); setPullName(""); },
  });
  const deleteMutation = useMutation({
    mutationFn: (name: string) => primarySource().deleteModel(name),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["local-models"] }),
  });

  if (isLoading) return <div className="card skeleton">Загружаем настройки…</div>;
  if (settingsError || !settings) {
    return <div className="card"><p className="rejected-note">
      Не удалось загрузить настройки провайдеров: {String(settingsError)}
    </p></div>;
  }

  const ollamaDown = !!modelsError;
  const activeModel = settings.provider === "ollama" ? settings.ollama_model : null;

  return (
    <div>
      <div className="card">
        <h3>Модель озвучивания агента</h3>
        <p className="muted">
          Данные анализа (факты и сигналы) всегда формируются детерминированно.
          Модель только формулирует текст корреляций. Внешние облачные провайдеры
          намеренно не подключены: точка входа есть, реализация — по решению администратора.
        </p>
        <div className="provider-grid">
          {settings.providers.map((provider) => (
            <button
              key={provider.id}
              className={`provider-card ${settings.provider === provider.id ? "active" : ""}`}
              disabled={saveMutation.isPending || !provider.available}
              onClick={() => saveMutation.mutate({ ...settings, provider: provider.id })}
              title={provider.detail}
            >
              <b>{provider.title}</b>
              <span className={`badge ${provider.available ? "low" : "medium"}`}>
                {provider.available ? "доступен" : "недоступен"}
              </span>
              <span className="muted small">{provider.detail}</span>
              {settings.provider === provider.id && <span className="badge high">активен</span>}
            </button>
          ))}
        </div>
        {settings.providers.some((provider) => provider.requires_network) && (
          <p className="rejected-note">
            Один из провайдеров требует сеть: данные покинут контур. Включайте только
            с подтверждением администратора.
          </p>
        )}
        {saveMutation.error && (
          <p className="rejected-note">
            Не удалось переключить провайдера: {String(saveMutation.error)}
          </p>
        )}
        <p className="muted small">
          Внешний облачный провайдер: не подключён. Это осознанное ограничение текущего контура.
        </p>
      </div>

      <div className="card">
        <h3>Локальные модели (Ollama)</h3>
        {ollamaDown && (
          <p className="rejected-note">
            Ollama не запущен. Установите Ollama и выполните «ollama serve» —
            тогда здесь появятся локальные модели. Сейчас работает детерминированный режим.
          </p>
        )}
        {!ollamaDown && (
          <table className="table">
            <thead>
              <tr><th>Модель</th><th className="num">Размер</th><th>Изменена</th><th></th></tr>
            </thead>
            <tbody>
              {models?.models.map((model: LocalModel) => (
                <tr key={model.name}>
                  <td className="mono">
                    {model.name} {model.name === activeModel && <span className="badge low">активна</span>}
                  </td>
                  <td className="num">{formatSize(model.size)}</td>
                  <td className="muted">
                    {model.modified_at ? new Date(model.modified_at).toLocaleDateString("ru-RU") : "—"}
                  </td>
                  <td className="num">
                    {model.name !== activeModel && (
                      <button className="link" onClick={() => saveMutation.mutate(
                        { ...settings, provider: "ollama", ollama_model: model.name })}>
                        сделать активной
                      </button>
                    )}{" "}
                    <button className="link danger-link"
                            onClick={() => deleteMutation.mutate(model.name)}>
                      удалить
                    </button>
                  </td>
                </tr>
              ))}
              {models?.models.length === 0 && (
                <tr><td colSpan={4} className="muted">Моделей нет — скачайте первую ниже.</td></tr>
              )}
            </tbody>
          </table>
        )}
        {deleteMutation.error && (
          <p className="rejected-note">Не удалось удалить модель: {String(deleteMutation.error)}</p>
        )}
        <div className="pull-row">
          <input
            className="input"
            placeholder="Скачать модель, например: llama3.1:8b или qwen2.5:7b"
            value={pullName}
            onChange={(e) => setPullName(e.target.value)}
          />
          <button className="btn" disabled={!pullName.trim() || ollamaDown || pullMutation.isPending}
                  onClick={() => pullMutation.mutate(pullName.trim())}>
            Скачать
          </button>
        </div>
        {pullMutation.error && (
          <p className="rejected-note">Не удалось начать скачивание: {String(pullMutation.error)}</p>
        )}
        {pulls && Object.entries(pulls.pulls).length > 0 && (
          <div className="pull-statuses">
            {Object.entries(pulls.pulls).map(([name, status]) => (
              <p className="muted small" key={name}>
                {name}: {status.status === "running" ? "скачивание…"
                  : status.status === "done" ? "готова" : `ошибка (${status.detail})`}
              </p>
            ))}
          </div>
        )}
        {modelsLoading && <p className="muted small">Обновляем список…</p>}
      </div>
    </div>
  );
}
