import { expect, test } from "vitest";
import { formatDate, formatDotted, formatPeriod, readingMinutes, sortProjects } from "@/lib/format";
import { noteSchema, postSchema, projectSchema } from "@/lib/schema";
import { tagSlug } from "@/lib/tags";

const d = (s: string) => new Date(s);

test("날짜는 시간대와 무관하게 쓴 그대로다", () => {
  expect(formatDate(d("2026-12-18"))).toBe("2026년 12월 18일");
  expect(formatDotted(d("2026-01-08"))).toBe("2026.01.08");
});

test("기간", () => {
  expect(formatPeriod(d("2025-12-01"), d("2026-02-01"))).toBe("2025.12 ~ 2026.02");
  expect(formatPeriod(d("2026-07-01"))).toBe("2026.07 ~ 진행 중");
});

test("읽는 시간은 공백을 뺀 글자 500자에 1분이고 최소 1분이다", () => {
  expect(readingMinutes("가".repeat(500) + "  \n")).toBe(1);
  expect(readingMinutes("가".repeat(501))).toBe(2);
  expect(readingMinutes("")).toBe(1);
});

test("태그 주소", () => {
  expect(tagSlug("네트워크".normalize("NFD"))).toBe("네트워크");
  expect(tagSlug("네트워크/기초 이론")).toBe("네트워크-기초-이론");
  expect(tagSlug("AWS")).toBe("aws");
});

test("진행 중인 프로젝트가 먼저, 그 안에서 늦게 시작한 것이 먼저다", () => {
  const p = (id: string, status: "active" | "done", started: string) => ({ id, data: { status, started: d(started) } });
  const sorted = sortProjects([p("a", "done", "2026-09"), p("b", "active", "2026-01"), p("c", "active", "2026-07")]);
  expect(sorted.map((x) => x.id)).toEqual(["c", "b", "a"]);
});

const done = {
  title: "t", description: "d", summary: "s", status: "done", started: "2025-12-01", ended: "2026-02-01", role: "r", result: "x",
};

test("끝난 프로젝트는 성과, 역할, 끝난 날이 있어야 한다", () => {
  expect(projectSchema.safeParse(done).success).toBe(true);
  for (const key of ["result", "role", "ended"]) {
    expect(projectSchema.safeParse({ ...done, [key]: undefined }).success).toBe(false);
  }
  expect(projectSchema.safeParse({ ...done, status: "active", result: undefined, role: undefined, ended: undefined }).success).toBe(true);
});

test("글은 정해진 종류만 받는다", () => {
  const post = { title: "t", date: "2026-12-18", category: "설계" };
  expect(postSchema.parse(post)).toMatchObject({ tags: [], draft: false });
  expect(postSchema.safeParse({ ...post, category: "독서" }).success).toBe(false);
  expect(postSchema.safeParse({ ...post, category: undefined }).success).toBe(false);
});

test("독서 글은 책과 저자가 있어야 한다", () => {
  const note = { title: "t", date: "2026-12-18", book: "책", book_author: "저자" };
  expect(noteSchema.safeParse(note).success).toBe(true);
  expect(noteSchema.safeParse({ ...note, book: undefined }).success).toBe(false);
});
