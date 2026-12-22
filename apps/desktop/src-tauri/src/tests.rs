use crate::{assets, bundle, db, import, library, publish};
use rusqlite::Connection;
use serde_json::{json, Value};
use std::path::Path;

fn write_export(data: &Path, title: &str, issues: &[(&str, i64)]) {
    let dir = data.join("export");
    std::fs::create_dir_all(&dir).unwrap();
    std::fs::create_dir_all(data.join("covers")).unwrap();
    let webp = webp::Encoder::from_rgb(&[120u8; 30 * 40 * 3], 30, 40).encode(80.0).to_vec();
    std::fs::write(data.join("covers/a.webp"), webp).unwrap();
    let ed = json!({ "id": "h", "whakoom_id": 7, "title": title, "publisher": "ECC", "owned_count": issues.len(),
        "cover_thumb": "covers/a.webp", "cover_medium": "covers/a.webp", "cover_large": "covers/a.webp" });
    let lines: Vec<String> = issues
        .iter()
        .map(|(id, pos)| json!({ "edition_id": "h", "comic_id": id, "position": pos, "issue_number": id }).to_string())
        .collect();
    std::fs::write(dir.join("editions.jsonl"), ed.to_string()).unwrap();
    std::fs::write(dir.join("issues.jsonl"), lines.join("\n")).unwrap();
    std::fs::write(dir.join("authors.jsonl"), json!({ "edition_id": "h", "position": 1, "name": "Ana" }).to_string()).unwrap();
    std::fs::write(dir.join("manifest.json"), json!({ "counts": { "editions": 1, "issues": issues.len() } }).to_string()).unwrap();
}

fn setup() -> (tempfile::TempDir, Connection) {
    let tmp = tempfile::tempdir().unwrap();
    write_export(tmp.path(), "Batman", &[("a", 1), ("b", 2)]);
    let conn = db::open(tmp.path()).unwrap();
    import::run(&conn, tmp.path(), false).unwrap();
    (tmp, conn)
}

fn patch(v: Value) -> serde_json::Map<String, Value> {
    v.as_object().unwrap().clone()
}

#[test]
fn reimport_keeps_manual_edits_and_reports_conflicts() {
    let (tmp, conn) = setup();
    library::save(&conn, "wk:7", &patch(json!({ "title": "Mi Batman", "item_order": ["wkc:b", "wkc:a"] }))).unwrap();
    write_export(tmp.path(), "Batman 2", &[("b", 2)]);
    let report = import::run(&conn, tmp.path(), false).unwrap();
    assert_eq!(report.conflicts, vec!["wk:7: title"]);
    assert_eq!(report.missing, 1);
    let c = library::get(&conn, "wk:7").unwrap();
    assert_eq!(c["title"], "Mi Batman");
    assert_eq!(c["items"][0]["uid"], "wkc:b");
    assert!(c["items"][1]["missing_since"].is_string());
}

#[test]
fn saving_the_original_value_removes_the_override() {
    let (_tmp, conn) = setup();
    library::save(&conn, "wk:7", &patch(json!({ "title": "x" }))).unwrap();
    library::save(&conn, "wk:7", &patch(json!({ "title": "Batman" }))).unwrap();
    assert_eq!(library::get(&conn, "wk:7").unwrap()["overridden"], json!([]));
    assert!(library::save(&conn, "wk:7", &patch(json!({ "title": "" }))).is_err());
    assert!(library::save(&conn, "wk:7", &patch(json!({ "slug": "x" }))).is_err());
}

#[test]
fn dry_run_writes_nothing() {
    let tmp = tempfile::tempdir().unwrap();
    write_export(tmp.path(), "Batman", &[("a", 1)]);
    let conn = db::open(tmp.path()).unwrap();
    assert_eq!(import::run(&conn, tmp.path(), true).unwrap().new_collections, 1);
    assert!(library::list(&conn).unwrap().is_empty());
    assert!(!assets::dir(tmp.path()).exists());
}

#[test]
fn bundle_excludes_hidden_and_notes() {
    let (tmp, conn) = setup();
    library::save(&conn, "wkc:a", &patch(json!({ "hidden": true }))).unwrap();
    library::save(&conn, "wk:7", &patch(json!({ "notes": "secreto" }))).unwrap();
    let out = tmp.path().join("bundle");
    bundle::export(&conn, tmp.path(), &out).unwrap();
    let index = std::fs::read_to_string(out.join("index.json")).unwrap();
    let items = std::fs::read_to_string(out.join("collections/batman.json")).unwrap();
    assert!(!index.contains("secreto"));
    assert!(items.contains("wkc:b") && !items.contains("wkc:a"));
}

/// El navegador (crypto.js) debe poder abrir lo que cifra Rust.
#[test]
fn web_copy_opens_with_the_js_reference() {
    let (tmp, conn) = setup();
    let dest = tmp.path().join("web");
    assert!(publish::publish(&conn, tmp.path(), &dest).is_err(), "sin usuarios no se copia");
    for weak in ["Aa1!", "sinmayuscula1!", "SINMINUSCULA1!", "SinNumero!!!", "SinEspecial123"] {
        assert!(publish::add_user(&conn, "a@b.es", weak).is_err(), "{weak}");
    }
    publish::add_user(&conn, "Ana@B.es", "Clave-de-prueba1").unwrap();
    publish::publish(&conn, tmp.path(), &dest).unwrap();
    let script = r#"
      const [dir, mod] = process.argv.slice(1);
      const fs = await import("node:fs");
      const { unlock, open, fileName } = await import(mod);
      const keys = await unlock(JSON.parse(fs.readFileSync(dir + "/vault.json")), "ana@b.es", "Clave-de-prueba1");
      const read = async (p) => open(keys, p, fs.readFileSync(dir + "/data/" + await fileName(keys, p)));
      const index = JSON.parse(new TextDecoder().decode(await read("index.json")));
      await read("collections/batman.json");
      for (const a of Object.values(index.assets)) await read(a.path);
      console.log(index.collections[0].title);
    "#;
    let module = concat!(env!("CARGO_MANIFEST_DIR"), "/../../../packages/contracts/src/crypto.js");
    let out = std::process::Command::new("node")
        .args(["--input-type=module", "-e", script, dest.to_str().unwrap(), module])
        .output()
        .expect("node");
    assert_eq!(String::from_utf8_lossy(&out.stdout).trim(), "Batman", "{}", String::from_utf8_lossy(&out.stderr));
}

/// Importa los datos reales (solo lectura) en una BD temporal: MC_REAL_DATA=<raíz> cargo test real -- --ignored
#[test]
#[ignore]
fn real_data() {
    let real = std::path::PathBuf::from(std::env::var("MC_REAL_DATA").unwrap()).join("data");
    let tmp = tempfile::tempdir().unwrap();
    for d in ["export", "covers"] {
        std::os::unix::fs::symlink(real.join(d), tmp.path().join(d)).unwrap();
    }
    let conn = db::open(tmp.path()).unwrap();
    let r = import::run(&conn, tmp.path(), false).unwrap();
    println!("{} colecciones, {} ítems, {} avisos {:?}", r.collections, r.items, r.warnings.len(), r.warnings.first());
    if let Ok(out) = std::env::var("MC_WEB_OUT") {
        publish::add_user(&conn, "prueba@example.com", "Clave-de-prueba1").unwrap();
        publish::publish(&conn, tmp.path(), std::path::Path::new(&out)).unwrap();
    }
    println!("bundle: {} ficheros", bundle::export(&conn, tmp.path(), &tmp.path().join("bundle")).unwrap());
}
