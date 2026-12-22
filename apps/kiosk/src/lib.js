// Utilidades puras del visor (sin framework): consultas, sugerencias, similitud, facetas.
import { norm } from "@mycollection/shared/search";

const q = (s) => String(s).replace(/"/g, "");
export const queryFor = {
  author: (n) => `autor:"${q(n)}"`,
  publisher: (n) => `editorial:"${q(n)}"`,
  format: (n) => `formato:"${q(n)}"`,
};

export const letterOf = (title) => {
  const c = norm(title).replace(/[^a-z0-9]/g, "")[0] || "#";
  return /[a-z]/.test(c) ? c.toUpperCase() : "#";
};

/** Lista de autores / editoriales / formatos con nº de ediciones, ordenada A–Z. */
export function facetList(items, kind) {
  const m = new Map();
  const add = (k) => k && m.set(k, (m.get(k) || 0) + 1);
  for (const it of items) {
    if (kind === "author") it.authors.forEach(add);
    else if (kind === "publisher") add(it.publisher);
    else it._formats.forEach(add);
  }
  return [...m.entries()].map(([name, count]) => ({ name, count })).sort((a, b) => norm(a.name).localeCompare(norm(b.name)));
}

const words = (s) => new Set(norm(s).split(/[^a-z0-9]+/).filter((w) => w.length > 3));

/** "Más como este": mismos autores > etiquetas > editorial/formato > palabras del título y sinopsis. */
export function similarTo(item, items, limit = 24) {
  const au = new Set(item.authors.map(norm));
  const tg = new Set(item.tags.map(norm));
  const tw = words(`${item._title}`);
  const sw = words(item.synopsis || "");
  const scored = [];
  for (const o of items) {
    if (o.id === item.id) continue;
    let s = 0;
    for (const a of o.authors) if (au.has(norm(a))) s += 6;
    for (const t of o.tags) if (tg.has(norm(t))) s += 4;
    if (item.publisher && o.publisher === item.publisher) s += 1;
    if (o._formats.some((f) => item._formats.includes(f))) s += 0.5;
    for (const w of words(o._title)) if (tw.has(w)) s += 3;
    if (sw.size) for (const w of words(o.synopsis || "")) if (sw.has(w)) s += 0.4;
    if (s >= 1.5) scored.push([s, o]);
  }
  return scored.sort((a, b) => b[0] - a[0] || a[1]._title.localeCompare(b[1]._title, "es")).slice(0, limit).map(([, o]) => o);
}

export const TODAY_MODES = [
  { id: "any", label: "Lo que sea", pool: () => true },
  { id: "short", label: "Algo corto", pool: (it) => it.is_single_volume || (it.edition_issues_count || 0) <= 3 },
  { id: "series", label: "Una serie", pool: (it) => !it.is_single_volume && (it.edition_issues_count || 0) > 3 && (it.owned_count || 0) > 0 },
  { id: "unfinished", label: "Para terminar", pool: (it) => it._progress < 1 && (it.owned_count || 0) > 0 },
];

/** Elige n elementos distintos al azar (Fisher–Yates parcial). `rng` inyectable para tests. */
export function pickRandom(items, n, rng = Math.random) {
  const a = [...items];
  const out = [];
  while (out.length < n && a.length) out.push(a.splice(Math.floor(rng() * a.length), 1)[0]);
  return out;
}

export const hasCover = (it) => !!(it.large_path || it.medium_path || it.thumb_path);

/** Color estable por título (portadas ausentes). */
export function hue(s) {
  let h = 0;
  for (const c of String(s)) h = (h * 31 + c.charCodeAt(0)) % 360;
  return h;
}
