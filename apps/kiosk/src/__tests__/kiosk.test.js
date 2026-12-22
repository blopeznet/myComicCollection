import { afterEach, describe, expect, it, vi } from "vitest";
import { flushPromises, mount } from "@vue/test-utils";
import { EDITIONS } from "@mycollection/shared/fixtures";
import { adapt } from "@mycollection/shared/collection";
import App from "../App.vue";
import { EMAIL, PASSWORD, fakeSite } from "../test/site";
import { facetList, letterOf, pickRandom, queryFor, similarTo } from "../lib";
import { handle, moveFocus, pushBack } from "../input";

// ── helpers (sin testing-library): nombre accesible = aria-label o texto de los hijos ──
const nameOf = (el) => el.getAttribute("aria-label") ?? [...el.childNodes].filter((n) => n.nodeType === 3 || n.nodeType === 1).filter((n) => n.nodeType !== 1 || n.getAttribute("aria-hidden") !== "true").map((n) => n.textContent).join(" ").replace(/\s+/g, " ").trim();
const match = (name, q) => (q instanceof RegExp ? q.test(name) : name === q);
const buttons = (q, root = document) => [...root.querySelectorAll("button")].filter((b) => match(nameOf(b), q));
const button = (q, root) => buttons(q, root)[0] ?? null;
const region = (name) => document.querySelector(`section[aria-label="${name}"]`);
const box = (name) => [...document.querySelectorAll('input[type="search"], input:not([type])')].find((i) => i.getAttribute("aria-label") === name) ?? null;
const text = (t) => [...document.querySelectorAll("body *")].find((e) => e.children.length === 0 && match(e.textContent.trim(), t)) ?? null;

async function until(fn, timeout = 2000) {
  const t0 = Date.now();
  for (;;) {
    await flushPromises();
    const v = fn();
    if (v) return v;
    if (Date.now() - t0 > timeout) throw new Error(`timeout esperando: ${fn}`);
    await new Promise((r) => setTimeout(r, 15));
  }
}
const gone = (fn, timeout) => until(() => !fn(), timeout);
const click = async (el) => { el.click(); await flushPromises(); };
const type = async (el, v) => { el.value = v; el.dispatchEvent(new Event("input", { bubbles: true })); await flushPromises(); };

let wrapper;
const site = await fakeSite(EDITIONS);
const calls = [];
function setup(props = {}) {
  calls.length = 0;
  vi.stubGlobal("fetch", vi.fn(async (url, init = {}) => {
    calls.push({ method: init.method || "GET", url });
    return site.respond(url);
  }));
  wrapper = mount(App, { props: { idleMs: 1e9, ...props }, attachTo: document.body });
  return wrapper;
}
const login = async (password = PASSWORD) => {
  await type(await until(() => document.querySelector('input[type="email"]')), EMAIL);
  await type(document.querySelector('input[type="password"]'), password);
  document.querySelector("form.login").dispatchEvent(new Event("submit", { cancelable: true }));
  await flushPromises();
};
const start = async () => { await login(); await click(await until(() => button("PULSA START"))); };
const enterHome = async () => { await start(); return until(() => document.querySelector("h1.caption")); };

afterEach(() => { wrapper?.unmount(); wrapper = null; document.body.innerHTML = ""; });

describe("visor: acceso", () => {
  it("sin credenciales no se descarga ni se ve nada de la biblioteca", async () => {
    setup();
    await until(() => document.querySelector("form.login"));
    expect(calls.map((c) => c.url)).toEqual(["/library/vault.json"]);
    await login("contraseña equivocada");
    await until(() => text("Email o contraseña incorrectos"));
    expect(button("PULSA START")).toBeNull();
    expect(document.body.textContent).not.toContain("Watchmen");
  });

  it("el título lleva directo al inicio con los 'sistemas'", async () => {
    setup();
    await enterHome();
    for (const n of ["Mi colección", "Buscar título", "Hoy toca", "Autores", "Editoriales", "Formatos", "Tomos únicos", "Por completar", "Asistente"]) {
      expect(button(new RegExp(`^${n}`))).not.toBeNull();
    }
  });
});

describe("visor: búsqueda y navegación", () => {
  it("buscar por autor, abrir ficha, pulsar un autor lista todo lo suyo, volver", async () => {
    setup();
    await enterHome();
    await click(button(/^Buscar título/));
    const b = await until(() => box("Buscar"));
    expect(document.activeElement).toBe(b);
    await type(b, "miller");
    await gone(() => button("Saga"));
    expect(button("Batman: Año Uno")).not.toBeNull();
    await click(button("Batman: Año Uno"));
    expect(await until(() => region("Batman: Año Uno"))).toBeTruthy();
    expect(text("Origen del murciélago")).not.toBeNull();
    await click(button("David Mazzucchelli"));
    const b2 = await until(() => box("Buscar"));
    expect(b2.value).toBe('autor:"David Mazzucchelli"');
    await gone(() => button("Watchmen"));
    expect(button("Batman: Año Uno")).not.toBeNull();
  });

  it("autores → lista A–Z con contador → estantería filtrada", async () => {
    setup();
    await enterHome();
    await click(button(/^Autores/));
    await until(() => button(/Alan Moore/));
    await click(button(/Alan Moore/));
    await gone(() => button("Saga"));
    expect(button("Watchmen")).not.toBeNull();
  });

  it("sin resultados: viñeta de aviso; con filtro 'Tomos únicos' oculta las colecciones", async () => {
    setup();
    await enterHome();
    await click(button(/^Buscar título/));
    await until(() => button("Saga"));
    await click(button("Tomos únicos"));
    await gone(() => button("Saga"));
    expect(button("Watchmen")).not.toBeNull();
    await type(box("Buscar"), "zzzzqq");
    expect(await until(() => text("¡Nada por aquí!"))).toBeTruthy();
  });

  it("Hoy toca: tres propuestas, abre ficha", async () => {
    setup();
    await enterHome();
    await click(button(/^Hoy toca/));
    const r = await until(() => region("Hoy toca"));
    const picks = () => buttons(/Batman|Saga|Watchmen/, r);
    expect(picks()).toHaveLength(3);
    await click(picks()[0]);
    expect(await until(() => text("Ficha"))).toBeTruthy();
  });

  it("'Volver' (acción back) regresa a la pantalla anterior", async () => {
    setup();
    await enterHome();
    await click(button(/^Autores/));
    await until(() => region("Autores"));
    handle("back");
    await gone(() => region("Autores"));
    expect(region("Inicio")).not.toBeNull();
  });
});

describe("visor: asistente", () => {
  it("pregunta → búsqueda local; la respuesta enlaza a la ficha; no llama a ningún /api", async () => {
    setup();
    await enterHome();
    await click(button(/^Asistente/));
    const m = await until(() => box("Mensaje"));
    await type(m, "algo de Miller");
    m.closest("form").dispatchEvent(new Event("submit", { cancelable: true }));
    expect(await until(() => text(/Esto es lo que encontré/))).toBeTruthy();
    await click(button("Batman: Año Uno"));
    expect(await until(() => text("Ficha"))).toBeTruthy();
    expect(button(/Editar|Nueva edición|Papelera/)).toBeNull();
    expect(calls.filter((c) => c.url.startsWith("/api/"))).toEqual([]);
  });
});

describe("visor: modo kiosco", () => {
  it("bloquea el menú contextual salvo en campos de texto", async () => {
    setup();
    const input = await until(() => document.querySelector('input[type="email"]'));
    const fire = (el) => { const e = new Event("contextmenu", { bubbles: true, cancelable: true }); el.dispatchEvent(e); return e.defaultPrevented; };
    expect(fire(input)).toBe(false);
    expect(fire(document.querySelector("h1"))).toBe(true);
  });
});

describe("visor: salvapantallas", () => {
  it("tras inactividad aparece y se cierra al tocar", async () => {
    setup({ idleMs: -1 });
    await enterHome();
    await click(button(/^Buscar título/));
    await until(() => document.querySelector(".saver"), 7000);
    expect(box("Buscar")).toBeNull(); // la inactividad devuelve al inicio
    await click(document.querySelector(".saver"));
    await gone(() => document.querySelector(".saver"));
  }, 12000);
});

describe("visor: lib y entrada", () => {
  const items = EDITIONS.map(adapt);
  it("facetas, letras y consultas", () => {
    expect(facetList(items, "publisher")).toEqual([{ name: "ECC Ediciones", count: 2 }, { name: "Panini", count: 1 }]);
    expect(facetList(items, "author").map((a) => a.name)).toContain("Alan Moore");
    expect(letterOf("Álbum")).toBe("A");
    expect(letterOf("¡Hola!")).toBe("H");
    expect(letterOf("1984")).toBe("#");
    expect(queryFor.author('Fr"ank')).toBe('autor:"Frank"');
  });
  it("similarTo prioriza autores compartidos; pickRandom no repite", () => {
    const extra = adapt({ ...EDITIONS[0], id: "x", title: "Batman: Hush", authors: ["Frank Miller"], synopsis: "otra" });
    expect(similarTo(items[0], [...items, extra])[0].id).toBe("x");
    expect(similarTo(items[0], items).find((i) => i.id === items[0].id)).toBeUndefined();
    const p = pickRandom(items, 5, () => 0);
    expect(p).toHaveLength(3);
    expect(new Set(p.map((i) => i.id)).size).toBe(3);
  });
  it("moveFocus: usa la geometría y 'back' llama al último registrado", () => {
    document.body.innerHTML = '<div data-nav-root><button data-nav id="a"></button><button data-nav id="b"></button><button data-nav id="c"></button></div>';
    const pos = { a: [0, 0], b: [200, 0], c: [0, 200] };
    for (const [id, [x, y]] of Object.entries(pos)) document.getElementById(id).getBoundingClientRect = () => ({ left: x, top: y, width: 100, height: 100 });
    document.getElementById("a").focus();
    expect(moveFocus("right")).toBe(true);
    expect(document.activeElement.id).toBe("b");
    expect(moveFocus("down")).toBe(true);
    expect(document.activeElement.id).toBe("c"); // c es el más cercano hacia abajo desde b
    expect(moveFocus("down")).toBe(false);
    let n = 0;
    const off = pushBack(() => n++);
    handle("back");
    off();
    handle("back");
    expect(n).toBe(1);
  });
});
