// Реестры: процедуры раскрывают карточку, контракты показывают таблицу.
import { expect, test } from "@playwright/test";

test.describe("Процедуры и контракты", () => {
  test("раздел «Реестры» показывает техническое меню и JSON-схему", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Реестры", exact: true }).click();

    await expect(page.getByRole("heading", { name: "Управление реестрами" })).toBeVisible();
    await expect(page.getByRole("button", { name: /Реестр контрактов/ })).toBeVisible();
    await expect(page.getByText("шаблон CSV")).toBeVisible();
    await expect(page.getByLabel("JSON-схема формата")).toBeVisible();

    await page.getByRole("tab", { name: "Обработка JSON" }).click();
    await expect(page.getByLabel("JSON-массив для обработки")).toBeVisible();

    await page.getByRole("tab", { name: "История импорта" }).click();
    await expect(page.getByRole("heading", { name: "История импорта" })).toBeVisible();
  });

  test("процедура открывает карточку с заявками", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: /Процедуры/ }).click();

    await expect(page.getByRole("heading", { name: "Процедуры закупок" })).toBeVisible();
    const row = page.locator("tbody tr.clickable-row").first();
    await expect(row).toBeVisible();
    // Клик по безопасной ячейке: в строке есть ссылки на заказчика.
    await row.locator("td").nth(1).click();

    await expect(page.getByRole("heading", { name: /Процедура #\d+/ })).toBeVisible();
    await expect(page.getByRole("columnheader", { name: "Участник" })).toBeVisible();
    await expect(page.getByRole("columnheader", { name: "Допуск" })).toBeVisible();
  });

  test("реестр контрактов показывает строки и раскрывает детали", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: /Контракты/ }).click();

    await expect(page.getByRole("heading", { name: "Реестр контрактов" })).toBeVisible();
    await expect(page.getByText(/Найдено: \d+/)).toBeVisible();

    const row = page.locator("tbody tr.clickable-row").first();
    await expect(row).toBeVisible();
    // Клик по номеру контракта: в строке есть ссылки на стороны.
    await row.locator("td").first().click();
    const detail = page.locator(".contract-detail");
    await expect(detail).toBeVisible();
    await expect(detail.getByText(/Источник:/)).toBeVisible();
  });
});
