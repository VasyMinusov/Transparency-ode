// Лента сигналов: карточки правил и фильтр по степени.
import { expect, test } from "@playwright/test";

test.describe("Сигналы", () => {
  test("лента показывает карточки сигналов", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: /Сигналы/ }).click();

    await expect(page.getByRole("heading", { name: "Лента сигналов" })).toBeVisible();
    await expect(page.getByText(/Показано сигналов:/)).toBeVisible();

    const firstCard = page.locator(".card.signal").first();
    await expect(firstCard).toBeVisible();
    await expect(firstCard.getByText(/Методическое основание:/)).toBeVisible();
    await expect(firstCard.locator(".badge").first()).toHaveText(/Высокая|Средняя/);
  });

  test("фильтр по высокой степени оставляет только высокие сигналы", async ({ page }) => {
    await page.goto("/");
    await page.getByRole("button", { name: /Сигналы/ }).click();
    await expect(page.getByRole("heading", { name: "Лента сигналов" })).toBeVisible();

    await page.locator("select").first().selectOption("high");
    await expect(page.locator("select").first()).toHaveValue("high");

    const cards = page.locator(".card.signal");
    await expect(cards.first()).toBeVisible();
    const count = await cards.count();
    for (let index = 0; index < count; index += 1) {
      await expect(cards.nth(index).locator(".badge").first())
        .toHaveText("Высокая степень");
    }
  });
});
