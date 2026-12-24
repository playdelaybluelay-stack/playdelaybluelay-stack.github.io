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

test("이력서 화면", () => {
  const d = page("resume/index.html");
  expect([...d.querySelectorAll("main h2")].map((x) => x.textContent)).toEqual([
    "Career", "Projects", "Tech Stack", "Certifications", "Education& Experience",
  ]);
  const t = d.querySelector("main")!.textContent!;
  expect(t).toContain("2027.08 졸업 예정");
  expect(t).not.toContain("2027.02");
  expect(t).not.toContain("%%");
  expect(d.querySelector("main button")!.textContent!.trim()).toBe("PDF로 저장");
  expect(d.querySelector("header a[aria-current=page]")!.textContent!.trim()).toBe("Resume");
});
