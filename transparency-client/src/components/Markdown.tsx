// Мини-Markdown для текста нейросети: модель отвечает в разметке, поэтому
// показываем заголовки, списки, выделение и код, а не сырые «**» и «-».
// Всё собирается в React-узлы, без dangerouslySetInnerHTML: HTML из ответа
// модели не исполняется.
import { useState } from "react";
import type { ReactNode } from "react";

type Block =
  | { kind: "heading"; level: number; text: string }
  | { kind: "ul"; items: string[] }
  | { kind: "ol"; items: string[]; start: number }
  | { kind: "p"; text: string }
  | { kind: "quote"; text: string }
  | { kind: "hr" };

const HEADING = /^\s*(#{1,6})\s+(.*\S)\s*$/;
const BULLET = /^\s*[-*•]\s+(.+)$/;
const NUMBERED = /^\s*(\d+)[.)]\s+(.+)$/;
const RULE = /^\s*(?:-{3,}|\*{3,}|_{3,})\s*$/;
const QUOTE = /^\s*>\s?(.*)$/;

function isBlockStart(line: string): boolean {
  return HEADING.test(line) || BULLET.test(line) || NUMBERED.test(line)
    || RULE.test(line) || QUOTE.test(line);
}

/** Модель иногда нумерует пункты внутри абзаца: «Сводка: 1. … 2. …».
 *  Разбиваем такую последовательность на строки, чтобы она стала списком.
 *  Срабатывает только на ряде 1, 2, 3…, поэтому «ст. 93» и суммы не ломаются. */
export function expandInlineLists(text: string): string {
  const marks = [...text.matchAll(/(^|[.!?:;])\s*(\d{1,2})[.)]\s+/g)].map((match) => ({
    at: (match.index ?? 0) + match[1].length,
    number: Number(match[2]),
  })).filter((mark) => mark.at > 0);
  let best: typeof marks = [];
  for (let i = 0; i < marks.length; i += 1) {
    if (marks[i].number !== 1) continue;
    const run = [marks[i]];
    for (let j = i + 1; j < marks.length; j += 1) {
      if (marks[j].number !== run.length + 1) break;
      run.push(marks[j]);
    }
    if (run.length > best.length) best = run;
  }
  if (best.length < 2) return text;
  let out = text;
  for (const mark of [...best].reverse()) {
    out = `${out.slice(0, mark.at).trimEnd()}\n${out.slice(mark.at).trimStart()}`;
  }
  return out;
}

/** Разбор текста на блоки: заголовки, списки, цитаты, абзацы, разделители. */
export function parseMarkdown(text: string): Block[] {
  const lines = expandInlineLists(text).replace(/\r\n?/g, "\n").split("\n");
  const blocks: Block[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i += 1; continue; }

    const heading = HEADING.exec(line);
    if (heading) {
      blocks.push({ kind: "heading", level: heading[1].length, text: heading[2] });
      i += 1;
      continue;
    }
    if (RULE.test(line)) {
      blocks.push({ kind: "hr" });
      i += 1;
      continue;
    }
    if (BULLET.test(line)) {
      const items: string[] = [];
      while (i < lines.length && BULLET.test(lines[i])) {
        items.push(BULLET.exec(lines[i])![1].trim());
        i += 1;
      }
      blocks.push({ kind: "ul", items });
      continue;
    }
    if (NUMBERED.test(line)) {
      const items: string[] = [];
      let start = 1;
      while (i < lines.length && NUMBERED.test(lines[i])) {
        const match = NUMBERED.exec(lines[i])!;
        if (items.length === 0) start = Number(match[1]) || 1;
        items.push(match[2].trim());
        i += 1;
      }
      blocks.push({ kind: "ol", items, start });
      continue;
    }
    if (QUOTE.test(line)) {
      const parts: string[] = [];
      while (i < lines.length && QUOTE.test(lines[i])) {
        parts.push(QUOTE.exec(lines[i])![1].trim());
        i += 1;
      }
      blocks.push({ kind: "quote", text: parts.join(" ") });
      continue;
    }

    const parts = [line.trim()];
    i += 1;
    while (i < lines.length && lines[i].trim() && !isBlockStart(lines[i])) {
      parts.push(lines[i].trim());
      i += 1;
    }
    const text = parts.join(" ");
    // Короткая подпись с двоеточием («Что проверить:») — подзаголовок, а не абзац.
    if (parts.length === 1 && text.length <= 60 && text.endsWith(":")) {
      blocks.push({ kind: "heading", level: 3, text });
    } else {
      blocks.push({ kind: "p", text });
    }
  }
  return blocks;
}

const INLINE = /(\*\*[^*]+\*\*|__[^_]+__|`[^`]+`|\*[^*\s][^*]*\*)/g;

/** Строчное выделение: **жирный**, *курсив*, `код`. Ссылки оставляем текстом. */
export function inlineMarkdown(text: string): ReactNode[] {
  const nodes: ReactNode[] = [];
  let last = 0;
  let key = 0;
  for (const match of text.matchAll(INLINE)) {
    const start = match.index ?? 0;
    if (start > last) nodes.push(text.slice(last, start));
    const token = match[0];
    key += 1;
    if (token.startsWith("**") || token.startsWith("__")) {
      nodes.push(<strong key={key}>{token.slice(2, -2)}</strong>);
    } else if (token.startsWith("`")) {
      nodes.push(<code className="md-code" key={key}>{token.slice(1, -1)}</code>);
    } else {
      nodes.push(<em key={key}>{token.slice(1, -1)}</em>);
    }
    last = start + token.length;
  }
  if (last < text.length) nodes.push(text.slice(last));
  return nodes;
}

function blockLength(block: Block): number {
  if (block.kind === "hr") return 0;
  if (block.kind === "ul" || block.kind === "ol") {
    return block.items.reduce((sum, item) => sum + item.length, 0);
  }
  return block.text.length;
}

function takeBlocks(blocks: Block[], limit: number): Block[] {
  const shown: Block[] = [];
  let budget = limit;
  for (const block of blocks) {
    const size = blockLength(block);
    if (size <= budget) {
      shown.push(block);
      budget -= size;
      continue;
    }
    if (block.kind === "ul" || block.kind === "ol") {
      const items: string[] = [];
      for (const item of block.items) {
        if (items.length > 0 && item.length > budget) break;
        items.push(item);
        budget -= item.length;
        if (budget <= 0) break;
      }
      if (items.length > 0) shown.push({ ...block, items });
    } else if (block.kind === "p" || block.kind === "quote") {
      const cut = block.text.slice(0, Math.max(budget, 0));
      const stop = Math.max(cut.lastIndexOf(". "), cut.lastIndexOf("; "));
      const text = (stop > 20 ? cut.slice(0, stop + 1) : cut).trim();
      if (text) shown.push({ ...block, text });
    }
    break;
  }
  return shown.length > 0 ? shown : [blocks[0]];
}

function renderBlock(block: Block, index: number): ReactNode {
  switch (block.kind) {
    case "heading": {
      const Tag = `h${Math.min(block.level + 3, 6)}` as "h4" | "h5" | "h6";
      return <Tag className="md-heading" key={index}>{inlineMarkdown(block.text)}</Tag>;
    }
    case "ul":
      return (
        <ul className="md-list" key={index}>
          {block.items.map((item, i) => <li key={i}>{inlineMarkdown(item)}</li>)}
        </ul>
      );
    case "ol":
      return (
        <ol className="md-list" key={index} start={block.start}>
          {block.items.map((item, i) => <li key={i}>{inlineMarkdown(item)}</li>)}
        </ol>
      );
    case "quote":
      return <blockquote className="md-quote" key={index}>{inlineMarkdown(block.text)}</blockquote>;
    case "hr":
      return <hr className="md-rule" key={index} />;
    default:
      return <p key={index}>{inlineMarkdown(block.text)}</p>;
  }
}

export default function Markdown({ text, limit, className = "" }: {
  text: string;
  /** Свернуть длинный текст: показываем целые блоки до этого лимита. */
  limit?: number;
  className?: string;
}) {
  const [open, setOpen] = useState(false);
  if (!text) return null;

  const blocks = parseMarkdown(text);
  const total = blocks.reduce((sum, block) => sum + blockLength(block), 0);
  const collapsible = limit != null && total > limit;
  const shown = collapsible && !open ? takeBlocks(blocks, limit) : blocks;

  return (
    <div className={`md ${className}`.trim()}>
      {shown.map(renderBlock)}
      {collapsible && (
        <button className="link small-link" onClick={() => setOpen((value) => !value)}>
          {open ? "свернуть" : "развернуть"}
        </button>
      )}
    </div>
  );
}
