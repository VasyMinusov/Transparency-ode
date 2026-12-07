// Лента сигналов: карточка показывает правило и решение привязано к signal_key.
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import SignalsPanel from "../components/SignalsPanel";
import type { Signal } from "../data/types";
import { renderWithQuery } from "./utils";

const api = vi.hoisted(() => ({
  getSignals: vi.fn(),
  getAgentOverview: vi.fn(),
  listDecisions: vi.fn(),
  getLaws: vi.fn(),
  submitDecision: vi.fn(),
}));

vi.mock("../data/sources", () => ({
  primarySource: () => ({
    getSignals: api.getSignals,
    getAgentOverview: api.getAgentOverview,
    listDecisions: api.listDecisions,
    getLaws: api.getLaws,
    submitDecision: api.submitDecision,
  }),
}));

const signal: Signal = {
  entity_id: 12,
  entity_name: "ООО «Поставщик»",
  signal_key: "R3:12:abc123",
  rule: "R3",
  scheme: "Аффилированность через адрес",
  severity: "high",
  description: "Заказчик и поставщик зарегистрированы по одному адресу.",
  law_refs: ["44-ФЗ"],
  action: "Запросить сведения о владельцах.",
  methodology: "Методика проверки контрагентов.",
  articles: [],
  facts: { address: "г. Москва, ул. Тестовая, 1" },
};

describe("SignalsPanel", () => {
  it("показывает сигнал и отправляет решение по его signal_key", async () => {
    api.getSignals.mockResolvedValue([signal]);
    api.getAgentOverview.mockResolvedValue(null);
    api.listDecisions.mockResolvedValue([]);
    api.getLaws.mockResolvedValue([]);
    api.submitDecision.mockResolvedValue({
      id: 1, entity_id: 12, signal_key: signal.signal_key, rule: "R3",
      author: "аналитик", decision: "confirmed", status: "confirmed",
      comment: "", created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z",
    });

    renderWithQuery(<SignalsPanel onOpenEntity={() => undefined} />);

    expect(await screen.findByText("Аффилированность через адрес")).toBeInTheDocument();
    expect(screen.getAllByText("R3").length).toBeGreaterThan(0);
    expect(screen.getByText("ООО «Поставщик»")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Подтвердить" }));

    await waitFor(() => {
      expect(api.submitDecision).toHaveBeenCalledWith(expect.objectContaining({
        signal_key: "R3:12:abc123",
        entity_id: 12,
        status: "confirmed",
      }));
    });
  });

  it("передаёт фильтр по степени в запрос сигналов", async () => {
    api.getSignals.mockResolvedValue([signal]);
    api.getAgentOverview.mockResolvedValue(null);
    api.listDecisions.mockResolvedValue([]);
    api.getLaws.mockResolvedValue([]);

    renderWithQuery(<SignalsPanel onOpenEntity={() => undefined} />);
    await screen.findByText("Аффилированность через адрес");

    fireEvent.change(screen.getAllByRole("combobox")[0], { target: { value: "high" } });

    await waitFor(() => {
      expect(api.getSignals).toHaveBeenLastCalledWith(expect.objectContaining({
        severity: "high",
        limit: 500,
      }));
    });
  });
});
