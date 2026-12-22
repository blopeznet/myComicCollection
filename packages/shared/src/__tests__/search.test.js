import { describe, expect, it } from "vitest";
import { adapt } from "../collection.js";
import { buildIndex, didYouMean, highlight, search, suggestFacets } from "../search.js";
import { EDITIONS } from "../fixtures.js";

const index = buildIndex(EDITIONS.map(adapt));
const ids = (q) => [...(search(index, q).results ?? new Map()).keys()].sort();

describe("motor de búsqueda (search.js) sobre datos de la API", () => {
  it("ignora acentos y mayúsculas", () => {
    expect(ids("ano uno")).toEqual(["e1"]);
    expect(ids("BATMAN")).toEqual(["e1"]);
  });
  it("prefijos y tolerancia a erratas", () => {
    expect(ids("watch")).toEqual(["e3"]);
    expect(ids("watchmem")).toEqual(["e3"]);
  });
  it("filtros por campo, frases y exclusiones", () => {
    expect(ids('autor:"frank miller"')).toEqual(["e1"]);
    expect(ids("editorial:panini")).toEqual(["e2"]);
    expect(ids('"año uno"')).toEqual(["e1"]);
    expect(ids("ecc -batman")).toEqual(["e3"]);
  });
  it("indexa números, sinopsis, notas y etiquetas", () => {
    expect(ids("capitulo dos")).toEqual(["e2"]);
    expect(ids("murcielago")).toEqual(["e1"]);
    expect(ids("firmado")).toEqual(["e2"]);
    expect(ids("favorito")).toEqual(["e1"]);
  });
  it("sin consulta no filtra", () => expect(search(index, "  ").results).toBeNull());
  it("did-you-mean y facetas", () => {
    expect(didYouMean(index, "wachmen")).toBe("watchmen");
    expect(suggestFacets(index, "mill").authors[0].name).toBe("Frank Miller");
    expect(suggestFacets(index, "pan").publishers[0].name).toBe("Panini");
  });
  it("resalta sin acentos sobre el texto real", () => {
    expect(highlight("Año Uno", ["ano"]).filter((p) => p.hit).map((p) => p.t)).toEqual(["Año"]);
  });
});
