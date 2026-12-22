import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
import { resolve } from "node:path";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";

// Visor estático (sin servidor): `./run.sh kiosk-build` -> kiosk-dist/, con la biblioteca cifrada que el
// gestor deja en public/library/. Vale para cualquier hosting estático (GitHub Pages).
// GitHub Pages ignora _headers: la CSP va también en el HTML (solo en build; en dev rompería Vite).
const csp = () => ({
  name: "mc-csp",
  apply: "build",
  transformIndexHtml: () => [{
    tag: "meta",
    injectTo: "head-prepend",
    attrs: {
      "http-equiv": "Content-Security-Policy",
      content: "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'none'",
    },
  }],
});

// Emite sw.js con la lista de ficheros del build (la biblioteca se cachea al usarla).
const serviceWorker = () => ({
  name: "mc-sw",
  apply: "build",
  enforce: "post",
  generateBundle(_, bundle) {
    const files = ["./", ...Object.keys(bundle).filter((f) => f !== "index.html"), "icon.svg", "manifest.webmanifest"];
    const version = createHash("sha256").update(files.join() + (bundle["index.html"]?.source ?? "")).digest("hex").slice(0, 12);
    const source = readFileSync(resolve(import.meta.dirname, "src/sw.js"), "utf8")
      .replace("__VERSION__", version)
      .replace("= __PRECACHE__", `= ${JSON.stringify(files)}`);
    this.emitFile({ type: "asset", fileName: "sw.js", source });
  },
});

export default defineConfig({
  plugins: [vue(), csp(), serviceWorker()],
  base: "./", // relativa: sirve igual en la raíz o en https://usuario.github.io/<repo>/
  server: { port: 8001, strictPort: true, host: true },
  preview: { port: 8001 },
  build: {
    outDir: resolve(import.meta.dirname, "../../kiosk-dist"),
    emptyOutDir: true,
    assetsInlineLimit: 0,
    cssCodeSplit: false,
    reportCompressedSize: true,
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.js"],
    include: ["src/__tests__/**/*.test.js"],
    css: false,
  },
});
