#!/usr/bin/env bash
# Punto de entrada único: scraping, gestor de escritorio y visor web.
#   ./run.sh              menú interactivo
#   ./run.sh <comando> [flags extra para whakoom_scraper.py]
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_DIR="$ROOT/script"
KIOSK_DIR="$ROOT/apps/kiosk"
DATA_DIR="$ROOT/data"
VENV="$SCRIPT_DIR/.venv"
# Variables del proyecto (WHAKOOM_USER) desde .env en la raíz; el entorno tiene prioridad.
if [[ -f "$ROOT/.env" ]]; then
  while IFS='=' read -r key value; do
    [[ "$key" =~ ^[A-Z_][A-Z0-9_]*$ ]] || continue
    [[ -n "${!key+x}" ]] || export "$key=${value%$'\r'}"
  done < "$ROOT/.env"
fi
WHAKOOM_USER="${WHAKOOM_USER:-}"

usage() {
  cat <<USO
Uso: ./run.sh [comando] [flags extra del scraper]

Datos (todo se guarda en data/):
  sync      Actualiza: colecciones nuevas, portadas (WebP), fichas, números y export. Reanudable.
  verify    Sin re-listar la colección: repara imágenes/fichas que falten y audita todo.
  full      Borra la caché SQLite (NO las imágenes) y reconstruye todo desde cero.
  export    Regenera solo data/export/*.jsonl + manifest.json (sin red).
  backup    Copia tu biblioteca editada (library.db y sus portadas) a data/backup_*.tgz.
  demo      Datos 100% ficticios en data/ para probar sin Whakoom (no sobrescribe datos reales).

Aplicaciones:
  desktop       Gestor local: descargar, editar, usuarios y «Copiar a la web». Necesita Rust.
  kiosk-build   Visor estático con acceso por email y contraseña -> kiosk-dist/ (antes: «Copiar a la web»).
  kiosk-preview Sirve kiosk-dist/ en http://localhost:8001.
  publish       Genera la web y la sube a la rama gh-pages de tu repositorio (GitHub Pages).

Otros:
  test      Todos los tests.
USO
}

ensure_python() {
  [[ -x "$VENV/bin/python" ]] || python3 -m venv "$VENV"
  "$VENV/bin/python" -c "import httpx, bs4, PIL" 2>/dev/null || "$VENV/bin/pip" install -q -r "$SCRIPT_DIR/requirements.txt"
}
# Monorepo npm workspaces: una sola instalación en la raíz.
ensure_web() { [[ -d "$ROOT/node_modules" ]] || (cd "$ROOT" && npm install); }

scraper() {
  [[ -n "$WHAKOOM_USER" ]] || { echo "Define WHAKOOM_USER en .env (copia .env.example)." >&2; return 1; }
  ensure_python
  "$VENV/bin/python" "$SCRIPT_DIR/whakoom_scraper.py" --user "$WHAKOOM_USER" --data-dir "$DATA_DIR" "$@"
}

# Flags comunes: todo lo necesario para dejar data/ completo y consistente.
FULL_FLAGS=(--download-covers --enrich-details --only-missing-details --download-issue-covers --verify --export --csv)

cmd_sync()   { scraper --sync "${FULL_FLAGS[@]}" "$@"; }
cmd_verify() { scraper "${FULL_FLAGS[@]}" "$@"; }
cmd_full() {
  if [[ -t 0 ]]; then
    read -r -p "⚠️  Se borrará la caché SQLite y se rehará todo el scraping (las imágenes se conservan). ¿Continuar? [s/N]: " ans
    [[ "$ans" =~ ^[sSyY]$ ]] || { echo "Cancelado."; return 0; }
  fi
  scraper --reset-cache "${FULL_FLAGS[@]}" "$@"
}
cmd_export() { scraper --export --csv --max-pages 0 "$@"; }
cmd_demo()   { ensure_python; "$VENV/bin/python" "$SCRIPT_DIR/make_demo_data.py" && echo "Siguiente: ./run.sh desktop e Importar."; }

# Lo editado a mano no se puede regenerar desde el scraper: solo está aquí.
cmd_backup() {
  [[ -f "$DATA_DIR/library.db" ]] || { echo "Todavía no hay data/library.db." >&2; return 1; }
  local out tmp
  out="$DATA_DIR/backup_$(date +%Y%m%d_%H%M%S).tgz"
  tmp="$(mktemp -d)"
  python3 -c 'import sqlite3,sys; a=sqlite3.connect(sys.argv[1]); b=sqlite3.connect(sys.argv[2]); a.backup(b); b.close()' "$DATA_DIR/library.db" "$tmp/library.db"
  if [[ -d "$DATA_DIR/library" ]]; then tar czf "$out" -C "$tmp" library.db -C "$DATA_DIR" library; else tar czf "$out" -C "$tmp" library.db; fi
  rm -rf "$tmp"
  chmod 600 "$out"   # incluye las claves de los usuarios del visor
  echo "✔ Copia en $out"
}

cmd_desktop() {
  ensure_web
  [[ -d "$HOME/.cargo/bin" ]] && export PATH="$HOME/.cargo/bin:$PATH"
  command -v cargo >/dev/null || { echo "Falta Rust: https://rustup.rs" >&2; return 1; }
  (cd "$ROOT" && npm run tauri -w @mycollection/desktop -- dev)
}
# La biblioteca (cifrada) la deja antes el gestor en apps/kiosk/public/library.
cmd_kiosk_build() {
  [[ -f "$KIOSK_DIR/public/library/vault.json" ]] || { echo "Falta la biblioteca: en el gestor (./run.sh desktop) pulsa «Copiar a la web»." >&2; return 1; }
  ensure_web
  (cd "$ROOT" && npm run build)
  echo "▶ Listo: kiosk-dist/. Prueba: ./run.sh kiosk-preview  ·  Despliega esa carpeta."
}
cmd_kiosk_preview() {
  [[ -f "$ROOT/kiosk-dist/index.html" ]] || { echo "Falta kiosk-dist/: ejecuta antes ./run.sh kiosk-build." >&2; return 1; }
  ensure_web
  (cd "$KIOSK_DIR" && npx vite preview --port 8001 --open);
}

# Rama gh-pages con un único commit (se sobrescribe): el historial no guarda bibliotecas antiguas.
cmd_publish() {
  local url name email ans tmp
  url="$(git -C "$ROOT" remote get-url origin 2>/dev/null)" || { echo "Falta el remoto: git remote add origin <url de tu repositorio>" >&2; return 1; }
  name="$(git -C "$ROOT" config user.name)"; email="$(git -C "$ROOT" config user.email)"
  cmd_kiosk_build
  echo "Se publicará kiosk-dist/ (biblioteca cifrada incluida) en la rama gh-pages de $url."
  read -r -p "¿Continuar? [s/N]: " ans
  [[ "$ans" =~ ^[sSyY]$ ]] || { echo "Cancelado."; return 0; }
  tmp="$(mktemp -d)"
  cp -R "$ROOT/kiosk-dist/." "$tmp/"
  find "$tmp" -name .DS_Store -delete
  touch "$tmp/.nojekyll"
  git -C "$tmp" init -q
  git -C "$tmp" -c core.excludesFile=/dev/null add -A
  TZ=UTC git -C "$tmp" -c user.name="$name" -c user.email="$email" -c commit.gpgsign=false commit -q -m "Publica la web"
  # Búfer grande: con el de por defecto, GitHub corta con HTTP 401 las subidas de decenas de MB.
  if ! git -C "$tmp" -c http.postBuffer=524288000 push -f "$url" HEAD:refs/heads/gh-pages; then
    rm -rf "$tmp"; echo "✘ No se pudo publicar." >&2; return 1
  fi
  rm -rf "$tmp"
  echo "✔ Publicado. La primera vez: en GitHub, Settings → Pages → Deploy from a branch → gh-pages / (root)."
}

cmd_test() {
  ensure_web; ensure_python
  "$VENV/bin/python" -m unittest discover -s "$ROOT/tests" -t "$ROOT" -v
  (cd "$ROOT" && npm test)
  if command -v cargo >/dev/null || [[ -x "$HOME/.cargo/bin/cargo" ]]; then
    (cd "$ROOT/apps/desktop/src-tauri" && PATH="$HOME/.cargo/bin:$PATH" cargo test)
  else
    echo "ℹ Sin Rust: se omiten los tests del gestor."
  fi
}

menu() {
  echo "============================================================"
  echo "   MI COMICTECA  ·  usuario Whakoom: ${WHAKOOM_USER:-sin definir}"
  echo "============================================================"
  echo "1) sync          · descargar datos e imágenes"
  echo "2) desktop       · gestor local"
  echo "3) kiosk-build   · generar la web"
  echo "4) kiosk-preview · ver la web en local"
  echo "5) verify        · reparar y auditar imágenes"
  echo "6) backup        · copiar tu biblioteca"
  echo "7) test          · ejecutar todos los tests"
  echo "d) demo          · datos ficticios para probar"
  echo "0) salir"
  read -r -p "Opción: " opt
  case "$opt" in
    1) cmd_sync ;; 2) cmd_desktop ;; 3) cmd_kiosk_build ;; 4) cmd_kiosk_preview ;;
    5) cmd_verify ;; 6) cmd_backup ;; 7) cmd_test ;; d) cmd_demo ;;
    0) exit 0 ;; *) echo "Opción no válida"; exit 1 ;;
  esac
}

if [[ $# -eq 0 ]]; then
  menu
  exit 0
fi

command="$1"; shift
case "$command" in
  sync|verify|full|export|demo|backup|desktop|test|publish) "cmd_$command" "$@" ;;
  kiosk-build) cmd_kiosk_build "$@" ;;
  kiosk-preview) cmd_kiosk_preview "$@" ;;
  -h|--help|help) usage ;;
  *) echo "Comando desconocido: $command" >&2; usage >&2; exit 1 ;;
esac
