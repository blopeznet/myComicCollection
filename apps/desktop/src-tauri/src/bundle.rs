//! Contenido del bundle/ (ver packages/contracts): se escribe en claro o se cifra para la web.
use crate::{assets, db::now};
use anyhow::{bail, Context, Result};
use rusqlite::Connection;
use serde_json::{json, Map, Value};
use std::path::{Path, PathBuf};

pub enum Source {
    Bytes(Vec<u8>),
    File(PathBuf),
}
impl Source {
    pub fn read(&self) -> Result<Vec<u8>> {
        Ok(match self {
            Source::Bytes(b) => b.clone(),
            Source::File(f) => std::fs::read(f).with_context(|| format!("Falta {}", f.display()))?,
        })
    }
}

fn rows(conn: &Connection, sql: &str, uid: Option<&str>) -> Result<Vec<Value>> {
    let mut st = conn.prepare(sql)?;
    let out = st
        .query_map(rusqlite::params_from_iter(uid), |r| r.get::<_, String>(0))?
        .map(|s| Ok(serde_json::from_str(&s?)?))
        .collect();
    out
}

fn add_asset(
    conn: &Connection, data_dir: &Path, hash: &Value, map: &mut Map<String, Value>, files: &mut Vec<(String, Source)>,
) -> Result<()> {
    let Some(hash) = hash.as_str() else { return Ok(()) };
    if map.contains_key(hash) {
        return Ok(());
    }
    let (path, mime, bytes): (String, String, i64) = conn.query_row(
        "SELECT path, mime, bytes FROM asset WHERE hash = ?",
        [hash],
        |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?)),
    )?;
    let logical = format!("assets/{}", path.rsplit('/').next().unwrap_or_default());
    map.insert(hash.into(), json!({ "path": logical, "mime": mime, "bytes": bytes }));
    files.push((logical, Source::File(data_dir.join(path))));
    Ok(())
}

/// Ficheros del bundle: (ruta lógica, contenido). Ocultos, borrados y notas quedan fuera.
pub fn build(conn: &Connection, data_dir: &Path) -> Result<Vec<(String, Source)>> {
    let mut files = Vec::new();
    let mut map = Map::new();
    let mut collections = rows(
        conn,
        "SELECT json_object('uid', uid, 'slug', slug, 'title', title, 'publisher', publisher, 'format', format,
           'format_detail', format_detail, 'edition_status', edition_status,
           'is_single_volume', json(iif(is_single_volume, 'true', 'false')), 'owned_count', owned_count,
           'total_issues', total_issues, 'synopsis', synopsis, 'authors', json(authors), 'tags', json(tags),
           'covers', json_object('thumb', cover_thumb, 'medium', cover_medium, 'large', cover_large))
         FROM v_collection WHERE NOT hidden AND NOT deleted ORDER BY title COLLATE NOCASE",
        None,
    )?;
    for c in &mut collections {
        let uid = c["uid"].as_str().context("uid")?.to_string();
        let items = rows(
            conn,
            "SELECT json_object('uid', uid, 'number', number, 'title', title, 'cover', cover,
               'owned', json(iif(owned, 'true', 'false')))
             FROM v_item WHERE collection_uid = ? AND NOT hidden AND NOT deleted ORDER BY position, uid",
            Some(&uid),
        )?;
        for i in &items {
            add_asset(conn, data_dir, &i["cover"], &mut map, &mut files)?;
        }
        for k in ["thumb", "medium", "large"] {
            add_asset(conn, data_dir, &c["covers"][k], &mut map, &mut files)?;
        }
        let body = serde_json::to_vec(&json!({ "uid": uid, "items": items }))?;
        c["sha256"] = assets::sha256_hex(&body).into();
        let slug = c["slug"].as_str().context("slug")?;
        files.push((format!("collections/{slug}.json"), Source::Bytes(body)));
    }
    let index = json!({ "schema_version": 1, "generated_at": now(), "collections": collections, "assets": map });
    files.push(("index.json".into(), Source::Bytes(serde_json::to_vec(&index)?)));
    Ok(files)
}

/// Sustituye `dest` por `tmp`. Solo borra una carpeta vacía o con el fichero marcador de una salida anterior.
pub fn swap_dir(tmp: &Path, dest: &Path, marker: &str) -> Result<()> {
    if dest.exists() {
        if !dest.join(marker).exists() && std::fs::read_dir(dest)?.next().is_some() {
            bail!("{} tiene otros ficheros: no se sobrescribe", dest.display());
        }
        std::fs::remove_dir_all(dest)?;
    }
    std::fs::rename(tmp, dest)?;
    Ok(())
}

pub fn export(conn: &Connection, data_dir: &Path, dest: &Path) -> Result<usize> {
    let files = build(conn, data_dir)?;
    let tmp = dest.with_extension("tmp");
    let _ = std::fs::remove_dir_all(&tmp);
    for (path, src) in &files {
        let out = tmp.join(path);
        std::fs::create_dir_all(out.parent().context("ruta")?)?;
        std::fs::write(out, src.read()?)?;
    }
    swap_dir(&tmp, dest, "index.json")?;
    verify(dest)?;
    Ok(files.len())
}

/// Comprueba hashes de un bundle en claro.
pub fn verify(dir: &Path) -> Result<()> {
    let index: Value = serde_json::from_slice(&std::fs::read(dir.join("index.json"))?)?;
    let check = |path: &str, hash: &str| -> Result<()> {
        if path.starts_with('/') || path.split('/').any(|p| p == "..") {
            bail!("Ruta no permitida: {path}");
        }
        if assets::sha256_hex(&std::fs::read(dir.join(path))?) != hash {
            bail!("Hash incorrecto: {path}");
        }
        Ok(())
    };
    for c in index["collections"].as_array().context("collections")? {
        let slug = c["slug"].as_str().context("slug")?;
        check(&format!("collections/{slug}.json"), c["sha256"].as_str().context("sha256")?)?;
    }
    for (hash, a) in index["assets"].as_object().context("assets")? {
        check(a["path"].as_str().context("path")?, hash)?;
    }
    Ok(())
}
