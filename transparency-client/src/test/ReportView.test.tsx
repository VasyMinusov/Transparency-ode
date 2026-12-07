// Отчёт по сущности: вердикт, гипотеза и решение человека.
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import ReportView from "../components/ReportView";
import type { Report, Verdict } from "../data/types";
import { renderWithQuery } from "./utils";

const api = vi.hoisted(() => ({
  getReport: vi.fn(),
  getVerdict: vi.fn(),
  getContracts: vi.fn(),
  listDecisions: vi.fn(),
  submitDecision: vi.fn(),
  getAgentReport: vi.fn(),
}));

vi.mock("../data/sources", () => ({
  primarySource: () => ({
    getReport: api.getReport,
    getVerdict: api.getVerdict,
    getContracts: api.getContracts,
    listDecisions: api.listDecisions,
    submitDecision: api.submitDecision,
    getAgentReport: api.getAgentReport,
  }),
}));

const report: Report = {
  entity: {
    id: 5, name: "ООО «Тест»", entity_type: "org",
    external_id: "7700000001", attributes: { address: "г. Москва" },
  },
  risk_score: 0.42,
  risk_level: "medium",
  factors: [{ name: "affiliation", value: 1, contribution: 0.2 }],
  hypothesis: "Возможна аффилированность заказчика и поставщика.",
  data_note: "Демонстрационные синтетические данные.",
  counterparties: [],
  sources: ["demo"],
  generated_at: "2026-01-01T00:00:00Z",
};

const verdict: Verdict = {
  entity_id: 5,
  level: "attention",
  level_label: "Требует внимания",
  summary: "Выявлены признаки для проверки.",
  recommendation: "Запросить документы.",
  facts: [],
  indicators: [],
  signals: [],
  laws: [],
};

describe("ReportView", () => {
  it("показывает отчёт и отправляет решение по сущности", async () => {
    api.getReport.mockResolvedValue(report);
    api.getVerdict.mockResolvedValue(verdict);
    api.getContracts.mockResolvedValue([]);
    api.listDecisions.mockResolvedValue([]);
    api.getAgentReport.mockResolvedValue({ narrative: "Связей не найдено.", findings: [], provider: "offline" });
    api.submitDecision.mockResolvedValue({ id: 1 });

    renderWithQuery(<ReportView id={5} onSelect={() => undefined} />);

    expect(await screen.findByText("ООО «Тест»")).toBeInTheDocument();
    expect(screen.getByText("0.42")).toBeInTheDocument();
    expect(screen.getByText(/Возможна аффилированность/)).toBeInTheDocument();
    expect(screen.getByText("Выявлены признаки для проверки.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Подтвердить сигнал" }));
    await waitFor(() => {
      expect(api.submitDecision).toHaveBeenCalledWith(expect.objectContaining({
        entity_id: 5,
        decision: "confirmed",
      }), expect.anything());
    });
  });

  it("показывает пустое состояние при ошибке загрузки", async () => {
    api.getReport.mockRejectedValue(new Error("network down"));
    api.getVerdict.mockResolvedValue(verdict);
    api.getContracts.mockResolvedValue([]);
    api.listDecisions.mockResolvedValue([]);

    renderWithQuery(<ReportView id={5} onSelect={() => undefined} />);

    expect(await screen.findByText("Не удалось сформировать отчёт.")).toBeInTheDocument();
  });
});
