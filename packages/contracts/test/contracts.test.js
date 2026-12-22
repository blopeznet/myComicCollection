import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import Ajv from "ajv";
import { createVault, fileName, open, seal, unlock } from "../src/crypto.js";

const schema = (n) => JSON.parse(readFileSync(new URL(`../schema/${n}.schema.json`, import.meta.url), "utf8"));
const ajv = new Ajv({ allowUnionTypes: true });
const ana = { email: "Ana@Example.com ", password: "una contraseña larga" };
const leo = { email: "leo@example.com", password: "otra contraseña larga" };
const fast = (users = [ana, leo]) => createVault(users, 1000); // pocas iteraciones solo en tests

test("cada usuario abre el vault; el email no distingue mayúsculas", async () => {
  const { vault, keys } = await fast();
  const blob = await seal(keys, "index.json", new TextEncoder().encode("secreto"));
  for (const u of [{ ...ana, email: "ana@example.com" }, leo]) {
    const k = await unlock(vault, u.email, u.password);
    assert.equal(new TextDecoder().decode(await open(k, "index.json", blob)), "secreto");
  }
  assert.ok(!JSON.stringify(vault).includes("example.com"));
});

test("falla con credenciales erróneas, otra ruta o fichero alterado", async () => {
  const { vault, keys } = await fast();
  await assert.rejects(unlock(vault, ana.email, leo.password));
  await assert.rejects(unlock(vault, "otro@example.com", ana.password));
  const blob = await seal(keys, "assets/a.jpg", new Uint8Array([1, 2, 3]));
  await assert.rejects(open(keys, "assets/b.jpg", blob));
  blob[blob.length - 1] ^= 1;
  await assert.rejects(open(keys, "assets/a.jpg", blob));
});

test("los nombres publicados no delatan la ruta y dependen de la clave", async () => {
  const a = (await fast()).keys;
  const b = (await fast()).keys;
  assert.equal(await fileName(a, "index.json"), "index.bin");
  const name = await fileName(a, "collections/batman.json");
  assert.match(name, /^[0-9a-f]{32}\.bin$/);
  assert.notEqual(name, await fileName(b, "collections/batman.json"));
});

test("los esquemas compilan y validan", async () => {
  const index = ajv.compile(schema("index"));
  ajv.compile(schema("collection"));
  const vault = ajv.compile(schema("vault"));
  assert.ok(index({ schema_version: 1, generated_at: "2026-01-01T00:00:00Z", collections: [], assets: {} }));
  assert.ok(!index({ schema_version: 1, generated_at: "x", collections: [{}], assets: {} }));
  assert.ok(vault((await createVault([ana])).vault));
  assert.ok(!vault((await fast()).vault), "menos de 600000 iteraciones no es válido");
});
