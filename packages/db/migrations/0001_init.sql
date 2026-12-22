-- Esquema de la app de gestión. Biblioteca > colecciones (una edición: tomo único o varias grapas) > ítems.
-- La importación solo escribe collection/item/asset. Las ediciones manuales van SIEMPRE a override
-- (única excepción: filas creadas a mano, origin = 'manual', que la importación nunca toca).
-- La app lee de las vistas v_collection y v_item.

CREATE TABLE asset (
  hash   TEXT PRIMARY KEY CHECK (length(hash) = 64),   -- sha256 del fichero
  path   TEXT NOT NULL,
  mime   TEXT NOT NULL CHECK (mime IN ('image/jpeg','image/png','image/webp')),
  bytes  INTEGER NOT NULL,
  width  INTEGER,
  height INTEGER
);

CREATE TABLE collection (
  uid              TEXT PRIMARY KEY CHECK (uid GLOB 'wk:?*' OR uid GLOB 'man:?*'),
  origin           TEXT NOT NULL CHECK (origin IN ('whakoom','manual')),
  slug             TEXT NOT NULL UNIQUE,               -- se fija al crear; renombrar no lo cambia
  title            TEXT NOT NULL,
  publisher        TEXT,
  format           TEXT,
  format_detail    TEXT,
  edition_status   TEXT,
  is_single_volume INTEGER NOT NULL DEFAULT 0 CHECK (is_single_volume IN (0,1)),
  owned_count      INTEGER,
  total_issues     INTEGER,
  synopsis         TEXT,
  authors          TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(authors)),
  cover_thumb      TEXT REFERENCES asset(hash),
  cover_medium     TEXT REFERENCES asset(hash),
  cover_large      TEXT REFERENCES asset(hash),
  missing_since    TEXT                                -- ya no viene en la importación (no se borra)
);

CREATE TABLE item (
  uid            TEXT PRIMARY KEY CHECK (uid GLOB 'wkc:?*' OR uid GLOB 'man:?*'),
  collection_uid TEXT NOT NULL REFERENCES collection(uid) ON DELETE CASCADE,
  origin         TEXT NOT NULL CHECK (origin IN ('whakoom','manual')),
  number         TEXT,
  title          TEXT,
  position       INTEGER NOT NULL,
  cover          TEXT REFERENCES asset(hash),
  owned          INTEGER NOT NULL DEFAULT 1 CHECK (owned IN (0,1)),
  missing_since  TEXT
);
CREATE INDEX idx_item_collection ON item(collection_uid);

-- Un campo editado a mano. value es JSON ('null' = vaciado a propósito).
-- Campos sin columna base: notes, tags, hidden, deleted, item_order (solo colecciones).
CREATE TABLE override (
  entity_uid TEXT NOT NULL,
  field      TEXT NOT NULL,
  value      TEXT NOT NULL CHECK (json_valid(value)),
  base_value TEXT CHECK (base_value IS NULL OR json_valid(base_value)), -- base al editar: detecta conflictos
  updated_at TEXT NOT NULL,
  PRIMARY KEY (entity_uid, field)
);

CREATE TABLE import_run (
  id     INTEGER PRIMARY KEY,
  source TEXT NOT NULL,
  sha256 TEXT NOT NULL,
  at     TEXT NOT NULL,
  report TEXT NOT NULL CHECK (json_valid(report))
);

CREATE VIEW v_collection AS
WITH o AS (SELECT entity_uid, json_group_object(field, json(value)) AS j FROM override GROUP BY entity_uid)
SELECT c.uid, c.origin, c.slug,
  iif(json_type(o.j,'$.title')            IS NULL, c.title,            o.j ->> '$.title')            AS title,
  iif(json_type(o.j,'$.publisher')        IS NULL, c.publisher,        o.j ->> '$.publisher')        AS publisher,
  iif(json_type(o.j,'$.format')           IS NULL, c.format,           o.j ->> '$.format')           AS format,
  iif(json_type(o.j,'$.format_detail')    IS NULL, c.format_detail,    o.j ->> '$.format_detail')    AS format_detail,
  iif(json_type(o.j,'$.edition_status')   IS NULL, c.edition_status,   o.j ->> '$.edition_status')   AS edition_status,
  iif(json_type(o.j,'$.is_single_volume') IS NULL, c.is_single_volume, o.j ->> '$.is_single_volume') AS is_single_volume,
  iif(json_type(o.j,'$.owned_count')      IS NULL, c.owned_count,      o.j ->> '$.owned_count')      AS owned_count,
  iif(json_type(o.j,'$.total_issues')     IS NULL, c.total_issues,     o.j ->> '$.total_issues')     AS total_issues,
  iif(json_type(o.j,'$.synopsis')         IS NULL, c.synopsis,         o.j ->> '$.synopsis')         AS synopsis,
  iif(json_type(o.j,'$.authors')          IS NULL, c.authors,          o.j ->> '$.authors')          AS authors,
  iif(json_type(o.j,'$.cover_thumb')      IS NULL, c.cover_thumb,      o.j ->> '$.cover_thumb')      AS cover_thumb,
  iif(json_type(o.j,'$.cover_medium')     IS NULL, c.cover_medium,     o.j ->> '$.cover_medium')     AS cover_medium,
  iif(json_type(o.j,'$.cover_large')      IS NULL, c.cover_large,      o.j ->> '$.cover_large')      AS cover_large,
  o.j ->> '$.notes'                 AS notes,
  coalesce(o.j ->> '$.tags', '[]')  AS tags,
  coalesce(o.j ->> '$.hidden', 0)   AS hidden,
  coalesce(o.j ->> '$.deleted', 0)  AS deleted,
  c.missing_since
FROM collection c LEFT JOIN o ON o.entity_uid = c.uid;

-- position: orden manual (item_order de la colección); los ítems nuevos van al final en orden de origen.
CREATE VIEW v_item AS
WITH o AS (SELECT entity_uid, json_group_object(field, json(value)) AS j FROM override GROUP BY entity_uid),
     ord AS (SELECT v.entity_uid AS collection_uid, e.value AS item_uid, e.key AS idx
             FROM override v, json_each(v.value) e WHERE v.field = 'item_order')
SELECT i.uid, i.collection_uid, i.origin,
  iif(json_type(o.j,'$.number') IS NULL, i.number, o.j ->> '$.number') AS number,
  iif(json_type(o.j,'$.title')  IS NULL, i.title,  o.j ->> '$.title')  AS title,
  iif(json_type(o.j,'$.cover')  IS NULL, i.cover,  o.j ->> '$.cover')  AS cover,
  iif(json_type(o.j,'$.owned')  IS NULL, i.owned,  o.j ->> '$.owned')  AS owned,
  coalesce(ord.idx, 1000000 + i.position) AS position,
  o.j ->> '$.notes'                AS notes,
  coalesce(o.j ->> '$.hidden', 0)  AS hidden,
  coalesce(o.j ->> '$.deleted', 0) AS deleted,
  i.missing_since
FROM item i
LEFT JOIN o ON o.entity_uid = i.uid
LEFT JOIN ord ON ord.collection_uid = i.collection_uid AND ord.item_uid = i.uid;
