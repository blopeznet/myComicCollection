// Motor de búsqueda local: sin acentos, por palabras, con prefijos, tolerancia a erratas,
// ponderación por campo (título > autor > editorial > números > formato > sinopsis),
// frases entre comillas, exclusiones (-palabra) y filtros por campo (autor:, editorial:, formato:...).

export const norm = (s) =>
  (s ?? "")
    .toString()
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase();

const tokenize = (s) => norm(s).split(/[^a-z0-9]+/).filter(Boolean);

// Misma longitud que el original (1 carácter -> 1 carácter): permite resaltar sobre el texto real.
const foldChars = (s) => {
  let out = "";
  for (let i = 0; i < s.length; i++) out += s[i].normalize("NFD")[0].toLowerCase();
  return out;
};

const FIELD_ALIASES = {
  titulo: "title", título: "title", title: "title",
  autor: "authors", autores: "authors", author: "authors",
  editorial: "publisher", publisher: "publisher",
  numero: "issues", número: "issues", num: "issues", issue: "issues",
  formato: "format", format: "format", estado: "format",
  sinopsis: "synopsis",
};
export const FIELD_LABEL = { title: "Título", authors: "Autor", publisher: "Editorial", issues: "Número", format: "Formato", synopsis: "Sinopsis" };
const WEIGHT = { title: 10, authors: 5, publisher: 4, issues: 3, format: 2, synopsis: 1 };

// Distancia de Damerau-Levenshtein acotada (corta en cuanto supera `max`).
function distance(a, b, max) {
  if (Math.abs(a.length - b.length) > max) return max + 1;
  const prev2 = new Array(b.length + 1);
  let prev = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const cur = [i];
    let rowMin = i;
    for (let j = 1; j <= b.length; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      let v = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) v = Math.min(v, prev2[j - 2] + 1);
      cur[j] = v;
      if (v < rowMin) rowMin = v;
    }
    if (rowMin > max) return max + 1;
    for (let j = 0; j <= b.length; j++) prev2[j] = prev[j];
    prev = cur;
  }
  return prev[b.length];
}

const maxTypos = (len) => (len >= 8 ? 2 : len >= 4 ? 1 : 0);

function tokenScore(q, tok, fuzzy) {
  if (tok === q) return 1;
  if (q.length >= 2 && tok.startsWith(q)) return 0.85;
  if (q.length >= 4 && tok.includes(q)) return 0.4;
  if (fuzzy && q.length >= 4) {
    const t = maxTypos(q.length);
    if (distance(q, tok, t) <= t || distance(q, tok.slice(0, q.length), t) <= t) return 0.45;
  }
  return 0;
}

function entry(raw) {
  const text = raw ?? "";
  const n = norm(text);
  const tokens = n.split(/[^a-z0-9]+/).filter(Boolean);
  return { raw: text, n, tokens, t: tokens.join(" ") }; // t: texto sin signos, para frases
}

export function buildIndex(items) {
  const vocab = new Set();
  const docs = items.map((it) => {
    const fields = {
      title: [entry(it.title || it.collection)],
      authors: (it.authors || []).map(entry),
      publisher: it.publisher ? [entry(it.publisher)] : [],
      issues: (it.issue_covers || [])
        .map((ic) => entry([ic.issue_number, ic.issue_title].filter(Boolean).join(" ")))
        .filter((e) => e.n),
      format: [entry([it.format_hint, it.format_edition, it.edition_type, it.status].filter(Boolean).join(" "))],
      synopsis: [it.synopsis, it.notes, ...(it.tags || [])].filter(Boolean).join(" ") ? [entry([it.synopsis, it.notes, ...(it.tags || [])].filter(Boolean).join(" "))] : [],
    };
    for (const f of ["title", "authors", "publisher", "issues"]) {
      for (const e of fields[f]) for (const t of e.tokens) if (t.length >= 3) vocab.add(t);
    }
    return { id: it.id, fields };
  });
  const facets = { authors: new Map(), publishers: new Map() };
  for (const it of items) {
    for (const a of it.authors || []) facets.authors.set(a, (facets.authors.get(a) || 0) + 1);
    if (it.publisher) facets.publishers.set(it.publisher, (facets.publishers.get(it.publisher) || 0) + 1);
  }
  return { docs, vocab: [...vocab], facets };
}

export function parseQuery(query) {
  const terms = [];
  const re = /(-?)(?:([\p{L}]+):)?(?:"([^"]+)"|(\S+))/gu;
  let m;
  while ((m = re.exec(query))) {
    const [, neg, rawField, phrase, word] = m;
    const field = rawField ? FIELD_ALIASES[norm(rawField)] || FIELD_ALIASES[rawField.toLowerCase()] : undefined;
    // "algo:" desconocido se trata como texto normal.
    const text = rawField && !field ? `${rawField}:${phrase ?? word}` : (phrase ?? word);
    const parts = phrase ? [tokenize(phrase).join(" ")] : tokenize(text);
    for (const p of parts) if (p) terms.push({ text: p, phrase: !!phrase, field, negate: neg === "-" });
  }
  return terms;
}

/** Devuelve Map(id -> {score, where}) con solo los elementos que cumplen TODOS los términos. */
export function search(index, query) {
  const terms = parseQuery(query);
  const positive = terms.filter((t) => !t.negate);
  const negative = terms.filter((t) => t.negate);
  const results = new Map();
  if (!positive.length && !negative.length) return { results: null, terms: [] };

  const fullQuery = positive.filter((t) => !t.field).map((t) => t.text).join(" ");

  for (const doc of index.docs) {
    let total = 0;
    let best = null; // mejor coincidencia fuera del título, para mostrar "por qué sale"
    let ok = true;

    for (const term of positive) {
      let termScore = 0;
      let termHit = null;
      for (const [fname, entries] of Object.entries(doc.fields)) {
        if (term.field && term.field !== fname) continue;
        for (const e of entries) {
          let s = 0;
          if (term.phrase) s = e.t.includes(term.text) ? 1 : 0;
          else for (const tok of e.tokens) s = Math.max(s, tokenScore(term.text, tok, fname !== "synopsis"));
          const weighted = s * WEIGHT[fname];
          if (weighted > termScore) {
            termScore = weighted;
            termHit = { field: fname, text: e.raw, score: weighted };
          }
        }
      }
      if (termScore === 0) {
        ok = false;
        break;
      }
      total += termScore;
      if (termHit.field !== "title" && (!best || termHit.score > best.score)) best = termHit;
    }
    if (!ok) continue;

    for (const term of negative) {
      for (const [fname, entries] of Object.entries(doc.fields)) {
        if (term.field && term.field !== fname) continue;
        if (entries.some((e) => (term.phrase ? e.t.includes(term.text) : e.tokens.some((t) => tokenScore(term.text, t, false) >= 0.85)))) ok = false;
      }
    }
    if (!ok) continue;

    // Bonus por título completo / frase / comienzo.
    const title = doc.fields.title[0]?.t ?? "";
    if (fullQuery) {
      if (title === fullQuery) total += 40;
      else if (title.startsWith(fullQuery)) total += 15;
      else if (positive.length > 1 && title.includes(fullQuery)) total += 8;
    }
    results.set(doc.id, { score: total, where: best });
  }
  return { results, terms: positive.filter((t) => !t.field || t.field === "title").map((t) => t.text) };
}

/** Trozos {t, hit} del texto con los términos resaltados (insensible a acentos). */
export function highlight(text, terms) {
  if (!text || !terms.length) return [{ t: text ?? "", hit: false }];
  const folded = foldChars(text);
  const mark = new Array(text.length).fill(false);
  for (const term of terms) {
    if (term.length < 2) continue;
    const re = new RegExp(`(?:^|[^a-z0-9])(${term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}[a-z0-9]*)`, "g");
    let m;
    while ((m = re.exec(folded))) {
      const start = m.index + m[0].length - m[1].length;
      for (let i = start; i < start + term.length; i++) mark[i] = true;
    }
  }
  const out = [];
  for (let i = 0; i < text.length; i++) {
    const last = out[out.length - 1];
    if (last && last.hit === mark[i]) last.t += text[i];
    else out.push({ t: text[i], hit: mark[i] });
  }
  return out;
}

/** Sugerencia "¿Quisiste decir…?" cuando no hay resultados. */
export function didYouMean(index, query) {
  const parts = query.split(/\s+/).filter(Boolean);
  let changed = false;
  const fixed = parts.map((p) => {
    if (/^-|:|"/.test(p)) return p;
    const q = norm(p);
    if (q.length < 3 || index.vocab.includes(q)) return p;
    let best = null;
    let bestD = 3;
    for (const tok of index.vocab) {
      const d = distance(q, tok, Math.min(2, bestD - 1));
      if (d < bestD) {
        bestD = d;
        best = tok;
      }
    }
    if (best) {
      changed = true;
      return best;
    }
    return p;
  });
  return changed ? fixed.join(" ") : null;
}

/** Autocompletado: coincidencias de autores y editoriales por prefijo/subcadena. */
export function suggestFacets(index, query, limit = 3) {
  const q = norm(query.replace(/^[\p{L}]+:/u, "").replace(/"/g, "")).trim();
  if (q.length < 2) return { authors: [], publishers: [] };
  const pick = (map) =>
    [...map.entries()]
      .map(([name, count]) => ({ name, count, n: norm(name) }))
      .filter((x) => x.n.split(/[^a-z0-9]+/).some((t) => t.startsWith(q)) || x.n.startsWith(q) || x.n.includes(q))
      .sort((a, b) => Number(b.n.startsWith(q)) - Number(a.n.startsWith(q)) || b.count - a.count)
      .slice(0, limit);
  return { authors: pick(index.facets.authors), publishers: pick(index.facets.publishers) };
}
