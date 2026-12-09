// Shared helper: the merged catalog of one language (app/locales/<lang>.json + <lang>/*.json).
import { readFileSync, readdirSync } from "node:fs";

export function catalogOf(lang) {
  const root = new URL("../../app/locales/", import.meta.url);
  const merged = JSON.parse(readFileSync(new URL(`${lang}.json`, root), "utf8"));
  for (const file of readdirSync(new URL(`${lang}/`, root)).filter((f) => f.endsWith(".json")).sort()) {
    Object.assign(merged, JSON.parse(readFileSync(new URL(`${lang}/${file}`, root), "utf8")));
  }
  return merged;
}
