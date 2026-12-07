// Слой абстракции над источниками данных.
//
// Чтобы подключить новый реестр (zakupki.gov.ru, кадровый реестр, декларации):
// 1. Реализуйте TransparencySource для него.
// 2. Добавьте экземпляр в SOURCES ниже.
// Интерфейс менять не нужно — он работает с доменными типами, а не с конкретным сервером.
import type {
  AgentOverview, AgentReport, AuthProfile, AuthRoles, ContractFilters, ContractRow,
  Decision, DecisionFilters, DeclarationRow, DocumentReview, DocumentRow, EntitySummary,
  ImportBatch, ImportFormat, ImportPreview, ImportResult, LawEntry, LegalActGroup,
  LegalArticle, LLMSettings, LegalProvider, LocalModel, Meta, NewDecision, PullStatuses,
  RegistryFormatValidation, Report, Signal, Tender, TenderDetail, TenderFilters, Verdict,
  GraphPayload,
} from "./types";
import { httpSource } from "./httpSource";

export interface SignalFilters {
  severity?: string;
  rule?: string;
  entity_id?: number;
  q?: string;
  limit?: number;
  offset?: number;
}

export type LegalSearchResult = LegalArticle & {
  act: string;
  act_title: string;
  score: number;
};

export interface TransparencySource {
  /** Стабильный идентификатор источника */
  readonly id: string;
  /** Название для интерфейса */
  readonly title: string;
  /** Поиск сущностей по названию / ИНН */
  searchEntities(query: string): Promise<EntitySummary[]>;
  /** Аналитический отчёт по сущности */
  getReport(entityId: number): Promise<Report>;
  /** Экспертный вердикт по сущности (цепочка: факты → признаки → сигналы → вердикт) */
  getVerdict(entityId: number): Promise<Verdict>;
  /** Лента сигналов по всем сущностям */
  getSignals(filters?: SignalFilters): Promise<Signal[]>;
  /** Реестр контрактов (по мере подключения реестров — полнота растёт) */
  getContracts(filters?: ContractFilters): Promise<ContractRow[]>;
  /** Процедуры закупок с индикаторами C1–C4 */
  getTenders(filters?: TenderFilters): Promise<Tender[]>;
  /** Карточка процедуры: заявки, допуск, победитель */
  getTender(id: number): Promise<TenderDetail>;
  /** Нормативно-правовая база */
  getLaws(): Promise<LawEntry[]>;
  /** Поиск по статьям корпуса НПА */
  getLegalSearch(query: string, act?: string): Promise<{
    query: string; act: string | null; results: LegalSearchResult[];
  }>;
  /** Акты, сгруппированные по статьям */
  getLegalActs(): Promise<{
    acts: { act: string; act_title: string; articles: number }[];
    grouped: LegalActGroup[];
  }>;
  /** Восходящий агент: корреляции в сети по сущности */
  getAgentReport(entityId: number): Promise<AgentReport>;
  /** Восходящий агент: сводка по всей сети */
  getAgentOverview(): Promise<AgentOverview>;
  /** Граф всей сети для визуализации */
  getGraph(): Promise<GraphPayload>;
  /** Метаданные контура: версии, объёмы, источники, провайдеры */
  getMeta(): Promise<Meta>;
  /** Настройки LLM */
  getLLMSettings(): Promise<LLMSettings>;
  setLLMSettings(s: LLMSettings): Promise<LLMSettings>;
  /** Провайдеры правового слоя */
  getLegalProviders(): Promise<{ providers: LegalProvider[] }>;
  /** Локальные модели (Ollama) */
  getLocalModels(): Promise<{ models: LocalModel[] }>;
  pullModel(model: string): Promise<{ model: string; status: string }>;
  getPullStatuses(): Promise<PullStatuses>;
  deleteModel(name: string): Promise<{ deleted: string }>;
  /** Журнал решений сотрудника */
  listDecisions(filters?: DecisionFilters): Promise<Decision[]>;
  /** Записать решение сотрудника (человек в контуре) */
  submitDecision(d: NewDecision): Promise<Decision>;
  /** Документы и очередь проверки извлечённых фактов */
  listDocuments(status?: string): Promise<DocumentRow[]>;
  uploadDocument(file: File): Promise<DocumentRow>;
  reviewDocument(id: number, review: DocumentReview): Promise<DocumentRow>;
  /** Синтетические декларации и гипотезы расхождений */
  getDeclarations(filters?: { year?: number; q?: string }): Promise<DeclarationRow[]>;
  /** Текущая роль токена и матрица прав */
  getAuthMe(): Promise<AuthProfile>;
  /** Справочник трёх ролей */
  getAuthRoles(): Promise<AuthRoles>;
  /** Каталог встроенных и пользовательских форматов реестров */
  getImportFormats(): Promise<{ formats: ImportFormat[] }>;
  /** Проверить JSON-схему формата без сохранения */
  validateRegistryFormat(schema: Record<string, unknown>): Promise<RegistryFormatValidation>;
  /** Создать пользовательский формат */
  createRegistryFormat(schema: Record<string, unknown>): Promise<ImportFormat>;
  /** Изменить пользовательский формат */
  updateRegistryFormat(
    formatId: string,
    schema: Record<string, unknown>,
  ): Promise<ImportFormat>;
  /** Удалить пользовательский формат */
  deleteRegistryFormat(formatId: string): Promise<void>;
  /** История загрузок реестров */
  getImportHistory(): Promise<ImportBatch[]>;
  /** Удалить запись истории (данные импорта не откатываются) */
  deleteImportBatch(batchId: number): Promise<{ deleted: number }>;
  /** Шаблон формата в CSV или JSON */
  getImportTemplate(formatId: string, fmt?: "csv" | "json"): Promise<Blob>;
  /** Предпросмотр файла без записи в БД */
  previewImport(
    formatId: string,
    file: File,
    mapping?: Record<string, string | null>,
  ): Promise<ImportPreview>;
  /** Импорт файла в БД */
  commitImport(
    formatId: string,
    file: File,
    mapping?: Record<string, string | null>,
  ): Promise<ImportResult>;
  /** Предпросмотр JSON-массива без файла */
  previewImportJson(
    formatId: string,
    rows: Record<string, unknown>[],
    mapping?: Record<string, string | null>,
    filename?: string,
  ): Promise<ImportPreview>;
  /** Импорт JSON-массива без файла */
  commitImportJson(
    formatId: string,
    rows: Record<string, unknown>[],
    mapping?: Record<string, string | null>,
    filename?: string,
  ): Promise<ImportResult>;
}

const SOURCES: TransparencySource[] = [
  httpSource,
  // будущие реестры: закупки, кадры, декларации — та же реализация контракта
];

export function getSources(): readonly TransparencySource[] {
  return SOURCES;
}

/**
 * Основной источник для интерфейса.
 * Когда подключится несколько реестров, здесь появится композит:
 * параллельные запросы + слияние ответов в один доменный результат.
 */
export function primarySource(): TransparencySource {
  return SOURCES[0];
}
