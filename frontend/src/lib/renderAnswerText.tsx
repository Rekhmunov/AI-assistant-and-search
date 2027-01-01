import type { ReactNode } from "react";
import { AnswerTable } from "../components/AnswerTable";
import type { Source } from "../api/client";
import { splitTextWithMarkdownTables } from "./parseMarkdownTables";
import { renderAnswerMarkdown } from "./renderAnswerMarkdown";

/** Текстовый фрагмент: таблицы GFM, markdown и чипы источников. */
export function renderAnswerTextSegment(text: string, sources: Source[], keyPrefix: string): ReactNode[] {
  const blocks = splitTextWithMarkdownTables(text);
  const nodes: ReactNode[] = [];
  let bi = 0;

  for (const block of blocks) {
    const id = bi++;
    if (block.type === "table") {
      nodes.push(
        <AnswerTable
          key={`${keyPrefix}-tbl-${id}`}
          header={block.header}
          rows={block.rows}
          sources={sources}
          keyPrefix={`${keyPrefix}-tbl-${id}`}
        />,
      );
      continue;
    }
    const rendered = renderAnswerMarkdown(block.content, sources, `${keyPrefix}-t-${id}`);
    if (rendered.length) {
      nodes.push(
        <div key={`${keyPrefix}-txt-${id}`} className="answer-text-part">
          {rendered}
        </div>,
      );
    }
  }

  return nodes;
}
