import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { Article } from "@/lib/content";
import { formatDotted, KINDS } from "@/lib/format";

const ALL = "전체";

export default function ArticleList({ articles, pageSize }: { articles: Article[]; pageSize: number }) {
  const [kind, setKind] = useState<string>(ALL);
  // 스크립트가 없으면 줄이지 않고 모두 보여 준다
  const [limit, setLimit] = useState(Infinity);
  const list = useRef<HTMLUListElement>(null);
  const focusAt = useRef<number | null>(null);

  useEffect(() => setLimit(pageSize), [pageSize]);
  useEffect(() => {
    if (focusAt.current === null) return;
    list.current?.querySelectorAll("a")[focusAt.current]?.focus();
    focusAt.current = null;
  }, [limit]);

  const kinds = KINDS.filter((k) => articles.some((a) => a.kind === k));
  const matched = articles.filter((a) => kind === ALL || a.kind === kind);

  const content = (
    <>
      <ul ref={list}>
        {matched.slice(0, limit).map((a) => (
          <li key={a.url}>
            <a className="row" href={a.url}>
              <div>
                <h3>{a.title}</h3>
                {a.description && <p>{a.description}</p>}
              </div>
              <small>{formatDotted(a.date)}</small>
            </a>
          </li>
        ))}
      </ul>
      {matched.length > limit && (
        <Button
          type="button"
          className="mt-7"
          onClick={() => {
            focusAt.current = limit;
            setLimit(limit + pageSize);
          }}
        >
          더 보기
        </Button>
      )}
    </>
  );

  if (kinds.length < 2) return content;
  return (
    <Tabs
      value={kind}
      onValueChange={(k) => {
        setKind(k);
        setLimit(pageSize);
      }}
    >
      <TabsList aria-label="글 종류" className="-mt-[3px] -ml-2.5 mb-[22px]">
        {[ALL, ...kinds].map((k) => (
          <TabsTrigger key={k} value={k}>
            {k}
          </TabsTrigger>
        ))}
      </TabsList>
      <TabsContent value={kind} tabIndex={-1}>
        {content}
      </TabsContent>
    </Tabs>
  );
}
