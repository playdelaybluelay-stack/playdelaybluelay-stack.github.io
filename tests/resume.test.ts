import { readFileSync } from "node:fs";
import { expect, test } from "vitest";
import { parseResume } from "@/lib/resume";
import { page } from "./dist";

test("구역, 항목, 기간, 목록을 순서대로 읽는다", () => {
  expect(parseResume("## Career\n### 회사 | 2026.05 ~ 재직 중\n설명\n- 가\n- 나\n\n### 다음")).toEqual([
    {
      title: "Career",
      blocks: [
        { type: "item", title: "회사", period: "2026.05 ~ 재직 중" },
        { type: "text", text: "설명" },
        { type: "list", items: ["가", "나"] },
        { type: "item", title: "다음" },
      ],
    },
  ]);
});

test("비공개 메모는 여러 줄이어도 빠진다", () => {
  const out = JSON.stringify(parseResume("%%앞%%\n## A\n%%비밀\n둘째%%\n글 %%옆%% 끝"));
  expect(out).not.toMatch(/앞|비밀|둘째|옆|%%/);
  expect(out).toContain("글");
});

test("닫히지 않은 %%는 오류다", () => expect(() => parseResume("## A\n%%비밀")).toThrow("%%"));
test("구역 앞의 글은 오류다", () => expect(() => parseResume("글\n## A")).toThrow("글"));
test("알 수 없는 제목 수준은 오류다", () => expect(() => parseResume("## A\n#### 깊은 제목")).toThrow());

// 이력서는 승인만 거쳐 자동으로 바뀐다. 문구를 여기에 적으면 내용이 바뀔 때 배포가 막힌다
test("이력서 화면은 원본의 내용을 순서대로 모두 담는다", () => {
  const d = page("resume/index.html");
  const plain = (s: string) => s.replace(/\s+/g, "");
  const sections = parseResume(readFileSync("src/content/resume.md", "utf8"));
  expect(sections.length).toBeGreaterThan(0);
  expect([...d.querySelectorAll("main h2")].map((x) => plain(x.textContent!))).toEqual(sections.map((s) => plain(s.title)));
  const expected = sections.flatMap((s) => s.blocks).flatMap((b) =>
    b.type === "item" ? [b.title + (b.period ?? "")] : b.type === "list" ? b.items : [b.text],
  );
  expect([...d.querySelectorAll("main .cv :is(h3, p, li)")].map((x) => plain(x.textContent!))).toEqual(expected.map(plain));
  expect(d.querySelector("main")!.textContent).not.toContain("%%");
  expect(d.querySelector("main button")!.textContent!.trim()).toBe("PDF로 저장");
  expect(d.querySelector("header a[aria-current=page]")!.textContent!.trim()).toBe("Resume");
});
