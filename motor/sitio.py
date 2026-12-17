"""Construye el sitio completo a partir de notas.yml."""
import hashlib, json, os, shutil, time, traceback
from pathlib import Path

import yaml

import componer, leer

RAIZ = componer.RAIZ
OBRA, PUBLICO, CONF = RAIZ / ".obra", RAIZ / "publico", RAIZ / "notas.yml"


def es_nota(p: Path) -> bool:
    """En una carpeta, no son notas el .tex que deja Quarto junto a su cuaderno ni los pedazos que otro trae con \\input."""
    return p.suffix != ".tex" or not any(p.with_suffix(s).exists() for s in (".ipynb", ".qmd")) and "\\documentclass" in p.read_text(encoding="utf-8", errors="replace")


def configuracion() -> dict:
    c = yaml.safe_load(CONF.read_text(encoding="utf-8")) or {} if CONF.exists() else {}
    c.setdefault("titulo", "Apuntes"); c.setdefault("autor", ""); c.setdefault("lema", "")
    if not c.get("url") and (RAIZ / "publicacion.json").exists():
        c["url"] = json.loads((RAIZ / "publicacion.json").read_text(encoding="utf-8")).get("url")
    entradas = []
    for e in c.get("notas") or []:
        e = {"archivo": e} if isinstance(e, str) else dict(e)
        p = Path(os.path.expanduser(str(e.get("archivo", ""))))
        p = p if p.is_absolute() else (RAIZ / p)
        if p.is_dir():
            entradas += [{**e, "archivo": q} for q in sorted(p.iterdir()) if q.suffix in leer.TIPOS and not q.name.startswith((".", "_")) and es_nota(q)]
        else:
            entradas.append({**e, "archivo": p})
    vistos, c["entradas"] = set(), []
    for e in entradas:
        e["archivo"] = Path(os.path.normpath(e["archivo"]))
        if e["archivo"] in vistos:
            continue
        vistos.add(e["archivo"])
        base = s = leer.slug(str(e.get("direccion") or e["archivo"].stem)); i = 2
        while any(x["slug"] == s for x in c["entradas"]):
            s = f"{base}-{i}"; i += 1
        c["entradas"].append({**e, "slug": s})
    return c


def mal_escrito(e) -> str:
    """Qué decir cuando notas.yml no se puede leer."""
    m = getattr(e, "context_mark", None) or getattr(e, "problem_mark", None)
    return "No pude leer notas.yml." + (f" Revisa la línea {m.line + 1}." if m else "")


_hechas = {}


def recuerda(que, clave, hace):
    """Lo que ya se armó en esta corrida y no ha cambiado no se vuelve a armar: al guardar, solo se rehace tu nota."""
    k = hashlib.sha1(repr(clave).encode()).hexdigest()
    if que not in _hechas or _hechas[que][0] != k:
        _hechas[que] = (k, hace())
    return _hechas[que][1]


def lee_nota(e: dict, sitio: dict) -> dict:
    obra = OBRA / e["slug"]; obra.mkdir(parents=True, exist_ok=True)
    n = leer.lee(e["archivo"], obra)
    n["slug"] = e["slug"]; n["semilla"] = componer.semilla(e["slug"])
    n["opciones"] = {"codigo": e.get("codigo") or sitio.get("codigo", "plegado")}
    for k in ("titulo", "subtitulo"):
        if e.get(k):
            n[k] = componer.esc(e[k]); n[k + "_plano"] = str(e[k])
    n["miniatura"] = recuerda(("miniatura", e["slug"]), (n["firma"], n["cuerpo"], e.get("figura")), lambda: componer.miniatura(n, e))
    n["lienzos"] = {p.stem for p in (obra / "lienzos").glob("*.json")} if str(sitio.get("interactivas", "si")).lower() not in ("no", "false") else set()
    pdf = e["archivo"].with_suffix(".pdf")
    if e.get("pdf", True) and pdf.exists() and pdf.stat().st_mtime >= e["archivo"].stat().st_mtime - 120:
        n["pdf"], n["pdf_origen"] = leer.slug(e["archivo"].stem) + ".pdf", str(pdf)
    return n


def escribe(ruta: Path, texto: str) -> bool:
    """Escribe solo si cambió: así la vista previa y git no ven cambios que no existen."""
    if ruta.exists() and ruta.read_text(encoding="utf-8") == texto:
        return False
    ruta.parent.mkdir(parents=True, exist_ok=True); ruta.write_text(texto, encoding="utf-8")
    return True


def copia(a: Path, b: Path):
    if b.exists() and b.stat().st_size == a.stat().st_size and b.stat().st_mtime >= a.stat().st_mtime:
        return
    b.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(a, b)


def construye(sitio=None, avisa=lambda *_: None):
    """Devuelve (notas, errores). Una nota con error no impide publicar las demás."""
    sitio = sitio or configuracion()
    notas, errores = [], []
    for e in sitio["entradas"]:
        try:
            t = time.time(); n = lee_nota(e, sitio); n["tardo"] = time.time() - t
            notas.append(n); avisa(e, n, None)
        except leer.NotaError as x:
            errores.append((e, str(x))); avisa(e, None, str(x))
        except Exception as x:                              # que una nota rara no tire el sitio entero
            (OBRA / e["slug"] / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
            t = f"No pude convertirla ({type(x).__name__}: {str(x)[:160]}). Detalle en .obra/{e['slug']}/error.txt"
            errores.append((e, t)); avisa(e, None, t)
    v = componer.version(); quedan = set(); componer.tarjetas(notas, sitio, OBRA)
    def pon(ruta, texto):
        escribe(PUBLICO / ruta, texto); quedan.add(PUBLICO / ruta)
    general = {k: x for k, x in sitio.items() if k not in ("entradas", "notas")}
    for i, n in enumerate(notas):
        d = n["slug"]; antes, despues = notas[i - 1] if i else None, notas[i + 1] if i + 1 < len(notas) else None
        clave = ({k: sorted(x) if isinstance(x, set) else x for k, x in n.items() if k != "tardo"}, general, v, [x and (x["slug"], x["titulo"]) for x in (antes, despues)])
        pon(f"{d}/index.html", recuerda(("página", d), clave, lambda: componer.pagina_nota(n, sitio, v, antes, despues)))
        for nombre, origen in n["archivos"].items():
            copia(Path(origen), PUBLICO / d / "img" / nombre); quedan.add(PUBLICO / d / "img" / nombre)
        for h in set(n["huellas"].values()) & n["lienzos"]:
            copia(OBRA / d / "lienzos" / f"{h}.json", PUBLICO / d / "root" / f"{h}.json"); quedan.add(PUBLICO / d / "root" / f"{h}.json")
        if n.get("pdf"):
            copia(Path(n["pdf_origen"]), PUBLICO / d / n["pdf"]); quedan.add(PUBLICO / d / n["pdf"])
        copia(OBRA / d / "tarjeta.png", PUBLICO / d / "tarjeta.png"); quedan.add(PUBLICO / d / "tarjeta.png")
    pon("index.html", componer.pagina_inicio(notas, sitio, v))
    if notas:
        copia(OBRA / "tarjeta.png", PUBLICO / "tarjeta.png"); quedan.add(PUBLICO / "tarjeta.png")
    for p in componer.TEMA.rglob("*"):
        if p.is_file():
            q = PUBLICO / "tema" / p.relative_to(componer.TEMA); copia(p, q); quedan.add(q)
    # Aquí no se borra nada: se apunta qué archivos forman el sitio de hoy y solo esos se publican.
    # Los que sobran de versiones anteriores se ven (y se quitan) con «web limpiar».
    escribe(OBRA / "sitio.json", json.dumps(sorted(str(q.relative_to(PUBLICO)) for q in quedan), ensure_ascii=False, indent=0))
    return notas, errores


def sobrantes() -> list:
    """Archivos de publico/ que ya no forman parte del sitio (sin contar lo que se usa para publicar)."""
    lista = OBRA / "sitio.json"
    if not lista.exists():
        return []
    quedan = set(json.loads(lista.read_text(encoding="utf-8")))
    return sorted(p for p in PUBLICO.rglob("*") if p.is_file() and p.relative_to(PUBLICO).parts[0] != ".git"
                  and str(p.relative_to(PUBLICO)) not in quedan | {"version.json"})


if __name__ == "__main__":
    t = time.time()
    ns, er = construye(avisa=lambda e, n, x: print(" ", e["slug"], x or f'{n["tardo"]:.1f} s', *(n or {}).get("avisos", [])))
    print(f"{len(ns)} notas, {len(er)} con error, {time.time() - t:.1f} s")
