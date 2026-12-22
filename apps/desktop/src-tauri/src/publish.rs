//! Usuarios del kiosko y copia cifrada a la web (formato: packages/contracts/src/crypto.js).
use crate::{bundle, db};
use aes_gcm::{aead::{Aead, KeyInit, Payload}, Aes256Gcm, Nonce};
use anyhow::{anyhow, bail, Context, Result};
use base64::{engine::general_purpose::STANDARD as B64, Engine};
use hmac::{Hmac, Mac};
use rusqlite::{params, Connection};
use serde_json::json;
use sha2::Sha256;
use std::path::Path;

pub const ITERATIONS: u32 = 600_000;
pub const MIN_PASSWORD: usize = 10;

fn random<const N: usize>() -> Result<[u8; N]> {
    let mut b = [0u8; N];
    getrandom::getrandom(&mut b).map_err(|e| anyhow!("{e}"))?;
    Ok(b)
}

fn salt(conn: &Connection) -> Result<Vec<u8>> {
    if let Some(s) = db::setting(conn, "salt")? {
        return Ok(s);
    }
    let s = random::<16>()?.to_vec();
    db::set_setting(conn, "salt", &s)?;
    Ok(s)
}

/// Clave de datos nueva tras cambiar usuarios: quien ya no está no abre lo que se copie después.
fn rotate(conn: &Connection) -> Result<()> {
    conn.execute("DELETE FROM setting WHERE key = 'dek'", [])?;
    Ok(())
}

pub fn users(conn: &Connection) -> Result<Vec<String>> {
    let mut st = conn.prepare("SELECT email FROM kiosk_user ORDER BY email")?;
    let v = st.query_map([], |r| r.get(0))?.collect::<rusqlite::Result<_>>()?;
    Ok(v)
}

/// Los ficheros publicados permiten probar contraseñas sin límite: longitud y los cuatro tipos.
fn check_password(p: &str) -> Result<()> {
    let ok = p.chars().count() >= MIN_PASSWORD
        && p.chars().any(char::is_uppercase)
        && p.chars().any(char::is_lowercase)
        && p.chars().any(|c| c.is_ascii_digit())
        && p.chars().any(|c| !c.is_alphanumeric() && !c.is_whitespace());
    if !ok {
        bail!("La contraseña necesita {MIN_PASSWORD} caracteres o más, con mayúscula, minúscula, número y carácter especial");
    }
    Ok(())
}

pub fn add_user(conn: &Connection, email: &str, password: &str) -> Result<()> {
    let email = email.trim().to_lowercase();
    if !email.contains('@') {
        bail!("Email no válido");
    }
    check_password(password)?;
    let mut kek = [0u8; 32];
    pbkdf2::pbkdf2_hmac::<Sha256>(format!("{email}\n{password}").as_bytes(), &salt(conn)?, ITERATIONS, &mut kek);
    let replaced: bool = conn.query_row(
        "SELECT count(*) > 0 FROM kiosk_user WHERE email = ?", [&email], |r| r.get(0))?;
    conn.execute(
        "INSERT OR REPLACE INTO kiosk_user VALUES (?, ?, ?)",
        params![email, kek.to_vec(), db::now()],
    )?;
    if replaced {
        rotate(conn)?;
    }
    Ok(())
}

pub fn remove_user(conn: &Connection, email: &str) -> Result<()> {
    conn.execute("DELETE FROM kiosk_user WHERE email = ?", [email])?;
    rotate(conn)
}

fn seal(key: &[u8], path: &str, data: &[u8]) -> Result<Vec<u8>> {
    let cipher = Aes256Gcm::new_from_slice(key).map_err(|e| anyhow!("{e}"))?;
    let iv = random::<12>()?;
    let ct = cipher
        .encrypt(Nonce::from_slice(&iv), Payload { msg: data, aad: path.as_bytes() })
        .map_err(|_| anyhow!("Fallo al cifrar"))?;
    Ok([iv.to_vec(), ct].concat())
}

fn file_name(mac_key: &[u8], path: &str) -> Result<String> {
    if path == "index.json" {
        return Ok("index.bin".into());
    }
    let mut mac = <Hmac<Sha256> as Mac>::new_from_slice(mac_key).map_err(|e| anyhow!("{e}"))?;
    mac.update(path.as_bytes());
    let hex: String = mac.finalize().into_bytes()[..16].iter().map(|b| format!("{b:02x}")).collect();
    Ok(format!("{hex}.bin"))
}

/// Escribe <dest>/vault.json y <dest>/data/*.bin. Devuelve el número de ficheros.
pub fn publish(conn: &Connection, data_dir: &Path, dest: &Path) -> Result<usize> {
    let keks: Vec<Vec<u8>> = {
        let mut st = conn.prepare("SELECT kek FROM kiosk_user ORDER BY random()")?;
        let v = st.query_map([], |r| r.get(0))?.collect::<rusqlite::Result<_>>()?;
        v
    };
    if keks.is_empty() {
        bail!("Añade al menos un usuario antes de copiar a la web");
    }
    let dek = match db::setting(conn, "dek")? {
        Some(d) => d,
        None => {
            let d = random::<64>()?.to_vec();
            db::set_setting(conn, "dek", &d)?;
            d
        }
    };
    let (aes, mac) = dek.split_at(32);
    let wrapped = keks
        .iter()
        .map(|k| Ok(B64.encode(seal(k, "dek", &dek)?)))
        .collect::<Result<Vec<_>>>()?;
    let vault = json!({
        "version": 1,
        "kdf": { "name": "PBKDF2", "hash": "SHA-256", "iterations": ITERATIONS, "salt": B64.encode(salt(conn)?) },
        "users": wrapped,
    });

    let files = bundle::build(conn, data_dir)?;
    let tmp = dest.with_extension("tmp");
    let _ = std::fs::remove_dir_all(&tmp);
    std::fs::create_dir_all(tmp.join("data"))?;
    for (path, src) in &files {
        let name = file_name(mac, path)?;
        let old = dest.join("data").join(&name);
        let out = tmp.join("data").join(&name);
        // Las portadas ya cifradas con esta clave no cambian: se reutilizan.
        if path.starts_with("assets/") && old.exists() {
            std::fs::copy(old, out)?;
        } else {
            std::fs::write(out, seal(aes, path, &src.read()?)?)?;
        }
    }
    std::fs::write(tmp.join("vault.json"), serde_json::to_vec(&vault)?)?;
    std::fs::create_dir_all(dest.parent().context("ruta")?)?;
    bundle::swap_dir(&tmp, dest, "vault.json")?;
    Ok(files.len())
}
