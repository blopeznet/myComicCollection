// Sitio publicado de mentira: cifra las fixtures con el formato real (pocas iteraciones, solo tests).
import { createVault, fileName, seal } from "@mycollection/contracts/crypto";

export const EMAIL = "ana@example.com";
export const PASSWORD = "una contraseña larga";

export async function fakeSite(editions) {
  const { vault, keys } = await createVault([{ email: EMAIL, password: PASSWORD }], 1000);
  const enc = new TextEncoder();
  const files = new Map();
  const add = async (path, bytes) => files.set(`/library/data/${await fileName(keys, path)}`, await seal(keys, path, bytes));
  const assets = {};
  const cover = async (path) => {
    if (!path) return null;
    assets[path] = { path: `assets/${path.replace(/\W/g, "_")}.webp`, mime: "image/webp", bytes: 3 };
    await add(assets[path].path, new Uint8Array([1, 2, 3]));
    return path;
  };
  const collections = [];
  for (const [n, e] of editions.entries()) {
    const items = [];
    for (const i of e.issues || []) {
      if (i.owned === false) continue;
      items.push({ uid: `wkc:${n}-${i.position}`, number: i.issue_number, title: i.title ?? null, cover: await cover(i.cover), owned: true });
    }
    const { id, issues, cover_thumb, cover_medium, cover_large, ...rest } = e;
    collections.push({ ...rest, uid: id, slug: `c${n}`, covers: { thumb: await cover(cover_thumb), medium: await cover(cover_medium), large: await cover(cover_large) } });
    await add(`collections/c${n}.json`, enc.encode(JSON.stringify({ uid: id, items })));
  }
  await add("index.json", enc.encode(JSON.stringify({ schema_version: 1, collections, assets })));
  return {
    respond(url) {
      if (url === "/library/vault.json") return { ok: true, status: 200, json: async () => vault };
      const file = files.get(url);
      return { ok: !!file, status: file ? 200 : 404, arrayBuffer: async () => file.slice().buffer };
    },
  };
}
