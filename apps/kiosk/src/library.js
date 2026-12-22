/** Biblioteca cifrada que deja el gestor en public/library/ (formato: packages/contracts). */
import { fileName, open, unlock } from "@mycollection/contracts/crypto";

const base = () => `${import.meta.env.BASE_URL}library/`;
const MIME = { jpg: "image/jpeg", png: "image/png", webp: "image/webp" };
const PARALLEL = 8;

/** vault.json, o null si la web se ha desplegado sin biblioteca. */
export async function fetchVault() {
  const res = await fetch(`${base()}vault.json`, { cache: "no-cache" });
  if (!res.ok) return null;
  try { return await res.json(); } catch { return null; } // el servidor de desarrollo responde con index.html
}

/** Lanza si las credenciales no abren el vault. Las claves solo viven en memoria. */
export async function openLibrary(vault, email, password) {
  const keys = await unlock(vault, email, password);
  const urls = new Map();

  async function read(path, cache = "no-cache") {
    const res = await fetch(`${base()}data/${await fileName(keys, path)}`, { cache });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return open(keys, path, new Uint8Array(await res.arrayBuffer()));
  }
  const json = async (path) => JSON.parse(new TextDecoder().decode(await read(path)));

  /** URL blob: de una portada; se descifra una vez. Su nombre depende del contenido: se puede cachear. */
  function url(path) {
    if (!urls.has(path)) {
      const p = read(path, "default").then((bytes) => URL.createObjectURL(new Blob([bytes], { type: MIME[path.split(".").pop()] })));
      p.catch(() => urls.delete(path));
      urls.set(path, p);
    }
    return urls.get(path);
  }

  /** Quita de la caché lo que ya no forma parte de la biblioteca publicada. */
  async function prune(paths) {
    if (!globalThis.caches) return;
    const names = await Promise.all(paths.map((p) => fileName(keys, p)));
    const keep = new Set(names.map((n) => new URL(`${base()}data/${n}`, window.location.href).href));
    const cache = await caches.open("library");
    for (const req of await cache.keys()) if (req.url.includes("/library/data/") && !keep.has(req.url)) await cache.delete(req);
  }

  /** Colecciones con la misma forma que usa el adaptador compartido. */
  async function collections() {
    const index = await json("index.json");
    const cover = (hash) => index.assets[hash]?.path ?? null;
    const out = new Array(index.collections.length);
    let next = 0;
    const worker = async () => {
      while (next < out.length) {
        const i = next++;
        const { uid, slug, covers, sha256, ...c } = index.collections[i];
        const { items } = await json(`collections/${slug}.json`);
        out[i] = {
          ...c, id: uid,
          cover_thumb: cover(covers.thumb), cover_medium: cover(covers.medium), cover_large: cover(covers.large),
          issues: items.map((it, n) => ({ position: n + 1, comic_id: it.uid, issue_number: it.number, title: it.title, cover: cover(it.cover), owned: it.owned })),
        };
      }
    };
    await Promise.all(Array.from({ length: PARALLEL }, worker));
    prune(["index.json", ...index.collections.map((c) => `collections/${c.slug}.json`), ...Object.values(index.assets).map((a) => a.path)]).catch(() => {});
    return out;
  }

  return { url, collections };
}
