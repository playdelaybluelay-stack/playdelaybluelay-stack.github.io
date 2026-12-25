import { getViteConfig } from "astro/config";

export default getViteConfig({
  // @ts-expect-error vitest 설정은 astro의 vite 타입에 없다
  test: { include: ["tests/**/*.test.{ts,tsx}"] },
});
