# Guía de Mi Comicteca

```
Whakoom ──sync──▶ data/ ──Importar──▶ data/library.db ──Copiar a la web──▶ biblioteca cifrada ──kiosk-build──▶ kiosk-dist/
```

Todo lo que editas queda en tu máquina. A la web solo llega la copia cifrada.

## 1. Requisitos (una vez)

- Node 22 o superior y Python 3.9 o superior.
- Rust: [rustup.rs](https://rustup.rs).
- `cp .env.example .env` y pon tu usuario de Whakoom en `WHAKOOM_USER`.

## 2. Descargar la colección

```bash
./run.sh sync
```

La primera vez tarda 1–2 h; si se corta, vuelve a lanzarlo. Las portadas se guardan en WebP.
También puedes usar el botón **Sincronizar con Whakoom** del gestor (en Windows usa la terminal con Git Bash).

- `./run.sh verify`: repara imágenes o fichas que falten.
- `./run.sh full`: borra la caché y rehace todo (conserva las imágenes).

## 3. Gestor

```bash
./run.sh desktop     # la primera vez compila y tarda
```

1. **Sincronizar → Simular** (opcional) e **Importar**.
2. **Biblioteca**: edita fichas y números, cambia portadas y orden, oculta o borra. Reimportar no pisa tus cambios.
3. **Usuarios**: email y contraseña de quien podrá ver la web. Mínimo 10 caracteres con mayúscula, minúscula, número y carácter
   especial; **Generar** crea una y **Copiar** la lleva al portapapeles.
4. **Sincronizar → Copiar a la web**: deja la copia cifrada en `apps/kiosk/public/library/`.

## 4. Web

```bash
./run.sh kiosk-build      # genera kiosk-dist/
./run.sh kiosk-preview    # http://localhost:8001
```

**Publicar en GitHub Pages** (con el repositorio ya creado y `origin` configurado):

```bash
./run.sh publish          # genera kiosk-dist/ y la sube a la rama gh-pages
```

La primera vez, en GitHub: *Settings → Pages → Deploy from a branch → `gh-pages` / (root)*. En otro hosting estático, sube el contenido de `kiosk-dist/`.

- El navegador solo descifra con `https://` o en `localhost`. En una tablet por `http://` de tu red no abre.
- Recargar la página vuelve a pedir la contraseña. El botón ✕ cierra la sesión.
- Las portadas vistas quedan en caché (cifradas) y la web abre sin conexión.
- Tras cambiar datos o usuarios: **Copiar a la web** y `./run.sh publish`.

**Controles**: táctil (en las portadas de números, desliza para pasar), teclado (flechas, `Enter`, `Esc` volver, `/` buscar, `R` sorpresa, `H` inicio, `RePág/AvPág` letra) y mando (cruceta, A elegir, B volver, X sorpresa, Y buscar, LB/RB letra, Start inicio). Tras 3 minutos sin uso vuelve al inicio y muestra el salvapantallas. Búsqueda: título, autor, `autor:"Frank Miller"`, `editorial:Panini`, `"frase exacta"`, `-excluir`.

### Seguridad

- Cualquiera puede descargar los ficheros cifrados y probar contraseñas sin límite: usa contraseñas largas y únicas.
- Quitar un usuario genera una clave nueva, pero no borra lo que ya descargó. `public/library/` está fuera de git, y `publish` sobrescribe `gh-pages` con un único commit (GitHub puede tardar en purgar lo antiguo).
- Quien tiene la contraseña puede copiar las portadas, que son de sus editoriales.

## 5. Copias de seguridad

```bash
./run.sh backup
```

Guarda tus ediciones y portadas propias en `data/backup_*.tgz`. No se pueden recuperar volviendo a descargar. Llévate la copia fuera de este equipo.

## 6. Comandos

| Comando | Qué hace |
|---|---|
| `./run.sh sync` / `verify` / `full` / `export` | Datos de Whakoom |
| `./run.sh desktop` | Gestor |
| `./run.sh kiosk-build` / `kiosk-preview` | Web |
| `./run.sh publish` | Publicar la web |
| `./run.sh backup` | Copia de tu biblioteca |
| `./run.sh demo` | Datos ficticios |
| `./run.sh test` | Todos los tests |
