// Поиск: debounce, выдача результатов, выбор сущности и история запросов.
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import SearchPanel from "../components/SearchPanel";
import { renderWithQuery } from "./utils";

const api = vi.hoisted(() => ({
  searchEntities: vi.fn(),
}));

vi.mock("../data/sources", () => ({
  primarySource: () => ({ searchEntities: api.searchEntities }),
}));

describe("SearchPanel", () => {
  it("ищет после debounce и открывает выбранную сущность", async () => {
    api.searchEntities.mockResolvedValue([
      { id: 7, name: "ООО «Ромашка»", entity_type: "org", external_id: "7707083893", attributes: {} },
    ]);

    const onSelect = vi.fn();
    renderWithQuery(<SearchPanel onSelect={onSelect} />);

    fireEvent.change(screen.getByLabelText("Поиск организации по названию или ИНН"), {
      target: { value: "Ромашка" },
    });

    const item = await screen.findByText("ООО «Ромашка»", {}, { timeout: 3000 });
    expect(api.searchEntities).toHaveBeenCalledWith("Ромашка");

    fireEvent.click(item);
    expect(onSelect).toHaveBeenCalledWith(7);
    await waitFor(() => {
      expect(JSON.parse(localStorage.getItem("kp.search.history") ?? "[]")).toContain("Ромашка");
    });
  });

  it("выбирает результат клавиатурой", async () => {
    api.searchEntities.mockResolvedValue([
      { id: 7, name: "ООО «Ромашка»", entity_type: "org", external_id: "7707083893", attributes: {} },
      { id: 8, name: "ООО «Ромашка Плюс»", entity_type: "org", external_id: "7707083894", attributes: {} },
    ]);

    const onSelect = vi.fn();
    renderWithQuery(<SearchPanel onSelect={onSelect} />);

    const input = screen.getByLabelText("Поиск организации по названию или ИНН");
    fireEvent.change(input, { target: { value: "Ромашка" } });
    await screen.findByText("ООО «Ромашка Плюс»", {}, { timeout: 3000 });

    fireEvent.keyDown(input, { key: "ArrowDown" });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onSelect).toHaveBeenCalledWith(8);
  });
});
