export type Block =
  | { type: "item"; title: string; period?: string }
  | { type: "text"; text: string }
  | { type: "list"; items: string[] };

export interface Section {
  title: string;
  blocks: Block[];
}

/**
 * 이력서 원본의 형식: ## 구역, ### 항목 | 기간, 문단, - 목록, %%비공개 메모%%
 * 메모가 닫히지 않았거나 모르는 형식이면 공개될 수 있으므로 빌드를 멈춘다.
 */
export function parseResume(md: string): Section[] {
  const text = md.replace(/%%[\s\S]*?%%/g, "");
  if (text.includes("%%")) throw new Error("이력서에 닫히지 않은 %% 메모가 있다");

  const sections: Section[] = [];
  for (const line of text.split("\n").map((l) => l.trim()).filter(Boolean)) {
    if (line.startsWith("## ")) {
      sections.push({ title: line.slice(3).trim(), blocks: [] });
      continue;
    }
    const blocks = sections.at(-1)?.blocks;
    if (!blocks) throw new Error(`이력서의 첫 구역(##) 앞에 글이 있다: ${line}`);
    const last = blocks.at(-1);
    if (line.startsWith("### ")) {
      const [title, period] = line.slice(4).split(" | ").map((s) => s.trim());
      blocks.push({ type: "item", title, ...(period && { period }) });
    } else if (line.startsWith("#")) {
      throw new Error(`이력서에서 쓸 수 없는 제목 수준이다: ${line}`);
    } else if (line.startsWith("- ")) {
      if (last?.type === "list") last.items.push(line.slice(2));
      else blocks.push({ type: "list", items: [line.slice(2)] });
    } else {
      blocks.push({ type: "text", text: line });
    }
  }
  return sections;
}
