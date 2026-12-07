// Доменные типы приложения. UI работает только с ними —
// источник данных (сервер, будущие реестры) их маппит.

export type RiskLevel = "low" | "medium" | "high";

export interface EntitySummary {
  id: number;
  name: string;
  entity_type: string;
  external_id: string | null;
  attributes: Record<string, unknown>;
}

export interface Factor {
  name: string;
  value: number;
  contribution: number;
}

export interface CounterpartyRow {
  entity: EntitySummary;
  relation_types: string[];
  relation_count: number;
  total_amount: number;
  risk_score: number;
  risk_level: RiskLevel;
}

export interface Report {
  entity: EntitySummary;
  risk_score: number;
  risk_level: RiskLevel;
  factors: Factor[];
  hypothesis: string;
  data_note: string;
  counterparties: CounterpartyRow[];
  sources: string[];
  generated_at: string;
}

// ── Экспертная система ──
export interface Fact {
  name: string;
  value: string;
}

// Подобранная системой статья НПА (legal RAG: запрос из текста сигнала)
export interface ArticleMatch {
  id: string;
  act: string;
  act_title: string;
  article: string;
  title: string;
  excerpt: string;
  score: number;
}

export interface Indicator {
  rule: string;
  scheme: string;
  severity: "high" | "medium";
  description: string;
  law_refs: string[];
  action: string;        // что запросить у контрагента / какую проверку провести
  methodology: string;   // методическое основание (Минтруд / OCP / ГУСП)
  articles: ArticleMatch[];
}

export interface Signal extends Indicator {
  entity_id: number;
  entity_name: string;
  signal_key: string;     // стабильный ключ: правило + сущность + хэш фактов
  facts: Record<string, string>;
}

export type VerdictLevel = "critical" | "attention" | "normal";

export interface Verdict {
  entity_id: number;
  level: VerdictLevel;
  level_label: string;
  summary: string;
  recommendation: string;
  facts: Fact[];
  indicators: Indicator[];
  signals: Signal[];
  laws: string[];
}

export interface ContractFlag {
  code: string;
  label: string;
  severity: "medium" | "high";
}

export interface ContractRow {
  id: number;
  contract_number: string;
  date: string;
  amount: number;
  subject: string;
  customer: { id: number; name: string };
  supplier: { id: number; name: string };
  source: string;
  party_severity: "none" | "medium" | "high"; // риск сторон
  contract_flags: ContractFlag[];              // проверка самого контракта
  check_status: string; // "в_норме" | "средняя_степень" | "высокая_степень"
  severity: "none" | "medium" | "high";
}

export interface Bid {
  id: number;
  supplier: { id: number; name: string };
  price: number;
  is_winner: boolean;
  admitted: boolean;
}

export interface Tender {
  id: number;
  subject: string;
  procedure: string;
  date: string;
  submission_days: number;
  start_price: number;
  customer: { id: number; name: string };
  bids_count: number;
  winner: { id: number; name: string } | null;
  flags: string[];
  severity: "none" | "medium" | "high";
}

export interface TenderDetail extends Tender {
  bids: Bid[];
}

export interface ContractFilters {
  severity?: string;
  customer_id?: number;
  supplier_id?: number;
  q?: string;
  date_from?: string;
  date_to?: string;
  amount_min?: number;
  amount_max?: number;
  sort?: string;
  limit?: number;
  offset?: number;
}

export interface TenderFilters {
  severity?: string;
  flag?: string;
  customer_id?: number;
  q?: string;
  sort?: string;
  limit?: number;
  offset?: number;
}

export interface LegalProvider {
  id: string;
  title: string;
  status: string;
  detail: string;
}

export interface LawEntry {
  id: string;
  title: string;
  annotation: string;
}

export interface LegalArticle {
  id: string;
  article: string;
  title: string;
  excerpt: string;
  keywords: string;
}

export interface LegalActGroup {
  act: string;
  act_title: string;
  articles: LegalArticle[];
}

// ── Модели LLM ──
export interface LLMProviderStatus {
  id: "offline" | "ollama";
  title: string;
  requires_network: boolean;
  available: boolean;
  detail: string;
}

export interface LLMSettings {
  provider: "offline" | "ollama";
  ollama_url: string;
  ollama_model: string;
  providers: LLMProviderStatus[];
}

export interface LocalModel {
  name: string;
  size: number;
  modified_at: string;
}

export interface PullStatuses {
  pulls: Record<string, { status: string; detail?: string }>;
}

// ── Восходящий агент ──
export interface AgentFinding {
  type: string;
  description: string;
  related: string[];
  related_ids?: number[];
  facts?: Record<string, string | number>;
}

export interface AgentReport {
  narrative: string;
  findings: AgentFinding[];
  provider: string;
}

export interface AgentOverview extends AgentReport {
  entities_count: number;
  relations_count: number;
}

// ── Журнал решений ──
export type DecisionKind = "confirmed" | "rejected";
export type DecisionStatus = "new" | "in_review" | "confirmed" | "rejected";

export interface Decision {
  id: number;
  entity_id: number;
  signal_key: string;
  rule: string;
  author: string;
  decision: DecisionKind;
  status: DecisionStatus;
  comment: string;
  created_at: string;
  updated_at: string;
}

export interface NewDecision {
  entity_id: number;
  signal_key?: string;
  rule?: string;
  author?: string;
  status?: DecisionStatus;
  decision?: DecisionKind;
  comment: string;
}

export interface DecisionFilters {
  entity_id?: number;
  signal_key?: string;
  status?: DecisionStatus;
  author?: string;
  limit?: number;
  offset?: number;
}

// ── Метаданные контура ──
export interface SourceStatus {
  id: string;
  title: string;
  capabilities: string[];
  enabled: boolean;
  available: boolean;
  detail: string;
}

// ── Импорт реестров ──
export interface ImportField {
  key: string;
  label: string;
  type: "text" | "number" | "int" | "bool" | "date" | string;
  required: boolean;
  example: string;
  aliases: string[];
  description: string;
}

export interface ImportFormat {
  id: string;
  title: string;
  description: string;
  target: string;
  capabilities: string[];
  fields: ImportField[];
  required: string[];
  sample: Record<string, string>[];
  /** true — формат описан в коде и не редактируется через API. */
  builtin?: boolean;
  origin?: "builtin" | "custom" | string;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface RegistryFormatValidation {
  valid: boolean;
  errors: string[];
  format: ImportFormat | null;
}

// ── Роли и доступ ──
export type RoleId = "specialist" | "senior-specialist" | "admin" | "local-admin" | string;

export interface AuthProfile {
  role: RoleId | null;
  label: string;
  rank: number;
  permissions: string[];
  tokens_configured: boolean;
  local_mode: boolean;
}

export interface AuthRole {
  id: RoleId;
  label: string;
  rank: number;
  permissions: string[];
}

export interface AuthRoles {
  roles: AuthRole[];
  local_role: Omit<AuthRole, "rank">;
}

export interface ImportIssue {
  row: number;
  field: string;
  message: string;
  severity: "error" | "warning" | string;
}

export interface ImportPreview {
  format_id: string;
  filename: string;
  source?: "file" | "json" | string;
  file_format: string;
  columns: string[];
  mapping: Record<string, string | null>;
  missing_required: string[];
  ignored_columns: string[];
  row_count: number;
  valid_rows: number;
  invalid_rows: number;
  can_import: boolean;
  preview: Record<string, string>[];
  issues: ImportIssue[];
}

export interface ImportResult {
  id: number;
  format_id: string;
  filename: string;
  status: string;
  rows_total: number;
  rows_imported: number;
  rows_skipped: number;
  entities_created: number;
  relations_created: number;
  issues: ImportIssue[];
  created_at: string;
}

export interface ImportBatch {
  id: number;
  format_id: string;
  filename: string;
  source: string;
  status: string;
  rows_total: number;
  rows_imported: number;
  rows_skipped: number;
  entities_created: number;
  relations_created: number;
  issues: ImportIssue[];
  actor: string;
  created_at: string;
}

export interface Meta {
  app_version: string;
  dataset: "synthetic" | "mixed" | string;
  data_version: number;
  counts: { entities: number; relations: number; tenders: number; bids: number };
  sources: SourceStatus[];
  model: {
    name: string; version: string; trained_on: string;
    checksum?: string;
    features?: string[];
    metrics?: Record<string, number>;
    limitations?: string;
  };
  legal_corpus: { articles: number; acts: number };
  providers: { llm: LLMProviderStatus[]; legal: string; documents: string };
}

// ── Документы и очередь проверки ──
export interface DocumentFact {
  type: "inn" | "amount" | "date" | "organization" | "contract_number" | "person" | string;
  value: string;
  source: string;
}

export interface DocumentRow {
  id: number;
  filename: string;
  mime: string;
  size: number;
  sha256: string;
  status: "pending" | "approved" | "rejected" | string;
  facts: DocumentFact[];
  entity_ids: number[];
  text_excerpt: string;
  reviewer: string | null;
  note: string | null;
  uploaded_at: string;
  reviewed_at: string | null;
}

export interface DocumentReview {
  status: "approved" | "rejected";
  note?: string;
  accepted_indexes?: number[] | null;
}

// ── Декларации о доходах (синтетика, выключены по умолчанию) ──
export interface DeclarationFinding {
  code: string;
  title: string;
  severity: "high" | "medium" | string;
  description: string;
  law_refs: string[];
  action: string;
  methodology: string;
}

export interface DeclarationRow {
  id: number;
  person_external_id: string;
  person_name: string;
  year: number;
  income_total: number;
  expenses_total: number;
  property_value: number;
  liabilities_total: number;
  data_source: string;
  attributes: {
    synthetic?: boolean;
    position?: string;
    org_name?: string;
    org_inn?: string;
    relatives?: { name: string; relation: string }[];
    [key: string]: unknown;
  };
  findings: DeclarationFinding[];
}

// ── Русские подписи (в интерфейсе только русский язык) ──
export const FACTOR_LABELS: Record<string, string> = {
  degree: "число связей",
  betweenness: "роль посредника в сети",
  contracts_count: "число контрактов",
  weight_ratio: "концентрация сумм (максимум к среднему)",
};

export const SOURCE_LABELS: Record<string, string> = {
  "fastapi-local": "Локальный сервер данных",
  procurement_mock: "Макет реестра закупок (синтетические данные)",
};

export const SEVERITY_LABELS: Record<string, string> = {
  high: "Высокая степень",
  medium: "Средняя степень",
};

export const VERDICT_LEVEL_LABELS: Record<VerdictLevel, string> = {
  critical: "Требует немедленной проверки",
  attention: "Повышенное внимание",
  normal: "В норме",
};

// ── Граф сети ──
export interface GraphNode {
  id: number;
  name: string;
  entity_type: string;
  risk_score: number;
  risk_level: "low" | "medium" | "high";
}
export interface GraphEdge {
  source: number;
  target: number;
  relation_type: string;
  weight: number;
}
export interface GraphPayload {
  nodes: GraphNode[];
  edges: GraphEdge[];
}