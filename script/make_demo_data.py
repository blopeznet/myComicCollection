"""Genera una biblioteca de DEMO 100% ficticia en data/export + data/covers, para probar el gestor y el kiosko.

Uso: ./run.sh demo   (se niega a sobrescribir datos reales)
"""
from __future__ import annotations

import colorsys
import json
import random
from pathlib import Path

from PIL import Image, ImageDraw

DATA = Path(__file__).resolve().parent.parent / "data"
rng = random.Random(7)
WORDS = ["Nébula", "Vela", "Cometa", "Sombra", "Aurora", "Eco", "Ceniza", "Faro", "Quimera", "Brújula", "Marea", "Umbral"]
AUTHORS = ["Ana Ficticia", "Luis Inventado", "María Muestra", "Pablo Prueba", "Eva Ejemplar"]
PUBLISHERS = ["Editorial Ejemplo", "Ediciones Demo", "Cómics Imaginarios"]


def cover(rel: str, label: str, size: tuple[int, int]) -> str:
    rgb = tuple(int(c * 255) for c in colorsys.hsv_to_rgb(rng.random(), 0.65, 0.6))
    img = Image.new("RGB", size, rgb)
    ImageDraw.Draw(img).text((12, size[1] // 2), label, fill="white")
    path = DATA / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, "WEBP")
    return rel


def jsonl(name: str, rows: list[dict]) -> None:
    (DATA / "export" / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def main() -> None:
    if (DATA / "export/editions.jsonl").exists() or (DATA / "whakoom_cache.db").exists():
        raise SystemExit(f"Ya hay datos en {DATA}: la demo no los sobrescribe.")
    (DATA / "export").mkdir(parents=True, exist_ok=True)
    editions, issues, authors = [], [], []
    for n, word in enumerate(WORDS, start=1):
        eid, title = f"demo{n}", f"Las crónicas de {word}"
        total = rng.choice([1, 1, 5, 8, 12])
        own = total if total == 1 else rng.randint(2, total)
        covers = {f"cover_{k}": cover(f"covers/{eid}_{k}.webp", title, s) for k, s in (("thumb", (150, 225)), ("medium", (260, 390)), ("large", (520, 780)))}
        editions.append({"id": eid, "whakoom_id": 900000 + n, "title": title, "publisher": rng.choice(PUBLISHERS), "format": "Cartoné",
                         "is_single_volume": total == 1, "owned_count": own, "total_issues": total,
                         "synopsis": "Historia de ejemplo generada para la demo.", **covers})
        authors += [{"edition_id": eid, "position": i, "name": a} for i, a in enumerate(rng.sample(AUTHORS, 2), start=1)]
        for k in range(1, own + 1) if total > 1 else []:
            issues.append({"edition_id": eid, "comic_id": f"demo{n}x{k}", "position": k, "issue_number": f"#{k}",
                           "title": f"{rng.choice(WORDS)} y {rng.choice(WORDS).lower()}",
                           "cover": cover(f"covers/issues/{eid}/{k:03d}_{k}.webp", f"{title} #{k}", (260, 390)), "owned": True})
    jsonl("editions.jsonl", editions)
    jsonl("issues.jsonl", issues)
    jsonl("authors.jsonl", authors)
    (DATA / "export/manifest.json").write_text(json.dumps({"source": "demo", "counts": {"editions": len(editions), "issues": len(issues), "authors": len(authors)}}), encoding="utf-8")
    print(f"Demo generada: {len(editions)} colecciones ficticias en {DATA}")


if __name__ == "__main__":
    main()
