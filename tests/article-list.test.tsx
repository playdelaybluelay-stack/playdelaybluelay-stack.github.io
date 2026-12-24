// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderToString } from "react-dom/server";
import { afterEach, expect, test } from "vitest";
import ArticleList from "@/components/ArticleList";
import type { Article } from "@/lib/content";

afterEach(cleanup);

const make = (n: number, kind: Article["kind"] = "설계"): Article[] =>
  Array.from({ length: n }, (_, i) => ({
    url: `/posts/${kind}-${i}/`, title: `${kind} ${i}`, kind, date: new Date("2026-12-18"), tags: [], minutes: 1,
  }));
const titles = () => screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent);

test("서버에서 만든 HTML에 글이 모두 들어 있다", () => {
  const html = renderToString(<ArticleList articles={make(25)} pageSize={20} />);
  expect((html.match(/<h3/g) ?? []).length).toBe(25);
  expect(html).not.toContain("더 보기");
  expect(html).toContain("2026.12.18");
});

test("글이 있는 종류만 정해진 순서로 탭에 나온다", () => {
  render(<ArticleList articles={[...make(1, "독서"), ...make(1, "설계")]} pageSize={20} />);
  expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["전체", "설계", "독서"]);
});

test("종류가 하나면 탭이 없다", () => {
  render(<ArticleList articles={make(3)} pageSize={20} />);
  expect(screen.queryByRole("tablist")).toBeNull();
  expect(titles().length).toBe(3);
});

test("탭을 바꾸면 그 종류만 나온다", async () => {
  render(<ArticleList articles={[...make(2, "독서"), ...make(1, "설계")]} pageSize={20} />);
  await userEvent.click(screen.getByRole("tab", { name: "독서" }));
  expect(titles()).toEqual(["독서 0", "독서 1"]);
});

test("더 보기는 다음 묶음을 잇고 새로 나온 첫 글로 초점을 옮긴다", async () => {
  render(<ArticleList articles={make(25)} pageSize={20} />);
  expect(titles().length).toBe(20);
  await userEvent.click(screen.getByRole("button", { name: "더 보기" }));
  expect(titles().length).toBe(25);
  expect(document.activeElement!.getAttribute("href")).toBe("/posts/설계-20/");
  expect(screen.queryByRole("button", { name: "더 보기" })).toBeNull();
});
