import rss from "@astrojs/rss";
import { getArticles } from "@/lib/content";
import { site } from "@/lib/site";

export const GET = async () =>
  rss({
    title: site.author,
    description: site.description,
    site: site.url,
    customData: "<language>ko</language>",
    items: (await getArticles()).map((a) => ({
      title: a.title,
      link: a.url,
      pubDate: a.date,
      description: a.description,
      categories: [a.kind, ...a.tags],
    })),
  });
