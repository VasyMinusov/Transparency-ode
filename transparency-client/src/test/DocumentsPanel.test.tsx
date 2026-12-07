// Очередь документов: факты видимы, в граф уходят только выбранные.
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import DocumentsPanel from "../components/DocumentsPanel";
import type { DocumentRow } from "../data/types";
import { renderWithQuery } from "./utils";

const api = vi.hoisted(() => ({
  listDocuments: vi.fn(),
  reviewDocument: vi.fn(),
  uploadDocument: vi.fn(),
}));

vi.mock("../data/sources", () => ({
  primarySource: () => api,
}));

const document: DocumentRow = {
  id: 7,
  filename: "dogovor.txt",
  mime: "text/plain",
  size: 2048,
  sha256: "a".repeat(64),
  status: "pending",
  facts: [
    { type: "organization", value: "ООО «Тест»", source: "local" },
    { type: "inn", value: "7701000011", source: "local" },
    { type: "amount", value: "100 000 руб", source: "local" },
  ],
  entity_ids: [],
  text_excerpt: "ООО «Тест» ИНН 7701000011",
  reviewer: null,
  note: null,
  uploaded_at: "2026-01-01T00:00:00Z",
  reviewed_at: null,
};

describe("DocumentsPanel", () => {
  it("показывает факты и подтверждает только отмеченные", async () => {
    api.listDocuments.mockResolvedValue([document]);
    api.reviewDocument.mockResolvedValue({ ...document, status: "approved" });
    renderWithQuery(<DocumentsPanel />);

    expect(await screen.findByText("ООО «Тест»")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Подтвердить факт ИНН"));
    fireEvent.click(screen.getByRole("button", { name: "Подтвердить выбранные факты" }));

    await waitFor(() => {
      expect(api.reviewDocument).toHaveBeenCalledWith(7, expect.objectContaining({
        status: "approved",
        accepted_indexes: [0, 2],
      }));
    });
  });

  it("отклоняет документ без создания сущностей", async () => {
    api.listDocuments.mockResolvedValue([document]);
    api.reviewDocument.mockResolvedValue({ ...document, status: "rejected" });
    renderWithQuery(<DocumentsPanel />);

    fireEvent.click(await screen.findByRole("button", { name: "Отклонить документ" }));

    await waitFor(() => {
      expect(api.reviewDocument).toHaveBeenCalledWith(7, expect.objectContaining({
        status: "rejected",
      }));
    });
  });
});
