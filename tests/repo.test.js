import test from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const ROOT = fileURLToPath(new URL("..", import.meta.url));
const read = (f) => (existsSync(ROOT + f) ? readFileSync(ROOT + f, "utf8") : "");

test("el repositorio no contiene el usuario de Whakoom ni rutas personales (fuera de data/)", () => {
  const user = read(".env").match(/^WHAKOOM_USER=(.+)$/m)?.[1]?.trim();
  const skip = [".git", "node_modules", "data", ".wrangler", "dist", "kiosk-dist", "target", "gen", ".venv"].map((d) => `--exclude-dir=${d}`);
  for (const needle of [user, process.env.HOME].filter((x) => x && x.length > 3 && !/tu_usuario/.test(x))) {
    let out = "";
    try {
      out = execFileSync("grep", ["-rIlF", ...skip, "--exclude=.env", "--", needle, "."], { cwd: ROOT, encoding: "utf8" });
    } catch (e) {
      if (e.status !== 1) throw e; // 1 = sin coincidencias
    }
    assert.equal(out, "", `"${needle.slice(0, 3)}…" aparece en: ${out}`);
  }
});

test("el kiosko publicado tiene CSP estricta", () => {
  for (const f of ["apps/kiosk/public/_headers", "apps/kiosk/vite.config.js"]) {
    assert.match(read(f), /script-src 'self';/);
    assert.match(read(f), /object-src 'none'/);
  }
});
