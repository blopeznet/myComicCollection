# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Personal comic catalog: local desktop manager + encrypted static web viewer. No server, no cloud backend (Cloudflare was removed). Library > collections (one Whakoom edition: single volume or several issues) > items.

- `script/whakoom_scraper.py`: Python scraper (user from `WHAKOOM_USER` in `.env`) into `data/`. Covers are saved as WebP. **The user runs the scraper; do not launch it.**
- `apps/desktop` (Tauri v2 + Vue + TS): local manager. Rust core in `src-tauri/src/`: `import.rs` (export -> base tables), `library.rs` (read views, edits go to `override`), `bundle.rs`, `publish.rs` (users, encrypted copy to `apps/kiosk/public/library/`), `lib.rs` (commands, `cover://` protocol). Data in `data/library.db` + `data/library/assets/`.
- `apps/kiosk` (Vue 3 + Vite, JS): read-only viewer; email+password decrypts the library in the browser. Build to `kiosk-dist/`, any static host (GitHub Pages; needs HTTPS or localhost).
- `packages/`: `shared` (search, adapter, icons), `contracts` (bundle schemas + `crypto.js`, the reference for the encrypted format; Rust must match it), `db` (SQLite migrations).

Contracts, import and publish rules: `docs/paso-05-contratos-sqlite.md`. UI and script text in Spanish. No linter.

## Commands

User guide (Spanish): `GUIA.md`; keep it in sync. Entrypoint `./run.sh` (no args = menu): `sync|verify|full|export` (scraper), `desktop`, `kiosk-build|kiosk-preview`, `backup`, `demo`, `test`, `publish` (user runs it). `npm install` once at the root.

Tests: `./run.sh test` = python unittest (venv) + `npm test` (vitest workspaces, contracts, db, `tests/repo.test.js`) + `cargo test`. Real-data check without touching it: `MC_REAL_DATA=$PWD cargo test real -- --ignored` in `src-tauri/`.

## Rules

- `data/` is gitignored (personal data, copyrighted covers). Never commit or publish plaintext catalog, covers or `bundle/`. `apps/kiosk/public/library/` (encrypted) is gitignored too: only `kiosk-dist/` gets deployed (`./run.sh publish` -> `gh-pages`). Repo is public: no personal data anywhere; commits use the local anonymous git identity.
- The repo must stay free of the Whakoom username and home paths (`tests/repo.test.js`).
- Importer writes only `collection`, `item`, `asset`; never `override`. Keys: `wk:<whakoom_id>`, `wkc:<comic_id>`, never position or title hashes.
- Schema changes: new file in `packages/db/migrations/`, add it to `MIGRATIONS` in `db.rs`.
- Scraper: CSS selectors at the top of the file are the first thing to update if Whakoom changes its markup. Edition pages list only ~11 issues; owned issues come from `https://www.whakoom.com/<user>?e=<whakoom_id>`. Collection pagination: first page HTML, then ASMX `PProfilePage` blocks.

## Kiosk

`library.js` (vault, decrypt, blob URLs, cache pruning), `components/Login.vue`, `components/SecureImg.vue` (lazy decrypt; use it for every cover), `App.vue` (screen stack synced with `history`, idle: home + screensaver), `sw.js` (template filled by `vite.config.js`; caches the shell and encrypted library only), `input.js` (keyboard, Gamepad API, spatial focus via `[data-nav]` inside the last `[data-nav-root]`). Vite `base` is relative; CSP is injected as `<meta>` at build and also in `public/_headers` (`script-src 'self'`, never inline scripts). Tests build an encrypted fake site (`src/test/site.js`).
