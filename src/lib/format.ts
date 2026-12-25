// 화면에 보이는 순서다. scripts/publish.py의 ALLOWED_KINDS와 같아야 한다
export const POST_KINDS = ["설계", "트러블슈팅", "개념", "회고"] as const;
export const KINDS = [...POST_KINDS, "독서"] as const;
export type Kind = (typeof KINDS)[number];

// 브라우저에서도 쓰는 순수 함수. front matter의 날짜는 UTC 자정이라 UTC로만 읽는다
const parts = (d: Date) => {
  const [year, month, day] = d.toISOString().slice(0, 10).split("-");
  return { year, month, day };
};

export function formatDate(d: Date): string {
  const { year, month, day } = parts(d);
  return `${year}년 ${Number(month)}월 ${Number(day)}일`;
}

export function formatDotted(d: Date): string {
  const { year, month, day } = parts(d);
  return `${year}.${month}.${day}`;
}

export function formatPeriod(start: Date, end?: Date): string {
  const month = (d: Date) => formatDotted(d).slice(0, 7);
  return `${month(start)} ~ ${end ? month(end) : "진행 중"}`;
}

export const readingMinutes = (md: string): number => Math.max(1, Math.ceil(md.replace(/\s/g, "").length / 500));

export const sortProjects = <T extends { data: { status: string; started: Date } }>(list: T[]): T[] =>
  [...list].sort(
    (a, b) =>
      Number(b.data.status === "active") - Number(a.data.status === "active") ||
      b.data.started.getTime() - a.data.started.getTime(),
  );
