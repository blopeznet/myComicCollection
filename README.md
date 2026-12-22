# Mi Comicteca

> Proyecto personal sin ánimo de lucro, hecho por interés en la programación. Sin relación con Whakoom ni con ninguna editorial.

**Live demo: <https://blopeznet.github.io/myComicCollection/>**

Catálogo de una colección de cómics: un gestor de escritorio que trabaja en tu máquina y una web estática cifrada para verla.

- **Scraper (Python)**: baja tu colección de [Whakoom](https://www.whakoom.com) a `data/`, con las portadas en WebP.
- **Gestor** (`apps/desktop`, Tauri + Vue + TypeScript): importar, editar, usuarios y «Copiar a la web».
- **Visor** (`apps/kiosk`, Vue 3 + Vite): web estática de solo lectura para tablet, móvil o pantalla. Pide email y contraseña y descifra la biblioteca en el navegador.

## Probarlo con datos ficticios

```bash
./run.sh demo      # genera 12 colecciones inventadas en data/
./run.sh desktop   # Importar, crear un usuario, «Copiar a la web»
./run.sh kiosk-build && ./run.sh kiosk-preview
```

Requisitos: Node 22+, Python 3.9+, Rust.

Guía paso a paso: [GUIA.md](GUIA.md).

## Estructura

```
apps/desktop/        Gestor (Tauri)
apps/kiosk/          Visor estático
packages/shared/     Buscador, adaptador e iconos
packages/contracts/  Formato del bundle y del cifrado
packages/db/         Migraciones SQLite
script/              Scraper
data/                Tus datos (fuera de git)
```

## Privacidad

`data/`, `.env`, `bundle/`, las copias de seguridad y `apps/kiosk/public/library/` (la biblioteca cifrada) no se suben al repositorio. Para publicar la web, `./run.sh publish` sube `kiosk-dist/` a la rama `gh-pages`.

Cada persona debe usar su propio usuario y respetar las condiciones de Whakoom. Las portadas pertenecen a sus editoriales; este repositorio no las incluye.
