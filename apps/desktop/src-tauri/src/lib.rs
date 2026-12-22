mod assets;
mod bundle;
mod db;
mod import;
mod library;
mod publish;
#[cfg(test)]
mod tests;

use rusqlite::Connection;
use serde_json::{Map, Value};
use std::io::{BufRead, BufReader, Read};
use std::path::PathBuf;
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
use tauri::{Emitter, Manager, State};

/// La app se ejecuta desde el código descargado: la raíz es la del repositorio.
struct App {
    root: PathBuf,
    db: Mutex<Connection>,
    syncing: AtomicBool,
}
impl App {
    fn data(&self) -> PathBuf {
        self.root.join("data")
    }
    fn with<T>(&self, f: impl FnOnce(&Connection) -> anyhow::Result<T>) -> Result<T, String> {
        let conn = self.db.lock().map_err(|e| e.to_string())?;
        f(&conn).map_err(|e| format!("{e:#}"))
    }
}
type R<T> = Result<T, String>;

#[tauri::command(async)]
fn list_collections(app: State<App>) -> R<Vec<Value>> {
    app.with(library::list)
}
#[tauri::command(async)]
fn get_collection(app: State<App>, uid: String) -> R<Value> {
    app.with(|c| library::get(c, &uid))
}
#[tauri::command(async)]
fn save_entity(app: State<App>, uid: String, patch: Map<String, Value>) -> R<()> {
    app.with(|c| library::save(c, &uid, &patch))
}
#[tauri::command(async)]
fn reset_fields(app: State<App>, uid: String, fields: Vec<String>) -> R<()> {
    app.with(|c| library::reset(c, &uid, &fields))
}
#[tauri::command(async)]
fn create_collection(app: State<App>, title: String) -> R<String> {
    app.with(|c| library::create_collection(c, &title))
}
#[tauri::command(async)]
fn create_item(app: State<App>, collection_uid: String, number: String, title: String) -> R<String> {
    app.with(|c| library::create_item(c, &collection_uid, &number, &title))
}

#[tauri::command(async)]
fn set_cover(app: State<App>, uid: String, bytes: Vec<u8>) -> R<()> {
    let data = app.data();
    app.with(|c| {
        let mut patch = Map::new();
        let sizes: &[(&str, u32)] = if library::table_of(c, &uid)? == "item" {
            &[("cover", 400)]
        } else {
            &[("cover_thumb", 200), ("cover_medium", 400), ("cover_large", 800)]
        };
        for (field, side) in sizes {
            let webp = assets::to_webp(&bytes, *side)?;
            patch.insert((*field).into(), assets::store(c, &data, &webp, true)?.into());
        }
        library::save(c, &uid, &patch)
    })
}

#[tauri::command(async)]
fn import_whakoom(app: State<App>, dry_run: bool) -> R<import::Report> {
    let data = app.data();
    app.with(|c| import::run(c, &data, dry_run))
}

#[tauri::command(async)]
fn list_users(app: State<App>) -> R<Vec<String>> {
    app.with(publish::users)
}
#[tauri::command(async)]
fn add_user(app: State<App>, email: String, password: String) -> R<()> {
    app.with(|c| publish::add_user(c, &email, &password))
}
#[tauri::command(async)]
fn remove_user(app: State<App>, email: String) -> R<()> {
    app.with(|c| publish::remove_user(c, &email))
}

/// Copia cifrada en apps/kiosk/public/library: viaja con el código de la web al desplegarla.
#[tauri::command(async)]
fn copy_to_web(app: State<App>) -> R<String> {
    let data = app.data();
    let dest = app.root.join("apps/kiosk/public/library");
    let n = app.with(|c| publish::publish(c, &data, &dest))?;
    Ok(format!("{n} ficheros cifrados en {}", dest.display()))
}

#[tauri::command(async)]
fn export_bundle(app: State<App>) -> R<String> {
    let data = app.data();
    let dest = app.root.join("bundle");
    let n = app.with(|c| bundle::export(c, &data, &dest))?;
    Ok(format!("{n} ficheros en claro en {}", dest.display()))
}

/// Lanza `./run.sh sync` (scraper de Python) y emite su salida como eventos "sync-log".
#[tauri::command(async)]
fn sync_whakoom(handle: tauri::AppHandle, app: State<App>) -> R<()> {
    if app.syncing.swap(true, Ordering::SeqCst) {
        return Err("Ya hay una sincronización en marcha".into());
    }
    let run = || -> R<()> {
        let mut child = Command::new("bash")
            .args(["-c", "exec ./run.sh sync 2>&1"])
            .current_dir(&app.root)
            .stdout(Stdio::piped())
            .spawn()
            .map_err(|e| format!("No se pudo lanzar run.sh: {e}"))?;
        if let Some(out) = child.stdout.take() {
            emit_lines(&handle, out);
        }
        let status = child.wait().map_err(|e| e.to_string())?;
        status.success().then_some(()).ok_or_else(|| format!("El scraper terminó con error ({status})"))
    };
    let result = run();
    app.syncing.store(false, Ordering::SeqCst);
    result
}

fn emit_lines(handle: &tauri::AppHandle, out: impl Read) {
    for line in BufReader::new(out).split(b'\n').map_while(Result::ok) {
        let _ = handle.emit("sync-log", String::from_utf8_lossy(&line).into_owned());
    }
}

pub fn run() {
    let root = std::env::var_os("MYCOLLECTION_ROOT")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from(concat!(env!("CARGO_MANIFEST_DIR"), "/../../..")));
    let covers = assets::dir(&root.join("data"));
    tauri::Builder::default()
        .register_uri_scheme_protocol("cover", move |_ctx, request| {
            // cover://localhost/<sha256>: sirve solo ficheros de la carpeta de portadas.
            let hash = request.uri().path().trim_start_matches('/');
            let valid = hash.len() == 64 && hash.bytes().all(|b| b.is_ascii_hexdigit());
            let found = valid
                .then(|| ["webp", "jpg", "png"].iter().find_map(|e| std::fs::read(covers.join(format!("{hash}.{e}"))).ok()))
                .flatten();
            let mut response = tauri::http::Response::builder();
            let body = match found {
                Some(bytes) => {
                    response = response.header("Content-Type", assets::detect(&bytes).map_or("image/jpeg", |m| m.0));
                    bytes
                }
                None => {
                    response = response.status(404);
                    Vec::new()
                }
            };
            response.body(body).expect("respuesta")
        })
        .setup(move |app| {
            let db = Mutex::new(db::open(&root.join("data"))?);
            app.manage(App { root, db, syncing: AtomicBool::new(false) });
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            list_collections, get_collection, save_entity, reset_fields, create_collection, create_item, set_cover,
            import_whakoom, list_users, add_user, remove_user, copy_to_web, export_bundle, sync_whakoom
        ])
        .run(tauri::generate_context!())
        .expect("error al arrancar la app");
}
