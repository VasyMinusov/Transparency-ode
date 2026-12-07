// Каркас приложения: демо-баннер, меню и переходы по разделам.
import { expect, test } from "@playwright/test";

test.describe("Каркас приложения", () => {
  test("загружается, показывает демо-баннер и меню", async ({ page }) => {
    await page.goto("/");

    await expect(page.getByRole("status")).toContainText("Синтетический набор");
    await expect(page.getByRole("button", { name: /Проверка сущностей/ })).toBeVisible();
    await expect(page.getByRole("button", { name: /Сигналы/ })).toBeVisible();
    await expect(page.getByRole("button", { name: /Процедуры/ })).toBeVisible();
    await expect(page.getByRole("button", { name: /Контракты/ })).toBeVisible();
    await expect(page.getByRole("button", { name: /Документы/ })).toBeVisible();
    await expect(page.getByRole("button", { name: /Декларации/ })).toBeVisible();
    await expect(page.getByRole("button", { name: /Нормативная база/ })).toBeVisible();
    await expect(page.getByRole("button", { name: /Модели/ })).toBeVisible();
    await expect(page.getByRole("button", { name: /Сеть/ })).toBeVisible();
  });

  test("стартовая панель показывает метрики и сигналы", async ({ page }) => {
    await page.goto("/");

    await expect(
      page.getByRole("heading", { name: /Аналитический контур/ }),
    ).toBeVisible();
    await expect(page.getByText("сущностей в сети")).toBeVisible();
    await expect(page.getByText("связей (контрактов)")).toBeVisible();
    await expect(page.getByRole("heading", { name: /Распределение рисков/ })).toBeVisible();
    await expect(page.getByRole("heading", { name: /Топ-5 сущностей/ })).toBeVisible();
    await expect(page.getByRole("heading", { name: /Сигналы, требующие внимания/ })).toBeVisible();
  });
});
