//! data/export/*.jsonl -> capa base. Nunca escribe en `override`.
use crate::{assets, db::now, library};
use anyhow::{Context, Result};
use rusqlite::{params, Connection, OptionalExtension};
use serde::{Deserialize, Serialize};
use std::collections::{HashMap, HashSet};
use std::path::Path;

#[derive(Deserialize)]
struct Edition {
    id: String,
    whakoom_id: Option<i64>,
    title: String,
    publisher: Option<String>,
    format: Option<String>,
    format_detail: Option<String>,
    edition_status: Option<String>,
    #[serde(default)]
    is_single_volume: bool,
    owned_count: Option<i64>,
    total_issues: Option<i64>,
    synopsis: Option<String>,
    cover_thumb: Option<String>,
    cover_medium: Option<String>,
    cover_large: Option<String>,
}
#[derive(Deserialize)]
struct Issue {
    edition_id: String,
    comic_id: Option<String>,
    position: i64,
    issue_number: Option<String>,
    title: Option<String>,
    cover: Option<String>,
    owned: Option<bool>,
}
#[derive(Deserialize)]
struct Author {
    edition_id: String,
    position: i64,
    name: String,
}

#[derive(Serialize, Default)]
pub struct Report {
    pub new_collections: usize,
    pub collections: usize,
    pub items: usize,
    pub missing: usize,
    pub conflicts: Vec<String>,
    pub warnings: Vec<String>,
}

fn jsonl<T: for<'de> Deserialize<'de>>(file: &Path) -> Result<Vec<T>> {
    let text = std::fs::read_to_string(file)
        .with_context(|| format!("No se puede leer {}: sincroniza primero", file.display()))?;
    text.lines()
        .filter(|l| !l.trim().is_empty())
        .map(|l| Ok(serde_json::from_str(l)?))
        .collect()
}

struct Covers<'a> {
    conn: &'a Connection,
    data: &'a Path,
    write: bool,
    warnings: Vec<String>,
}
impl Covers<'_> {
    fn load(&mut self, rel: &Option<String>) -> Result<Option<String>> {
        let Some(rel) = rel else { return Ok(None) };
        let safe = rel.starts_with("covers/") && !rel.split('/').any(|p| p == "..");
        match safe.then(|| std::fs::read(self.data.join(rel))) {
            Some(Ok(bytes)) if assets::detect(&bytes).is_some() => {
                Ok(Some(assets::store(self.conn, self.data, &bytes, self.write)?))
            }
            _ => {
                self.warnings.push(format!("Portada no disponible: {rel}"));
                Ok(None)
            }
        }
    }
}

pub fn run(conn: &Connection, data_dir: &Path, dry_run: bool) -> Result<Report> {
    let dir = data_dir.join("export");
    let editions: Vec<Edition> = jsonl(&dir.join("editions.jsonl"))?;
    let issues: Vec<Issue> = jsonl(&dir.join("issues.jsonl"))?;
    let authors: Vec<Author> = jsonl(&dir.join("authors.jsonl"))?;
    let manifest_bytes = std::fs::read(dir.join("manifest.json")).context("Falta manifest.json")?;
    let manifest: serde_json::Value = serde_json::from_slice(&manifest_bytes)?;

    let tx = conn.unchecked_transaction()?;
    let mut report = Report::default();
    let count = |k: &str| manifest["counts"][k].as_u64();
    let existing: usize =
        tx.query_row("SELECT count(*) FROM collection WHERE origin = 'whakoom'", [], |r| r.get(0))?;
    // Solo se marca como desaparecido si la importación parece completa.
    let complete = count("editions") == Some(editions.len() as u64)
        && count("issues") == Some(issues.len() as u64)
        && editions.len() * 10 >= existing * 9;
    if !complete {
        report.warnings.push("Importación incompleta: no se marca nada como desaparecido".into());
    }

    let mut by_edition: HashMap<&str, Vec<(i64, &str)>> = HashMap::new();
    for a in &authors {
        by_edition.entry(&a.edition_id).or_default().push((a.position, &a.name));
    }
    let mut covers = Covers { conn: &tx, data: data_dir, write: !dry_run, warnings: Vec::new() };
    let mut uids: HashMap<&str, String> = HashMap::new();
    let mut seen: HashSet<String> = HashSet::new();

    for e in &editions {
        let Some(wid) = e.whakoom_id else {
            report.warnings.push(format!("Sin whakoom_id, omitida: {}", e.title));
            continue;
        };
        let uid = format!("wk:{wid}");
        uids.insert(&e.id, uid.clone());
        seen.insert(uid.clone());
        let mut names = by_edition.remove(e.id.as_str()).unwrap_or_default();
        names.sort();
        let names: Vec<&str> = names.into_iter().map(|n| n.1).collect();
        let slug: Option<String> = tx
            .query_row("SELECT slug FROM collection WHERE uid = ?", [&uid], |r| r.get(0))
            .optional()?;
        let slug = match slug {
            Some(s) => s,
            None => {
                report.new_collections += 1;
                library::slug(&tx, &e.title, &wid.to_string())?
            }
        };
        tx.execute(
            "INSERT INTO collection (uid, origin, slug, title, publisher, format, format_detail, edition_status,
               is_single_volume, owned_count, total_issues, synopsis, authors, cover_thumb, cover_medium, cover_large)
             VALUES (?1, 'whakoom', ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11, ?12, ?13, ?14, ?15)
             ON CONFLICT(uid) DO UPDATE SET title = ?3, publisher = ?4, format = ?5, format_detail = ?6,
               edition_status = ?7, is_single_volume = ?8, owned_count = ?9, total_issues = ?10, synopsis = ?11,
               authors = ?12, cover_thumb = coalesce(?13, cover_thumb), cover_medium = coalesce(?14, cover_medium),
               cover_large = coalesce(?15, cover_large), missing_since = NULL",
            params![
                uid, slug, e.title, e.publisher, e.format, e.format_detail, e.edition_status, e.is_single_volume,
                e.owned_count, e.total_issues, e.synopsis, serde_json::to_string(&names)?,
                covers.load(&e.cover_thumb)?, covers.load(&e.cover_medium)?, covers.load(&e.cover_large)?
            ],
        )?;
        report.collections += 1;
    }

    let mut with_items: HashSet<String> = HashSet::new();
    for i in &issues {
        let (Some(col), Some(cid)) = (uids.get(i.edition_id.as_str()), &i.comic_id) else {
            report.warnings.push(format!("Número sin comic_id o sin colección: {:?}", i.issue_number));
            continue;
        };
        let uid = format!("wkc:{cid}");
        seen.insert(uid.clone());
        with_items.insert(col.clone());
        tx.execute(
            "INSERT INTO item (uid, collection_uid, origin, number, title, position, cover, owned)
             VALUES (?1, ?2, 'whakoom', ?3, ?4, ?5, ?6, ?7)
             ON CONFLICT(uid) DO UPDATE SET collection_uid = ?2, number = ?3, title = ?4, position = ?5,
               cover = coalesce(?6, cover), owned = ?7, missing_since = NULL",
            params![uid, col, i.issue_number, i.title, i.position, covers.load(&i.cover)?, i.owned.unwrap_or(true)],
        )?;
        report.items += 1;
    }
    report.warnings.append(&mut covers.warnings);

    if complete {
        let gone = |sql: &str| -> Result<Vec<(String, String)>> {
            let mut st = tx.prepare(sql)?;
            let v = st
                .query_map([], |r| Ok((r.get(0)?, r.get(1)?)))?
                .collect::<rusqlite::Result<_>>()?;
            Ok(v)
        };
        for (uid, _) in gone("SELECT uid, uid FROM collection WHERE origin = 'whakoom' AND missing_since IS NULL")? {
            if !seen.contains(&uid) {
                tx.execute("UPDATE collection SET missing_since = ? WHERE uid = ?", params![now(), uid])?;
                report.missing += 1;
            }
        }
        // Colección sin ningún número en esta importación = no consultada: sus ítems no se tocan.
        for (uid, col) in gone("SELECT uid, collection_uid FROM item WHERE origin = 'whakoom' AND missing_since IS NULL")? {
            if with_items.contains(&col) && !seen.contains(&uid) {
                tx.execute("UPDATE item SET missing_since = ? WHERE uid = ?", params![now(), uid])?;
                report.missing += 1;
            }
        }
    }

    // Conflictos: cambió el origen de un campo que está editado a mano (gana la edición).
    let overrides: Vec<(String, String, String, String)> = {
        let mut st = tx.prepare("SELECT entity_uid, field, value, base_value FROM override WHERE base_value IS NOT NULL")?;
        let v = st
            .query_map([], |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?, r.get(3)?)))?
            .collect::<rusqlite::Result<_>>()?;
        v
    };
    for (uid, field, value, base) in overrides {
        let new = library::base_json(&tx, library::table_of(&tx, &uid)?, &field, &uid)?;
        if new != serde_json::from_str::<serde_json::Value>(&base)? && new != serde_json::from_str::<serde_json::Value>(&value)? {
            report.conflicts.push(format!("{uid}: {field}"));
        }
    }

    if dry_run {
        tx.rollback()?;
    } else {
        tx.execute(
            "INSERT INTO import_run (source, sha256, at, report) VALUES ('whakoom', ?, ?, ?)",
            params![assets::sha256_hex(&manifest_bytes), now(), serde_json::to_string(&report)?],
        )?;
        tx.commit()?;
    }
    Ok(report)
}
