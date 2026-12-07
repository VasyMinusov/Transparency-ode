// Реестр контрактов: риск сторон и проверка контракта показаны раздельно.
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import ContractsPanel from "../components/ContractsPanel";
import type { ContractRow } from "../data/types";
import { renderWithQuery } from "./utils";

const api = vi.hoisted(() => ({ getContracts: vi.fn() }));

vi.mock("../data/sources", () => ({
  primarySource: () => ({ getContracts: api.getContracts }),
}));

const rows: ContractRow[] = [
  {
    id: 1, contract_number: "К-100", date: "2025-06-01", amount: 1_000_000,
    subject: "Поставка бумаги",
    customer: { id: 1, name: "Заказчик А" },
    supplier: { id: 2, name: "Поставщик Б" },
    source: "demo", party_severity: "high", severity: "high", check_status: "высокая_степень",
    contract_flags: [{ code: "C2", label: "Аномальная сумма", severity: "high" }],
  },
  {
    id: 2, contract_number: "К-200", date: "2025-07-01", amount: 50_000,
    subject: "Услуги связи",
    customer: { id: 1, name: "Заказчик А" },
    supplier: { id: 3, name: "Поставщик В" },
    source: "demo", party_severity: "none", severity: "none", check_status: "в_норме",
    contract_flags: [],
  },
];

describe("ContractsPanel", () => {
  it("показывает замечания контракта и открывает сторону по клику", async () => {
    api.getContracts.mockResolvedValue(rows);

    const onOpenEntity = vi.fn();
    renderWithQuery(<ContractsPanel onOpenEntity={onOpenEntity} />);

    expect(await screen.findByText("К-100")).toBeInTheDocument();
    expect(screen.getAllByText("Есть замечания").length).toBeGreaterThan(0);

    fireEvent.click(screen.getByText("К-100"));
    expect(screen.getByText("Аномальная сумма")).toBeInTheDocument();
    expect(screen.getByText("C2")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Поставщик Б" }));
    expect(onOpenEntity).toHaveBeenCalledWith(2);
  });

  it("передаёт выбранную проверку в запрос к источнику", async () => {
    api.getContracts.mockResolvedValue(rows);
    renderWithQuery(<ContractsPanel onOpenEntity={() => undefined} />);

    await screen.findByText("К-100");
    fireEvent.change(screen.getAllByRole("combobox")[0], { target: { value: "high" } });

    await waitFor(() => {
      expect(api.getContracts).toHaveBeenLastCalledWith(expect.objectContaining({
        severity: "high",
        limit: 1000,
      }));
    });
  });
});
