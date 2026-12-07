// Документы и декларации: базовая панель и честный статус выключенного источника.
import { expect, test } from "@playwright/test";

test.describe("Документы и декларации", () => {
  test("очередь документов пуста и объясняет загрузку", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: /Документы/ }).click();

    await expect(
      page.getByRole("heading", { name: "Документы и очередь проверки" }),
    ).toBeVisible();
    await expect(page.getByLabel("Файл документа")).toBeVisible();
    await expect(page.getByText("Документов пока нет.")).toBeVisible();
  });

  test("декларации выключены по умолчанию и объясняют включение", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: /Декларации/ }).click();

    await expect(page.getByRole("heading", { name: "Декларации о доходах" })).toBeVisible();
    await expect(page.getByText(/Источник деклараций выключен/)).toBeVisible();
    await expect(page.getByText(/APP_ENABLED_SOURCES/)).toBeVisible();
    await expect(page.getByText(/152-ФЗ/)).toBeVisible();
  });
});
