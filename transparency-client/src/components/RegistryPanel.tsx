// Реестры: техническое меню управления форматами и обработки выгрузок.
// JSON-схема описывает поля формата; JSON-массив можно проверить и импортировать
// без файла. Все операции выполняет локальный сервер, сеть не используется.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { primarySource } from "../data/sources";
import type { AuthProfile, ImportFormat, ImportPreview } from "../data/types";

const TARGET_LABELS: Record<string, string> = {
  relations: "Граф связей",
  tenders: "Процедуры",
  bids: "Заявки",
  declarations: "Декларации",
};

const TYPE_LABELS: Record<string, string> = {
  text: "текст",
  number: "число",
  int: "целое",
  bool: "да/нет",
  date: "дата",
};

type Tab = "formats" | "json" | "file" | "history";

function requiredLabel(format: ImportFormat): string {
  return format.fields
    .filter((field) => field.required)
    .map((field) => field.label)
    .join(", ");
}

function specToSchema(format: ImportFormat): Record<string, unknown> {
  return {
    id: format.id,
    title: format.title,
    description: format.description,
    target: format.target,
    capabilities: format.capabilities,
    fields: format.fields.map((field) => ({
      key: field.key,
      label: field.label,
      type: field.type,
      required: field.required,
      example: field.example,
      aliases: field.aliases,
      description: field.description,
    })),
    sample: format.sample,
  };
}

function blankSchema(): Record<string, unknown> {
  return {
    id: "custom_registry",
    title: "Новый реестр",
    description: "Пользовательский формат выгрузки",
    target: "relations",
    capabilities: ["relations"],
    fields: [
      {
        key: "source_name",
        label: "Источник",
        type: "text",
        required: true,
        example: "ООО «Пример»",
        aliases: ["источник"],
        description: "",
      },
      {
        key: "target_name",
        label: "Цель",
        type: "text",
        required: true,
        example: "ООО «Контрагент»",
        aliases: ["цель"],
        description: "",
      },
      {
        key: "relation_type",
        label: "Тип связи",
        type: "text",
        required: true,
        example: "связан_с",
        aliases: ["тип связи"],
        description: "",
      },
    ],
    sample: [{
      source_name: "ООО «Пример»",
      target_name: "ООО «Контрагент»",
      relation_type: "связан_с",
    }],
  };
}

function pretty(value: unknown): string {
  return JSON.stringify(value, null, 2);
}

function asRows(value: unknown): Record<string, unknown>[] {
  if (!Array.isArray(value)) {
    throw new Error("JSON должен быть массивом объектов");
  }
  if (!value.every((item) => item && typeof item === "object" && !Array.isArray(item))) {
    throw new Error("Каждый элемент JSON должен быть объектом");
  }
  return value as Record<string, unknown>[];
}

function mappingPayload(
  format: ImportFormat | undefined,
  mapping: Record<string, string>,
  auto = false,
): Record<string, string | null> {
  if (!format || auto || Object.keys(mapping).length === 0) return {};
  return Object.fromEntries(
    format.fields.map((field) => [field.key, mapping[field.key] ?? null]),
  );
}

function hasPermission(auth: AuthProfile | undefined, key: string): boolean {
  return Boolean(auth?.permissions.includes(key));
}

function PreviewDetails({
  format,
  preview,
  mapping,
  setMapping,
  busy,
  canImport,
  onCommit,
  onRecheck,
}: {
  format: ImportFormat;
  preview: ImportPreview;
  mapping: Record<string, string>;
  setMapping: (next: Record<string, string>) => void;
  busy: boolean;
  canImport: boolean;
  onCommit: () => void;
  onRecheck: () => void;
}) {
  return (
    <div className="registry-preview">
      <div className="registry-summary">
        <span className="badge low">строк: {preview.row_count}</span>
        <span className="badge low">корректных: {preview.valid_rows}</span>
        {preview.invalid_rows > 0 && (
          <span className="badge high">с ошибками: {preview.invalid_rows}</span>
        )}
        {preview.missing_required.length > 0 && (
          <span className="badge high">
            не сопоставлено: {preview.missing_required.length}
          </span>
        )}
        <span className="muted small">
          источник: {preview.source === "json" ? "JSON без файла" : preview.file_format}
        </span>
      </div>

      <h4 className="registry-subtitle">Сопоставление полей</h4>
      <div className="mapping-grid">
        {format.fields.map((field) => (
          <label className="mapping-row" key={field.key}>
            <span>
              {field.label}
              {field.required && <span className="required-mark"> *</span>}
            </span>
            <select
              className="input"
              value={mapping[field.key] ?? ""}
              onChange={(event) => {
                const next = { ...mapping };
                if (event.target.value) next[field.key] = event.target.value;
                else delete next[field.key];
                setMapping(next);
              }}
            >
              <option value="">— авто / не импортировать —</option>
              {preview.columns.map((column) => (
                <option key={column} value={column}>{column}</option>
              ))}
            </select>
          </label>
        ))}
      </div>
      {preview.ignored_columns.length > 0 && (
        <p className="muted small">
          Не используются: {preview.ignored_columns.join(", ")}
        </p>
      )}

      {preview.preview.length > 0 && (
        <>
          <h4 className="registry-subtitle">Предпросмотр</h4>
          <div className="table-scroll">
            <table className="table">
              <thead>
                <tr>
                  {format.fields.map((field) => <th key={field.key}>{field.label}</th>)}
                </tr>
              </thead>
              <tbody>
                {preview.preview.map((row, index) => (
                  <tr key={index}>
                    {format.fields.map((field) => (
                      <td key={field.key} className="mono small">
                        {row[field.key] || "—"}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {preview.issues.length > 0 && (
        <>
          <h4 className="registry-subtitle">Проверка</h4>
          <div className="import-issues">
            {preview.issues.slice(0, 20).map((issue, index) => (
              <p key={index} className={issue.severity === "error" ? "rejected-note" : "muted small"}>
                {issue.row > 0 ? `строка ${issue.row}: ` : ""}
                {issue.message}
              </p>
            ))}
            {preview.issues.length > 20 && (
              <p className="muted small">… ещё {preview.issues.length - 20}</p>
            )}
          </div>
        </>
      )}

      <div className="filters-row">
        <button className="btn" disabled={!preview.can_import || busy || !canImport}
                onClick={onCommit}>
          Импортировать
        </button>
        <button className="btn ghost" disabled={busy} onClick={onRecheck}>
          Проверить снова
        </button>
        {!canImport && (
          <span className="muted small">
            Импорт доступен старшему специалисту и администратору.
          </span>
        )}
      </div>
    </div>
  );
}

export default function RegistryPanel() {
  const qc = useQueryClient();
  const formatsQuery = useQuery({
    queryKey: ["import-formats"],
    queryFn: () => primarySource().getImportFormats(),
    staleTime: 60_000,
  });
  const historyQuery = useQuery({
    queryKey: ["import-history"],
    queryFn: () => primarySource().getImportHistory(),
    refetchInterval: 30_000,
  });
  const metaQuery = useQuery({
    queryKey: ["meta"],
    queryFn: () => primarySource().getMeta(),
    staleTime: 60_000,
  });
  const authQuery = useQuery({
    queryKey: ["auth-me"],
    queryFn: () => primarySource().getAuthMe(),
    staleTime: 30_000,
  });

  const formats = formatsQuery.data?.formats ?? [];
  const auth = authQuery.data;
  const canManage = hasPermission(auth, "registries.manage");
  const canImport = canManage || hasPermission(auth, "imports");

  const [tab, setTab] = useState<Tab>("formats");
  const [selectedId, setSelectedId] = useState("contracts");
  const [editorId, setEditorId] = useState<string | null>("contracts");
  const [editor, setEditor] = useState("");
  const [validation, setValidation] = useState<string[]>([]);
  const [formatMessage, setFormatMessage] = useState("");
  const [formatError, setFormatError] = useState("");

  const [jsonFormatId, setJsonFormatId] = useState("relations");
  const [jsonText, setJsonText] = useState("");
  const [jsonPreview, setJsonPreview] = useState<ImportPreview | null>(null);
  const [jsonMapping, setJsonMapping] = useState<Record<string, string>>({});

  const [file, setFile] = useState<File | null>(null);
  const [filePreview, setFilePreview] = useState<ImportPreview | null>(null);
  const [fileMapping, setFileMapping] = useState<Record<string, string>>({});

  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const format = useMemo(
    () => formats.find((item) => item.id === selectedId) ?? formats[0],
    [formats, selectedId],
  );
  const jsonFormat = useMemo(
    () => formats.find((item) => item.id === jsonFormatId) ?? formats[0],
    [formats, jsonFormatId],
  );

  // Редактор заполняется при смене формата. Фоновое обновление каталога
  // и очистка textarea не должны затирать несохранённые правки.
  const loadedFormat = useRef<string | null>(null);
  const loadedJsonFormat = useRef<string | null>(null);

  useEffect(() => {
    if (!format || editorId === null || loadedFormat.current === format.id) return;
    loadedFormat.current = format.id;
    setEditorId(format.id);
    setEditor(pretty(specToSchema(format)));
    setValidation([]);
    setFormatError("");
    setFormatMessage("");
  }, [format, editorId]);

  useEffect(() => {
    if (!jsonFormat || loadedJsonFormat.current === jsonFormat.id) return;
    loadedJsonFormat.current = jsonFormat.id;
    setJsonText(pretty(jsonFormat.sample.length ? jsonFormat.sample : [{}]));
  }, [jsonFormat]);

  const chooseJsonFormat = (id: string) => {
    const next = formats.find((item) => item.id === id);
    loadedJsonFormat.current = id;
    setJsonFormatId(id);
    setJsonText(pretty(next?.sample.length ? next.sample : [{}]));
    setJsonPreview(null);
    setJsonMapping({});
  };

  const invalidateFormats = async () => {
    await qc.invalidateQueries({ queryKey: ["import-formats"] });
  };
  const invalidateData = async () => {
    for (const key of ["import-history", "meta", "graph", "signals",
      "contracts", "tenders", "declarations", "agent-overview"]) {
      await qc.invalidateQueries({ queryKey: [key] });
    }
  };

  const refreshAuth = () => qc.invalidateQueries({ queryKey: ["auth-me"] });

  const pickFormat = (item: ImportFormat) => {
    setSelectedId(item.id);
    setEditorId(item.id);
    setEditor(pretty(specToSchema(item)));
    setValidation([]);
    setFormatError("");
    setFormatMessage("");
  };

  const newFormat = () => {
    setEditorId(null);
    setEditor(pretty(blankSchema()));
    setValidation([]);
    setFormatError("");
    setFormatMessage("Заполните JSON-схему и нажмите «Создать формат».");
  };

  const parseEditor = (): Record<string, unknown> => {
    try {
      const parsed = JSON.parse(editor);
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error("схема должна быть JSON-объектом");
      }
      return parsed as Record<string, unknown>;
    } catch (exc) {
      throw new Error(`JSON-схема: ${String(exc)}`);
    }
  };

  const validateSchema = async () => {
    setBusy("validate");
    setFormatError("");
    setFormatMessage("");
    setValidation([]);
    try {
      const schema = parseEditor();
      const result = await primarySource().validateRegistryFormat(schema);
      setValidation(result.errors);
      setFormatMessage(result.valid ? "Схема корректна." : "Схема содержит ошибки.");
    } catch (exc) {
      setFormatError(String(exc));
    } finally {
      setBusy(null);
    }
  };

  const saveFormat = async () => {
    setBusy("save");
    setFormatError("");
    setFormatMessage("");
    setValidation([]);
    try {
      const schema = parseEditor();
      const saved = editorId
        ? await primarySource().updateRegistryFormat(editorId, schema)
        : await primarySource().createRegistryFormat(schema);
      setFormatMessage(
        editorId ? `Формат «${saved.title}» обновлён.` : `Формат «${saved.title}» создан.`,
      );
      await invalidateFormats();
      setSelectedId(saved.id);
      setEditorId(saved.id);
      setEditor(pretty(specToSchema(saved)));
    } catch (exc) {
      setFormatError(String(exc));
    } finally {
      setBusy(null);
    }
  };

  const removeFormat = async () => {
    if (!format || format.builtin) return;
    if (!window.confirm(`Удалить формат «${format.title}»? История импорта сохранится.`)) {
      return;
    }
    setBusy("delete");
    setFormatError("");
    try {
      await primarySource().deleteRegistryFormat(format.id);
      setFormatMessage(`Формат «${format.title}» удалён.`);
      await invalidateFormats();
      setSelectedId("contracts");
    } catch (exc) {
      setFormatError(String(exc));
    } finally {
      setBusy(null);
    }
  };

  const downloadTemplate = async (fmt: "csv" | "json") => {
    if (!format) return;
    setBusy("template");
    setError("");
    try {
      const blob = await primarySource().getImportTemplate(format.id, fmt);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${format.id}_template.${fmt}`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (exc) {
      setError(String(exc));
    } finally {
      setBusy(null);
    }
  };

  const applyPreview = (
    result: ImportPreview,
    setMapping: (next: Record<string, string>) => void,
  ) => {
    setMapping(Object.fromEntries(
      Object.entries(result.mapping).filter(([, value]) => Boolean(value)),
    ) as Record<string, string>);
  };

  const runJsonPreview = async () => {
    if (!jsonFormat) return;
    setBusy("json-preview");
    setError("");
    setMessage("");
    try {
      const rows = asRows(JSON.parse(jsonText));
      const result = await primarySource().previewImportJson(
        jsonFormat.id,
        rows,
        mappingPayload(jsonFormat, jsonMapping),
        "inline.json",
      );
      setJsonPreview(result);
      applyPreview(result, setJsonMapping);
    } catch (exc) {
      setJsonPreview(null);
      setError(String(exc));
    } finally {
      setBusy(null);
    }
  };

  const runJsonImport = async () => {
    if (!jsonFormat || !jsonPreview?.can_import) return;
    setBusy("json-commit");
    setError("");
    setMessage("");
    try {
      const rows = asRows(JSON.parse(jsonText));
      const result = await primarySource().commitImportJson(
        jsonFormat.id,
        rows,
        mappingPayload(jsonFormat, jsonMapping),
        "inline.json",
      );
      setMessage(
        `Импортировано строк: ${result.rows_imported}, пропущено: ${result.rows_skipped}. ` +
        `Создано сущностей: ${result.entities_created}, связей: ${result.relations_created}.`,
      );
      setJsonPreview(null);
      await invalidateData();
    } catch (exc) {
      setError(String(exc));
    } finally {
      setBusy(null);
    }
  };

  const runFilePreview = async (auto = false) => {
    if (!file || !format) return;
    setBusy("file-preview");
    setError("");
    setMessage("");
    try {
      const result = await primarySource().previewImport(
        format.id, file, mappingPayload(format, fileMapping, auto),
      );
      setFilePreview(result);
      applyPreview(result, setFileMapping);
    } catch (exc) {
      setFilePreview(null);
      setError(String(exc));
    } finally {
      setBusy(null);
    }
  };

  const runFileImport = async () => {
    if (!file || !format || !filePreview?.can_import) return;
    setBusy("file-commit");
    setError("");
    setMessage("");
    try {
      const result = await primarySource().commitImport(
        format.id, file, mappingPayload(format, fileMapping),
      );
      setMessage(
        `Импортировано строк: ${result.rows_imported}, пропущено: ${result.rows_skipped}. ` +
        `Создано сущностей: ${result.entities_created}, связей: ${result.relations_created}.`,
      );
      setFilePreview(null);
      setFile(null);
      setFileMapping({});
      await invalidateData();
    } catch (exc) {
      setError(String(exc));
    } finally {
      setBusy(null);
    }
  };

  const removeBatch = async (batchId: number) => {
    if (!window.confirm("Удалить запись истории? Данные импорта останутся в базе.")) return;
    setBusy(`history-${batchId}`);
    setError("");
    try {
      await primarySource().deleteImportBatch(batchId);
      await qc.invalidateQueries({ queryKey: ["import-history"] });
    } catch (exc) {
      setError(String(exc));
    } finally {
      setBusy(null);
    }
  };

  if (formatsQuery.isLoading) {
    return <div className="card skeleton">Загружаем форматы реестров…</div>;
  }
  if (formatsQuery.error || !format) {
    return (
      <div className="card">
        <p className="rejected-note">
          Не удалось загрузить каталог форматов: {String(formatsQuery.error)}
        </p>
      </div>
    );
  }

  return (
    <div>
      <div className="card">
        <div className="signal-head">
          <h3>Управление реестрами</h3>
          <span className="badge medium">технический раздел</span>
        </div>
        <p className="muted">
          Форматы выгрузок, JSON-схемы, предпросмотр и импорт. Новый реестр
          описывается JSON-схемой и сразу доступен для обработки. Файл и JSON
          разбирает локальный сервер, сеть не используется.
        </p>
        <div className="registry-summary">
          <span className={`badge ${auth?.role ? "low" : "medium"}`}>
            роль: {auth?.label ?? "определяется…"}
          </span>
          <span className="muted small">
            {canImport ? "импорт разрешён" : "только просмотр"}
            {canManage ? " · управление форматами разрешено" : ""}
          </span>
          {!auth?.tokens_configured && (
            <span className="muted small">локальный режим: проверки токенов выключены</span>
          )}
          {auth?.tokens_configured && (
            <button className="link small-link" onClick={() => void refreshAuth()}>
              обновить роль
            </button>
          )}
        </div>
        {metaQuery.data && (
          <>
            <div className="registry-summary">
              {metaQuery.data.sources.map((source) => (
                <span className={`chip ${source.enabled ? "chip-on" : ""}`} key={source.id}>
                  {source.title}: {source.enabled ? "включён" : "выключен"}
                </span>
              ))}
            </div>
            <p className="muted small">
              Встроенные источники включаются переменной{" "}
              <span className="mono">APP_ENABLED_SOURCES</span>. Пользовательские
              форматы хранятся в таблице{" "}
              <span className="mono">registry_formats</span>.
            </p>
          </>
        )}
        <div className="registry-tabs" role="tablist" aria-label="Разделы управления реестрами">
          {([
            ["formats", "Форматы и JSON-схемы"],
            ["json", "Обработка JSON"],
            ["file", "Файл"],
            ["history", "История импорта"],
          ] as [Tab, string][]).map(([key, label]) => (
            <button
              key={key}
              role="tab"
              aria-selected={tab === key}
              className={`btn ghost ${tab === key ? "active" : ""}`}
              onClick={() => setTab(key)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {tab === "formats" && (
        <>
          <div className="card">
            <div className="signal-head">
              <h3>Каталог форматов</h3>
              <button className="btn ghost" onClick={newFormat} disabled={!canManage}>
                Новый формат
              </button>
            </div>
            <div className="registry-grid">
              {formats.map((item) => (
                <button
                  key={item.id}
                  className={`registry-card ${format.id === item.id ? "active" : ""}`}
                  onClick={() => pickFormat(item)}
                >
                  <b>{item.title}</b>
                  <span className="muted small">
                    {TARGET_LABELS[item.target] ?? item.target} · полей: {item.fields.length}
                  </span>
                  <span className="muted small mono">{item.id}</span>
                  <span className={`badge ${item.builtin ? "low" : "medium"}`}>
                    {item.builtin ? "встроенный" : "пользовательский"}
                  </span>
                </button>
              ))}
            </div>
          </div>

          <div className="card">
            <div className="signal-head">
              <h3>JSON-схема формата</h3>
              <button className="link" onClick={() => void downloadTemplate("csv")}
                      disabled={busy !== null}>
                шаблон CSV
              </button>
              <button className="link" onClick={() => void downloadTemplate("json")}
                      disabled={busy !== null}>
                шаблон JSON
              </button>
            </div>
            <p className="muted small">
              {editorId
                ? <>Редактируется <span className="mono">{editorId}</span>.
                    {format.builtin ? " Встроенный формат только для чтения." : ""}</>
                : <>Новый формат: задайте уникальный <span className="mono">id</span>.</>}
              {" "}Обязательные поля: {requiredLabel(format) || "—"}.
            </p>
            <textarea
              className="input mono registry-json"
              aria-label="JSON-схема формата"
              spellCheck={false}
              value={editor}
              onChange={(event) => setEditor(event.target.value)}
              rows={18}
            />
            <div className="filters-row">
              <button className="btn ghost" onClick={() => void validateSchema()}
                      disabled={busy !== null}>
                {busy === "validate" ? "Проверяем…" : "Проверить JSON"}
              </button>
              <button className="btn" onClick={() => void saveFormat()}
                      disabled={busy !== null || !canManage || (format.builtin && Boolean(editorId))}>
                {busy === "save" ? "Сохраняем…" : editorId ? "Сохранить" : "Создать формат"}
              </button>
              <button className="btn ghost" onClick={() => void removeFormat()}
                      disabled={busy !== null || !canManage || Boolean(format.builtin) || !editorId}>
                Удалить формат
              </button>
              {!canManage && (
                <span className="muted small">
                  Управление форматами доступно администратору.
                </span>
              )}
            </div>
            {validation.length > 0 && (
              <div className="import-issues">
                {validation.map((item, index) => (
                  <p key={index} className="rejected-note">{item}</p>
                ))}
              </div>
            )}
            {formatMessage && <p className="muted small">{formatMessage}</p>}
            {formatError && <p className="rejected-note">{formatError}</p>}
            <h4 className="registry-subtitle">Поля выбранного формата</h4>
            <table className="table">
              <thead>
                <tr><th>Поле</th><th>Тип</th><th>Обязательно</th><th>Пример</th><th>Синонимы</th></tr>
              </thead>
              <tbody>
                {format.fields.map((field) => (
                  <tr key={field.key}>
                    <td>
                      <div>{field.label}</div>
                      <span className="mono muted small">{field.key}</span>
                    </td>
                    <td className="muted">{TYPE_LABELS[field.type] ?? field.type}</td>
                    <td>{field.required ? <span className="badge medium">да</span> : "—"}</td>
                    <td className="mono small">{field.example || "—"}</td>
                    <td className="muted small">{field.aliases.slice(0, 4).join(", ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {tab === "json" && (
        <div className="card">
          <h3>Обработка JSON без файла</h3>
          <p className="muted small">
            Вставьте JSON-массив объектов. Сервер сопоставит ключи с полями формата,
            проверит типы и покажет ошибки до записи в базу.
          </p>
          <label className="mapping-row">
            <span>Формат обработки</span>
            <select
              className="input"
              aria-label="Формат обработки JSON"
              value={jsonFormat?.id ?? ""}
              onChange={(event) => chooseJsonFormat(event.target.value)}
            >
              {formats.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.title} ({item.id})
                </option>
              ))}
            </select>
          </label>
          <textarea
            className="input mono registry-json"
            aria-label="JSON-массив для обработки"
            spellCheck={false}
            value={jsonText}
            onChange={(event) => {
              setJsonText(event.target.value);
              setJsonPreview(null);
            }}
            rows={14}
          />
          <div className="filters-row">
            <button className="btn" onClick={() => void runJsonPreview()}
                    disabled={busy !== null || !jsonFormat}>
              {busy === "json-preview" ? "Разбираем…" : "Проверить JSON"}
            </button>
            <button className="btn ghost" onClick={() => setJsonText(pretty(
              jsonFormat?.sample.length ? jsonFormat.sample : [{}],
            ))}
                    disabled={busy !== null}>
              Подставить пример
            </button>
          </div>
          {jsonPreview && jsonFormat && (
            <PreviewDetails
              format={jsonFormat}
              preview={jsonPreview}
              mapping={jsonMapping}
              setMapping={setJsonMapping}
              busy={busy !== null}
              canImport={canImport}
              onCommit={() => void runJsonImport()}
              onRecheck={() => void runJsonPreview()}
            />
          )}
        </div>
      )}

      {tab === "file" && (
        <div className="card">
          <h3>Импорт файла</h3>
          <p className="muted small">
            CSV с разделителем «;», «,» или tab, либо JSON-массив объектов. До 10 МБ
            и 50 000 строк. Обязательные поля: {requiredLabel(format) || "—"}.
          </p>
          <label className="mapping-row">
            <span>Формат файла</span>
            <select
              className="input"
              aria-label="Формат файла"
              value={format.id}
              onChange={(event) => pickFormat(
                formats.find((item) => item.id === event.target.value) ?? format,
              )}
            >
              {formats.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.title} ({item.id})
                </option>
              ))}
            </select>
          </label>
          <div className="filters-row">
            <input
              className="input"
              type="file"
              accept=".csv,.json,.txt"
              aria-label="Файл выгрузки реестра"
              onChange={(event) => {
                setFile(event.target.files?.[0] ?? null);
                setFilePreview(null);
                setFileMapping({});
              }}
            />
            <button className="btn" disabled={!file || busy !== null}
                    onClick={() => void runFilePreview(false)}>
              {busy === "file-preview" ? "Проверяем…" : "Проверить файл"}
            </button>
            <button className="btn ghost" disabled={!file || busy !== null}
                    onClick={() => void runFilePreview(true)}>
              Сопоставить автоматически
            </button>
          </div>
          {filePreview && (
            <PreviewDetails
              format={format}
              preview={filePreview}
              mapping={fileMapping}
              setMapping={setFileMapping}
              busy={busy !== null}
              canImport={canImport}
              onCommit={() => void runFileImport()}
              onRecheck={() => void runFilePreview()}
            />
          )}
        </div>
      )}

      {tab === "history" && (
        <div className="card">
          <h3>История импорта</h3>
          {historyQuery.isLoading && <p className="muted">Загружаем историю…</p>}
          {historyQuery.error && (
            <p className="rejected-note">
              Не удалось загрузить историю: {String(historyQuery.error)}
            </p>
          )}
          {historyQuery.data?.length === 0 && (
            <p className="muted">Загрузок ещё не было.</p>
          )}
          {!!historyQuery.data?.length && (
            <div className="table-scroll">
              <table className="table">
                <thead>
                  <tr>
                    <th>Дата</th><th>Формат</th><th>Файл</th><th className="num">Строк</th>
                    <th className="num">Импорт</th><th className="num">Пропуск</th>
                    <th className="num">Связей</th><th>Статус</th><th>Автор</th>
                    {canManage && <th />}
                  </tr>
                </thead>
                <tbody>
                  {historyQuery.data.map((row) => (
                    <tr key={row.id}>
                      <td className="muted small">
                        {new Date(row.created_at).toLocaleString("ru-RU")}
                      </td>
                      <td className="mono small">{row.format_id}</td>
                      <td>{row.filename}</td>
                      <td className="num">{row.rows_total}</td>
                      <td className="num">{row.rows_imported}</td>
                      <td className="num">{row.rows_skipped}</td>
                      <td className="num">{row.relations_created}</td>
                      <td>
                        <span className={`badge ${row.status === "completed" ? "low" : "medium"}`}>
                          {row.status === "completed" ? "готово" : "частично"}
                        </span>
                      </td>
                      <td className="muted small">{row.actor || "—"}</td>
                      {canManage && (
                        <td>
                          <button className="link small-link"
                                  disabled={busy === `history-${row.id}`}
                                  onClick={() => void removeBatch(row.id)}>
                            удалить
                          </button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {error && <p className="rejected-note">{error}</p>}
      {message && <p className="muted small">{message}</p>}
    </div>
  );
}
