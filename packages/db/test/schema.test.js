import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";

const SQL = readFileSync(new URL("../migrations/0001_init.sql", import.meta.url), "utf8");

function db() {
  const d = new DatabaseSync(":memory:");
  d.exec("PRAGMA foreign_keys = ON");
  d.exec(SQL);
  d.exec(`INSERT INTO collection (uid, origin, slug, title, publisher) VALUES ('wk:1','whakoom','batman','Batman','ECC');
    INSERT INTO item (uid, collection_uid, origin, number, position) VALUES
      ('wkc:a','wk:1','whakoom','#1',1), ('wkc:b','wk:1','whakoom','#2',2)`);
  return d;
}
const set = (d, uid, field, value) =>
  d.prepare("INSERT OR REPLACE INTO override VALUES (?, ?, ?, NULL, '2026-01-01T00:00:00Z')").run(uid, field, JSON.stringify(value));
const col = (d) => d.prepare("SELECT * FROM v_collection WHERE uid = 'wk:1'").get();
const order = (d) => d.prepare("SELECT uid FROM v_item ORDER BY position").all().map((r) => r.uid);

test("sin overrides se ve la base", () => {
  const c = col(db());
  assert.equal(c.title, "Batman");
  assert.equal(c.hidden, 0);
  assert.equal(c.tags, "[]");
});

test("el override sobrevive a una reimportación", () => {
  const d = db();
  set(d, "wk:1", "title", "Mi Batman");
  set(d, "wk:1", "authors", ["A", "B"]);
  d.exec("UPDATE collection SET title = 'Batman (2026)', publisher = 'Otra' WHERE uid = 'wk:1'");
  const c = col(d);
  assert.equal(c.title, "Mi Batman");
  assert.equal(c.publisher, "Otra");
  assert.deepEqual(JSON.parse(c.authors), ["A", "B"]);
});

test("null explícito vacía el campo", () => {
  const d = db();
  set(d, "wk:1", "publisher", null);
  assert.equal(col(d).publisher, null);
});

test("orden manual; los ítems nuevos van al final", () => {
  const d = db();
  set(d, "wk:1", "item_order", ["wkc:b", "wkc:a"]);
  d.exec("INSERT INTO item (uid, collection_uid, origin, number, position) VALUES ('wkc:c','wk:1','whakoom','#0',0)");
  assert.deepEqual(order(d), ["wkc:b", "wkc:a", "wkc:c"]);
});

test("rechaza uid mal formado y JSON inválido", () => {
  const d = db();
  assert.throws(() => d.exec("INSERT INTO collection (uid, origin, slug, title) VALUES ('1','whakoom','x','x')"));
  assert.throws(() => d.exec("INSERT INTO override VALUES ('wk:1','title','sin comillas',NULL,'x')"));
});
