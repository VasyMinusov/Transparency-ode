// Текст нейросети приходит в Markdown: проверяем, что разметка не показывается сырой.
import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import Markdown, { inlineMarkdown, parseMarkdown } from "../components/Markdown";
import { renderWithQuery } from "./utils";

describe("Markdown агента", () => {
  it("разбирает заголовки, списки и абзацы", () => {
    const blocks = parseMarkdown("## Итог\n\n- первый\n- второй\n\n1. шаг\n2. шаг");
    expect(blocks.map((block) => block.kind)).toEqual(["heading", "ul", "ol"]);
    expect(blocks[1]).toMatchObject({ items: ["первый", "второй"] });
  });

  it("рендерит жирный текст и код без служебных символов", () => {
    renderWithQuery(<Markdown text={"**Вывод:** проверьте `ИНН`"} />);
    expect(screen.getByText("Вывод:").tagName).toBe("STRONG");
    expect(screen.getByText("ИНН").tagName).toBe("CODE");
    expect(screen.queryByText(/\*\*/)).toBeNull();
  });

  it("строчное выделение не ломает обычный текст", () => {
    const nodes = inlineMarkdown("доля 5% и *курсив*");
    expect(nodes[0]).toBe("доля 5% и ");
    expect(nodes).toHaveLength(2);
    expect((nodes[1] as { props: { children: string } }).props.children).toBe("курсив");
  });

  it("разбивает нумерованный перечень внутри абзаца", () => {
    const blocks = parseMarkdown("Сводка:1. Первое. 2. Второе. 3. Третье.");
    expect(blocks.map((block) => block.kind)).toEqual(["heading", "ol"]);
    expect(blocks[1]).toMatchObject({ items: ["Первое.", "Второе.", "Третье."] });
  });

  it("не принимает за список номера статей и суммы", () => {
    const blocks = parseMarkdown("Ссылка на ст. 93. УК РФ и сумма 3.5 млн.");
    expect(blocks.map((block) => block.kind)).toEqual(["p"]);
  });

  it("сворачивает длинный текст и разворачивает по кнопке", () => {
    const long = Array.from({ length: 12 }, (_, i) => `- пункт ${i + 1} с пояснением`).join("\n");
    renderWithQuery(<Markdown text={long} limit={60} />);
    expect(screen.getByText("развернуть")).toBeTruthy();
    expect(screen.getByText("пункт 1 с пояснением")).toBeTruthy();
    expect(screen.queryByText("пункт 12 с пояснением")).toBeNull();
    fireEvent.click(screen.getByText("развернуть"));
    expect(screen.getByText("пункт 12 с пояснением")).toBeTruthy();
    expect(screen.getByText("свернуть")).toBeTruthy();
  });

  it("не исполняет HTML из ответа модели", () => {
    renderWithQuery(<Markdown text={"<script>alert(1)</script>"} />);
    expect(document.querySelector("script")).toBeNull();
    expect(screen.getByText("<script>alert(1)</script>")).toBeTruthy();
  });
});
