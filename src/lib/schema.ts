import { z } from "astro/zod";

export const POST_KINDS = ["설계", "트러블슈팅", "개념", "회고"] as const;

const article = {
  title: z.string(),
  date: z.coerce.date(),
  description: z.string().optional(),
  tags: z.array(z.string()).default([]),
  project: z.string().optional(),
  milestone: z.string().optional(),
  draft: z.boolean().default(false),
  generated: z.string().optional(),
};

export const postSchema = z.object({ ...article, category: z.enum(POST_KINDS) });

export const noteSchema = z.object({ ...article, book: z.string(), book_author: z.string() });

export const projectSchema = z
  .object({
    title: z.string(),
    description: z.string(),
    summary: z.string(),
    status: z.enum(["active", "done"]),
    started: z.coerce.date(),
    ended: z.coerce.date().optional(),
    role: z.string().optional(),
    result: z.string().optional(),
    repo: z.url().optional(),
    figure: z.enum(["route"]).optional(),
    milestones: z
      .array(
        z.object({
          id: z.string(),
          title: z.string(),
          state: z.enum(["done", "active", "planned"]),
          done_on: z.coerce.date().optional(),
        }),
      )
      .default([]),
  })
  .superRefine((p, ctx) => {
    if (p.status !== "done") return;
    for (const key of ["ended", "role", "result"] as const) {
      if (!p[key]) ctx.addIssue({ code: "custom", path: [key], message: `끝난 프로젝트에는 ${key}가 필요하다` });
    }
  });
