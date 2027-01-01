const FENCE_RE = /```[\s\S]*?```/g;
const MATH_RE = /\$\$([\s\S]+?)\$\$|\\\[([\s\S]+?)\\\]|\\\(([\s\S]+?)\\\)/g;

const COMMANDS: Record<string, string> = {
  cdot: "·",
  times: "×",
  div: "÷",
  pm: "±",
  mp: "∓",
  leq: "≤",
  geq: "≥",
  neq: "≠",
  approx: "≈",
  infty: "∞",
  ldots: "…",
  dots: "…",
};

const SUPER: Record<string, string> = {
  "0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴",
  "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹",
  "+": "⁺", "-": "⁻", "=": "⁼", "(": "⁽", ")": "⁾", n: "ⁿ", i: "ⁱ",
};

const SUB: Record<string, string> = {
  "0": "₀", "1": "₁", "2": "₂", "3": "₃", "4": "₄",
  "5": "₅", "6": "₆", "7": "₇", "8": "₈", "9": "₉",
  "+": "₊", "-": "₋", "=": "₌", "(": "₍", ")": "₎",
  a: "ₐ", e: "ₑ", i: "ᵢ", o: "ₒ", r: "ᵣ", u: "ᵤ", v: "ᵥ", x: "ₓ",
};

function mapScript(value: string, table: Record<string, string>): string {
  const chars = [...value];
  if (!chars.length || chars.some((ch) => !table[ch])) return value;
  return chars.map((ch) => table[ch]).join("");
}

export function formatMathExpression(expr: string): string {
  let text = expr.trim();
  text = text.replace(/\\left/g, "").replace(/\\right/g, "");
  text = text.replace(/\\(?:text|mathrm|mathbf|operatorname)\{([^{}]*)\}/g, "$1");
  text = text.replace(/\\frac\{([^{}]+)\}\{([^{}]+)\}/g, "($1)/($2)");
  text = text.replace(/\\sqrt\{([^{}]+)\}/g, "√($1)");
  for (const [name, symbol] of Object.entries(COMMANDS)) {
    text = text.replaceAll(`\\${name}`, symbol);
  }
  text = text.replace(/\^\{([^{}]+)\}/g, (_, value: string) => mapScript(value, SUPER));
  text = text.replace(/_\{([^{}]+)\}/g, (_, value: string) => mapScript(value, SUB));
  text = text.replace(/\^([0-9])/g, (_, value: string) => SUPER[value] ?? value);
  text = text.replace(/_([0-9])/g, (_, value: string) => SUB[value] ?? value);
  text = text.replace(/\\,/g, " ").replace(/\\;/g, " ").replace(/\\!/g, "");
  text = text.replace(/\\\{/g, "{").replace(/\\\}/g, "}");
  return text.replace(/[ \t]+\n/g, "\n").replace(/\n{3,}/g, "\n\n").trim();
}

function replaceMath(chunk: string): string {
  return chunk.replace(MATH_RE, (full, display, bracket, inline) => {
    const rendered = formatMathExpression(display ?? bracket ?? inline ?? "");
    return full.startsWith("$$") || full.startsWith("\\[") ? `\n${rendered}\n` : rendered;
  });
}

/** Переводит завершённые формулы в обычные знаки. Блоки кода не трогает. */
export function formatMathText(text: string): string {
  if (!text || (!text.includes("\\") && !text.includes("$$"))) return text;
  let out = "";
  let last = 0;
  FENCE_RE.lastIndex = 0;
  for (const match of text.matchAll(FENCE_RE)) {
    const start = match.index ?? 0;
    out += replaceMath(text.slice(last, start));
    out += match[0];
    last = start + match[0].length;
  }
  out += replaceMath(text.slice(last));
  return out;
}
