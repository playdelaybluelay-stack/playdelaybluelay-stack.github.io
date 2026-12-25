import { defineConfig } from "astro/config";
import react from "@astrojs/react";
import sitemap from "@astrojs/sitemap";
import { unified } from "@astrojs/markdown-remark";
import tailwindcss from "@tailwindcss/vite";
import { markdownOptions } from "./src/lib/remark-obsidian.ts";

const { syntaxHighlight, shikiConfig, ...processor } = markdownOptions;

export default defineConfig({
  // 점검용 글(CONTENT_DIR)은 배포 결과와 섞이지 않게 따로 만든다
  ...(process.env.CONTENT_DIR && { outDir: "./dist-fixture", cacheDir: "./node_modules/.astro-fixture" }),
  site: "https://playdelaybluelay-stack.github.io",
  trailingSlash: "always",
  // 7의 기본값 "jsx"는 인라인 요소 사이의 공백을 지운다
  compressHTML: true,
  integrations: [react(), sitemap()],
  redirects: {
    "/about": "/resume/",
    "/projects": "/#projects",
    "/posts": "/#posts",
    "/notes": "/#posts",
    "/tags": "/#posts",
  },
  markdown: { syntaxHighlight, shikiConfig, processor: unified(processor) },
  vite: { plugins: [tailwindcss()] },
});
