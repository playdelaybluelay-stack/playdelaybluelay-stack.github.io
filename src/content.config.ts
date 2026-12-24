import { defineCollection } from "astro:content";
import { glob } from "astro/loaders";
import { noteSchema, postSchema, projectSchema } from "@/lib/schema";

// 점검용 글로 빌드할 때만 CONTENT_DIR을 바꾼다
const articles = process.env.CONTENT_DIR ?? "src/content";
const bundles = (base: string) => glob({ base, pattern: "*/index.md" });

export const collections = {
  posts: defineCollection({ loader: bundles(`${articles}/posts`), schema: postSchema }),
  notes: defineCollection({ loader: bundles(`${articles}/notes`), schema: noteSchema }),
  projects: defineCollection({ loader: bundles("src/content/projects"), schema: projectSchema }),
};
