//! Lectura (vistas) y edición (siempre sobre `override`).
use crate::db::now;
use anyhow::{bail, Context, Result};
use rusqlite::{params, types::Value as Sql, Connection, OptionalExtension};
use serde_json::{json, Map, Value};

#[derive(Clone, Copy, PartialEq)]
pub enum Kind {
    Text,
    Int,
    Bool,
    List,
    Asset,
}
use Kind::*;

/// (campo, tipo, tiene columna base)
const COLLECTION: &[(&str, Kind, bool)] = &[
    ("title", Text, true), ("publisher", Text, true), ("format", Text, true), ("format_detail", Text, true),
    ("edition_status", Text, true), ("is_single_volume", Bool, true), ("owned_count", Int, true),
    ("total_issues", Int, true), ("synopsis", Text, true), ("authors", List, true), ("cover_thumb", Asset, true),
    ("cover_medium", Asset, true), ("cover_large", Asset, true), ("notes", Text, false), ("tags", List, false),
    ("hidden", Bool, false), ("deleted", Bool, false), ("item_order", List, false),
];
const ITEM: &[(&str, Kind, bool)] = &[
    ("number", Text, true), ("title", Text, true), ("cover", Asset, true), ("owned", Bool, true),
    ("notes", Text, false), ("hidden", Bool, false), ("deleted", Bool, false),
];

pub fn table_of(conn: &Connection, uid: &str) -> Result<&'static str> {
    for t in ["collection", "item"] {
        let found: Option<i64> = conn
            .query_row(&format!("SELECT 1 FROM {t} WHERE uid = ?"), [uid], |r| r.get(0))
            .optional()?;
        if found.is_some() {
            return Ok(t);
        }
    }
    bail!("No existe {uid}")
}

fn spec(table: &str, field: &str) -> Result<(Kind, bool)> {
    let list = if table == "collection" { COLLECTION } else { ITEM };
    list.iter()
        .find(|f| f.0 == field)
        .map(|f| (f.1, f.2))
        .with_context(|| format!("Campo no editable: {field}"))
}

/// Valor de la columna base como JSON, comparable con el de un override.
pub fn base_json(conn: &Connection, table: &str, field: &str, uid: &str) -> Result<Value> {
    let (kind, has_base) = spec(table, field)?;
    if !has_base {
        return Ok(Value::Null);
    }
    let raw: Sql = conn.query_row(&format!("SELECT {field} FROM {table} WHERE uid = ?"), [uid], |r| r.get(0))?;
    Ok(match (kind, raw) {
        (Bool, Sql::Integer(n)) => Value::Bool(n != 0),
        (_, Sql::Integer(n)) => json!(n),
        (List, Sql::Text(s)) => serde_json::from_str(&s)?,
        (_, Sql::Text(s)) => Value::String(s),
        _ => Value::Null,
    })
}

fn check(kind: Kind, field: &str, v: &Value) -> Result<Value> {
    let ok = match (kind, v) {
        (_, Value::Null) => field != "title",
        (Text, Value::String(s)) => s.len() <= 20_000 && (field != "title" || !s.trim().is_empty()),
        (Int, v) => v.as_u64().is_some_and(|n| n <= 100_000),
        (Bool, Value::Bool(_)) => true,
        (List, Value::Array(a)) => a.len() <= 2000 && a.iter().all(Value::is_string),
        (Asset, Value::String(s)) => s.len() == 64 && s.bytes().all(|b| b.is_ascii_hexdigit()),
        _ => false,
    };
    if !ok {
        bail!("Valor no válido para {field}");
    }
    Ok(match v {
        Value::String(s) if kind == Text => match s.trim() {
            "" => Value::Null,
            t => Value::String(t.into()),
        },
        other => other.clone(),
    })
}

/// Guarda cambios. Volver al valor original elimina el override.
pub fn save(conn: &Connection, uid: &str, patch: &Map<String, Value>) -> Result<()> {
    let table = table_of(conn, uid)?;
    let tx = conn.unchecked_transaction()?;
    for (field, value) in patch {
        let (kind, has_base) = spec(table, field)?;
        let value = check(kind, field, value)?;
        let base = base_json(&tx, table, field, uid)?;
        let default = if has_base {
            value == base
        } else {
            value == Value::Null || value == json!(false) || (field != "item_order" && value == json!([]))
        };
        if default {
            tx.execute("DELETE FROM override WHERE entity_uid = ? AND field = ?", params![uid, field])?;
        } else {
            tx.execute(
                "INSERT OR REPLACE INTO override VALUES (?, ?, ?, ?, ?)",
                params![uid, field, value.to_string(), has_base.then(|| base.to_string()), now()],
            )?;
        }
    }
    tx.commit()?;
    Ok(())
}

pub fn reset(conn: &Connection, uid: &str, fields: &[String]) -> Result<()> {
    for f in fields {
        conn.execute("DELETE FROM override WHERE entity_uid = ? AND field = ?", params![uid, f])?;
    }
    Ok(())
}

fn rows(conn: &Connection, sql: &str, p: &[&str]) -> Result<Vec<Value>> {
    let mut st = conn.prepare(sql)?;
    let out = st
        .query_map(rusqlite::params_from_iter(p), |r| r.get::<_, String>(0))?
        .map(|s| Ok(serde_json::from_str(&s?)?))
        .collect();
    out
}

pub fn list(conn: &Connection) -> Result<Vec<Value>> {
    rows(
        conn,
        "SELECT json_object('uid', uid, 'title', title, 'publisher', publisher, 'format', format,
           'owned_count', owned_count, 'total_issues', total_issues, 'cover_thumb', cover_thumb,
           'hidden', hidden, 'deleted', deleted, 'missing_since', missing_since)
         FROM v_collection ORDER BY title COLLATE NOCASE",
        &[],
    )
}

pub fn get(conn: &Connection, uid: &str) -> Result<Value> {
    let mut c = rows(
        conn,
        "SELECT json_object('uid', uid, 'origin', origin, 'slug', slug, 'title', title, 'publisher', publisher,
           'format', format, 'format_detail', format_detail, 'edition_status', edition_status,
           'is_single_volume', is_single_volume, 'owned_count', owned_count, 'total_issues', total_issues,
           'synopsis', synopsis, 'authors', json(authors), 'cover_thumb', cover_thumb, 'cover_medium', cover_medium,
           'cover_large', cover_large, 'notes', notes, 'tags', json(tags), 'hidden', hidden, 'deleted', deleted,
           'missing_since', missing_since)
         FROM v_collection WHERE uid = ?",
        &[uid],
    )?
    .pop()
    .context("Colección no encontrada")?;
    c["items"] = rows(
        conn,
        "SELECT json_object('uid', uid, 'number', number, 'title', title, 'cover', cover, 'owned', owned,
           'notes', notes, 'hidden', hidden, 'deleted', deleted, 'missing_since', missing_since)
         FROM v_item WHERE collection_uid = ? ORDER BY position, uid",
        &[uid],
    )?
    .into();
    c["overridden"] = rows(conn, "SELECT json_quote(field) FROM override WHERE entity_uid = ?", &[uid])?.into();
    Ok(c)
}

pub fn slug(conn: &Connection, title: &str, suffix: &str) -> Result<String> {
    let mut s = String::new();
    for c in deunicode::deunicode(title).to_lowercase().chars() {
        if c.is_ascii_alphanumeric() {
            s.push(c);
        } else if !s.ends_with('-') && !s.is_empty() {
            s.push('-');
        }
    }
    let s: String = s.chars().take(80).collect();
    let s = s.trim_end_matches('-');
    let base = if s.is_empty() { "coleccion" } else { s };
    let taken: i64 = conn.query_row("SELECT count(*) FROM collection WHERE slug = ?", [base], |r| r.get(0))?;
    Ok(if taken == 0 && !s.is_empty() { base.into() } else { format!("{base}-{suffix}") })
}

fn new_id() -> Result<String> {
    let mut b = [0u8; 12];
    getrandom::getrandom(&mut b).map_err(|e| anyhow::anyhow!("{e}"))?;
    Ok(b.iter().map(|x| format!("{x:02x}")).collect())
}

pub fn create_collection(conn: &Connection, title: &str) -> Result<String> {
    let title = title.trim();
    if title.is_empty() {
        bail!("El título es obligatorio");
    }
    let id = new_id()?;
    let uid = format!("man:{id}");
    conn.execute(
        "INSERT INTO collection (uid, origin, slug, title, owned_count) VALUES (?, 'manual', ?, ?, 1)",
        params![uid, slug(conn, title, &id)?, title],
    )?;
    Ok(uid)
}

pub fn create_item(conn: &Connection, collection_uid: &str, number: &str, title: &str) -> Result<String> {
    let uid = format!("man:{}", new_id()?);
    let opt = |s: &str| (!s.trim().is_empty()).then(|| s.trim().to_string());
    conn.execute(
        "INSERT INTO item (uid, collection_uid, origin, number, title, position)
         SELECT ?1, ?2, 'manual', ?3, ?4, coalesce(max(position), 0) + 1 FROM item WHERE collection_uid = ?2",
        params![uid, collection_uid, opt(number), opt(title)],
    )?;
    Ok(uid)
}
