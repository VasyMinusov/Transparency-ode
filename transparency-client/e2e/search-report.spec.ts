// Критический путь: поиск сущности → отчёт → решение сотрудника.
import { expect, test } from "@playwright/test";

test.describe("Поиск и отчёт", () => {
  test("поиск открывает отчёт по сущности", async ({ page }) => {
    await page.goto("/");

    const input = page.getByLabel("Поиск организации по названию или ИНН");
    await input.fill("Поставщик A");

    const result = page.getByRole("option", { name: /Поставщик A/ }).first();
    await expect(result).toBeVisible();
    await result.click();

    await expect(page.getByRole("heading", { name: /Экспертный вердикт/ })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Связанные сущности" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Гипотеза для проверки" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Факторы оценки риска" })).toBeVisible();
    await expect(page.getByText(/Экспертная система анализирует/)).toHaveCount(0);
  });

  test("решение сотрудника фиксируется в отчёте", async ({ page }) => {
    await page.goto("/");

    await page.getByLabel("Поиск организации по названию или ИНН").fill("Поставщик A");
    await page.getByRole("option", { name: /Поставщик A/ }).first().click();
    await expect(page.getByRole("heading", { name: /Экспертный вердикт/ })).toBeVisible();

    await page.getByPlaceholder("Комментарий к решению").fill("E2E: проверено");
    await page.getByRole("button", { name: "Подтвердить сигнал" }).click();

    await expect(page.getByText(/Решение сотрудника: сигнал подтверждён/)).toBeVisible();
  });
});
