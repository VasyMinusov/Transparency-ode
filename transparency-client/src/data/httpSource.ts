// Реализация TransparencySource поверх локального сервера (FastAPI).
// Единственное место, где знают про HTTP и формат сервера.
import type { TransparencySource } from "./sources";
import { getApiToken } from "./auth";
import { apiBase } from "./config";
import type {
  AgentOverview, AgentReport, AuthProfile, AuthRoles, ContractFilters, ContractRow,
  Decision, DecisionFilters, DeclarationRow, DocumentReview, DocumentRow, EntitySummary,
  ImportBatch, ImportFormat, ImportPreview, ImportResult, LawEntry, LegalActGroup,
  LegalArticle, LLMSettings, LegalProvider, LocalModel, Meta, NewDecision, PullStatuses,
  RegistryFormatValidation, Report, Signal, Tender, TenderDetail, TenderFilters, Verdict,
  GraphPayload,
} from "./types";

const MUTATING = new Set(["POST", "PUT", "PATCH", "DELETE"]);

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const method = (init?.method ?? "GET").toUpperCase();
  const headers = new Headers(init?.headers);
  const token = getApiToken();
  if (token && MUTATING.has(method)) {
    headers.set("X-API-Token", token);
  }
  const resp = await fetch(`${apiBase()}${path}`, { ...init, headers });
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const body = await resp.json();
      if (body?.detail) detail = typeof body.detail === "string"
        ? body.detail
        : JSON.stringify(body.detail);
    } catch { /* тело не JSON */ }
    throw new Error(`${path}: ${detail}`);
  }
  if (resp.status === 204) return undefined as T;
  return resp.json() as Promise<T>;
}

function qs(params: object): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "" && value !== null) {
      search.set(key, String(value));
    }
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export const httpSource: TransparencySource = {
  id: "fastapi-local",
  title: "Локальный сервер данных",

  searchEntities: (query: string) =>
    req<EntitySummary[]>(`/entities?q=${encodeURIComponent(query)}`),

  getReport: (entityId: number) => req<Report>(`/entities/${entityId}/report`),

  getVerdict: (entityId: number) => req<Verdict>(`/entities/${entityId}/verdict`),

  getSignals: (filters = {}) => req<Signal[]>(`/signals${qs(filters)}`),

  getContracts: (filters: ContractFilters = {}) =>
    req<ContractRow[]>(`/contracts${qs(filters)}`),

  getTenders: (filters: TenderFilters = {}) =>
    req<Tender[]>(`/tenders${qs(filters)}`),

  getTender: (id: number) => req<TenderDetail>(`/tenders/${id}`),

  getLaws: () => req<LawEntry[]>("/laws"),

  getLegalSearch: (query: string, act?: string) =>
    req<{ query: string; act: string | null; results: (LegalArticle & {
      act: string; act_title: string; score: number;
    })[] }>(`/legal/search${qs({ q: query, act })}`),

  getLegalActs: () =>
    req<{ acts: { act: string; act_title: string; articles: number }[];
         grouped: LegalActGroup[] }>("/legal/acts"),

  getAgentReport: (entityId: number) => req<AgentReport>(`/entities/${entityId}/agent-report`),

  getAgentOverview: () => req<AgentOverview>("/agent/overview"),

  getGraph: () => req<GraphPayload>("/graph"),

  getMeta: () => req<Meta>("/meta"),

  getAuthMe: () => req<AuthProfile>("/auth/me"),

  getAuthRoles: () => req<AuthRoles>("/auth/roles"),

  getLLMSettings: () => req<LLMSettings>("/settings/llm"),

  setLLMSettings: (s: LLMSettings) =>
    req<LLMSettings>("/settings/llm", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        provider: s.provider, ollama_url: s.ollama_url, ollama_model: s.ollama_model,
      }),
    }),

  getLegalProviders: () => req<{ providers: LegalProvider[] }>("/legal/providers"),

  getLocalModels: () => req<{ models: LocalModel[] }>("/settings/llm/models"),

  pullModel: (model: string) =>
    req<{ model: string; status: string }>("/settings/llm/models/pull", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model }),
    }),

  getPullStatuses: () => req<PullStatuses>("/settings/llm/models/pulls"),

  deleteModel: (name: string) =>
    req<{ deleted: string }>(`/settings/llm/models/${encodeURIComponent(name)}`, {
      method: "DELETE",
    }),

  listDecisions: (filters: DecisionFilters = {}) =>
    req<Decision[]>(`/decisions${qs(filters)}`),

  submitDecision: (d: NewDecision) =>
    req<Decision>("/decisions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(d),
    }),

  listDocuments: (status?: string) =>
    req<DocumentRow[]>(`/documents${qs({ status })}`),

  uploadDocument: async (file: File) => {
    const form = new FormData();
    form.append("file", file);
    const headers = new Headers();
    const token = getApiToken();
    if (token) headers.set("X-API-Token", token);
    const resp = await fetch(`${apiBase()}/documents`, { method: "POST", body: form, headers });
    if (!resp.ok) {
      let detail = `HTTP ${resp.status}`;
      try {
        const body = await resp.json();
        if (body?.detail) detail = typeof body.detail === "string"
          ? body.detail
          : JSON.stringify(body.detail);
      } catch { /* тело не JSON */ }
      throw new Error(`/documents: ${detail}`);
    }
    return resp.json() as Promise<DocumentRow>;
  },

  reviewDocument: (id: number, review: DocumentReview) =>
    req<DocumentRow>(`/documents/${id}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(review),
    }),

  getDeclarations: (filters = {}) =>
    req<DeclarationRow[]>(`/declarations${qs(filters)}`),

  getImportFormats: () =>
    req<{ formats: ImportFormat[] }>("/imports/formats"),

  validateRegistryFormat: (schema) =>
    req<RegistryFormatValidation>("/imports/formats/validate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(schema),
    }),

  createRegistryFormat: (schema) =>
    req<ImportFormat>("/imports/formats", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(schema),
    }),

  updateRegistryFormat: (formatId, schema) =>
    req<ImportFormat>(`/imports/formats/${encodeURIComponent(formatId)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(schema),
    }),

  deleteRegistryFormat: async (formatId) => {
    await req<void>(`/imports/formats/${encodeURIComponent(formatId)}`, {
      method: "DELETE",
    });
  },

  getImportHistory: () => req<ImportBatch[]>("/imports/history"),

  deleteImportBatch: (batchId) =>
    req<{ deleted: number }>(`/imports/history/${batchId}`, { method: "DELETE" }),

  getImportTemplate: async (formatId: string, fmt: "csv" | "json" = "csv") => {
    const resp = await fetch(
      `${apiBase()}/imports/formats/${encodeURIComponent(formatId)}/template?fmt=${fmt}`,
    );
    if (!resp.ok) throw new Error(`шаблон ${formatId}: HTTP ${resp.status}`);
    return resp.blob();
  },

  previewImport: (formatId: string, file: File,
                  mapping: Record<string, string | null> = {}) => {
    const form = new FormData();
    form.append("file", file);
    form.append("format_id", formatId);
    form.append("mapping", JSON.stringify(mapping));
    return req<ImportPreview>("/imports/preview", { method: "POST", body: form });
  },

  commitImport: (formatId: string, file: File,
                 mapping: Record<string, string | null> = {}) => {
    const form = new FormData();
    form.append("file", file);
    form.append("format_id", formatId);
    form.append("mapping", JSON.stringify(mapping));
    return req<ImportResult>("/imports/commit", { method: "POST", body: form });
  },

  previewImportJson: (formatId, rows, mapping = {}, filename = "inline.json") =>
    req<ImportPreview>("/imports/json/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ format_id: formatId, rows, mapping, filename }),
    }),

  commitImportJson: (formatId, rows, mapping = {}, filename = "inline.json") =>
    req<ImportResult>("/imports/json/commit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ format_id: formatId, rows, mapping, filename }),
    }),
};
