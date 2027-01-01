import type { ReactNode } from "react";
import MarkdownIt from "markdown-it";
import type { Source } from "../api/client";
import { SourceChipsRow } from "../components/SourceChipsRow";
import { SourceLink } from "../components/SourceLink";
import { linkifyPlainText } from "./linkifyInlineText";
import { parseParagraphCitations } from "./paragraphCitations";
import { formatMathText } from "./formatMathText";
import { normalizeLinkHref } from "./sourceView";

type Token = ReturnType<MarkdownIt["parse"]>[number];

const md = new MarkdownIt({
  html: false,
  linkify: false,
  breaks: false,
});
md.enable("strikethrough");
// Разбираем ссылку целиком, а небезопасный адрес отбрасываем при отрисовке.
md.validateLink = () => true;

const BLOCK_CHIPS_CLASS = "source-chips-row source-chips-row--block";
const BOLD_HEADING_RE = /^\*\*([^*].*?)\*\*$/;
const UNDER_HEADING_RE = /^__([^_].*?)__$/;

type RenderCtx = {
  sources: Source[];
  keyPrefix: string;
  n: number;
};

function nextKey(ctx: RenderCtx, hint: string): string {
  ctx.n += 1;
  return `${ctx.keyPrefix}-${hint}-${ctx.n}`;
}

function citationIndices(text: string): number[] {
  return parseParagraphCitations(text).indices;
}

/** Текст абзаца без inline-кода: [1] внутри `кода` не считается цитатой. */
function citationSourceText(inline: Token | undefined): string {
  if (!inline?.children?.length) {
    return inlineText(inline).replace(/`+[^`\n]*`+/g, " ");
  }
  return inline.children
    .filter((child) => child.type !== "code_inline")
    .map((child) => child.content || "")
    .join("");
}

function stripCitations(text: string): string {
  return parseParagraphCitations(text).text;
}

function renderChips(indices: number[], sources: Source[]): ReactNode {
  if (!indices.length || !sources.length) return null;
  return <SourceChipsRow indices={indices} sources={sources} className={BLOCK_CHIPS_CLASS} />;
}

function renderPlain(text: string, ctx: RenderCtx): ReactNode[] {
  const clean = stripCitations(text);
  if (!clean) return [];
  const nodes: ReactNode[] = [];
  for (const part of linkifyPlainText(clean)) {
    if (part.type === "text") {
      nodes.push(<span key={nextKey(ctx, "t")}>{part.value}</span>);
      continue;
    }
    const href = normalizeLinkHref(part.href);
    if (!href) {
      nodes.push(<span key={nextKey(ctx, "t")}>{part.label}</span>);
      continue;
    }
    nodes.push(
      <SourceLink key={nextKey(ctx, "a")} href={href} className="answer-link cite-link">
        {part.label}
      </SourceLink>,
    );
  }
  return nodes;
}

function renderInline(tokens: Token[] | null | undefined, ctx: RenderCtx): ReactNode[] {
  if (!tokens?.length) return [];
  const nodes: ReactNode[] = [];
  let i = 0;
  while (i < tokens.length) {
    const token = tokens[i];
    if (token.type === "text") {
      nodes.push(...renderPlain(token.content, ctx));
      i += 1;
      continue;
    }
    if (token.type === "softbreak" || token.type === "hardbreak") {
      nodes.push(<br key={nextKey(ctx, "br")} />);
      i += 1;
      continue;
    }
    if (token.type === "code_inline") {
      nodes.push(
        <code key={nextKey(ctx, "c")} className="answer-inline-code">
          {token.content}
        </code>,
      );
      i += 1;
      continue;
    }
    if (token.type === "strong_open" || token.type === "em_open" || token.type === "s_open" || token.type === "link_open") {
      const closeType = token.type.replace("_open", "_close");
      const inner: Token[] = [];
      i += 1;
      while (i < tokens.length && tokens[i].type !== closeType) {
        inner.push(tokens[i]);
        i += 1;
      }
      const body = renderInline(inner, ctx);
      if (token.type === "strong_open") {
        nodes.push(
          <strong key={nextKey(ctx, "b")} className="answer-bold">
            {body}
          </strong>,
        );
      } else if (token.type === "em_open") {
        nodes.push(
          <em key={nextKey(ctx, "i")} className="answer-italic">
            {body}
          </em>,
        );
      } else if (token.type === "s_open") {
        nodes.push(
          <s key={nextKey(ctx, "s")} className="answer-strike">
            {body}
          </s>,
        );
      } else {
        const href = normalizeLinkHref(token.attrGet("href"));
        const label = body.length ? body : stripCitations(token.content);
        nodes.push(
          href ? (
            <SourceLink key={nextKey(ctx, "a")} href={href} className="answer-link cite-link">
              {label}
            </SourceLink>
          ) : (
            <span key={nextKey(ctx, "t")}>{label}</span>
          ),
        );
      }
      i += 1;
      continue;
    }
    if (token.type === "image") {
      i += 1;
      continue;
    }
    if (token.content) nodes.push(...renderPlain(token.content, ctx));
    i += 1;
  }
  return nodes;
}

function inlineText(token: Token | undefined): string {
  if (!token) return "";
  if (token.content) return token.content;
  return (token.children ?? []).map((child) => child.content).join("");
}

function findClose(tokens: Token[], openIndex: number): number {
  const open = tokens[openIndex];
  const closeType = open.type.replace("_open", "_close");
  let depth = 0;
  for (let i = openIndex; i < tokens.length; i += 1) {
    if (tokens[i].type === open.type) depth += 1;
    if (tokens[i].type === closeType) {
      depth -= 1;
      if (depth === 0) return i;
    }
  }
  return tokens.length - 1;
}

function renderBlocks(tokens: Token[], ctx: RenderCtx, listDepth = 0): ReactNode[] {
  const nodes: ReactNode[] = [];
  let i = 0;
  while (i < tokens.length) {
    const token = tokens[i];
    if (token.type === "heading_open") {
      const close = findClose(tokens, i);
      const inline = tokens[i + 1];
      const level = Math.min(Math.max(Number(token.tag.slice(1)) || 2, 1), 6);
      const Tag = (`h${Math.min(level, 4)}`) as "h1" | "h2" | "h3" | "h4";
      nodes.push(
        <Tag key={nextKey(ctx, "h")} className={`answer-heading answer-heading--h${level}`}>
          <span className="answer-heading-body">{renderInline(inline?.children, ctx)}</span>
          {renderChips(citationIndices(citationSourceText(inline)), ctx.sources)}
        </Tag>,
      );
      i = close + 1;
      continue;
    }
    if (token.type === "paragraph_open") {
      const close = findClose(tokens, i);
      const inline = tokens[i + 1];
      const raw = inlineText(inline).trim();
      const boldHeading = raw.match(BOLD_HEADING_RE) || raw.match(UNDER_HEADING_RE);
      if (boldHeading && listDepth === 0) {
        nodes.push(
          <h3 key={nextKey(ctx, "h")} className="answer-heading answer-heading--h3">
            <span className="answer-heading-body">{boldHeading[1]}</span>
            {renderChips(citationIndices(citationSourceText(inline)), ctx.sources)}
          </h3>,
        );
      } else {
        const body = renderInline(inline?.children, ctx);
        const indices = citationIndices(citationSourceText(inline));
        if (body.length || indices.length) {
          nodes.push(
            <p key={nextKey(ctx, "p")} className="answer-paragraph">
              <span className="answer-paragraph-body">{body}</span>
              {renderChips(indices, ctx.sources)}
            </p>,
          );
        }
      }
      i = close + 1;
      continue;
    }
    if (token.type === "bullet_list_open" || token.type === "ordered_list_open") {
      const close = findClose(tokens, i);
      const ordered = token.type === "ordered_list_open";
      const start = Number(token.attrGet("start") || "1");
      const items: ReactNode[] = [];
      let j = i + 1;
      while (j < close) {
        if (tokens[j].type !== "list_item_open") {
          j += 1;
          continue;
        }
        const itemClose = findClose(tokens, j);
        const itemNodes = renderBlocks(tokens.slice(j + 1, itemClose), ctx, listDepth + 1);
        items.push(
          <li key={nextKey(ctx, "li")} className="answer-list-item">
            {itemNodes}
          </li>,
        );
        j = itemClose + 1;
      }
      const ListTag = ordered ? "ol" : "ul";
      nodes.push(
        <ListTag
          key={nextKey(ctx, "l")}
          className={`answer-list ${ordered ? "answer-list--ol" : "answer-list--ul"}`}
          start={ordered && start !== 1 ? start : undefined}
          style={ordered ? { counterReset: `answer-ol ${Number.isFinite(start) ? start - 1 : 0}` } : undefined}
        >
          {items}
        </ListTag>,
      );
      i = close + 1;
      continue;
    }
    if (token.type === "blockquote_open") {
      const close = findClose(tokens, i);
      nodes.push(
        <blockquote key={nextKey(ctx, "q")} className="answer-blockquote">
          {renderBlocks(tokens.slice(i + 1, close), ctx, listDepth)}
        </blockquote>,
      );
      i = close + 1;
      continue;
    }
    if (token.type === "hr") {
      nodes.push(<hr key={nextKey(ctx, "hr")} className="answer-hr" />);
      i += 1;
      continue;
    }
    if (token.type === "fence" || token.type === "code_block") {
      nodes.push(
        <pre key={nextKey(ctx, "pre")} className="answer-code-block">
          <code>{token.content}</code>
        </pre>,
      );
      i += 1;
      continue;
    }
    i += 1;
  }
  return nodes;
}

/** Markdown ответа: заголовки, вложенные и свободные списки, цитаты источников. */
export function renderAnswerMarkdown(text: string, sources: Source[], keyPrefix: string): ReactNode[] {
  const tokens = md.parse(formatMathText(text.replace(/\r\n/g, "\n")), {});
  return renderBlocks(tokens, { sources, keyPrefix, n: 0 });
}
