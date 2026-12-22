// Formato del sitio cifrado (referencia; la app de gestión en Rust produce lo mismo). Solo WebCrypto:
// funciona en el navegador (HTTPS o localhost) y en Node.
//   clave de datos (DEK) = 64 B aleatorios: 32 AES-GCM + 32 HMAC
//   por usuario: KEK = PBKDF2-SHA256(email en minúsculas + "\n" + contraseña, salt); users[] guarda la DEK
//                cifrada con cada KEK (AAD = "dek"). No aparecen los emails.
//   fichero = IV (12 B) || AES-256-GCM(contenido, AAD = ruta lógica en el bundle)
//   nombre = "index.bin" para index.json; el resto HMAC(ruta lógica), así no delata el contenido.
const enc = new TextEncoder();
export const ITERATIONS = 600_000;
export const MIN_PASSWORD = 10; // los ficheros son públicos: se puede probar contraseñas sin límite

const toB64 = (bytes) => btoa(String.fromCharCode(...bytes));
const fromB64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const random = (n) => crypto.getRandomValues(new Uint8Array(n));
const aesKey = (raw) => crypto.subtle.importKey("raw", raw, "AES-GCM", false, ["encrypt", "decrypt"]);

async function kek(kdf, email, password) {
  const material = await crypto.subtle.importKey("raw", enc.encode(`${email.trim().toLowerCase()}\n${password}`), "PBKDF2", false, ["deriveBits"]);
  const { hash, iterations, salt } = kdf;
  return aesKey(await crypto.subtle.deriveBits({ name: "PBKDF2", hash, iterations, salt: fromB64(salt) }, material, 256));
}

async function dataKeys(dek) {
  return {
    aes: await aesKey(dek.slice(0, 32)),
    mac: await crypto.subtle.importKey("raw", dek.slice(32), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]),
  };
}

/** Crea el vault para una lista de {email, password}. Devuelve también las claves de datos. */
export async function createVault(users, iterations = ITERATIONS) {
  const kdf = { name: "PBKDF2", hash: "SHA-256", iterations, salt: toB64(random(16)) };
  const dek = random(64);
  const wrapped = [];
  for (const { email, password } of users) {
    wrapped.push(toB64(await seal({ aes: await kek(kdf, email, password) }, "dek", dek)));
  }
  return { vault: { version: 1, kdf, users: wrapped }, keys: await dataKeys(dek) };
}

/** Claves de datos si email+contraseña abren alguna entrada; lanza si no. */
export async function unlock(vault, email, password) {
  if (vault.version !== 1 || vault.kdf.name !== "PBKDF2") throw new Error("Formato no soportado");
  const aes = await kek(vault.kdf, email, password);
  for (const entry of vault.users) {
    try {
      return await dataKeys(await open({ aes }, "dek", fromB64(entry)));
    } catch {
      /* de otro usuario */
    }
  }
  throw new Error("Email o contraseña incorrectos");
}

export async function fileName(keys, path) {
  if (path === "index.json") return "index.bin";
  const sig = new Uint8Array(await crypto.subtle.sign("HMAC", keys.mac, enc.encode(path)));
  return `${[...sig.slice(0, 16)].map((b) => b.toString(16).padStart(2, "0")).join("")}.bin`;
}

export async function seal(keys, path, bytes) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const data = await crypto.subtle.encrypt({ name: "AES-GCM", iv, additionalData: enc.encode(path) }, keys.aes, bytes);
  const out = new Uint8Array(12 + data.byteLength);
  out.set(iv);
  out.set(new Uint8Array(data), 12);
  return out;
}

/** Lanza si la clave es incorrecta, el fichero está alterado o corresponde a otra ruta. */
export async function open(keys, path, blob) {
  const iv = blob.subarray(0, 12);
  return new Uint8Array(await crypto.subtle.decrypt({ name: "AES-GCM", iv, additionalData: enc.encode(path) }, keys.aes, blob.subarray(12)));
}
