// Доступ к API: токен сохраняется через хранилище ОС и не показывается в открытом виде.
import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AccessPanel from "../components/AccessPanel";
import { renderWithQuery } from "./utils";

const auth = vi.hoisted(() => ({
  getApiToken: vi.fn(),
  saveApiToken: vi.fn(),
  clearApiToken: vi.fn(),
}));

const api = vi.hoisted(() => ({
  getAuthMe: vi.fn(),
  getAuthRoles: vi.fn(),
}));

vi.mock("../data/auth", () => auth);
vi.mock("../data/sources", () => ({
  primarySource: () => api,
}));

const roles = {
  roles: [
    { id: "specialist", label: "Специалист", rank: 1, permissions: ["read"] },
    { id: "senior-specialist", label: "Старший специалист", rank: 2,
      permissions: ["read", "imports"] },
    { id: "admin", label: "Администратор", rank: 3,
      permissions: ["read", "imports", "registries.manage"] },
  ],
  local_role: { id: "local-admin", label: "Локальный администратор",
    permissions: ["read", "imports", "registries.manage"] },
};

describe("AccessPanel", () => {
  beforeEach(() => {
    auth.getApiToken.mockReturnValue("token-value");
    auth.saveApiToken.mockReset();
    auth.clearApiToken.mockReset();
    api.getAuthRoles.mockResolvedValue(roles);
    api.getAuthMe.mockResolvedValue({
      role: "specialist", label: "Специалист", rank: 1,
      permissions: ["read"], tokens_configured: true, local_mode: false,
    });
  });

  it("сохраняет токен в защищённое хранилище", async () => {
    auth.saveApiToken.mockResolvedValue({
      secure: true,
      detail: "Токен сохранён в защищённом хранилище ОС",
    });
    renderWithQuery(<AccessPanel />);

    expect(await screen.findByText("Специалист")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Доступ к API/ }));
    fireEvent.change(screen.getByLabelText("Токен API"), {
      target: { value: "  secret-token  " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Сохранить" }));

    await waitFor(() =>
      expect(auth.saveApiToken).toHaveBeenCalledWith("  secret-token  "),
    );
    expect(
      await screen.findByText("Токен сохранён в защищённом хранилище ОС"),
    ).toBeInTheDocument();
  });

  it("честно сообщает, если хранилище ОС недоступно", async () => {
    auth.getApiToken.mockReturnValue(undefined);
    auth.saveApiToken.mockResolvedValue({
      secure: false,
      detail: "Хранилище ОС недоступно: токен действует только в этой сессии.",
    });
    api.getAuthMe.mockResolvedValue({
      role: "local-admin", label: "Локальный администратор", rank: 3,
      permissions: ["read", "imports"], tokens_configured: false, local_mode: true,
    });
    renderWithQuery(<AccessPanel />);

    expect(await screen.findByText("локальный режим")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Доступ к API/ }));
    fireEvent.change(screen.getByLabelText("Токен API"), {
      target: { value: "temp" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Сохранить" }));

    expect(
      await screen.findByText(/Хранилище ОС недоступно/),
    ).toBeInTheDocument();
  });

  it("удаляет токен", async () => {
    auth.clearApiToken.mockResolvedValue(undefined);
    renderWithQuery(<AccessPanel />);

    await screen.findByText("Специалист");
    fireEvent.click(screen.getByRole("button", { name: /Доступ к API/ }));
    fireEvent.click(screen.getByRole("button", { name: "Удалить" }));

    await waitFor(() => expect(auth.clearApiToken).toHaveBeenCalled());
    expect(
      await screen.findByText("Токен удалён из памяти и хранилища ОС."),
    ).toBeInTheDocument();
  });
});
