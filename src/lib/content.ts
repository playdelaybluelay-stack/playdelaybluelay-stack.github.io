import { getCollection, type CollectionEntry } from "astro:content";
import { readingMinutes } from "@/lib/format";
import type { POST_KINDS } from "@/lib/schema";

export type Kind = (typeof POST_KINDS)[number] | "독서";

export interface Article {
  url: string;
  title: string;
  description?: string;
  kind: Kind;
  date: Date;
  tags: string[];
  minutes: number;
  project?: string;
  milestone?: string;
}

const toArticle = (entry: CollectionEntry<"posts"> | CollectionEntry<"notes">): Article => {
  const { title, description, date, tags, project, milestone } = entry.data;
  return {
    url: `/${entry.collection}/${entry.id}/`,
    title, description, date, tags, project, milestone,
    kind: entry.collection === "notes" ? "독서" : entry.data.category,
    minutes: readingMinutes(entry.body ?? ""),
  };
};

export const getEntries = async () => {
  const published = ({ data }: { data: { draft: boolean } }) => !data.draft;
  return [...(await getCollection("posts", published)), ...(await getCollection("notes", published))].map((entry) => ({
    entry,
    article: toArticle(entry),
  }));
};

export const getArticles = async (): Promise<Article[]> =>
  (await getEntries()).map((e) => e.article).sort((a, b) => b.date.getTime() - a.date.getTime());
