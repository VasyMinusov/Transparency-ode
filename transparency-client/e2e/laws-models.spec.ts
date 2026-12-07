// Нормативная база и модели: поиск по статьям и детерминированный режим по умолчанию.
import { expect, test } from "@playwright/test";

test.describe("Нормативная база и модели", () => {
  test("поиск по статьям находит правовые основания", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: /Нормативная база/ }).click();

    await expect(page.getByRole("heading", { name: "Нормативная база" })).toBeVisible();
    await page.getByRole("button", { name: "Поиск по статьям" }).click();
    await page.getByPlaceholder(/Опишите нарушение/).fill("взятка");

    await expect(page.getByText(/Найдено статей: [1-9]/)).toBeVisible();
    await expect(page.getByText(/Получение взятки|Дача взятки/).first()).toBeVisible();
  });

  test("модели показывают детерминированный режим без облака", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: /^Модели$/ }).click();

    await expect(
      page.getByRole("heading", { name: "Модель озвучивания агента" }),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: /Детерминированный режим/ }),
    ).toBeVisible();
    await expect(page.getByText(/Внешний облачный провайдер: не подключён/)).toBeVisible();
  });
});
