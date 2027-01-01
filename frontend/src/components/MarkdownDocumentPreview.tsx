import type { ReactNode } from "react";
import { splitTextWithMarkdownTables } from "../lib/parseMarkdownTables";
import { renderAnswerMarkdown } from "../lib/renderAnswerMarkdown";

type Props = {
  content: string;
};

function renderDocumentChunk(text: string, key: string): ReactNode[] {
  const blocks = splitTextWithMarkdownTables(text);
  const nodes: ReactNode[] = [];
  blocks.forEach((block, i) => {
    if (block.type === "table") {
      nodes.push(
        <div key={`${key}-tbl-${i}`} className="markdown-document-table-wrap">
          <table className="markdown-document-table">
            <thead>
              <tr>
                {block.header.map((cell, ci) => (
                  <th key={ci}>{cell}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {block.rows.map((row, ri) => (
                <tr key={ri}>
                  {row.map((cell, ci) => (
                    <td key={ci}>{cell}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      return;
    }
    nodes.push(...renderAnswerMarkdown(block.content, [], `${key}-md-${i}`));
  });
  return nodes;
}

export function MarkdownDocumentPreview({ content }: Props) {
  return <div className="markdown-document-rendered">{renderDocumentChunk(content, "md")}</div>;
}
