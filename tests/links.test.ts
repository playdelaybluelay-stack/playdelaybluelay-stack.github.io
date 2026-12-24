import { existsSync, readdirSync, statSync } from "node:fs";
import { expect, test } from "vitest";
import { page } from "./dist";

test.each(["dist", "dist-fixture"])("%s 의 내부 링크와 앵커가 모두 존재한다", (root) => {
  const pages = (readdirSync(root, { recursive: true }) as string[]).filter((f) => f.endsWith(".html"));
  const broken: string[] = [];
  for (const file of pages) {
    const from = file === "404.html" ? "/404.html" : `/${file.replace(/index\.html$/, "")}`;
    const doc = page(file, root);
    // 이동 페이지의 /#posts는 글이 0편이면 홈 맨 위로 열린다
    const redirect = doc.querySelector("meta[http-equiv=refresh]") !== null;
    for (const a of doc.querySelectorAll("a[href^='/'], a[href^='#']")) {
      const url = new URL(a.getAttribute("href")!, `https://x${encodeURI(from)}`);
      const path = decodeURIComponent(url.pathname);
      const target = path.endsWith("/") ? `${path}index.html` : path;
      const found = existsSync(root + target) && statSync(root + target).isFile();
      const id = decodeURIComponent(url.hash.slice(1));
      if (!found || (id && !redirect && !page(target.slice(1), root).getElementById(id))) broken.push(`${from} → ${a.getAttribute("href")}`);
    }
  }
  expect(broken).toEqual([]);
});
