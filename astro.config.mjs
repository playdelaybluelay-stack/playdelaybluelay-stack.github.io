import { defineConfig } from "astro/config";
import react from "@astrojs/react";
import { unified } from "@astrojs/markdown-remark";
import tailwindcss from "@tailwindcss/vite";
import { markdownOptions } from "./src/lib/remark-obsidian.ts";

const { syntaxHighlight, shikiConfig, ...processor } = markdownOptions;

export default defineConfig({
  site: "https://playdelaybluelay-stack.github.io",
  trailingSlash: "always",
  // 7의 기본값 "jsx"는 인라인 요소 사이의 공백을 지운다
  compressHTML: true,
  integrations: [react()],
  markdown: { syntaxHighlight, shikiConfig, processor: unified(processor) },
  vite: { plugins: [tailwindcss()] },
});
