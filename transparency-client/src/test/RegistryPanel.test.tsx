// Реестры: техническое меню показывает форматы, JSON-схему и историю импорта.
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import RegistryPanel from "../components/RegistryPanel";
import type { ImportBatch, ImportFormat, ImportPreview } from "../data/types";
import { renderWithQuery } from "./utils";

const api = vi.hoisted(() => ({
  getImportFormats: vi.fn(),
  getImportHistory: vi.fn(),
  getMeta: vi.fn(),
  getAuthMe: vi.fn(),
  previewImportJson: vi.fn(),
  commitImportJson: vi.fn(),
}));

vi.mock("../data/sources", () => ({
  primarySource: () => api,
}));

const format: ImportFormat = {
  id: "contracts",
  title: "Реестр контрактов",
  description: "Связи заказчик → поставщик с суммой.",
  target: "relations",
  capabilities: ["contracts"],
  required: ["customer_inn", "supplier_inn", "amount"],
  builtin: true,
  origin: "builtin",
  fields: [
    { key: "customer_inn", label: "ИНН заказчика", type: "text", required: true,
      example: "7700000001", aliases: ["инн заказчика"], description: "" },
    { key: "supplier_inn", label: "ИНН поставщика", type: "text", required: true,
      example: "7800000001", aliases: [], description: "" },
    { key: "amount", label: "Сумма контракта, ₽", type: "number", required: true,
      example: "1250000", aliases: ["сумма"], description: "" },
  ],
  sample: [],
};

const batch: ImportBatch = {
  id: 1,
  format_id: "contracts",
  filename: "contracts.csv",
  source: "import:contracts.csv",
  status: "completed",
  rows_total: 2,
  rows_imported: 2,
  rows_skipped: 0,
  entities_created: 3,
  relations_created: 2,
  issues: [],
  actor: "старший специалист",
  created_at: "2026-12-06T10:00:00Z",
};

const preview: ImportPreview = {
  format_id: "contracts",
  filename: "inline.json",
  source: "json",
  file_format: "json",
  columns: ["customer_inn", "supplier_inn", "amount"],
  mapping: {
    customer_inn: "customer_inn",
    supplier_inn: "supplier_inn",
    amount: "amount",
  },
  missing_required: [],
  ignored_columns: [],
  row_count: 1,
  valid_rows: 1,
  invalid_rows: 0,
  can_import: true,
  preview: [{ customer_inn: "7700000001", supplier_inn: "7800000001", amount: "10" }],
  issues: [],
};

describe("RegistryPanel", () => {
  it("показывает форматы, поля и историю импорта", async () => {
    api.getImportFormats.mockResolvedValue({ formats: [format] });
    api.getImportHistory.mockResolvedValue([batch]);
    api.getMeta.mockResolvedValue({
      sources: [{
        id: "procurement_mock", title: "Реестр закупок", capabilities: ["contracts"],
        enabled: true, available: true, detail: "mock",
      }],
    });
    api.getAuthMe.mockResolvedValue({
      role: "admin", label: "Администратор", rank: 3,
      permissions: ["read", "imports", "registries.manage"],
      tokens_configured: true, local_mode: false,
    });
    renderWithQuery(<RegistryPanel />);

    expect(await screen.findByRole("heading", { name: "Управление реестрами" }))
      .toBeInTheDocument();
    expect((await screen.findAllByText("Реестр контрактов")).length).toBeGreaterThan(0);
    expect(screen.getByText("ИНН заказчика")).toBeInTheDocument();
    expect(screen.getByText("Сумма контракта, ₽")).toBeInTheDocument();
    expect(screen.getByText("шаблон CSV")).toBeInTheDocument();
    expect(screen.getByLabelText("JSON-схема формата")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "История импорта" }));
    expect(await screen.findByText("contracts.csv")).toBeInTheDocument();
    expect(screen.getByText("готово")).toBeInTheDocument();
    expect(screen.getByText("старший специалист")).toBeInTheDocument();
  });

  it("обрабатывает JSON-массив без файла", async () => {
    api.getImportFormats.mockResolvedValue({ formats: [format] });
    api.getImportHistory.mockResolvedValue([]);
    api.getMeta.mockResolvedValue({ sources: [] });
    api.getAuthMe.mockResolvedValue({
      role: "senior-specialist", label: "Старший специалист", rank: 2,
      permissions: ["read", "imports"], tokens_configured: true, local_mode: false,
    });
    api.previewImportJson.mockResolvedValue(preview);
    api.commitImportJson.mockResolvedValue({
      id: 2, format_id: "contracts", filename: "inline.json", status: "completed",
      rows_total: 1, rows_imported: 1, rows_skipped: 0, entities_created: 2,
      relations_created: 1, issues: [], created_at: "2026-12-06T10:00:00Z",
    });
    renderWithQuery(<RegistryPanel />);

    await screen.findByRole("heading", { name: "Управление реестрами" });
    fireEvent.click(screen.getByRole("tab", { name: "Обработка JSON" }));
    fireEvent.change(screen.getByLabelText("JSON-массив для обработки"), {
      target: {
        value: JSON.stringify([{
          customer_inn: "7700000001", supplier_inn: "7800000001", amount: 10,
        }]),
      },
    });
    fireEvent.click(screen.getByRole("button", { name: "Проверить JSON" }));

    expect(await screen.findByText("корректных: 1")).toBeInTheDocument();
    await waitFor(() => expect(api.previewImportJson).toHaveBeenCalled());
    fireEvent.click(screen.getByRole("button", { name: "Импортировать" }));

    await waitFor(() => expect(api.commitImportJson).toHaveBeenCalled());
    expect(await screen.findByText(/Импортировано строк: 1/)).toBeInTheDocument();
  });
});
