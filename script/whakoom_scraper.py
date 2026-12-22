from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import logging
import os
import random
import re
import sqlite3
import time
import unicodedata
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urljoin, urlparse

import httpx
from PIL import Image
from bs4 import BeautifulSoup, Tag

# ==============================================================================
# CONFIGURACIÓN BASE
# ==============================================================================
DEFAULT_USERNAME: str = os.environ.get("WHAKOOM_USER", "")  # sin usuario por defecto en el código; va en .env
DEFAULT_BASE_URL: str | None = None

USER_AGENTS_POOL: list[str] = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Mobile/15E148 Safari/604.1",
]

MIN_DELAY_SECONDS: float = 1.5
MAX_DELAY_SECONDS: float = 4.2
REQUEST_TIMEOUT_SECONDS: float = 20.0
MAX_RETRIES: int = 3

# Todos los datos generados viven en <repo>/data, sea cual sea el directorio de ejecución.
# Las rutas guardadas en JSON/SQLite son SIEMPRE relativas a DATA_DIR (p. ej. "covers/<id>_medium.jpg"),
# de modo que data/ es portable.
DATA_DIR: Path = Path(__file__).resolve().parent.parent / "data"
CACHE_DB_NAME: str = "whakoom_cache.db"
COVERS_DIR_NAME: str = "covers"
OUTPUT_JSON_NAME: str = "whakoom_base.json"
OUTPUT_CSV_NAME: str = "whakoom_base.csv"
EXPORT_DIR_NAME: str = "export"
MIN_IMAGE_BYTES: int = 400
# Todas las portadas se guardan en WebP (ocupan bastante menos que el JPEG de origen).
WEBP_QUALITY: int = 80
LEGACY_IMAGE_EXTS: tuple[str, ...] = (".jpg", ".jpeg", ".png", ".gif")

PPROFILEPAGE_ENDPOINT: str = "https://www.whakoom.com/pwkws.asmx/PProfilePage"
EDITIONPAGE_ENDPOINT: str = "https://www.whakoom.com/pwkws.asmx/EditionPage"

# ==============================================================================
# SELECTORES ESPECÍFICOS DE WHAKOOM
# ==============================================================================
ITEM_CARD_SELECTORS: list[str] = [
    "ul.ct-edition-list > li",
    ".ct-edition-list li",
    "li",
]

FORMAT_HINTS: list[tuple[str, str]] = [
    ("omnibus", "Omnibus"),
    ("deluxe", "Deluxe"),
    ("integral", "Integral"),
    ("cartone", "Cartoné"),
    ("rustica", "Rústica"),
    ("grapa", "Grapa"),
    ("tankobon", "Tankōbon"),
    ("kanzenban", "Kanzenban"),
    ("biblioteca", "Biblioteca"),
    ("premiere", "Premiere"),
    ("finest", "DC Finest"),
    ("black_label", "Black Label"),
    ("estuche", "Estuche"),
    ("cofre", "Cofre"),
    ("hardcover", "Hardcover"),
    ("softcover", "Softcover"),
    ("retapado", "Retapado"),
    ("comic book", "Comic Book"),
]


# ==============================================================================
# MODELOS DE DATOS
# ==============================================================================
@dataclass(frozen=True)
class ComicBaseItem:
    id: str
    whakoom_id: int | None = None
    collection: str | None = None
    issue_number: str | None = None
    title: str | None = None
    format_edition: str | None = None
    format_hint: str | None = None
    status: str | None = None
    is_single_volume: bool = False
    owned_count: int | None = None
    notes: str | None = None
    url: str | None = None
    cover_url: str | None = None
    cover_path: str | None = None
    thumb_path: str | None = None
    medium_path: str | None = None
    large_path: str | None = None
    publisher: str | None = None
    edition_type: str | None = None
    edition_status: str | None = None
    edition_issues_count: int | None = None
    synopsis: str | None = None
    authors: list[str] = field(default_factory=list)
    issue_covers: list[dict[str, Any]] = field(default_factory=list)
    search_text: str = ""
    fetched_at: str = ""
    enriched_at: str | None = None
    source_page: int = 1
    raw_snippet: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    def to_flat_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["raw_snippet"] = json.dumps(self.raw_snippet, ensure_ascii=False)
        data["authors"] = " | ".join(self.authors)
        data["issue_covers"] = json.dumps(self.issue_covers, ensure_ascii=False)
        return data

    def comparable_signature(self) -> tuple[object, ...]:
        return (
            self.whakoom_id,
            self.collection,
            self.issue_number,
            self.title,
            self.format_edition,
            self.format_hint,
            self.status,
            self.is_single_volume,
            self.owned_count,
            self.notes,
            self.url,
            self.cover_url,
            self.publisher,
            self.edition_type,
            self.edition_status,
            self.edition_issues_count,
            self.synopsis,
            tuple(self.authors),
            self.search_text,
        )


def build_deterministic_id(
    username: str,
    collection: str | None,
    issue_number: str | None,
    title: str | None,
    format_edition: str | None,
    url: str | None,
) -> str:
    canonical_parts = [
        (username or "").strip().lower(),
        (collection or "").strip().lower(),
        (issue_number or "").strip().lower(),
        (title or "").strip().lower(),
        (format_edition or "").strip().lower(),
        (url or "").strip().lower(),
    ]
    raw_key = "||".join(canonical_parts)
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()[:24]


# ==============================================================================
# CACHÉ / GUARDADO INCREMENTAL EN SQLITE
# ==============================================================================
class IncrementalCache:
    def __init__(self, db_path: Path, assets_root: Path) -> None:
        self.db_path = db_path
        self.assets_root = assets_root
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self._init_schema()

    def _init_schema(self) -> None:
        with self.conn:
            cur = self.conn.execute("PRAGMA table_info(fetched_pages)")
            columns = {row[1] for row in cur.fetchall()}
            if columns and "cache_key" not in columns:
                self.conn.execute("DROP TABLE fetched_pages")

            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS fetched_pages (
                    cache_key TEXT PRIMARY KEY,
                    url TEXT NOT NULL,
                    page_number INTEGER NOT NULL,
                    status_code INTEGER NOT NULL,
                    fetched_at REAL NOT NULL
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS comic_items (
                    id TEXT PRIMARY KEY,
                    whakoom_id INTEGER,
                    collection TEXT,
                    issue_number TEXT,
                    title TEXT,
                    format_edition TEXT,
                    format_hint TEXT,
                    status TEXT,
                    is_single_volume INTEGER NOT NULL DEFAULT 0,
                    owned_count INTEGER,
                    notes TEXT,
                    url TEXT,
                    cover_url TEXT,
                    cover_path TEXT,
                    thumb_path TEXT,
                    medium_path TEXT,
                    large_path TEXT,
                    publisher TEXT,
                    edition_type TEXT,
                    edition_status TEXT,
                    edition_issues_count INTEGER,
                    synopsis TEXT,
                    authors_json TEXT,
                    issue_covers_json TEXT,
                    search_text TEXT,
                    fetched_at TEXT,
                    enriched_at TEXT,
                    source_page INTEGER,
                    raw_snippet TEXT,
                    updated_at REAL NOT NULL
                )
                """
            )

            existing_cols = {
                row[1] for row in self.conn.execute("PRAGMA table_info(comic_items)").fetchall()
            }
            migrations: list[tuple[str, str]] = [
                ("whakoom_id", "INTEGER"),
                ("format_hint", "TEXT"),
                ("is_single_volume", "INTEGER NOT NULL DEFAULT 0"),
                ("owned_count", "INTEGER"),
                ("thumb_path", "TEXT"),
                ("medium_path", "TEXT"),
                ("large_path", "TEXT"),
                ("publisher", "TEXT"),
                ("edition_type", "TEXT"),
                ("edition_status", "TEXT"),
                ("edition_issues_count", "INTEGER"),
                ("synopsis", "TEXT"),
                ("authors_json", "TEXT"),
                ("issue_covers_json", "TEXT"),
                ("search_text", "TEXT"),
                ("fetched_at", "TEXT"),
                ("enriched_at", "TEXT"),
            ]
            for col_name, col_def in migrations:
                if col_name not in existing_cols:
                    self.conn.execute(f"ALTER TABLE comic_items ADD COLUMN {col_name} {col_def}")

            cov_cols = {
                row[1] for row in self.conn.execute("PRAGMA table_info(downloaded_covers)").fetchall()
            }
            if cov_cols and "variant" not in cov_cols:
                self.conn.execute("DROP TABLE downloaded_covers")

            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS downloaded_covers (
                    item_id TEXT NOT NULL,
                    variant TEXT NOT NULL,
                    cover_url TEXT NOT NULL,
                    local_path TEXT NOT NULL,
                    downloaded_at REAL NOT NULL,
                    PRIMARY KEY (item_id, variant)
                )
                """
            )

            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS fetched_details (
                    item_id TEXT PRIMARY KEY,
                    url TEXT NOT NULL,
                    status_code INTEGER NOT NULL,
                    detail_json TEXT NOT NULL,
                    fetched_at REAL NOT NULL
                )
                """
            )

    def is_page_cached(self, cache_key: str) -> bool:
        cur = self.conn.execute("SELECT 1 FROM fetched_pages WHERE cache_key = ?", (cache_key,))
        return cur.fetchone() is not None

    def mark_page_fetched(self, cache_key: str, url: str, page_number: int, status_code: int) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT OR REPLACE INTO fetched_pages (cache_key, url, page_number, status_code, fetched_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (cache_key, url, page_number, status_code, time.time()),
            )

    def is_detail_cached(self, item_id: str) -> bool:
        cur = self.conn.execute("SELECT 1 FROM fetched_details WHERE item_id = ?", (item_id,))
        return cur.fetchone() is not None

    def mark_detail_fetched(
        self,
        item_id: str,
        url: str,
        status_code: int,
        detail_payload: dict[str, Any],
    ) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT OR REPLACE INTO fetched_details (item_id, url, status_code, detail_json, fetched_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    item_id,
                    url,
                    status_code,
                    json.dumps(detail_payload, ensure_ascii=False),
                    time.time(),
                ),
            )

    def upsert_items(self, items: Iterable[ComicBaseItem]) -> dict[str, int]:
        item_list = list(items)
        if not item_list:
            return {"new": 0, "updated": 0, "unchanged": 0}

        existing_map: dict[str, ComicBaseItem] = {
            existing.id: existing for existing in self.get_all_items()
        }

        new_count = 0
        updated_count = 0
        unchanged_count = 0
        now = time.time()
        rows: list[tuple[object, ...]] = []

        for item in item_list:
            prev = existing_map.get(item.id)
            if prev is None:
                new_count += 1
            elif prev.comparable_signature() != item.comparable_signature():
                updated_count += 1
            else:
                unchanged_count += 1

            rows.append(
                (
                    item.id,
                    item.whakoom_id,
                    item.collection,
                    item.issue_number,
                    item.title,
                    item.format_edition,
                    item.format_hint,
                    item.status,
                    1 if item.is_single_volume else 0,
                    item.owned_count,
                    item.notes,
                    item.url,
                    item.cover_url,
                    item.cover_path,
                    item.thumb_path,
                    item.medium_path,
                    item.large_path,
                    item.publisher,
                    item.edition_type,
                    item.edition_status,
                    item.edition_issues_count,
                    item.synopsis,
                    json.dumps(item.authors, ensure_ascii=False),
                    json.dumps(item.issue_covers, ensure_ascii=False),
                    item.search_text,
                    item.fetched_at,
                    item.enriched_at,
                    item.source_page,
                    json.dumps(item.raw_snippet, ensure_ascii=False),
                    now,
                )
            )

        with self.conn:
            self.conn.executemany(
                """
                INSERT INTO comic_items (
                    id, whakoom_id, collection, issue_number, title,
                    format_edition, format_hint, status, is_single_volume, owned_count,
                    notes, url, cover_url, cover_path,
                    thumb_path, medium_path, large_path,
                    publisher, edition_type, edition_status, edition_issues_count,
                    synopsis, authors_json, issue_covers_json,
                    search_text, fetched_at, enriched_at, source_page, raw_snippet, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    whakoom_id = COALESCE(excluded.whakoom_id, comic_items.whakoom_id),
                    collection = COALESCE(excluded.collection, comic_items.collection),
                    issue_number = COALESCE(excluded.issue_number, comic_items.issue_number),
                    title = COALESCE(excluded.title, comic_items.title),
                    format_edition = COALESCE(excluded.format_edition, comic_items.format_edition),
                    format_hint = COALESCE(excluded.format_hint, comic_items.format_hint),
                    status = COALESCE(excluded.status, comic_items.status),
                    is_single_volume = excluded.is_single_volume,
                    owned_count = COALESCE(excluded.owned_count, comic_items.owned_count),
                    notes = COALESCE(excluded.notes, comic_items.notes),
                    url = COALESCE(excluded.url, comic_items.url),
                    cover_url = COALESCE(excluded.cover_url, comic_items.cover_url),
                    cover_path = COALESCE(comic_items.cover_path, excluded.cover_path),
                    thumb_path = COALESCE(comic_items.thumb_path, excluded.thumb_path),
                    medium_path = COALESCE(comic_items.medium_path, excluded.medium_path),
                    large_path = COALESCE(comic_items.large_path, excluded.large_path),
                    publisher = COALESCE(excluded.publisher, comic_items.publisher),
                    edition_type = COALESCE(excluded.edition_type, comic_items.edition_type),
                    edition_status = COALESCE(excluded.edition_status, comic_items.edition_status),
                    edition_issues_count = COALESCE(excluded.edition_issues_count, comic_items.edition_issues_count),
                    synopsis = COALESCE(excluded.synopsis, comic_items.synopsis),
                    authors_json = CASE
                        WHEN excluded.authors_json IS NOT NULL AND excluded.authors_json != '[]'
                        THEN excluded.authors_json
                        ELSE comic_items.authors_json
                    END,
                    issue_covers_json = CASE
                        WHEN excluded.issue_covers_json IS NOT NULL AND excluded.issue_covers_json != '[]'
                        THEN excluded.issue_covers_json
                        ELSE comic_items.issue_covers_json
                    END,
                    search_text = excluded.search_text,
                    fetched_at = COALESCE(excluded.fetched_at, comic_items.fetched_at),
                    enriched_at = COALESCE(excluded.enriched_at, comic_items.enriched_at),
                    source_page = excluded.source_page,
                    raw_snippet = excluded.raw_snippet,
                    updated_at = excluded.updated_at
                """,
                rows,
            )

        return {
            "new": new_count,
            "updated": updated_count,
            "unchanged": unchanged_count,
        }

    def record_cover_variant(
        self,
        item_id: str,
        variant: str,
        variant_url: str,
        local_path: str,
    ) -> None:
        now = time.time()
        col_map = {
            "thumb": "thumb_path",
            "medium": "medium_path",
            "large": "large_path",
        }
        target_col = col_map.get(variant)
        with self.conn:
            self.conn.execute(
                """
                INSERT OR REPLACE INTO downloaded_covers (item_id, variant, cover_url, local_path, downloaded_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (item_id, variant, variant_url, local_path, now),
            )
            if target_col:
                self.conn.execute(
                    f"""
                    UPDATE comic_items
                    SET {target_col} = ?,
                        cover_path = COALESCE(large_path, medium_path, thumb_path),
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (local_path, now, item_id),
                )

    def get_cached_cover_path(self, item_id: str, variant: str, variant_url: str) -> str | None:
        cur = self.conn.execute(
            """
            SELECT local_path FROM downloaded_covers
            WHERE item_id = ? AND variant = ? AND cover_url = ?
            """,
            (item_id, variant, variant_url),
        )
        row = cur.fetchone()
        if row and str(row[0]).endswith(".webp") and is_valid_image_file(self.assets_root / row[0]):
            return str(row[0])
        return None

    def get_all_items(self) -> list[ComicBaseItem]:
        cur = self.conn.execute(
            """
            SELECT id, whakoom_id, collection, issue_number, title,
                   format_edition, format_hint, status, is_single_volume, owned_count,
                   notes, url, cover_url, cover_path,
                   thumb_path, medium_path, large_path,
                   publisher, edition_type, edition_status, edition_issues_count,
                   synopsis, authors_json, issue_covers_json,
                   search_text, fetched_at, enriched_at, source_page, raw_snippet
            FROM comic_items
            ORDER BY source_page ASC, title ASC, id ASC
            """
        )
        results: list[ComicBaseItem] = []
        for row in cur.fetchall():
            def _load_json(raw_val: Any, default: Any) -> Any:
                if not raw_val:
                    return default
                try:
                    return json.loads(raw_val)
                except json.JSONDecodeError:
                    return default

            results.append(
                ComicBaseItem(
                    id=row[0],
                    whakoom_id=row[1],
                    collection=row[2],
                    issue_number=row[3],
                    title=row[4],
                    format_edition=row[5],
                    format_hint=row[6],
                    status=row[7],
                    is_single_volume=bool(row[8]),
                    owned_count=row[9],
                    notes=row[10],
                    url=row[11],
                    cover_url=row[12],
                    cover_path=row[13],
                    thumb_path=row[14],
                    medium_path=row[15],
                    large_path=row[16],
                    publisher=row[17],
                    edition_type=row[18],
                    edition_status=row[19],
                    edition_issues_count=row[20],
                    synopsis=row[21],
                    authors=_load_json(row[22], []),
                    issue_covers=_load_json(row[23], []),
                    search_text=row[24] or "",
                    fetched_at=row[25] or "",
                    enriched_at=row[26],
                    source_page=row[27] or 1,
                    raw_snippet=_load_json(row[28], {}),
                )
            )
        return results

    def clear(self) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM fetched_pages")
            self.conn.execute("DELETE FROM fetched_details")
            self.conn.execute("DELETE FROM comic_items")
            self.conn.execute("DELETE FROM downloaded_covers")

    def close(self) -> None:
        self.conn.close()


def looks_like_image(content: bytes) -> bool:
    """Valida por firma (JPEG/PNG/WEBP/GIF) para no guardar HTML de error como .jpg."""
    if len(content) < MIN_IMAGE_BYTES:
        return False
    return (
        content.startswith(b"\xff\xd8\xff")
        or content.startswith(b"\x89PNG\r\n\x1a\n")
        or (content[:4] == b"RIFF" and content[8:12] == b"WEBP")
        or content[:6] in (b"GIF87a", b"GIF89a")
    )


def is_valid_image_file(path: Path) -> bool:
    try:
        with path.open("rb") as f:
            head = f.read(16)
        return path.stat().st_size >= MIN_IMAGE_BYTES and looks_like_image(head + b"\0" * MIN_IMAGE_BYTES)
    except OSError:
        return False


def write_webp(content: bytes, dest_path: Path) -> bool:
    """Guarda una imagen (cualquier formato admitido) como WebP, con escritura atómica."""
    tmp_path = dest_path.with_suffix(dest_path.suffix + ".part")
    try:
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
            tmp_path.write_bytes(content)
        else:
            with Image.open(io.BytesIO(content)) as im:
                im.convert("RGB").save(tmp_path, "WEBP", quality=WEBP_QUALITY, method=6)
        tmp_path.replace(dest_path)
        return True
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        tmp_path.unlink(missing_ok=True)
        return False


def ensure_webp(target: Path) -> bool:
    """True si `target` (.webp) es válido, convirtiendo sin red el original antiguo si lo hay."""
    legacy = [c for c in (target.with_suffix(ext) for ext in LEGACY_IMAGE_EXTS) if c.is_file()]
    ok = is_valid_image_file(target) or any(
        is_valid_image_file(c) and write_webp(c.read_bytes(), target) for c in legacy
    )
    if ok:
        for old in legacy:
            old.unlink(missing_ok=True)
    return ok


def migrate_covers_to_webp(cache: "IncrementalCache", assets_root: Path, logger: logging.Logger) -> None:
    """Convierte a WebP las portadas ya descargadas y actualiza las rutas en la caché. Sin red."""
    root = assets_root / COVERS_DIR_NAME
    legacy = [
        f for f in sorted(root.rglob("*"))
        if f.is_file() and f.suffix.lower() in LEGACY_IMAGE_EXTS and "manual" not in f.relative_to(root).parts
    ]
    if legacy:
        logger.info("Convirtiendo %d portadas a WebP...", len(legacy))
    for f in legacy:
        if not ensure_webp(f.with_suffix(".webp")):
            logger.warning("No se pudo convertir %s", f.name)

    def moved(path: str | None) -> str | None:
        if not path or Path(path).suffix.lower() not in LEGACY_IMAGE_EXTS:
            return path
        new = Path(path).with_suffix(".webp").as_posix()
        return new if is_valid_image_file(assets_root / new) else path

    cols = ("cover_path", "thumb_path", "medium_path", "large_path")
    with cache.conn:
        rows = cache.conn.execute(f"SELECT id, issue_covers_json, {', '.join(cols)} FROM comic_items").fetchall()
        for item_id, issues_json, *paths in rows:
            issues = json.loads(issues_json) if issues_json else []
            for ic in issues:
                if ic.get("local_path"):
                    ic["local_path"] = moved(ic["local_path"])
            new_paths = [moved(p) for p in paths]
            new_json = json.dumps(issues, ensure_ascii=False) if issues_json else issues_json
            if new_paths != paths or new_json != issues_json:
                cache.conn.execute(
                    f"UPDATE comic_items SET issue_covers_json = ?, {', '.join(c + ' = ?' for c in cols)} WHERE id = ?",
                    (new_json, *new_paths, item_id),
                )
        for item_id, variant, path in cache.conn.execute("SELECT item_id, variant, local_path FROM downloaded_covers").fetchall():
            if moved(path) != path:
                cache.conn.execute(
                    "UPDATE downloaded_covers SET local_path = ? WHERE item_id = ? AND variant = ?",
                    (moved(path), item_id, variant),
                )


# ==============================================================================
# CLIENTE HTTP CON VARIACIÓN DE CABECERAS, RETARDO ALEATORIO Y REINTENTOS
# ==============================================================================
class PoliteHttpClient:
    def __init__(
        self,
        user_agent: str,
        min_delay: float,
        max_delay: float,
        timeout: float,
        max_retries: int,
        logger: logging.Logger,
        user_agents: list[str] | None = None,
    ) -> None:
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.max_retries = max_retries
        self.logger = logger
        self.user_agents = user_agents or ([user_agent] if user_agent else USER_AGENTS_POOL)
        self._request_count = 0
        self._client = httpx.Client(
            follow_redirects=True,
            timeout=timeout,
        )

    def _build_headers(self, referer: str | None = None, extra: dict[str, str] | None = None) -> dict[str, str]:
        ua = random.choice(self.user_agents)
        headers: dict[str, str] = {
            "User-Agent": ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": random.choice(["es-ES,es;q=0.9,en;q=0.8", "es-ES,es;q=0.9"]),
            "DNT": "1",
        }
        if referer:
            headers["Referer"] = referer
        if extra:
            headers.update(extra)
        return headers

    def _sleep_politely(self) -> None:
        self._request_count += 1
        if self._request_count == 1:
            return
        delay = random.uniform(self.min_delay, self.max_delay)
        if self._request_count % 12 == 0:
            delay += random.uniform(2.0, 4.5)
        self.logger.debug("Esperando %.2f s antes de la siguiente petición...", delay)
        time.sleep(delay)

    def fetch_html(
        self,
        url: str,
        method: str = "GET",
        params: dict[str, str] | None = None,
        data: dict[str, str] | None = None,
        referer: str | None = None,
    ) -> tuple[str, int]:
        last_exc: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            self._sleep_politely()
            try:
                self.logger.info("%s %s (intento %d/%d)", method, url, attempt, self.max_retries)
                resp = self._client.request(
                    method,
                    url,
                    params=params,
                    data=data,
                    headers=self._build_headers(referer=referer),
                )
                if resp.status_code in (429, 500, 502, 503, 504):
                    backoff = (2 ** attempt) + random.uniform(0.3, 1.2)
                    self.logger.warning(
                        "HTTP %d en %s. Reintentando en %.2f s...",
                        resp.status_code,
                        url,
                        backoff,
                    )
                    time.sleep(backoff)
                    continue
                resp.raise_for_status()
                return resp.text, resp.status_code
            except httpx.HTTPError as exc:
                last_exc = exc
                backoff = (2 ** attempt) + random.uniform(0.3, 1.2)
                self.logger.warning(
                    "Error de red en %s (%s). Reintentando en %.2f s...",
                    url,
                    exc,
                    backoff,
                )
                time.sleep(backoff)

        raise RuntimeError(f"No se pudo obtener {url} tras {self.max_retries} intentos.") from last_exc

    def post_json_asmx(
        self,
        url: str,
        payload_dict: dict[str, object],
        referer_url: str,
    ) -> tuple[str, int]:
        last_exc: Exception | None = None
        json_body = json.dumps(payload_dict)
        for attempt in range(1, self.max_retries + 1):
            self._sleep_politely()
            try:
                self.logger.info(
                    "POST %s payload=%s (intento %d/%d)",
                    url,
                    json_body,
                    attempt,
                    self.max_retries,
                )
                resp = self._client.post(
                    url,
                    content=json_body,
                    headers=self._build_headers(
                        referer=referer_url,
                        extra={
                            "Content-Type": "application/json; charset=utf-8",
                            "X-Requested-With": "XMLHttpRequest",
                        },
                    ),
                )
                if resp.status_code in (429, 500, 502, 503, 504):
                    backoff = (2 ** attempt) + random.uniform(0.3, 1.2)
                    self.logger.warning(
                        "HTTP %d en %s. Reintentando en %.2f s...",
                        resp.status_code,
                        url,
                        backoff,
                    )
                    time.sleep(backoff)
                    continue
                resp.raise_for_status()
                return resp.text, resp.status_code
            except httpx.HTTPError as exc:
                last_exc = exc
                backoff = (2 ** attempt) + random.uniform(0.3, 1.2)
                self.logger.warning(
                    "Error en POST %s (%s). Reintentando en %.2f s...",
                    url,
                    exc,
                    backoff,
                )
                time.sleep(backoff)

        raise RuntimeError(f"No se pudo completar POST {url} tras {self.max_retries} intentos.") from last_exc

    def download_binary(self, url: str, dest_path: Path, referer: str | None = None) -> bool:
        last_exc: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            self._sleep_politely()
            try:
                resp = self._client.get(
                    url,
                    headers=self._build_headers(
                        referer=referer,
                        extra={"Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8"},
                    ),
                )
                if resp.status_code in (429, 500, 502, 503, 504):
                    time.sleep((2 ** attempt) + random.uniform(0.3, 1.2))
                    continue
                resp.raise_for_status()
                if not looks_like_image(resp.content):
                    self.logger.warning("Respuesta no válida como imagen (%d bytes): %s", len(resp.content), url)
                    return False
                if not write_webp(resp.content, dest_path):
                    self.logger.warning("No se pudo convertir a WebP: %s", url)
                    return False
                return True
            except httpx.HTTPError as exc:
                last_exc = exc
                time.sleep((2 ** attempt) + random.uniform(0.3, 1.2))
        self.logger.warning("No se pudo descargar %s: %s", url, last_exc)
        return False

    def close(self) -> None:
        self._client.close()


# ==============================================================================
# PARSER HTML, ENRIQUECIMIENTO DE FICHA (COLECCIÓN + TOMO ÚNICO) Y PAGINACIÓN
# ==============================================================================
def _clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(value.split()).strip()
    return cleaned if cleaned else None


def find_item_containers(soup: BeautifulSoup) -> list[Tag]:
    for selector in ITEM_CARD_SELECTORS:
        matches = soup.select(selector)
        if matches:
            return matches
    return []


def build_variant_urls(base_cover_url: str) -> dict[str, str]:
    urls: dict[str, str] = {"thumb": base_cover_url}
    for size_seg in ("/thumb/", "/small/", "/medium/", "/large/"):
        if size_seg in base_cover_url:
            urls["thumb"] = base_cover_url.replace(size_seg, "/thumb/", 1)
            urls["medium"] = base_cover_url.replace(size_seg, "/medium/", 1)
            urls["large"] = base_cover_url.replace(size_seg, "/large/", 1)
            return urls
    urls["medium"] = base_cover_url
    urls["large"] = base_cover_url
    return urls


def extract_whakoom_id(url: str | None) -> int | None:
    if not url:
        return None
    match = re.search(r"/ediciones/(\d+)(?:/|$)", url)
    if match:
        return int(match.group(1))
    query_match = re.search(r"[?&]e=(\d+)", url)
    if query_match:
        return int(query_match.group(1))
    return None


def infer_format_hint(url: str | None, title: str | None, edition_type: str | None = None) -> str | None:
    haystack = " ".join(
        part.lower()
        for part in [urlparse(url).path if url else "", title or "", edition_type or ""]
        if part
    )
    # Sin acentos: los tokens de FORMAT_HINTS no los llevan ("cartone"), pero edition_type sí ("Cartoné").
    haystack = "".join(c for c in unicodedata.normalize("NFD", haystack) if unicodedata.category(c) != "Mn")
    if not haystack:
        return None
    found: list[str] = []
    for token, label in FORMAT_HINTS:
        if token in haystack and label not in found:
            found.append(label)
    return " / ".join(found) if found else None


def parse_status_metrics(status: str | None) -> tuple[bool, int | None]:
    if not status:
        return False, None
    normalized = status.strip().lower()
    if "tomo único" in normalized or "tomo unico" in normalized:
        return True, 1
    match = re.search(r"tiene\s+(\d+)", normalized)
    if match:
        return False, int(match.group(1))
    return False, None


def build_search_text(
    title: str | None,
    collection: str | None,
    format_hint: str | None,
    status: str | None,
    publisher: str | None = None,
    edition_type: str | None = None,
    authors: Iterable[str] = (),
    synopsis: str | None = None,
) -> str:
    parts: list[str] = []
    candidates: list[str | None] = [
        title,
        collection,
        publisher,
        format_hint,
        edition_type,
        status,
        ", ".join(authors) if authors else None,
        synopsis,
    ]
    for val in candidates:
        if val and val not in parts:
            parts.append(val)
    return " | ".join(parts)


def parse_item_card(card: Tag, page_url: str, page_number: int, username: str) -> ComicBaseItem | None:
    title_link = card.select_one("p.title a")
    title = _clean_text(title_link.get_text(" ", strip=True)) if title_link else None

    href = title_link.get("href") if title_link else None
    if not isinstance(href, str) or not href.strip():
        img_link = card.select_one("p.image a[href]")
        href = img_link.get("href") if img_link else None

    full_url = urljoin(page_url, href) if isinstance(href, str) and href.strip() else None

    meta_span = card.select_one("p.title span")
    status = _clean_text(meta_span.get_text(" ", strip=True)) if meta_span else None

    img_el = card.select_one("p.image img")
    raw_src = None
    if img_el:
        for attr in ("data-original", "data-src", "src"):
            val = img_el.get(attr)
            if isinstance(val, str) and val.strip():
                raw_src = val.strip()
                break
    cover_url = urljoin(page_url, raw_src) if raw_src else None

    collection = title
    issue_number = None
    format_edition = None
    notes = None

    if not any([title, full_url, status, cover_url]):
        return None

    whakoom_id = extract_whakoom_id(full_url)
    format_hint = infer_format_hint(full_url, title)
    is_single_volume, owned_count = parse_status_metrics(status)
    search_text = build_search_text(title, collection, format_hint, status)
    fetched_at = datetime.now(timezone.utc).isoformat()

    item_id = build_deterministic_id(
        username=username,
        collection=collection,
        issue_number=issue_number,
        title=title,
        format_edition=format_edition,
        url=full_url,
    )

    raw_snippet = {
        "raw_text": (_clean_text(card.get_text(" | ", strip=True)) or "")[:240],
    }

    return ComicBaseItem(
        id=item_id,
        whakoom_id=whakoom_id,
        collection=collection,
        issue_number=issue_number,
        title=title,
        format_edition=format_edition,
        format_hint=format_hint,
        status=status,
        is_single_volume=is_single_volume,
        owned_count=owned_count,
        notes=notes,
        url=full_url,
        cover_url=cover_url,
        search_text=search_text,
        fetched_at=fetched_at,
        source_page=page_number,
        raw_snippet=raw_snippet,
    )


def parse_issue_list(html: str, page_url: str) -> list[dict[str, Any]]:
    """Lista de números (cómics) de una página con `ul.v2-cover-list`.

    En la ficha pública de una edición solo salen los primeros ~11 números y no indican cuáles
    tienes. En cambio `/<usuario>?e=<whakoom_id>` lista EXACTAMENTE los números que posee el usuario.
    """
    soup = BeautifulSoup(html, "html.parser")
    issues: list[dict[str, Any]] = []
    seen: set[str] = set()
    for li_el in soup.select('ul.v2-cover-list li[id^="comic"]'):
        comic_id = li_el["id"][len("comic"):]
        if comic_id in seen:
            continue
        link_el = li_el.select_one("a[href]")
        img_el = li_el.select_one("img")
        num_el = li_el.select_one("span.issue-number")
        sub_title_el = li_el.select_one("span.title")

        raw_img = None
        if img_el:
            for attr in ("data-original", "data-src", "src"):
                val = img_el.get(attr)
                if isinstance(val, str) and val.strip():
                    raw_img = val.strip()
                    break
        if not raw_img:
            continue
        seen.add(comic_id)
        href = link_el.get("href") if link_el else None
        issues.append(
            {
                "comic_id": comic_id,
                "issue_number": _clean_text(num_el.get_text(" ", strip=True)) if num_el else None,
                "issue_title": _clean_text(sub_title_el.get_text(" ", strip=True)) if sub_title_el else None,
                "issue_url": urljoin(page_url, href) if isinstance(href, str) and href.strip() else None,
                "cover_url": urljoin(page_url, raw_img),
                "local_path": None,
                "owned": True,
            }
        )
    return issues


def parse_edition_detail_html(html: str, page_url: str) -> dict[str, Any]:
    """Soporta tanto fichas de colección/edición como tomos únicos (.comic-detail)."""
    soup = BeautifulSoup(html, "html.parser")
    is_comic_oneshot = soup.select_one(".comic-detail") is not None

    publisher_el = soup.select_one(
        ".comic-detail .lang-pub [itemprop='publisher'] [itemprop='name'], "
        ".comic-detail .lang-pub a[href*='/publisher/'], "
        ".edition-header p.publisher a, "
        ".edition-header p.publisher"
    )
    publisher = _clean_text(publisher_el.get_text(" ", strip=True)) if publisher_el else None

    edition_type_el = soup.select_one(
        ".comic-detail p.format, "
        ".edition-header p.edition-type"
    )
    edition_type = _clean_text(edition_type_el.get_text(" ", strip=True)) if edition_type_el else None

    edition_status_el = soup.select_one(".edition-header p.status")
    edition_status = (
        _clean_text(edition_status_el.get_text(" ", strip=True))
        if edition_status_el
        else ("Tomo único" if is_comic_oneshot else None)
    )

    issues_el = soup.select_one(".edition-header p.edition-issues")
    edition_issues_count: int | None = None
    if issues_el:
        m_issues = re.search(r"(\d+)", issues_el.get_text(" ", strip=True))
        if m_issues:
            edition_issues_count = int(m_issues.group(1))
    elif is_comic_oneshot:
        edition_issues_count = 1

    synopsis_parts: list[str] = []
    for p_el in soup.select(".about-this-edition p, .wiki-text p"):
        txt = _clean_text(p_el.get_text(" ", strip=True))
        if txt and txt not in synopsis_parts:
            synopsis_parts.append(txt)
    if not synopsis_parts:
        meta_desc = soup.select_one('meta[name="description"], meta[property="og:description"]')
        if meta_desc and isinstance(meta_desc.get("content"), str):
            desc_clean = _clean_text(meta_desc["content"])
            if desc_clean:
                synopsis_parts.append(desc_clean)
    synopsis = " ".join(synopsis_parts) if synopsis_parts else None

    authors: list[str] = []
    for a_el in soup.select(
        ".comic-detail .authors [itemprop='author'] [itemprop='name'], "
        ".comic-detail .authors a[href*='/autores/'], "
        ".tags a[href*='/autores/']"
    ):
        name = _clean_text(a_el.get_text(" ", strip=True))
        if name and name not in authors:
            authors.append(name)

    return {
        "publisher": publisher,
        "edition_type": edition_type,
        "edition_status": edition_status,
        "edition_issues_count": edition_issues_count,
        "synopsis": synopsis,
        "authors": authors,
    }


def inspect_dynamic_pagination(soup: BeautifulSoup) -> tuple[str | None, str | None]:
    next_page_el = soup.select_one("input#hdNextPage")
    mode_el = soup.select_one("input#hdMode")
    next_page = (
        _clean_text(next_page_el.get("value"))
        if next_page_el and isinstance(next_page_el.get("value"), str)
        else None
    )
    mode = (
        _clean_text(mode_el.get("value"))
        if mode_el and isinstance(mode_el.get("value"), str)
        else None
    )
    return next_page, mode


def _extract_asmx_payload(raw_text: str) -> tuple[str | None, str | None]:
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError:
        return None, None

    data_obj = parsed.get("d", parsed) if isinstance(parsed, dict) else None
    if not isinstance(data_obj, dict):
        return None, None

    html_val = data_obj.get("Html")
    extra_info = data_obj.get("ExtraInfo")

    html_fragment = html_val if isinstance(html_val, str) and html_val.strip() else None
    if extra_info is None:
        next_token = None
    else:
        next_token = str(extra_info).strip() or None

    return html_fragment, next_token


def fetch_next_dynamic_block(
    http: PoliteHttpClient,
    mode: str | None,
    next_page: str,
    referer_url: str,
) -> tuple[str | None, str | None]:
    mode_num: int | str = int(mode) if (mode and mode.isdigit()) else (mode or 0)
    page_num: int | str = int(next_page) if next_page.isdigit() else next_page
    payload = {"m": mode_num, "p": page_num}

    raw_resp, _ = http.post_json_asmx(
        url=PPROFILEPAGE_ENDPOINT,
        payload_dict=payload,
        referer_url=referer_url,
    )
    return _extract_asmx_payload(raw_resp)


# ==============================================================================
# DESCARGA DE PORTADAS (COLECCIÓN + ELEMENTOS INDIVIDUALES) Y EXPORTACIÓN
# ==============================================================================
def rel_to_root(path: Path, assets_root: Path) -> str:
    return path.relative_to(assets_root).as_posix()


def download_item_covers(
    items: list[ComicBaseItem],
    covers_dir: Path,
    assets_root: Path,
    cache: IncrementalCache,
    http: PoliteHttpClient,
    referer_url: str,
    logger: logging.Logger,
) -> None:
    """Descarga thumb/medium/large de cada edición. Reintenta lo que falte o esté corrupto."""
    total = len(items)
    stats = {"thumb": 0, "medium": 0, "large": 0, "cached": 0, "failed": 0}

    for idx, item in enumerate(items, start=1):
        if not item.cover_url:
            logger.warning("Sin cover_url: %s", item.title)
            continue

        variant_urls = build_variant_urls(item.cover_url)

        for variant in ("thumb", "medium", "large"):
            var_url = variant_urls[variant]
            if cache.get_cached_cover_path(item.id, variant, var_url):
                stats["cached"] += 1
                continue

            target_file = covers_dir / f"{item.id}_{variant}.webp"
            if ensure_webp(target_file):  # ya en disco (p. ej. tras --reset-cache): no volver a bajar
                cache.record_cover_variant(item.id, variant, var_url, rel_to_root(target_file, assets_root))
                stats["cached"] += 1
                continue
            if http.download_binary(var_url, target_file, referer=item.url or referer_url):
                cache.record_cover_variant(item.id, variant, var_url, rel_to_root(target_file, assets_root))
                stats[variant] += 1
            else:
                stats["failed"] += 1

        if idx % 25 == 0 or idx == total:
            logger.info(
                "Portadas edición (%d/%d) -> nuevas [thumb:%d, medium:%d, large:%d] | ya OK:%d | fallos:%d",
                idx, total, stats["thumb"], stats["medium"], stats["large"], stats["cached"], stats["failed"],
            )


def issues_need_refresh(item: ComicBaseItem, assets_root: Path) -> bool:
    """¿Hay que (re)consultar los números que posee el usuario de esta edición?"""
    if item.is_single_volume or not item.whakoom_id:
        return False
    issues = item.issue_covers
    if not issues or any(not ic.get("owned") or not ic.get("comic_id") for ic in issues):
        return True  # nunca consultado, o datos antiguos (solo primeros ~11 números, sin propiedad)
    if item.owned_count and len(issues) != item.owned_count:
        return True
    return any(not ic.get("local_path") or not is_valid_image_file(assets_root / ic["local_path"]) for ic in issues)


def sync_owned_issues(
    item: ComicBaseItem,
    username: str,
    covers_dir: Path,
    assets_root: Path,
    http: PoliteHttpClient,
    download: bool,
    logger: logging.Logger,
) -> list[dict[str, Any]]:
    """Números que posee el usuario + portadas locales en covers/issues/<item.id>/."""
    page_url = f"https://www.whakoom.com/{username.strip().lstrip('@')}?e={item.whakoom_id}"
    html, _ = http.fetch_html(page_url, method="GET", referer=item.url)
    issues = parse_issue_list(html, page_url)

    # La página trae 50 números; si hay más, el botón "Mostrar más" pide los siguientes bloques a
    # /pwkws.asmx/EditionPage (p=1 repite el bloque inicial, p>=2 son los nuevos; el referer fija el usuario).
    if BeautifulSoup(html, "html.parser").select_one("p.showmoreitems button"):
        seen = {ic["comic_id"] for ic in issues}
        for page in range(2, 60):
            raw, _ = http.post_json_asmx(
                url=EDITIONPAGE_ENDPOINT,
                payload_dict={"e": item.whakoom_id, "p": page, "m": 2, "o": 0},
                referer_url=page_url,
            )
            fragment, next_token = _extract_asmx_payload(raw)
            if not fragment:
                break
            for ic in parse_issue_list(f"<ul class='v2-cover-list'>{fragment}</ul>", page_url):
                if ic["comic_id"] not in seen:
                    seen.add(ic["comic_id"])
                    issues.append(ic)
            if not next_token or next_token == "0":
                break

    if item.owned_count and len(issues) != item.owned_count:
        logger.warning(
            "'%s': esperados %d números según el perfil, encontrados %d (¿paginación?).",
            item.title, item.owned_count, len(issues),
        )

    issue_dir = covers_dir / "issues" / item.id
    keep: set[str] = set()
    for pos, ic in enumerate(issues, start=1):
        variants = build_variant_urls(ic["cover_url"])
        chosen_url = variants.get("medium") or ic["cover_url"]
        slug_num = re.sub(r"[^a-zA-Z0-9_-]", "", str(ic.get("issue_number") or pos)) or str(pos)
        dest_file = issue_dir / f"{pos:03d}_{slug_num}.webp"
        keep.add(dest_file.name)
        if download:
            if ensure_webp(dest_file) or http.download_binary(chosen_url, dest_file, referer=page_url):
                ic["local_path"] = rel_to_root(dest_file, assets_root)

    # Borra portadas huérfanas de ejecuciones anteriores (p. ej. números que no posees).
    if issue_dir.is_dir():
        for stale in issue_dir.iterdir():
            if stale.is_file() and stale.name not in keep:
                stale.unlink()
    return issues


def enrich_items_details(
    items: list[ComicBaseItem],
    username: str,
    covers_dir: Path,
    assets_root: Path,
    cache: IncrementalCache,
    http: PoliteHttpClient,
    referer_url: str,
    limit: int | None,
    only_missing: bool,
    force_details: bool,
    download_issue_covers: bool,
    logger: logging.Logger,
) -> list[ComicBaseItem]:
    """Ficha de edición (editorial, autores, sinopsis...) + números poseídos con sus portadas."""
    todo: list[tuple[ComicBaseItem, bool, bool]] = []
    for item in items:
        if not item.url:
            continue
        need_detail = force_details or not (cache.is_detail_cached(item.id) and item.enriched_at)
        if only_missing and not force_details and (item.publisher or item.synopsis or item.authors):
            need_detail = False
        need_issues = force_details or issues_need_refresh(item, assets_root)
        if need_detail or need_issues:
            todo.append((item, need_detail, need_issues))

    if limit is not None:
        todo = todo[:limit]
    if not todo:
        logger.info("Nada pendiente: fichas y números al día.")
        return items

    logger.info("Pendientes: %d ediciones (ficha y/o números poseídos).", len(todo))
    updated_items: list[ComicBaseItem] = []

    for idx, (item, need_detail, need_issues) in enumerate(todo, start=1):
        assert item.url is not None
        detail: dict[str, Any] = {}
        if need_detail:
            html, status_code = http.fetch_html(item.url, method="GET", referer=referer_url)
            detail = parse_edition_detail_html(html, item.url)
            cache.mark_detail_fetched(item.id, item.url, status_code, detail)

        issue_covers = list(item.issue_covers)
        if need_issues:
            issue_covers = sync_owned_issues(
                item, username, covers_dir, assets_root, http, download_issue_covers, logger
            )

        edition_type = detail.get("edition_type") or item.edition_type
        publisher = detail.get("publisher") or item.publisher
        edition_status = detail.get("edition_status") or item.edition_status
        edition_issues_count = (
            detail.get("edition_issues_count")
            if detail.get("edition_issues_count") is not None
            else item.edition_issues_count
        )
        synopsis = detail.get("synopsis") or item.synopsis
        authors = detail.get("authors") or item.authors
        merged_format_hint = item.format_hint or infer_format_hint(item.url, item.title, edition_type)
        merged_format_edition = edition_type or item.format_edition
        new_search_text = build_search_text(
            title=item.title,
            collection=item.collection,
            format_hint=merged_format_hint,
            status=item.status,
            publisher=publisher,
            edition_type=edition_type,
            authors=authors,
            synopsis=synopsis,
        )

        updated_items.append(
            ComicBaseItem(
                id=item.id,
                whakoom_id=item.whakoom_id,
                collection=item.collection,
                issue_number=item.issue_number,
                title=item.title,
                format_edition=merged_format_edition,
                format_hint=merged_format_hint,
                status=item.status,
                is_single_volume=item.is_single_volume,
                owned_count=item.owned_count,
                notes=item.notes,
                url=item.url,
                cover_url=item.cover_url,
                cover_path=item.cover_path,
                thumb_path=item.thumb_path,
                medium_path=item.medium_path,
                large_path=item.large_path,
                publisher=publisher,
                edition_type=edition_type,
                edition_status=edition_status,
                edition_issues_count=edition_issues_count,
                synopsis=synopsis,
                authors=authors,
                issue_covers=issue_covers,
                search_text=new_search_text,
                fetched_at=item.fetched_at,
                enriched_at=datetime.now(timezone.utc).isoformat() if need_detail else item.enriched_at,
                source_page=item.source_page,
                raw_snippet=item.raw_snippet,
            )
        )

        if idx % 10 == 0 or idx == len(todo):
            logger.info("Ediciones procesadas: %d/%d", idx, len(todo))
            cache.upsert_items(updated_items)  # guardado incremental: si se corta, no se pierde
            updated_items = []

    if updated_items:
        cache.upsert_items(updated_items)
    return cache.get_all_items()


def verify_assets(items: list[ComicBaseItem], assets_root: Path, logger: logging.Logger) -> dict[str, int]:
    """Auditoría de imágenes: cada ruta referenciada existe y es una imagen válida."""
    stats = {"editions": len(items), "cover_files": 0, "cover_missing": 0, "issue_files": 0, "issue_missing": 0}
    for item in items:
        for key in ("thumb_path", "medium_path", "large_path"):
            path = getattr(item, key)
            if path and is_valid_image_file(assets_root / path):
                stats["cover_files"] += 1
            else:
                stats["cover_missing"] += 1
                logger.debug("Falta %s de '%s'", key, item.title)
        for ic in item.issue_covers:
            if ic.get("local_path") and is_valid_image_file(assets_root / ic["local_path"]):
                stats["issue_files"] += 1
            else:
                stats["issue_missing"] += 1
                logger.debug("Falta portada del número %s de '%s'", ic.get("issue_number"), item.title)
    referenced = {
        p
        for it in items
        for p in [it.thumb_path, it.medium_path, it.large_path, *[ic.get("local_path") for ic in it.issue_covers]]
        if p
    }
    covers_root = assets_root / COVERS_DIR_NAME
    on_disk = {rel_to_root(f, assets_root) for f in covers_root.rglob("*") if f.is_file() and f.name != ".DS_Store"}
    stats["orphan_files"] = len(on_disk - referenced)
    level = logging.WARNING if (stats["cover_missing"] or stats["issue_missing"]) else logging.INFO
    logger.log(level, "Verificación de imágenes: %s", stats)
    if stats["orphan_files"]:
        logger.warning("Hay %d ficheros en covers/ que ningún registro referencia.", stats["orphan_files"])
    return stats


def export_to_json(items: list[ComicBaseItem], output_path: Path) -> None:
    payload = {
        "phase": "phase_2_enriched_details",
        "total_items": len(items),
        "items": [item.to_dict() for item in items],
    }
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def export_to_csv(items: list[ComicBaseItem], output_path: Path) -> None:
    fieldnames = [
        "id",
        "whakoom_id",
        "collection",
        "issue_number",
        "title",
        "format_edition",
        "format_hint",
        "status",
        "is_single_volume",
        "owned_count",
        "notes",
        "url",
        "cover_url",
        "cover_path",
        "thumb_path",
        "medium_path",
        "large_path",
        "publisher",
        "edition_type",
        "edition_status",
        "edition_issues_count",
        "synopsis",
        "authors",
        "issue_covers",
        "search_text",
        "fetched_at",
        "enriched_at",
        "source_page",
        "raw_snippet",
    ]
    with output_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for item in items:
            writer.writerow(item.to_flat_dict())


def _write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> int:
    n = 0
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            n += 1
    return n


def export_normalized(items: list[ComicBaseItem], export_dir: Path) -> dict[str, int]:
    """Exportación relacional que importa el gestor (apps/desktop).

    Tablas (JSONL, una fila por línea; claves foráneas por `edition_id`):
      editions.jsonl, issues.jsonl, authors.jsonl, manifest.json
    Las rutas de imagen son relativas a `data/`.
    """
    export_dir.mkdir(parents=True, exist_ok=True)
    ordered = sorted(items, key=lambda it: (it.source_page, it.title or ""))

    editions = (
        {
            "id": it.id,
            "whakoom_id": it.whakoom_id,
            "title": it.title,
            "publisher": it.publisher,
            "format": it.format_hint,
            "format_detail": it.format_edition or it.edition_type,
            "edition_status": it.edition_status,
            "is_single_volume": it.is_single_volume,
            "owned_count": it.owned_count,
            "total_issues": it.edition_issues_count,
            "synopsis": it.synopsis,
            "whakoom_url": it.url,
            "cover_thumb": it.thumb_path,
            "cover_medium": it.medium_path,
            "cover_large": it.large_path,
            "cover_source_url": it.cover_url,
            "search_text": it.search_text,
            "scraped_at": it.fetched_at,
            "enriched_at": it.enriched_at,
        }
        for it in ordered
    )
    issues = (
        {
            "edition_id": it.id,
            "comic_id": ic.get("comic_id"),
            "position": pos,
            "issue_number": ic.get("issue_number"),
            "title": ic.get("issue_title"),
            "whakoom_url": ic.get("issue_url"),
            "cover": ic.get("local_path"),
            "cover_source_url": ic.get("cover_url"),
            "owned": True,
        }
        for it in ordered
        for pos, ic in enumerate(it.issue_covers, start=1)
    )
    authors = (
        {"edition_id": it.id, "position": pos, "name": name}
        for it in ordered
        for pos, name in enumerate(it.authors, start=1)
    )
    counts = {
        "editions": _write_jsonl(export_dir / "editions.jsonl", editions),
        "issues": _write_jsonl(export_dir / "issues.jsonl", issues),
        "authors": _write_jsonl(export_dir / "authors.jsonl", authors),
    }
    manifest = {
        "source": "whakoom",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "counts": counts,
        "image_root": "data/ (relative paths such as covers/<edition_id>_medium.jpg; same path under / on the web)",
        "tables": {
            "editions": "una fila por edición/colección del usuario (PK id; whakoom_id único)",
            "issues": "números que posee el usuario por edición (FK edition_id); vacío en tomos únicos",
            "authors": "autores por edición (FK edition_id)",
        },
    }
    (export_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return counts


# ==============================================================================
# ORQUESTACIÓN PRINCIPAL
# ==============================================================================
def build_start_url(username: str, base_url: str | None) -> str:
    if base_url and base_url.strip():
        return base_url.strip()
    clean_user = username.strip().lstrip("@")
    return f"https://www.whakoom.com/{clean_user}/collection"


def run_scraper(
    username: str,
    base_url: str | None,
    data_dir: Path,
    cache_db: Path,
    covers_dir: Path,
    json_out: Path,
    csv_out: Path | None,
    export_dir: Path | None,
    verify: bool,
    download_covers: bool,
    enrich_details: bool,
    details_limit: int | None,
    only_missing_details: bool,
    force_details: bool,
    download_issue_covers: bool,
    min_delay: float,
    max_delay: float,
    max_pages: int | None,
    reset_cache: bool,
    sync_mode: bool,
    logger: logging.Logger,
) -> None:
    start_url = build_start_url(username, base_url)
    cache = IncrementalCache(cache_db, data_dir)
    http = PoliteHttpClient(
        user_agent=USER_AGENTS_POOL[0],
        min_delay=min_delay,
        max_delay=max_delay,
        timeout=REQUEST_TIMEOUT_SECONDS,
        max_retries=MAX_RETRIES,
        logger=logger,
        user_agents=USER_AGENTS_POOL,
    )

    try:
        if reset_cache:
            logger.warning("Limpiando caché SQLite en %s por solicitud del usuario...", cache_db)
            cache.clear()
        elif sync_mode:
            logger.info("Modo --sync activado: re-consultando páginas/bloques para detectar novedades.")
        migrate_covers_to_webp(cache, data_dir, logger)

        page_number = 1
        next_page_token: str | None = None
        mode_token: str | None = "0"
        pending_url: str | None = start_url
        seen_tokens: set[str] = set()
        totals_diff = {"new": 0, "updated": 0, "unchanged": 0}

        while pending_url or (next_page_token and next_page_token not in seen_tokens):
            if max_pages is not None and page_number > max_pages:
                logger.info("Alcanzado límite --max-pages=%d. Deteniendo recorrido.", max_pages)
                break

            resp_next_page: str | None = None

            if page_number == 1 and pending_url:
                cache_key = f"page:1:{pending_url}"
                if not sync_mode and cache.is_page_cached(cache_key):
                    logger.info("Página 1 ya marcada en caché (%s); omitiendo descarga.", pending_url)
                    break
                html, status_code = http.fetch_html(pending_url, method="GET")
                cache.mark_page_fetched(cache_key, pending_url, page_number, status_code)
                soup = BeautifulSoup(html, "html.parser")
                pending_url = None
            else:
                assert next_page_token is not None
                seen_tokens.add(next_page_token)
                cache_key = f"asmx:{username}:{mode_token}:{next_page_token}"
                if not sync_mode and cache.is_page_cached(cache_key):
                    logger.info("Bloque ASMX %s ya en caché; omitiendo petición.", next_page_token)
                    break

                html_fragment, resp_next_page = fetch_next_dynamic_block(
                    http=http,
                    mode=mode_token,
                    next_page=next_page_token,
                    referer_url=start_url,
                )
                if not html_fragment:
                    logger.info("No hay más bloques dinámicos (hdNextPage=%s).", next_page_token)
                    break

                cache.mark_page_fetched(cache_key, PPROFILEPAGE_ENDPOINT, page_number, 200)
                soup = BeautifulSoup(
                    f"<ul class='ct-edition-list'>{html_fragment}</ul>",
                    "html.parser",
                )

            containers = find_item_containers(soup)
            logger.info("Página/bloque %d: detectados %d ítems.", page_number, len(containers))

            parsed_items: list[ComicBaseItem] = []
            for card in containers:
                parsed = parse_item_card(card, start_url, page_number, username)
                if parsed is not None:
                    parsed_items.append(parsed)

            diff_counts = cache.upsert_items(parsed_items)
            totals_diff["new"] += diff_counts["new"]
            totals_diff["updated"] += diff_counts["updated"]
            totals_diff["unchanged"] += diff_counts["unchanged"]
            logger.info(
                "Página/bloque %d procesada (+%d nuevos, ~%d actualizados, =%d sin cambios).",
                page_number,
                diff_counts["new"],
                diff_counts["updated"],
                diff_counts["unchanged"],
            )

            if page_number == 1:
                next_page_val, mode_val = inspect_dynamic_pagination(soup)
                if mode_val:
                    mode_token = mode_val
            else:
                next_page_val = resp_next_page

            if next_page_val and next_page_val not in seen_tokens:
                next_page_token = next_page_val
                page_number += 1
            else:
                next_page_token = None

        all_items = cache.get_all_items()

        if download_covers:
            logger.info("Verificando/descargando variantes (thumb, medium, large) en '%s'...", covers_dir)
            download_item_covers(
                items=all_items,
                covers_dir=covers_dir,
                assets_root=data_dir,
                cache=cache,
                http=http,
                referer_url=start_url,
                logger=logger,
            )
            all_items = cache.get_all_items()

        if enrich_details:
            all_items = enrich_items_details(
                items=all_items,
                username=username,
                covers_dir=covers_dir,
                assets_root=data_dir,
                cache=cache,
                http=http,
                referer_url=start_url,
                limit=details_limit,
                only_missing=only_missing_details,
                force_details=force_details,
                download_issue_covers=download_issue_covers,
                logger=logger,
            )

        fixed = [
            replace(
                it,
                format_hint=hint,
                search_text=build_search_text(
                    it.title, it.collection, hint, it.status, it.publisher, it.edition_type, it.authors, it.synopsis
                ),
            )
            for it in all_items
            if not it.format_hint and (hint := infer_format_hint(it.url, it.title, it.edition_type))
        ]
        if fixed:
            cache.upsert_items(fixed)
            all_items = cache.get_all_items()
            logger.info("format_hint inferido para %d ediciones que no lo tenían.", len(fixed))

        if verify:
            verify_assets(all_items, data_dir, logger)

        json_out.parent.mkdir(parents=True, exist_ok=True)
        export_to_json(all_items, json_out)
        logger.info("Exportados %d ítems a %s", len(all_items), json_out)

        if export_dir is not None:
            counts = export_normalized(all_items, export_dir)
            logger.info("Export relacional en %s: %s", export_dir, counts)

        if csv_out is not None:
            export_to_csv(all_items, csv_out)
            logger.info("Exportados %d ítems a %s", len(all_items), csv_out)

    finally:
        http.close()
        cache.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extractor incremental de comicteca en Whakoom con paginación, portadas, --sync y --enrich-details."
    )
    parser.add_argument("--user", default=DEFAULT_USERNAME, help="Nombre de usuario público en Whakoom.")
    parser.add_argument("--url", default=DEFAULT_BASE_URL, help="URL base explícita de la comicteca.")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DATA_DIR,
        help="Carpeta de salida (JSON, CSV, caché SQLite, covers/, export/). Por defecto <repo>/data.",
    )
    parser.add_argument("--export", action="store_true", help="Genera data/export/*.jsonl normalizados + manifest.json.")
    parser.add_argument("--verify", action="store_true", help="Audita que todas las imágenes referenciadas existan y sean válidas.")
    parser.add_argument(
        "--download-covers",
        action="store_true",
        help="Descarga thumb, medium y large de cada ítem en --covers-dir.",
    )
    parser.add_argument(
        "--enrich-details",
        action="store_true",
        help="Rasca /ediciones/... para extraer editorial, formato, autores, sinopsis y portadas de números.",
    )
    parser.add_argument(
        "--details-limit",
        type=int,
        default=None,
        help="Limita cuántas fichas /ediciones/... se enriquecen en esta ejecución.",
    )
    parser.add_argument(
        "--only-missing-details",
        action="store_true",
        help="Enriquece solo ítems que aún no tienen editorial, sinopsis o autores.",
    )
    parser.add_argument(
        "--force-details",
        action="store_true",
        help="Re-rasca fichas aunque ya estén marcadas en fetched_details.",
    )
    parser.add_argument(
        "--download-issue-covers",
        action="store_true",
        help="Descarga portadas individuales de elementos de la edición en covers/issues/<id>/.",
    )
    parser.add_argument("--csv", action="store_true", help="Exporta también a CSV.")
    parser.add_argument("--min-delay", type=float, default=MIN_DELAY_SECONDS, help="Retardo mínimo (s).")
    parser.add_argument("--max-delay", type=float, default=MAX_DELAY_SECONDS, help="Retardo máximo (s).")
    parser.add_argument("--max-pages", type=int, default=None, help="Límite opcional de páginas/bloques.")
    parser.add_argument("--reset-cache", action="store_true", help="Borra la caché SQLite antes de empezar.")
    parser.add_argument(
        "--sync",
        action="store_true",
        help="Re-consulta páginas/bloques sin borrar caché para detectar novedades o cambios.",
    )
    parser.add_argument("--verbose", action="store_true", help="Muestra logs detallados (DEBUG).")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
    )
    logger = logging.getLogger("whakoom_full")

    if not args.user.strip() and not args.url:
        raise SystemExit("Falta el usuario de Whakoom: define WHAKOOM_USER en .env (raíz del proyecto) o usa --user.")
    if args.min_delay < 0 or args.max_delay < args.min_delay:
        raise ValueError("Configuración de retardos inválida: verifica --min-delay y --max-delay.")

    data_dir = args.data_dir.resolve()
    run_scraper(
        username=args.user,
        base_url=args.url,
        data_dir=data_dir,
        cache_db=data_dir / CACHE_DB_NAME,
        covers_dir=data_dir / COVERS_DIR_NAME,
        json_out=data_dir / OUTPUT_JSON_NAME,
        csv_out=(data_dir / OUTPUT_CSV_NAME) if args.csv else None,
        export_dir=(data_dir / EXPORT_DIR_NAME) if args.export else None,
        verify=args.verify,
        download_covers=args.download_covers,
        enrich_details=args.enrich_details,
        details_limit=args.details_limit,
        only_missing_details=args.only_missing_details,
        force_details=args.force_details,
        download_issue_covers=args.download_issue_covers,
        min_delay=args.min_delay,
        max_delay=args.max_delay,
        max_pages=args.max_pages,
        reset_cache=args.reset_cache,
        sync_mode=args.sync,
        logger=logger,
    )


if __name__ == "__main__":
    main()