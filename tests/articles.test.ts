import { existsSync, readdirSync } from "node:fs";
import { describe, expect, test } from "vitest";
import { copyText } from "@/scripts/copy-text";
import { page, readDist } from "./dist";

const F = "dist-fixture";
const syntax = page("posts/syntax/index.html", F);
const short = page("posts/short/index.html", F);

test("글 정보", () => {
  const info = syntax.querySelector(".info")!;
  for (const s of ["설계", "2026년 12월 18일", "읽는 데"]) expect(info.textContent).toContain(s);
  expect([...info.querySelectorAll("a[href^='/tags/']")].map((a) => a.getAttribute("href"))).toEqual(["/tags/점검-문법/", "/tags/aws/"]);
  expect(syntax.querySelector("time")!.getAttribute("datetime")).toBe("2026-12-18");
  expect(syntax.querySelector("meta[property='og:type']")!.getAttribute("content")).toBe("article");
});

test("독서 글은 책을 밝힌다", () => {
  const t = page("notes/book/index.html", F).querySelector("article")!.textContent!;
  expect(t).toContain("『책 제목』, 저자");
  expect(t).toContain("독서");
});

test("h2가 네 개 이상일 때만 목차가 있고 링크가 모두 살아 있다", () => {
  const links = [...syntax.querySelectorAll("nav[aria-label=목차] a")];
  expect(links.map((a) => a.textContent)).toEqual(["할 일과 콜아웃", "표와 인용", "코드", "수식과 다이어그램", "HTML과 이미지"]);
  for (const a of links) expect(syntax.getElementById(decodeURIComponent(a.getAttribute("href")!.slice(1)))).not.toBeNull();
  expect(syntax.querySelector("details.toc")!.hasAttribute("open")).toBe(false);
  expect(short.querySelector("nav[aria-label=목차], details.toc")).toBeNull();
});

test("초안은 어디에도 나오지 않는다", () => {
  expect(existsSync(`${F}/posts/hidden`)).toBe(false);
  expect(existsSync(`${F}/tags/초안태그`)).toBe(false);
  for (const f of ["index.html", "index.xml", "sitemap-0.xml"]) expect(readDist(f, F)).not.toMatch(/초안은보이면안된다|posts\/hidden/);
  expect(readdirSync("dist").includes("posts") && existsSync("dist/posts/styleguide")).toBe(false);
});

test("크기를 지정한 로컬 이미지", () => {
  const img = syntax.querySelector("img[alt='크기를 줄인 그림']")!;
  expect(img.getAttribute("width")).toBe("300");
  expect(img.getAttribute("height")).toBe("100");
  expect(existsSync(F + img.getAttribute("src"))).toBe(true);
});

test("Mermaid와 수식 파일은 그 글에서만 부른다", () => {
  const scripts = (d: Document) =>
    [...d.querySelectorAll("script")].map((x) => (x.src ? readDist(new URL(x.src).pathname.slice(1), F) : x.textContent)).join("\n");
  expect(scripts(syntax)).toContain("language-mermaid");
  expect(scripts(short)).not.toContain("language-mermaid");
  expect(syntax.querySelector("link[href*=katex]")).not.toBeNull();
  expect(readDist("posts/short/index.html", F)).not.toMatch(/mermaid|katex/i);
  const css = readDist(syntax.querySelector("link[href*=katex]")!.getAttribute("href")!.slice(1), F);
  const font = /url\(([^)]+\.woff2)\)/.exec(css)![1].replace(/["']/g, "");
  expect(existsSync(font.startsWith("/") ? F + font : `${F}/_astro/${font}`)).toBe(true);
});

test("태그 페이지", () => {
  const d = page("tags/aws/index.html", F);
  expect(d.querySelector("h1")!.textContent).toBe("#AWS");
  expect([...d.querySelectorAll("main h3")].map((x) => x.textContent)).toEqual(["짧은 글", "문법 점검: 모든 문법을 담은 글"]);
});

test("홈과 메뉴에 글이 최신순으로 나온다", () => {
  const d = page("index.html", F);
  expect(d.querySelector("header a[href='/#posts']")!.textContent).toBe("Articles");
  expect([...d.querySelectorAll("#posts h3")].map((x) => x.textContent)).toEqual([
    "짧은 글", "문법 점검: 모든 문법을 담은 글", "책을 읽고 남긴 정리",
  ]);
});

test("마일스톤에 연결된 글이 붙는다", () => {
  const active = page("projects/llm-gateway/index.html", F).querySelector(".ms > .active")!;
  expect(active.querySelector("a[href='/posts/syntax/']")).not.toBeNull();
});

test("RSS는 기존 주소에 최신순, 절대 주소로 나온다", () => {
  const xml = readDist("index.xml", F);
  const links = [...xml.matchAll(/<item>.*?<link>(.*?)<\/link>/gs)].map((m) => m[1]);
  expect(links).toEqual(["posts/short/", "posts/syntax/", "notes/book/"].map((u) => `https://playdelaybluelay-stack.github.io/${u}`));
  expect(readDist("index.xml")).toContain("<channel>");
});

test("기존 주소는 새 주소로 이어진다", () => {
  for (const [from, to] of [["about", "/resume/"], ["projects", "/#projects"], ["notes", "/#posts"], ["posts", "/#posts"], ["tags", "/#posts"]])
    expect(page(`${from}/index.html`).querySelector("meta[http-equiv=refresh]")!.getAttribute("content")).toBe(`0;url=${to}`);
});

test("robots.txt와 sitemap", () => {
  expect(readDist("robots.txt")).toContain("https://playdelaybluelay-stack.github.io/sitemap-index.xml");
  const map = readDist("sitemap-0.xml");
  expect(map).toContain("/projects/llm-gateway/");
  expect(map).not.toMatch(/\/about\/|\/404/);
});

describe("코드 복사", () => {
  test("콘솔 기록에서는 프롬프트를 뺀다", () =>
    expect(copyText("$ kubectl get pods\nNAME  READY\n$ echo $HOME", "console")).toBe("kubectl get pods\nNAME  READY\necho $HOME"));
  test("다른 언어는 그대로다", () => expect(copyText("$ a\nb", "bash")).toBe("$ a\nb"));
});
