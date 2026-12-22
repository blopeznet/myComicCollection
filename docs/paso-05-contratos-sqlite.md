# Contratos, SQLite y web cifrada

App de gestión local (Tauri) + visor estático de solo lectura. No hay servidor.

- `packages/db/migrations/`: esquema SQLite (las aplica el core Rust).
- `packages/contracts/`: tipos, JSON Schema y formato de cifrado. Escritos a mano por ahora.

## Flujo
`data/export/` -> `import_whakoom` -> SQLite -> `export_bundle` (en claro, solo local) -> `copy_to_web` (cifrado) -> despliegue de la web.

## Importación
| Origen | Destino |
|---|---|
| `editions.jsonl` `whakoom_id` | `collection.uid` = `wk:<id>` (no usar `id`: cambia si cambia el título) |
| `issues.jsonl` `comic_id` | `item.uid` = `wkc:<id>` (no usar la posición: se desplaza) |
| `issue_number`, `position` | `item.number`, `item.position` |
| `authors.jsonl` | `collection.authors` (array en orden) |
| `format`, `cover_*`, `cover` | mismo nombre; las imágenes pasan a `asset` por sha256 |

- `slug`: título sin acentos en minúsculas; si ya existe, se añade `-<whakoom_id>`. No cambia al renombrar.
- Todo en una transacción. Solo se escriben `collection`, `item` y `asset`; `override` no se toca.
- Base nueva distinta de `base_value` y de `value`: conflicto en el informe; gana el override.
- Lo que desaparece: `missing_since`, solo si los totales de `manifest.json` cuadran.

## Exportación
`bundle/index.json`, `bundle/collections/<slug>.json`, `bundle/assets/<sha256>.<ext>` (solo las referenciadas).
Valores efectivos. Fuera: ocultos, borrados, notas y URLs de origen. Carpeta temporal y renombrado final.
`bundle/` va en claro: nunca se sube a ningún sitio.

## Sitio publicado
`vault.json` (salt y la clave de datos cifrada para cada usuario, sin emails), `data/*.bin` (cifrado, ver `packages/contracts/src/crypto.js`) y la web.

- Copia en `apps/kiosk/public/library/`; se despliega junto con la web (`./run.sh publish`). El gestor no publica nada.
- Usuarios en el gestor (`kiosk_user`): solo email y clave derivada. Contraseña de 10 o más con mayúscula, minúscula, número y especial:
  cualquiera puede descargar los ficheros y probar contraseñas sin límite.
- Quitar un usuario o cambiar una contraseña genera una clave de datos nueva: hay que copiar y desplegar.
- Si la carpeta se sube a un repositorio, el historial conserva copias antiguas que un usuario dado de baja
  todavía puede abrir.
- Nada protege copias ya descargadas.
- Cifrar no da derechos sobre las portadas: compartir la contraseña es compartirlas.
- El kiosko pide email y contraseña antes de mostrar nada; las claves solo viven en memoria.
