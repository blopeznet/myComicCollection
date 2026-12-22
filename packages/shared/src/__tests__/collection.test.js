import { describe, expect, it } from "vitest";
import { adapt, applyFilters, coverOf, DEFAULT_FILTERS, facetOptions, filtersFromUrl, filtersToUrl } from "../collection.js";
import { buildIndex, search } from "../search.js";
import { EDITIONS } from "../fixtures.js";

const items = EDITIONS.map(adapt);
const none = { results: null, terms: [] };

describe("adaptador API → item", () => {
  it("mapea campos y números", () => {
    const e2 = items.find((i) => i.id === "e2");
    expect(e2.edition_issues_count).toBe(5);
    expect(e2._progress).toBeCloseTo(0.4);
    expect(e2.issue_covers.map((i) => i.issue_number)).toEqual(["#1", "#2"]);
    expect(e2.issue_covers[0].local_path).toBe("covers/issues/e2/001.jpg");
    expect(coverOf(e2, "thumb_path")).toBe("covers/e2_medium.jpg"); // cae a la que exista
    expect(items[0].url).toBe("https://example.com/e1");
  });
  it("sin portada ni título no rompe", () => {
    const x = adapt({ id: "z", title: "", issues: [], tags: null, authors: null });
    expect(x._title).toBe("Sin título");
    expect(coverOf(x)).toBe("");
  });
});

describe("filtros", () => {
  const f = (p) => applyFilters(items, { ...DEFAULT_FILTERS, ...p }, none).map((i) => i.id);
  it("tipo, formato, editorial y orden", () => {
    expect(f({ type: "single" })).toEqual(["e1", "e3"]);
    expect(f({ type: "multi" })).toEqual(["e2"]);
    expect(f({ type: "incomplete" })).toEqual(["e2"]);
    expect(f({ formats: ["Grapa"] })).toEqual(["e2"]);
    expect(f({ publisher: "ECC Ediciones" })).toEqual(["e1", "e3"]);
    expect(f({ sort: "title_desc" })).toEqual(["e3", "e2", "e1"]);
    expect(f({ sort: "owned_desc" })[0]).toBe("e2");
  });
  it("con búsqueda ordena por relevancia", () => {
    const st = search(buildIndex(items), "ecc");
    expect(applyFilters(items, DEFAULT_FILTERS, st).map((i) => i.id).sort()).toEqual(["e1", "e3"]);
  });
  it("facetas con recuento", () => {
    const o = facetOptions(items);
    expect(o.formatOptions[0]).toEqual({ name: "Tomo", count: 2 });
    expect(o.publisherOptions[0]).toEqual({ name: "ECC Ediciones", count: 2 });
  });
});

describe("estado en la URL", () => {
  it("ida y vuelta", () => {
    const state = { search: "batman", formats: ["Tomo", "Grapa"], publisher: "Panini", type: "single", sort: "title_asc" };
    const qs = filtersToUrl(state, "e1");
    expect(filtersFromUrl(qs)).toEqual(state);
    expect(new URLSearchParams(qs).get("id")).toBe("e1");
    expect(filtersToUrl(DEFAULT_FILTERS, null)).toBe("");
  });
});
