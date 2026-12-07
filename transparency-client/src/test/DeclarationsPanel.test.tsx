// Декларации: суммы и гипотезы видны, пустой источник объяснён.
import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import DeclarationsPanel from "../components/DeclarationsPanel";
import type { DeclarationRow } from "../data/types";
import { renderWithQuery } from "./utils";

const api = vi.hoisted(() => ({
  getDeclarations: vi.fn(),
  getMeta: vi.fn(),
}));

vi.mock("../data/sources", () => ({
  primarySource: () => api,
}));

const meta = {
  sources: [{
    id: "declarations_mock",
    title: "Декларации (синтетика)",
    capabilities: ["income"],
    enabled: true,
    available: true,
    detail: "mock",
  }],
};

const row: DeclarationRow = {
  id: 1,
  person_external_id: "DECL-003",
  person_name: "Сидоров Олег Игоревич (синтетика)",
  year: 2023,
  income_total: 600_000,
  expenses_total: 1_400_000,
  property_value: 1_800_000,
  liabilities_total: 200_000,
  data_source: "declarations_mock",
  attributes: { synthetic: true, position: "Экономист", org_name: "ГБУ «Тест»" },
  findings: [{
    code: "D1",
    title: "Расходы превышают доход",
    severity: "high",
    description: "Расходы 1 400 000 ₽ превышают доход 600 000 ₽ на 800 000 ₽ за год.",
    law_refs: ["fz-273"],
    action: "Запросить письменные пояснения.",
    methodology: "Эвристика, не юридическая квалификация.",
  }],
};

describe("DeclarationsPanel", () => {
  it("показывает суммы и гипотезу расхождения", async () => {
    api.getMeta.mockResolvedValue(meta);
    api.getDeclarations.mockResolvedValue([row]);
    renderWithQuery(<DeclarationsPanel />);

    expect(await screen.findByText("Сидоров Олег Игоревич (синтетика)")).toBeInTheDocument();
    expect(screen.getByText("D1. Расходы превышают доход")).toBeInTheDocument();
    expect(screen.getByText("Высокая степень")).toBeInTheDocument();
    expect(screen.getByText(/гипотезы/)).toBeInTheDocument();
  });

  it("объясняет выключенный источник", async () => {
    api.getMeta.mockResolvedValue({
      sources: [{ ...meta.sources[0], enabled: false }],
    });
    api.getDeclarations.mockResolvedValue([]);
    renderWithQuery(<DeclarationsPanel />);

    expect(await screen.findByText(/Источник деклараций выключен/)).toBeInTheDocument();
    expect(screen.getByText(/APP_ENABLED_SOURCES/)).toBeInTheDocument();
  });
});
