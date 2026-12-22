// Adaptador API -> forma de "item" que usan componentes y buscador, y constantes de filtros.
export const titleOf = (item) => item.title || "Sin título";
export const progressOf = (it) => (it.edition_issues_count > 1 ? (it.owned_count || 0) / it.edition_issues_count : 1);

export function adapt(e) {
  const issues = e.issues || [];
  const item = {
    ...e,
    format_hint: e.format || "",
    format_edition: e.format_detail || "",
    status: e.edition_status || "",
    edition_issues_count: e.total_issues || 0,
    url: e.whakoom_url,
    thumb_path: e.cover_thumb,
    medium_path: e.cover_medium,
    large_path: e.cover_large,
    cover_path: e.cover_medium,
    cover_url: e.cover_source_url,
    authors: e.authors || [],
    tags: e.tags || [],
    issue_covers: issues
      .filter((i) => i.owned)
      .map((i) => ({
        position: i.position, comic_id: i.comic_id, issue_number: i.issue_number, issue_title: i.title,
        issue_url: i.whakoom_url, local_path: i.cover, cover_url: i.cover_source_url, notes: i.notes, locked_fields: i.locked_fields,
      })),
    all_issues: issues,
  };
  item._title = titleOf(item);
  item._formats = (item.format_hint || "").split("/").map((s) => s.trim()).filter(Boolean);
  item._progress = progressOf(item);
  return item;
}

export function coverOf(item, preferred = "medium_path") {
  for (const k of [preferred, "medium_path", "large_path", "thumb_path", "cover_path"]) if (item[k]) return item[k];
  return item.cover_url || "";
}

export const SORTS = {
  default: null,
  title_asc: (a, b) => a._title.localeCompare(b._title, "es"),
  title_desc: (a, b) => b._title.localeCompare(a._title, "es"),
  owned_desc: (a, b) => (b.owned_count || 0) - (a.owned_count || 0),
  incomplete: (a, b) => progressOf(a) - progressOf(b) || a._title.localeCompare(b._title, "es"),
};
export const SORT_OPTIONS = [
  { value: "default", label: "Relevancia / perfil" },
  { value: "title_asc", label: "Título A–Z" },
  { value: "title_desc", label: "Título Z–A" },
  { value: "owned_desc", label: "Más ejemplares" },
  { value: "incomplete", label: "Menos completas primero" },
];
export const TYPE_OPTIONS = [
  { value: "all", label: "Todo" },
  { value: "single", label: "Tomos únicos" },
  { value: "multi", label: "Colecciones" },
  { value: "incomplete", label: "Incompletas" },
];

export const DEFAULT_FILTERS = { search: "", formats: [], publisher: "", type: "all", sort: "default" };

export function filtersFromUrl(qs) {
  const p = new URLSearchParams(qs);
  return {
    search: p.get("q") ?? "",
    formats: p.get("fmt") ? p.get("fmt").split(",") : [],
    publisher: p.get("pub") ?? "",
    type: p.get("type") ?? "all",
    sort: p.get("sort") ?? "default",
  };
}

export function filtersToUrl(f, id, base = "") {
  const p = new URLSearchParams(base);
  const set = (k, v) => (v ? p.set(k, v) : p.delete(k));
  set("q", f.search);
  set("fmt", f.formats.join(","));
  set("pub", f.publisher);
  set("type", f.type === "all" ? "" : f.type);
  set("sort", f.sort === "default" ? "" : f.sort);
  set("id", id || "");
  return p.toString();
}

/** Aplica filtros + búsqueda. `searchState` = { results: Map|null, terms }. */
export function applyFilters(items, filters, searchState) {
  const { results } = searchState;
  let list = items.filter((it) => {
    if (results && !results.has(it.id)) return false;
    if (filters.formats.length && !filters.formats.some((f) => it._formats.includes(f))) return false;
    if (filters.publisher && it.publisher !== filters.publisher) return false;
    if (filters.type === "single" && !it.is_single_volume) return false;
    if (filters.type === "multi" && it.is_single_volume) return false;
    if (filters.type === "incomplete" && !(it._progress < 1)) return false;
    return true;
  });
  const cmp = SORTS[filters.sort];
  if (cmp) list = [...list].sort(cmp);
  else if (results) list = [...list].sort((a, b) => results.get(b.id).score - results.get(a.id).score || a._title.length - b._title.length);
  return list;
}

export function facetOptions(items) {
  const count = (pick) => {
    const m = new Map();
    for (const it of items) for (const k of pick(it)) m.set(k, (m.get(k) || 0) + 1);
    return m;
  };
  return {
    formatOptions: [...count((it) => it._formats).entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "es")).map(([name, n]) => ({ name, count: n })),
    publisherOptions: [...count((it) => (it.publisher ? [it.publisher] : [])).entries()].sort((a, b) => b[1] - a[1]).map(([name, n]) => ({ name, count: n })),
  };
}
