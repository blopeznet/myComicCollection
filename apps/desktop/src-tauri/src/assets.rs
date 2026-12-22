//! Portadas: data/library/assets/<sha256>.<ext> (copia propia: el scraper puede mover o borrar las suyas).
use anyhow::{bail, Context, Result};
use rusqlite::{params, Connection};
use sha2::{Digest, Sha256};
use std::path::{Path, PathBuf};

pub const MAX_UPLOAD: usize = 8 * 1024 * 1024;

pub fn dir(data_dir: &Path) -> PathBuf {
    data_dir.join("library/assets")
}

pub fn sha256_hex(bytes: &[u8]) -> String {
    Sha256::digest(bytes).iter().map(|b| format!("{b:02x}")).collect()
}

pub fn detect(bytes: &[u8]) -> Option<(&'static str, &'static str)> {
    if bytes.starts_with(&[0xff, 0xd8, 0xff]) {
        Some(("image/jpeg", "jpg"))
    } else if bytes.starts_with(b"\x89PNG\r\n\x1a\n") {
        Some(("image/png", "png"))
    } else if bytes.len() > 12 && &bytes[..4] == b"RIFF" && &bytes[8..12] == b"WEBP" {
        Some(("image/webp", "webp"))
    } else {
        None
    }
}

/// Registra la imagen y devuelve su hash. Con `write = false` (simulación) no copia el fichero.
pub fn store(conn: &Connection, data_dir: &Path, bytes: &[u8], write: bool) -> Result<String> {
    let (mime, ext) = detect(bytes).context("No es una imagen JPEG, PNG o WebP")?;
    let hash = sha256_hex(bytes);
    let rel = format!("library/assets/{hash}.{ext}");
    let file = data_dir.join(&rel);
    if write && !file.exists() {
        std::fs::create_dir_all(dir(data_dir))?;
        let tmp = file.with_extension("part");
        std::fs::write(&tmp, bytes)?;
        std::fs::rename(&tmp, &file)?;
    }
    conn.execute(
        "INSERT OR IGNORE INTO asset (hash, path, mime, bytes) VALUES (?, ?, ?, ?)",
        params![hash, rel, mime, bytes.len() as i64],
    )?;
    Ok(hash)
}

/// Redimensiona (lado máximo) y convierte a WebP una imagen subida a mano.
pub fn to_webp(bytes: &[u8], max_side: u32) -> Result<Vec<u8>> {
    if bytes.len() > MAX_UPLOAD {
        bail!("Imagen demasiado grande (máx. 8 MB)");
    }
    let mut img = image::load_from_memory(bytes).context("No se pudo leer la imagen")?;
    if img.width().max(img.height()) > max_side {
        img = img.resize(max_side, max_side, image::imageops::FilterType::Lanczos3);
    }
    let rgb = img.to_rgb8();
    Ok(webp::Encoder::from_rgb(&rgb, rgb.width(), rgb.height()).encode(80.0).to_vec())
}
