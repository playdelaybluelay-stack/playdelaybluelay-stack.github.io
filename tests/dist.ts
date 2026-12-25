import { readFileSync } from "node:fs";
import { JSDOM } from "jsdom";

export const readDist = (path: string, root = "dist") => readFileSync(`${root}/${path}`, "utf8");

export const page = (path: string, root = "dist"): Document =>
  new JSDOM(readDist(path, root), { url: `https://playdelaybluelay-stack.github.io/${path}` }).window.document;
