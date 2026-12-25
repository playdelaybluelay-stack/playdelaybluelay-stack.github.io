import { expect, test } from "vitest";
import { page, readDist } from "./dist";

test("404는 공통 머리말을 갖는다", () => {
  const d = page("404.html");
  expect(d.documentElement.lang).toBe("ko");
  expect(d.querySelector("header a[href='/resume/']")!.textContent!.trim()).toBe("Resume");
  expect(d.querySelector("header a[href='/resume/']")!.className).toContain("border");
  expect(d.querySelector("a.skip-link")!.getAttribute("href")).toBe("#main");
  expect(d.querySelector("#main")).not.toBeNull();
  expect(d.querySelector("header a[href='/#posts']")).toBeNull();
});

test("외부 글꼴을 부르지 않는다", () => {
  expect(readDist("404.html")).not.toMatch(/fonts\.googleapis|jsdelivr/);
});

test("검색과 공유에 쓰는 메타 정보가 있다", () => {
  const d = page("404.html");
  const og = (p: string) => d.querySelector(`meta[property='og:${p}']`)?.getAttribute("content");
  expect(og("image")).toBe("https://playdelaybluelay-stack.github.io/og-default.png");
  expect(og("site_name")).toBe("한예빈");
  expect(og("title")).toBeTruthy();
  expect(d.querySelector("meta[name=description]")!.getAttribute("content")).toBeTruthy();
  expect(d.querySelector("link[rel=alternate][type='application/rss+xml']")!.getAttribute("href")).toContain("/index.xml");
});

test("테마 단추는 이름이 있다", () => {
  const b = page("404.html").querySelector("header button[data-theme-toggle]")!;
  expect(b.getAttribute("aria-label")).toBe("어두운 화면으로 전환");
});

test("홈 문구와 프로젝트 순서", () => {
  const d = page("index.html");
  expect(d.querySelector("h1")!.textContent).toBe("Why? How!");
  expect(d.querySelector(".hero .lead")!.innerHTML).toMatch(/설계하고 운영하며<br[^>]*>\s*선택 이유와 학습 과정을 기록/);
  expect([...d.querySelectorAll("#projects h3")].map((x) => x.textContent)).toEqual([
    "LLM 멀티 테넌트 게이트웨이", "AWS Pilot Light 멀티리전 재해복구", "온프레미스 3-Tier 인프라",
  ]);
  expect([...d.querySelectorAll("#projects small")].map((x) => x.textContent)).toEqual([
    "in-progress", "2025.12 ~ 2026.02", "2025.10 ~ 2025.11",
  ]);
  for (const svg of d.querySelectorAll(".rings svg")) expect(svg.closest("[aria-hidden=true]")).not.toBeNull();
  expect(d.querySelectorAll(".rings svg").length).toBe(2);
});

test("공개 글이 없으면 Articles가 어디에도 없다", () => {
  const d = page("index.html");
  expect(d.querySelector("#posts")).toBeNull();
  expect(d.querySelector("header a[href='/#posts']")).toBeNull();
});

test("게이트웨이 상세는 기존 본문과 마일스톤을 모두 담는다", () => {
  const d = page("projects/llm-gateway/index.html");
  const labels = [...d.querySelectorAll("main h2")].map((x) => x.textContent);
  expect(labels).toEqual(["Background& Context", "게이트웨이가 하는 일", "구조", "약관이 정한 설계 제약", "Milestones"]);
  expect([...d.querySelectorAll(".ms small")].map((x) => x.textContent)).toEqual([
    "done", "in-progress", "planned", "planned", "planned", "planned",
  ]);
  const t = d.body.textContent!;
  for (const s of ["업타임 체커는 버리지 않고", "아끼는 것은 돈보다 한도", "처음 세운 라우팅 가설", "outbound pull", "circumvent any rate limits"])
    expect(t).toContain(s);
  expect(d.querySelectorAll("main table").length).toBe(2);
});

test("완료 프로젝트", () => {
  const d = page("projects/aws-pilot-light-dr/index.html");
  expect([...d.querySelectorAll("main h2")].map((x) => x.textContent)).toEqual(["성과", "역할과 기간", "수행내역", "저장소"]);
  for (const s of ["RTO 15분", "23건", "Cognito", "5명 팀에서"]) expect(d.body.textContent).toContain(s);
  expect(d.querySelector("main a[href='https://github.com/playdelaybluelay-stack/aws-pilot-light-dr']")).not.toBeNull();
  expect(page("projects/onprem-3tier/index.html").querySelector("main a[href$='/3tier-docker-ops']")).not.toBeNull();
});
