import { expect, test } from "vitest";
import { page, readDist } from "./dist";

test("404는 공통 머리말을 갖는다", () => {
  const d = page("404.html");
  expect(d.documentElement.lang).toBe("ko");
  expect(d.querySelector("header a[href='/resume/']")!.textContent!.trim()).toBe("Resume");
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
