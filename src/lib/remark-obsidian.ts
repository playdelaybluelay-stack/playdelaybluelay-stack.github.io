import type { Root as HastRoot } from "hast";
import type { Blockquote, Nodes, Paragraph, Parent, PhrasingContent, Root, RootContent, Text } from "mdast";
import rehypeKatex from "rehype-katex";
import remarkBreaks from "remark-breaks";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import remarkParse from "remark-parse";
import { type Processor, unified } from "unified";
import { SKIP, visit } from "unist-util-visit";
import { tagUrl } from "./tags.ts";

// ---- $ 기호: 수식인지 금액인지 구문 분석 전에 정한다 ----

const plainParser = unified().use(remarkParse).use(remarkGfm).freeze();

/** 코드, HTML, 주소처럼 글자를 그대로 두어야 하는 범위 */
function literalRanges(md: string): [number, number][] {
  const ranges: [number, number][] = [];
  visit(plainParser.parse(md), (node) => {
    const start = node.position!.start.offset!;
    const bareLink = node.type === "link" && md[start] !== "[";
    if (bareLink || ["code", "inlineCode", "html", "definition"].includes(node.type)) {
      ranges.push([start, node.position!.end.offset!]);
      return SKIP;
    }
  });
  return ranges;
}

/**
 * Obsidian의 규칙으로 수식을 가린다. 여는 $ 뒤와 닫는 $ 앞에 공백이 없고, 닫는 $ 뒤에 숫자가 없어야 한다.
 * 수식이 아닌 $는 \$로 바꾸고, 한 줄이나 문장에 붙여 쓴 $$ 수식은 줄을 나눈다.
 */
export function normalizeMath(md: string): string {
  if (!md.includes("$")) return md;
  const ranges = literalRanges(md);
  const skipTo = (i: number) => ranges.find(([a, b]) => i >= a && i < b)?.[1];
  const find = (needle: "$" | "$$", from: number) => {
    for (let i = from; i < md.length; ) {
      const end = skipTo(i);
      if (end) i = end;
      else if (md[i] === "\\") i += 2;
      else if (/^\n[ \t>]*\n/.test(md.slice(i, i + 40)) && needle === "$") return -1;
      else if (md.startsWith(needle, i)) return i;
      else i++;
    }
    return -1;
  };

  let out = "";
  for (let i = 0; i < md.length; ) {
    const end = skipTo(i);
    if (end) {
      out += md.slice(i, end);
      i = end;
    } else if (md[i] === "\\") {
      out += md.slice(i, i + 2);
      i += 2;
    } else if (md.startsWith("$$", i)) {
      const close = find("$$", i + 2);
      if (close === -1) {
        out += "\\$\\$";
        i += 2;
        continue;
      }
      const inner = md.slice(i + 2, close);
      const prefix = /[^\n]*$/.exec(md.slice(0, i))![0];
      if (inner.includes("\n") && /^[\s>]*$/.test(prefix)) {
        const lines = inner.split("\n");
        const first = lines[0].trim() ? `\n${prefix}${lines[0].trim()}` : "";
        const last = lines.at(-1)!.replace(/^[\s>]*/, "").trimEnd();
        const middle = lines.slice(1, -1).map((l) => `\n${l}`).join("");
        out += `$$${first}${middle}${last ? `\n${prefix}${last}` : ""}\n${prefix}$$`;
        if (/^[ \t]*[^\s]/.test(md.slice(close + 2))) out += `\n${prefix}`;
      } else {
        out += `$$${inner}$$`;
      }
      i = close + 2;
    } else if (md[i] === "$") {
      const close = find("$", i + 1);
      const isMath =
        close > i + 1 && /\S/.test(md[i + 1]) && /\S/.test(md[close - 1]) && !/\d/.test(md[close + 1] ?? "");
      out += isMath ? md.slice(i, close + 1) : "\\$";
      i = isMath ? close + 1 : i + 1;
    } else {
      out += md[i++];
    }
  }
  return out;
}

// ---- 콜아웃 ----

const CALLOUTS: Record<string, [title: string, ...aliases: string[]]> = {
  note: ["참고"],
  abstract: ["요약", "summary", "tldr"],
  info: ["정보"],
  todo: ["할 일"],
  tip: ["팁", "hint", "important"],
  success: ["완료", "check", "done"],
  question: ["질문", "help", "faq"],
  warning: ["주의", "caution", "attention"],
  failure: ["실패", "fail", "missing"],
  danger: ["위험", "error"],
  bug: ["버그"],
  example: ["예시"],
  quote: ["인용", "cite"],
};
const calloutKind = (type: string) =>
  Object.keys(CALLOUTS).find((k) => k === type || CALLOUTS[k].slice(1).includes(type)) ?? "note";

const text = (value: string): Text => ({ type: "text", value });

function callout(node: Blockquote) {
  const head = node.children[0];
  const first = head?.type === "paragraph" ? head.children[0] : undefined;
  if (head?.type !== "paragraph" || first?.type !== "text") return;
  const m = /^\[!([^\]|]+)(?:\|[^\]]*)?\]([+-]?)[ \t]*/.exec(first.value);
  if (!m) return;

  first.value = first.value.slice(m[0].length);
  // 첫 줄은 제목, 나머지는 본문이다
  const cut = head.children.findIndex((c) => c.type === "text" && c.value.includes("\n"));
  let title: PhrasingContent[] = head.children;
  let rest: PhrasingContent[] = [];
  if (cut !== -1) {
    const { value } = head.children[cut] as Text;
    const at = value.indexOf("\n");
    title = [...head.children.slice(0, cut), text(value.slice(0, at))];
    rest = [text(value.slice(at + 1)), ...head.children.slice(cut + 1)];
  }
  title = title.filter((c) => c.type !== "text" || c.value);
  rest = rest.filter((c) => c.type !== "text" || c.value);

  const kind = calloutKind(m[1].trim().toLowerCase());
  const fold = m[2];
  node.data = {
    hName: fold ? "details" : "div",
    hProperties: { ...(fold === "+" && { open: true }), className: ["callout"], "data-callout": kind },
  };
  const titleNode: Paragraph = {
    type: "paragraph",
    children: title.length ? title : [text(CALLOUTS[kind][0])],
    data: { hName: fold ? "summary" : "p", hProperties: { className: ["callout-title"] } },
  };
  node.children.splice(0, 1, titleNode, ...(rest.length ? [{ type: "paragraph", children: rest } as Paragraph] : []));
}

// ---- 문장 안의 기호 ----

/** 형제 노드의 [from, to) 범위를 잘라 낸다. 위치는 [자식 번호, 글자 번호]다 */
type Point = [child: number, offset: number];
function splitAt(parent: Parent, [child, offset]: Point): number {
  const node = parent.children[child] as Text;
  parent.children.splice(child, 1, text(node.value.slice(0, offset)), text(node.value.slice(offset)));
  return child + 1;
}
function wrap(parent: Parent, open: Point, close: Point, size: [number, number], make: (c: PhrasingContent[]) => Nodes) {
  const end = splitAt(parent, close);
  (parent.children[end] as Text).value = (parent.children[end] as Text).value.slice(size[1]);
  const start = splitAt(parent, open);
  (parent.children[start] as Text).value = (parent.children[start] as Text).value.slice(size[0]);
  // 여는 쪽을 나누면서 뒤의 번호가 하나씩 밀렸다
  const inner = parent.children.slice(start, end + 1) as PhrasingContent[];
  parent.children.splice(start, inner.length, make(inner) as RootContent);
}

function highlights(parent: Parent) {
  let open: Point | undefined;
  for (let c = 0; c < parent.children.length; c++) {
    const node = parent.children[c];
    if (node.type !== "text") continue;
    for (const m of node.value.matchAll(/(?<!=)==(?!=)/g)) {
      const before = m.index === 0 ? (c === 0 ? " " : "x") : node.value[m.index - 1];
      const after = node.value[m.index + 2] ?? (c === parent.children.length - 1 ? " " : "x");
      if (open && /\S/.test(before)) {
        wrap(parent, open, [c, m.index], [2, 2], (children) => ({ type: "emphasis", children, data: { hName: "mark" } }));
        return highlights(parent);
      }
      if (!open && /\S/.test(after)) open = [c, m.index];
    }
  }
}

function inlineFootnotes(parent: Parent, root: Root, count: { n: number }) {
  let open: Point | undefined;
  let depth = 0;
  for (let c = 0; c < parent.children.length; c++) {
    const node = parent.children[c];
    if (node.type !== "text") continue;
    for (let i = 0; i < node.value.length; i++) {
      if (!open) {
        if (node.value.startsWith("^[", i)) {
          open = [c, i++];
          depth = 1;
        }
        continue;
      }
      if (node.value[i] === "[") depth++;
      if (node.value[i] === "]" && --depth === 0) {
        const identifier = `inline-${++count.n}`;
        wrap(parent, open, [c, i], [2, 1], (children) => {
          root.children.push({ type: "footnoteDefinition", identifier, label: identifier, children: [{ type: "paragraph", children }] });
          return { type: "footnoteReference", identifier, label: identifier };
        });
        return inlineFootnotes(parent, root, count);
      }
    }
  }
}

function tags(node: Text, index: number, parent: Parent) {
  const out: PhrasingContent[] = [];
  let last = 0;
  for (const m of node.value.matchAll(/(^|\s)#([\p{L}\p{M}\p{N}_/-]+)/gu)) {
    const atStart = m[1] === "" && index > 0 && parent.children[index - 1].type !== "break";
    if (atStart || !/[^\d/_-]/.test(m[2])) continue;
    const start = m.index + m[1].length;
    out.push(text(node.value.slice(last, start)), {
      type: "link",
      url: tagUrl(m[2]),
      children: [text(`#${m[2]}`)],
      data: { hProperties: { className: ["tag"] } },
    });
    last = start + m[2].length + 1;
  }
  if (!out.length) return;
  out.push(text(node.value.slice(last)));
  parent.children.splice(index, 1, ...out);
  return index + out.length;
}

// ---- 블록 ID ----

const anchor = (id: string): Paragraph => ({
  type: "paragraph",
  children: [],
  data: { hName: "span", hProperties: { id: `^${id}`, className: ["block-id"] } },
});

function blockId(node: Paragraph | Extract<Nodes, { type: "heading" }>, index: number, parent: Parent) {
  const last = node.children.at(-1);
  if (last?.type !== "text") return;
  const m = /(^|\s)\^([A-Za-z0-9-]+)\s*$/.exec(last.value);
  if (!m) return;
  last.value = last.value.slice(0, m.index);
  if (node.children.length === 1 && !last.value && index > 0) {
    // 혼자 있는 ID는 바로 앞의 표나 목록을 가리킨다
    parent.children.splice(index, 1);
    parent.children.splice(index - 1, 0, anchor(m[2]));
    return index + 1;
  }
  node.children.unshift(anchor(m[2]) as unknown as PhrasingContent);
}

// ---- 이미지 크기 ----

function imageSize(node: Extract<Nodes, { type: "image" }>) {
  const m = /^(?:(.*)\|)?\s*(\d+)(?:x(\d+))?\s*$/.exec(node.alt ?? "");
  if (!m) return;
  node.alt = m[1] ?? "";
  node.data = { ...node.data, hProperties: { width: Number(m[2]), ...(m[3] && { height: Number(m[3]) }) } };
}

export function remarkObsidian(this: Processor) {
  const parse = this.parser!;
  this.parser = (document, file) => parse(normalizeMath(document), file);

  return (root: Root) => {
    visit(root, "blockquote", callout);
    visit(root, ["paragraph", "heading"], (node, index, parent) =>
      blockId(node as Paragraph, index!, parent as Parent),
    );
    const count = { n: 0 };
    visit(root, (node) => {
      if (!("children" in node)) return;
      inlineFootnotes(node as Parent, root, count);
      highlights(node as Parent);
    });
    visit(root, (node, index, parent) => {
      if (node.type === "link" || node.type === "linkReference") return SKIP;
      if (node.type === "text") return tags(node, index!, parent as Parent);
      if (node.type === "image") imageSize(node);
      if (node.type === "inlineMath") displayMath(node);
    });
  };
}

/** 한 줄로 쓴 $$수식$$은 문장 안에 있어도 따로 놓는다 */
function displayMath(node: Extract<Nodes, { type: "inlineMath" }>) {
  const { start, end } = node.position!;
  if (end.offset! - start.offset! < node.value.length + 4) return;
  node.data = { ...node.data, hProperties: { className: ["language-math", "math-display"] } };
}

/** 할 일 체크박스에 화면 낭독기가 읽을 이름을 붙인다 */
function rehypeTaskLabel() {
  return (root: HastRoot) =>
    visit(root, "element", (node) => {
      if (node.tagName !== "input" || node.properties.type !== "checkbox") return;
      node.properties.ariaLabel = node.properties.checked ? "완료" : "미완료";
    });
}

/** 좁은 화면에서 표만 안쪽으로 스크롤되게 감싼다 */
function rehypeTableWrap() {
  return (root: HastRoot) =>
    visit(root, "element", (node, index, parent) => {
      if (node.tagName !== "table") return;
      parent!.children[index!] = { type: "element", tagName: "div", properties: { className: ["table-wrap"], tabIndex: 0, role: "group", ariaLabel: "표" }, children: [node] };
      return SKIP;
    });
}

export const markdownOptions = {
  syntaxHighlight: { type: "shiki" as const, excludeLangs: ["mermaid", "math"] },
  shikiConfig: {
    themes: { light: "github-light-default" as const, dark: "github-dark-default" as const },
    defaultColor: "light-dark()" as const,
  },
  gfm: true,
  // 따옴표와 줄표를 쓴 그대로 둔다
  smartypants: false,
  remarkPlugins: [remarkMath, remarkObsidian, remarkBreaks],
  rehypePlugins: [rehypeKatex, rehypeTaskLabel, rehypeTableWrap],
  remarkRehype: { footnoteLabel: "각주", footnoteBackLabel: "본문으로 돌아가기" },
};
