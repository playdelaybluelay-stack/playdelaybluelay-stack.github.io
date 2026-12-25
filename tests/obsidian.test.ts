import { readFileSync } from "node:fs";
import { createMarkdownProcessor } from "@astrojs/markdown-remark";
import { JSDOM } from "jsdom";
import { describe, expect, test } from "vitest";
import { markdownOptions } from "@/lib/remark-obsidian";

const processor = await createMarkdownProcessor(markdownOptions);
const render = async (md: string) => (await processor.render(md)).code;
const dom = async (md: string) => new JSDOM(await render(md)).window.document.body;

describe("형광펜과 각주", () => {
  test.each([
    ["==강조==", "<mark>강조</mark>"],
    ["==**굵은** 강조==", "<mark><strong>굵은</strong> 강조</mark>"],
    ["앞 ==가== 중간 ==나== 뒤", "앞 <mark>가</mark> 중간 <mark>나</mark> 뒤"],
    ["**==강조==**", "<strong><mark>강조</mark></strong>"],
  ])("%s", async (md, html) => expect(await render(md)).toContain(html));

  test("인라인 각주는 글 끝에 모이고 기호가 남지 않는다", async () => {
    const b = await dom("글^[설명 **굵게** [링크](https://e.com)] 이어서\n\n보통[^1]\n\n[^1]: 일반 각주");
    expect(b.querySelectorAll("[data-footnote-ref]").length).toBe(2);
    expect(b.querySelector("section[data-footnotes]")!.textContent).toContain("설명 굵게 링크");
    expect(b.querySelector("section[data-footnotes] a[href='https://e.com']")).not.toBeNull();
    expect(b.textContent).not.toContain("^[");
    expect(b.querySelector("#footnote-label")!.textContent).toBe("각주");
  });
});

describe("콜아웃", () => {
  test("제목이 없으면 종류의 이름이 붙는다", async () => {
    const c = (await dom("> [!info]\n> 본문")).querySelector(".callout")!;
    expect(c.getAttribute("data-callout")).toBe("info");
    expect(c.querySelector(".callout-title")!.textContent).toBe("정보");
    expect(c.textContent).toContain("본문");
    expect(c.textContent).not.toContain("[!");
  });

  test.each([
    ["summary", "abstract", "요약"], ["TLDR", "abstract", "요약"], ["hint", "tip", "팁"], ["important", "tip", "팁"],
    ["check", "success", "완료"], ["faq", "question", "질문"], ["caution", "warning", "주의"], ["missing", "failure", "실패"],
    ["error", "danger", "위험"], ["bug", "bug", "버그"], ["example", "example", "예시"], ["cite", "quote", "인용"],
    ["todo", "todo", "할 일"], ["없는종류", "note", "참고"],
  ])("%s → %s", async (type, kind, title) => {
    const c = (await dom(`> [!${type}]\n> 본문`)).querySelector(".callout")!;
    expect(c.getAttribute("data-callout")).toBe(kind);
    expect(c.querySelector(".callout-title")!.textContent).toBe(title);
  });

  test("접기", async () => {
    const closed = (await dom("> [!tip]- 접힘 **굵게**\n> 본문")).querySelector("details")!;
    expect(closed.open).toBe(false);
    expect(closed.querySelector("summary")!.innerHTML).toBe("접힘 <strong>굵게</strong>");
    expect((await dom("> [!tip]+ 펼침\n> 본문")).querySelector("details")!.open).toBe(true);
  });

  test("중첩과 제목만 있는 콜아웃", async () => {
    const b = await dom("> [!note] A\n> > [!bug] B\n> > 안");
    expect(b.querySelector('[data-callout="note"] [data-callout="bug"]')!.textContent).toContain("안");
    expect((await dom("> [!note] 제목만")).querySelector(".callout")!.textContent!.trim()).toBe("제목만");
  });

  test("보통 인용은 그대로다", async () => expect(await render("> 인용")).toContain("<blockquote>"));
});

describe("태그와 블록 ID", () => {
  test("본문 태그는 태그 페이지로 간다", async () => {
    const a = (await dom("본문 #네트워크/기초 끝, #aws.")).querySelectorAll("a");
    expect([...a].map((x) => decodeURIComponent(x.getAttribute("href")!))).toEqual(["/tags/네트워크-기초/", "/tags/aws/"]);
    expect(a[0].textContent).toBe("#네트워크/기초");
  });

  test("링크 안의 # 글자는 태그가 아니다", async () =>
    expect((await dom("[보기 #태그](https://e.com)")).querySelectorAll("a").length).toBe(1));

  test("블록 ID는 숨고 위치만 남는다", async () => {
    const b = await dom("문단 끝 ^abc\n\n- 항목 ^item\n\n| a |\n|---|\n| b |\n\n^table");
    for (const id of ["^abc", "^item", "^table"]) expect(b.ownerDocument.getElementById(id), id).not.toBeNull();
    expect(b.textContent).not.toContain("^");
    const table = b.querySelector("table")!;
    const anchor = b.ownerDocument.getElementById("^table")!;
    expect(anchor.compareDocumentPosition(table) & 4).toBe(4);
  });
});

describe("이미지, 줄바꿈, HTML", () => {
  test("크기", async () => {
    const img = async (md: string) => (await dom(md)).querySelector("img")!;
    const a = await img("![설명|300](https://e.com/a.png)");
    expect([a.getAttribute("width"), a.getAttribute("height"), a.alt]).toEqual(["300", null, "설명"]);
    const b = await img("![300x200](https://e.com/a.png)");
    expect([b.getAttribute("width"), b.getAttribute("height"), b.alt]).toEqual(["300", "200", ""]);
    expect((await img("![2026년 그림](https://e.com/a.png)")).alt).toBe("2026년 그림");
  });

  test("한 줄 줄바꿈", async () => expect(await render("첫 줄\n둘째 줄")).toMatch(/첫 줄<br>\s*둘째 줄/));

  test("표는 안쪽으로 스크롤되는 상자에 담긴다", async () =>
    expect((await dom("| a |\n|---|\n| b |")).querySelector(".table-wrap > table")).not.toBeNull());

  test("HTML", async () =>
    expect(await render("<details><summary>제목</summary>속</details>")).toContain("<summary>제목</summary>속"));
});

describe("수식과 다이어그램", () => {
  test.each(["$a_1$", "식 $\\frac{1}{2}$은", "$5 수식 $x$ 끝"])("%s 에는 인라인 수식이 하나", async (md) => {
    const b = await dom(md);
    expect(b.querySelectorAll(".katex").length).toBe(1);
    expect(b.querySelector(".katex-display, .katex-error")).toBeNull();
  });

  test.each(["$$\nx\n$$", "$$x^2$$", "$$ x\n+ y $$\n\n뒤 문단", "> $$ x\n> + y $$"])("%s 는 따로 놓인 수식", async (md) => {
    const b = await dom(md);
    expect(b.querySelectorAll(".katex-display").length).toBe(1);
    expect(b.querySelector(".katex-error")).toBeNull();
    if (md.includes("뒤 문단")) expect(b.querySelector("p:last-child")!.textContent).toBe("뒤 문단");
  });

  test("Mermaid 코드는 그대로 넘긴다", async () =>
    expect(await render("```mermaid\ngraph LR\n  A --> B\n```")).toContain('class="language-mermaid"'));
});

describe("글자 그대로 보여야 하는 것", () => {
  const plain = [
    ["`==x==`", "==x=="], ["`$HOME`", "$HOME"], ["`#태그`", "#태그"], ["`a ^[b]`", "a ^[b]"],
    ["비용은 $5에서 $10", "비용은 $5에서 $10"], ["값 $ 5 $ 원", "값 $ 5 $ 원"], ["끝나지 않은 $$ 기호", "끝나지 않은 $$ 기호"],
    ["C# 언어", "C# 언어"], ["이슈 #1", "이슈 #1"], ["a == b", "a == b"], ["a == b == c", "a == b == c"],
    ["https://e.com/a#b", "https://e.com/a#b"], ["https://e.com/?a=$1&b=2", "https://e.com/?a=$1&b=2"], ["2^10", "2^10"],
  ];
  test.each(plain)("%s", async (md, text) => {
    const b = await dom(md);
    expect(b.textContent!.trim()).toBe(text);
    expect(b.querySelector("mark, .katex, [data-footnote-ref], a[href^='/tags/']")).toBeNull();
  });

  test("금액 사이의 굵은 글씨는 살아 있다", async () => {
    const b = await dom("비용은 $5에서 **굵게** $10");
    expect(b.querySelector("strong")!.textContent).toBe("굵게");
    expect(b.textContent!.trim()).toBe("비용은 $5에서 굵게 $10");
  });

  test.each(["```\nCODE\n```", "```bash\nCODE\n```", "- 목록\n\n  ```\n  CODE\n  ```", "문단\n\n    CODE"])("코드 블록 %#", async (md) => {
    const code = "==a== ^[b] #태그 $HOME $x$ [!info] ^id";
    const b = await dom(md.replace("CODE", code));
    expect(b.querySelector("pre")!.textContent!.trim()).toBe(code);
    expect(b.querySelector("mark, .katex, [data-footnote-ref], a")).toBeNull();
  });
});

test("점검 노트에 기호가 남지 않는다", async () => {
  const b = await dom(readFileSync("tests/fixtures/content/posts/syntax/index.md", "utf8").split("---\n").slice(2).join("---\n"));
  b.querySelectorAll("pre, code, .katex").forEach((e) => e.remove());
  expect(b.textContent).not.toMatch(/==|\^\[|\[!|\$|\^[a-z]/);
  expect(b.querySelectorAll("table, input[type=checkbox], del, hr, blockquote, ol, em").length).toBeGreaterThan(6);
});

describe("접근성", () => {
  test("할 일 체크박스는 상태를 이름으로 갖는다", async () => {
    const b = await dom("- [x] 끝낸 일\n- [ ] 남은 일");
    expect([...b.querySelectorAll("input")].map((i) => i.getAttribute("aria-label"))).toEqual(["완료", "미완료"]);
  });

  test("가로로 스크롤되는 표는 키보드로 움직일 수 있다", async () => {
    const wrap = (await dom("| a | b |\n|---|---|\n| 1 | 2 |")).querySelector(".table-wrap")!;
    expect(["tabindex", "role", "aria-label"].map((a) => wrap.getAttribute(a))).toEqual(["0", "group", "표"]);
  });

  test("코드 색은 배경과 4.5:1 이상 차이 난다", async () => {
    const css = readFileSync("src/styles/global.css", "utf8");
    const muted = /--muted: light-dark\((#\w{6}), (#\w{6})\)/.exec(css)!.slice(1);
    const luminance = (hex: string) => {
      const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const html = await render("```yaml\nspec:\n  replicas: 2 # 주석\n```\n\n```ts\nconst a = `x${f(1)}`;\n```\n\n```diff\n- a\n+ b\n```");
    const pairs = [...html.matchAll(/<span style="color:light-dark\((#\w{6}), ?(#\w{6})\)/g)];
    expect(pairs.length).toBeGreaterThan(5);
    for (const pair of pairs)
      for (const mode of [0, 1]) {
        const [hi, lo] = [luminance(pair[mode + 1]), luminance(muted[mode])].sort((a, b) => b - a);
        expect((hi + 0.05) / (lo + 0.05), pair[mode + 1]).toBeGreaterThanOrEqual(4.5);
      }
  });
});
