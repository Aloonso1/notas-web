"""Lee una nota (.ipynb, .qmd, .md o .tex) y la deja como HTML limpio y con significado.

Aquí no hay diseño: solo se decide qué es cada cosa (figura, teorema, ecuación, código, tabla…).
El resultado se guarda en .obra/<nota>/ y solo se rehace cuando el archivo original cambia.
"""
import base64, datetime, hashlib, html, json, os, re, shutil, subprocess, unicodedata
from pathlib import Path

import yaml
from bs4 import BeautifulSoup, NavigableString, Tag

import formulas, laminas, lienzos
from entorno import QUARTO
from laminas import clases, hereda

AQUI = Path(__file__).resolve().parent
VERSION = "1"                     # súbela si cambia la forma del resultado
MOTOR = hashlib.sha1(b"".join((AQUI / f).read_bytes() for f in ("leer.py", "leer_tex.py", "leer_beamer.py", "laminas.py", "tikz.py", "formulas.py", "formulas.mjs", "lienzos.py", "avisos.lua"))).digest()      # el programa con el que arrancó esta corrida
TIPOS = (".ipynb", ".qmd", ".md", ".tex")
MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()

TEOREMAS = {"theorem", "lemma", "corollary", "proposition", "conjecture", "definition", "example",
            "exercise", "solution", "remark", "proof"}


class NotaError(Exception):
    """Algo del archivo del usuario impide convertirlo; el mensaje se le muestra tal cual."""


def slug(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-") or "nota"


def fecha_larga(d: str) -> str:
    try:
        a = datetime.date.fromisoformat(str(d)[:10])
        return f"{a.day} de {MESES[a.month - 1]} de {a.year}"
    except ValueError:
        return str(d)


# ------------------------------------------------------------------ 1. preparar una copia de trabajo

def separa_yaml(texto: str):
    m = re.match(r"\s*---\s*\n(.*?)\n(?:---|\.\.\.)\s*(?:\n|$)", texto, re.S)
    if not m:
        return {}, texto
    try:
        meta = yaml.safe_load(m[1]) or {}
    except yaml.YAMLError as e:
        k = getattr(e, "problem_mark", None) or getattr(e, "context_mark", None)
        renglon = m[1].split("\n")[k.line].strip() if k and k.line < m[1].count("\n") + 1 else ""
        raise NotaError("El encabezado (lo que va entre los ---) tiene un error" + (f" cerca del renglón {k.line + 2}: {renglon}" if k else "."))
    if not isinstance(meta, dict):
        raise NotaError("El encabezado (lo que va entre los ---) no tiene la forma «clave: valor».")
    return meta, texto[m.end():]


def es_presentacion(meta: dict):
    """Las opciones de «format: beamer» o «revealjs», si es el primer formato del archivo; None si es una nota."""
    f = meta.get("format"); f = {f: {}} if isinstance(f, str) else f if isinstance(f, dict) else {}
    k = next(iter(f), ""); k2 = str(k).split("+")[0].split("-")[0]
    return {**(f[k] if isinstance(f[k], dict) else {}), "formato": k2} if k2 in ("beamer", "revealjs", "pptx", "slidy", "s5", "dzslides") else None


def instituciones(meta: dict) -> list:
    """De dónde son los autores, según el encabezado de Quarto (affiliations o institute)."""
    fuera = []
    def anota(x):
        for y in x if isinstance(x, list) else [x]:
            y = (y.get("name") or y.get("department") or "") if isinstance(y, dict) else y
            if y and str(y) not in fuera: fuera.append(str(y))
    for a in meta["author"] if isinstance(meta.get("author"), list) else [meta.get("author")]:
        if isinstance(a, dict): anota(a.get("affiliations") or a.get("affiliation"))
    anota(meta.get("institute"))
    return [html.escape(x) for x in fuera]


def limpia_meta(meta: dict, ruta: Path, opciones: dict) -> dict:
    """Se queda con el contenido (título, autor, resumen…) y descarta el formato del PDF."""
    formatos = meta.get("format")
    numerar = True
    if isinstance(formatos, dict):
        for f in formatos.values():
            if isinstance(f, dict) and "number-sections" in f:
                numerar = bool(f["number-sections"])
    if "number-sections" in meta:
        numerar = bool(meta["number-sections"])
    fuera = {"format", "toc", "toc-depth", "theme", "css", "embed-resources", "self-contained", "code-fold",
             "highlight-style", "number-sections", "html-math-method", "title-block-banner", "include-in-header"}
    m = {k: v for k, v in meta.items() if k not in fuera}
    m.setdefault("lang", "es")
    if str(m.get("date", "")) in ("today", "now", "last-modified"):
        m["date"] = datetime.date.fromtimestamp(ruta.stat().st_mtime).isoformat()
    for k in ("bibliography", "csl"):
        if k in m:
            vs = m[k] if isinstance(m[k], list) else [m[k]]
            vs = [str((ruta.parent / v).resolve()) if not re.match(r"https?:", str(v)) else v for v in vs]
            m[k] = vs if len(vs) > 1 else vs[0]
    filtros = m.pop("filters", []) or []
    m["filters"] = [str(AQUI / "avisos.lua")] + [
        str((ruta.parent / f).resolve()) if isinstance(f, str) and (ruta.parent / f).exists() else f
        for f in (filtros if isinstance(filtros, list) else [filtros])]
    m["format"] = {"html": {
        "theme": "none", "minimal": True, "toc": False, "number-sections": numerar, "section-divs": True,
        "code-fold": True, "code-line-numbers": False, "html-math-method": "mathjax", "embed-resources": False,
        "link-citations": True, "reference-location": "document"}}
    d = es_presentacion(meta)
    if d is not None:                                       # como las haría Quarto: sin código a la vista y con sus figuras anchas
        h = m["format"]["html"]; h["code-fold"], h["number-sections"] = False, False; ej = m["execute"] = dict(m.get("execute") or {})
        ej.setdefault("echo", bool(d.get("echo", False))); ej.setdefault("warning", bool(d.get("warning", False)))
        for k, v in (("fig-width", 10), ("fig-height", 7 if d["formato"] == "beamer" else 5), ("fig-dpi", None), ("fig-align", None), ("bibliography", None)):
            x = d.get(k, meta.get(k, v))
            if x is not None: h[k] = x
    return m


def prepara_ipynb(ruta: Path, trabajo: Path, opciones: dict):
    import nbformat
    try:
        nb = nbformat.read(ruta, 4)
    except Exception as e:
        raise NotaError(f"No pude leer el cuaderno: {e}")
    meta, interactivas, sin_imagen, de_root = {}, {}, 0, []
    for i, c in enumerate(nb.cells):
        if c.source.strip():
            if c.cell_type in ("raw", "markdown") and c.source.lstrip().startswith("---"):
                meta, resto = separa_yaml(c.source)
                c.source = resto
            break
    codigo = [c for c in nb.cells if c.cell_type == "code" and c.source.strip()]
    if codigo and not any(c.outputs or c.get("execution_count") for c in codigo):
        raise NotaError("El cuaderno no tiene resultados guardados. Ábrelo, dale «Run All», guarda y vuelve a intentarlo.")
    for c in nb.cells:
        if c.cell_type != "code":
            continue
        for k in ("execution", "papermill"):
            c.metadata.pop(k, None)
        salidas, pngs, js = [], [], []
        for o in c.outputs:
            datos = o.get("data") or {}
            h = datos.get("text/html", "")
            if "unzipJSON" in h:
                j = lienzos.descomprime(h)
                if j:
                    if not lienzos.vacio(j):
                        js.append((j, re.search(r"width:\s*(\d+)px;\s*height:\s*(\d+)px", h)))
                    continue
            if "image/png" in datos:
                pngs.append(base64.b64decode(datos["image/png"]))
            salidas.append(o)
        if pngs:
            # Si hay imagen, manda la imagen: el lienzo que ROOT deja en el cuaderno no avisa cuando viene
            # incompleto (motor/lienzos.py). Estas son las que «web vivas» puede volver interactivas.
            if js or re.search(r"\.Draw\(|TCanvas|gPad", c.source):
                de_root += [lienzos.huella(png) for png in pngs]
        else:                                # solo hay versión interactiva: se reserva su lugar
            for j, m in js:
                png = _hueco(*(map(int, m.groups()) if m else (800, 600)), sello=hashlib.sha1(j.encode()).digest())
                interactivas[lienzos.huella(png)] = j
                sin_imagen += 1
                salidas.append(nbformat.v4.new_output("display_data", {"image/png": base64.b64encode(png).decode()}))
        c.outputs = salidas
    m = limpia_meta(meta, ruta, opciones)
    for c in nb.cells if es_presentacion(meta) is not None else []:
        if c.cell_type == "markdown": c.source = pausas(c.source)
    nb.cells.insert(0, nbformat.v4.new_raw_cell("---\n" + yaml.safe_dump(m, allow_unicode=True, sort_keys=False) + "---\n"))
    nbformat.write(nb, trabajo / "nota.ipynb")
    return {**meta, "de_root": de_root}, interactivas, lienzos.usa_root(nb)


def pausas(t: str) -> str:
    """Un \\pause escrito en Markdown es la pausa de Quarto (. . .), fuera de los bloques de código."""
    trozos = re.split(r"(?ms)(^(`{3,}|~{3,}).*?^\2`*\s*$)", t)
    return "".join(x if i % 3 else re.sub(r"(?m)^[ \t]*\\pause[ \t]*$", "\n. . .\n", x) for i, x in enumerate(trozos) if i % 3 != 2)


def _hueco(ancho, alto, sello=b""):
    """PNG en blanco del tamaño del lienzo (con una marca invisible para que sea único)."""
    import io
    from PIL import Image
    im = Image.new("RGB", (ancho, alto), "white")
    for i, b in enumerate(sello[:12]):
        im.putpixel((i, 0), (255 - b % 3, 255 - (b >> 2) % 3, 255 - (b >> 4) % 3))
    f = io.BytesIO(); im.save(f, "PNG")
    return f.getvalue()


def prepara_qmd(ruta: Path, trabajo: Path, opciones: dict):
    meta, cuerpo = separa_yaml(ruta.read_text(encoding="utf-8"))
    m = limpia_meta(meta, ruta, opciones)
    if es_presentacion(meta) is not None: cuerpo = pausas(cuerpo)
    usa = bool(re.search(r"^```\{python\}", cuerpo, re.M) and re.search(r"^\s*(import ROOT|from ROOT)", cuerpo, re.M))
    if usa:
        (trabajo / "lienzos").mkdir(exist_ok=True)
        cuerpo = ("```{python}\n#| include: false\nimport sys\nexec(open(" + repr(str(trabajo / "gancho.py")) +
                  ").read())\n```\n\n" + cuerpo)
        (trabajo / "gancho.py").write_text(lienzos.GANCHO % str(trabajo / "lienzos"))
    (trabajo / "nota.qmd").write_text("---\n" + yaml.safe_dump(m, allow_unicode=True, sort_keys=False) + "---\n\n" + cuerpo, encoding="utf-8")
    return meta, {}, usa


def corre_quarto(archivo: str, trabajo: Path, original: Path) -> str:
    orden = [QUARTO, "render", archivo, "--to", "html"]
    if archivo.endswith(".qmd"):
        orden += ["--execute-dir", str(original.parent)]
    r = subprocess.run(orden, cwd=trabajo, capture_output=True, text=True, env={**os.environ, "NO_COLOR": "1"})
    registro = re.sub(r"\x1b\[[0-9;]*m", "", r.stdout + r.stderr)
    if r.returncode or not (trabajo / "nota.html").exists():
        lineas = [l for l in registro.splitlines() if l.strip()]
        raise NotaError("Quarto no pudo convertirla:\n    " + "\n    ".join(lineas[-12:]))
    return registro


# ------------------------------------------------------------------ 2. del HTML de Quarto al nuestro

def _interior(t) -> str:
    return "".join(str(x) for x in t.contents).strip() if t else ""


def _texto(t) -> str:
    if t is None:
        return ""
    t2 = BeautifulSoup(str(t), "html.parser")
    for m in t2.select("span.math"):
        m.replace_with(re.sub(r"\\\(|\\\)|\\\[|\\\]|\$|\\mathbb|\\mathrm|\\text|[{}]", "", m.get_text()))
    return re.sub(r"\s+", " ", t2.get_text(" " if False else "")).strip()


def _saca_etiqueta(cap: Tag):
    """«Figura 3: Payoff…» → ('Figura 3', 'Payoff…')"""
    h = _interior(cap)
    m = re.match(r"\s*((?:\(?[A-Za-zÁÉÍÓÚáéíóúñü]+\)?)(?:&nbsp;|\xa0| )?[\d.]*[A-Za-z]?)\s*:\s*", h)
    if m and re.search(r"\d", m[1]):
        return m[1].replace("&nbsp;", " ").replace("\xa0", " "), h[m.end():].strip()
    return "", h


class Limpieza:
    def __init__(self, s: BeautifulSoup):
        self.s = s

    def nuevo(self, nombre, clase=None, html=None, **at):
        t = self.s.new_tag(nombre)
        if clase:
            t["class"] = clase
        for k, v in at.items():
            if v is not None:
                t[k.replace("_", "-")] = v
        if html is not None:
            for x in list(BeautifulSoup(html, "html.parser").contents):
                t.append(x)
        return t

    # -- código y salidas
    def codigo(self, cuerpo):
        for a in cuerpo.select("pre code a[aria-hidden]"):
            a.decompose()
        for div in cuerpo.select("div.sourceCode"):
            pre = div.find("pre"); code = pre.find("code")
            leng = next((c for c in pre.get("class", []) if c not in ("sourceCode", "cell-code", "numberSource")), "")
            lineas = [x for x in code.find_all("span", recursive=False) if re.match(r"cb\d+-\d+$", x.get("id", ""))]
            for l in lineas:
                del l["id"]; l["class"] = "l"
            for sp in code.find_all("span"):
                if "l" in sp.get("class", []):
                    continue
                if not sp.get_text().strip():
                    sp.unwrap()
            n = len(lineas) or code.get_text().count("\n") + 1
            largo = max((len(x) for x in code.get_text().split("\n")), default=0)
            pre_viejo = {k: v for k, v in pre.attrs.items() if k.startswith("data-")}
            pre.attrs = {"class": "fuente" + (" larga" if largo > 80 else ""), "data-lenguaje": leng, "tabindex": "0"}
            code.attrs = {}
            det = div.find_parent("details")
            if det and "code-fold" in det.get("class", []):
                det["class"] = "codigo"; det.attrs.pop("open", None)
                sm = det.find("summary")
                nota = "" if sm.get_text(strip=True) in ("Código", "Code") else sm.get_text(strip=True)
                sm.clear()
                sm.append(self.nuevo("span", "cod-nombre", nota or "Código"))
                sm.append(self.nuevo("span", "cod-lineas", f"{n} línea{'s' if n != 1 else ''}"))
                div.replace_with(pre)
            else:
                div.replace_with(hereda(div, hereda(pre_viejo, pre)))
        for d in cuerpo.select("div.cell-output-stdout, div.cell-output-stderr, div.cell-output-error"):
            pre = d.find("pre")
            if not pre:
                d.unwrap(); continue
            t = re.sub(r"\x1b\[[0-9;]*m", "", pre.get_text()).strip("\n")
            largo = max((len(x) for x in t.split("\n")), default=0)
            n = self.nuevo("pre", "salida" + (" larga" if largo > 80 else "") + (" error" if "cell-output-error" in d["class"] else ""), tabindex="0")
            n.append(NavigableString(t))
            d.replace_with(n)

    # -- figuras y tablas con número
    def flotantes(self, cuerpo):
        for fl in list(cuerpo.select("div.quarto-float")):
            if fl.find_parent("div", class_="quarto-float") or fl.parent is None:
                continue
            fig = fl.find("figure")
            es_tabla = "quarto-float-tbl" in " ".join(fig.get("class", []))
            caps = [c for c in fig.find_all("figcaption") if c.find_parent("figure") is fig]
            etq, texto = _saca_etiqueta(caps[0]) if caps else ("", "")
            for c in caps:
                c.extract()
            caja = next((d for d in fig.find_all("div", recursive=False)), fig)
            # texto impreso por la misma celda: va después, no dentro de la lámina
            sueltos = [p.extract() for p in caja.select("pre.salida")]
            for sub in caja.select("div.quarto-float"):            # subfiguras (a), (b)…
                f2 = sub.find("figure"); c2 = f2.find("figcaption")
                n = self.nuevo("figure", "sub", id=sub.get("id"))
                for im in f2.select("img, svg, table"):
                    n.append(im.extract())
                if c2:
                    n.append(self.nuevo("figcaption", None, _interior(c2)))
                sub.replace_with(n)
            for d in caja.select("div.cell-output, div.cell-output-display"):
                d.unwrap()
            nuevo = self.nuevo("figure", "tabla" if es_tabla else "fig", id=fl.get("id"))
            lam = self.nuevo("div", "rueda" if es_tabla else "lamina")
            if es_tabla:
                lam["tabindex"] = "0"
            for x in list(caja.contents):
                lam.append(x.extract())
            pie = self.nuevo("figcaption", None, (f'<b class="etq">{etq}</b> ' if etq else "") + texto) if (etq or texto) else None
            if es_tabla:
                if pie: nuevo.append(pie)
                nuevo.append(lam)
            else:
                nuevo.append(lam)
                if pie: nuevo.append(pie)
            fl.replace_with(nuevo)
            for p in reversed(sueltos):
                nuevo.insert_after(p)

    def imagenes_sueltas(self, cuerpo):
        for im in list(cuerpo.find_all("img")):
            if im.find_parent(["figure"]):
                f = im.find_parent("figure")
                if not f.get("class") or "fig" not in f["class"] and "sub" not in f["class"]:
                    viejo = f.find_parent("div", class_="quarto-figure") or f
                    cap = f.find("figcaption")
                    n = self.nuevo("figure", "fig", id=viejo.get("id"))
                    l = self.nuevo("div", "lamina"); l.append(im.extract()); n.append(l)
                    if cap and cap.get_text(strip=True):
                        etq, tx = _saca_etiqueta(cap)
                        n.append(self.nuevo("figcaption", None, (f'<b class="etq">{etq}</b> ' if etq else "") + tx))
                    viejo.replace_with(hereda(viejo, n))
                continue
            p = im.parent
            solo = p.name in ("p", "div") and not p.get_text(strip=True) and len(p.find_all("img")) == 1
            if solo:
                n = hereda(p, self.nuevo("figure", "fig")); l = self.nuevo("div", "lamina"); l.append(im.extract()); n.append(l)
                p.replace_with(n)

    def tablas(self, cuerpo):
        for t in cuerpo.find_all("table"):
            for cg in t.find_all("colgroup"):
                cg.decompose()
            for x in t.find_all(["tr", "thead", "tbody"]):
                x.attrs = {k: v for k, v in x.attrs.items() if k in ("data-p", "data-s")}
            for x in t.find_all(["td", "th"]):
                est = x.get("style", "")
                m = re.search(r"text-align:\s*(\w+)", est)
                x.attrs = {k: v for k, v in x.attrs.items() if k in ("colspan", "rowspan", "data-p", "data-s")}
                if m and m[1] != "left":
                    x["class"] = {"right": "der", "center": "cen"}.get(m[1], "")
                if re.fullmatch(r"\s*-\s?[\d.,]+(?:e[-+]?\d+)?\s*%?\s*", x.get_text()):      # −0.068 con signo menos, no con guion
                    h = next(h for h in x.find_all(string=True) if h.strip()); h.replace_with(NavigableString(h.replace("-", "−", 1)))
            viejo = {k: v for k, v in t.attrs.items() if k in ("data-p", "data-s")}; t.attrs = {}
            if not t.find_parent("div", class_="rueda"):
                cap = t.find("caption")
                r = hereda(viejo, self.nuevo("div", "rueda", tabindex="0"))
                t.wrap(r)
                if cap:
                    etq, tx = _saca_etiqueta(cap); cap.extract()
                    f = self.nuevo("figure", "tabla")
                    r.wrap(f)
                    f.insert(0, self.nuevo("figcaption", None, (f'<b class="etq">{etq}</b> ' if etq else "") + tx))

    # -- teoremas, avisos, referencias
    def teoremas(self, cuerpo):
        for d in cuerpo.select("div.theorem, div.proof"):
            clases = d.get("class", [])
            tipo = next((c for c in clases if c in TEOREMAS and c != "theorem"), "theorem")
            tit = d.select_one("span.theorem-title, span.proof-title")
            n = self.nuevo("section", f"teorema t-{tipo}", id=d.get("id"))
            if tit:
                tx = _interior(tit.find("strong") or tit.find("em") or tit)
                m = re.match(r"(.*?)\s*\((.*)\)\s*$", tx, re.S)
                nombre, titulo = (m[1], m[2]) if m else (tx, "")
                p = tit.parent
                tit.extract()
                if p.contents and isinstance(p.contents[0], NavigableString):
                    p.contents[0].replace_with(NavigableString(str(p.contents[0]).lstrip()))
                if not p.get_text(strip=True) and not p.find(True):
                    p.extract()
                n.append(self.nuevo("header", None, f"<b>{nombre.strip(' .')}</b>" + (f" <span>{titulo}</span>" if titulo else "")))
            for x in list(d.contents):
                n.append(x.extract())
            d.replace_with(n)
        for d in cuerpo.select("div.aviso"):
            tipo = next((c[6:] for c in d["class"] if c.startswith("aviso-")), "note")
            n = self.nuevo("aside", f"aviso a-{tipo}", id=d.get("id"))
            t, c = d.select_one(".aviso-titulo"), d.select_one(".aviso-texto")
            rot = {"note": "Nota", "tip": "Consejo", "warning": "Cuidado", "important": "Importante", "caution": "Precaución"}.get(tipo, "Nota")
            n.append(self.nuevo("header", None, f"<b>{rot}</b>" + (f" <span>{_interior(t)}</span>" if t else "")))
            for x in list((c or d).contents):
                n.append(x.extract())
            (d.parent if d.parent.name == "div" and not d.parent.attrs and len([x for x in d.parent.children if isinstance(x, Tag)]) == 1 else d).replace_with(n)

    def referencias(self, cuerpo):
        for a in cuerpo.select("a.quarto-xref"):
            a["class"] = "ref"
        for a in cuerpo.select("a[role=doc-biblioref]"):
            a["class"] = "ref cita"
        # notas al pie: también al margen en pantallas anchas
        for a in cuerpo.select("a.footnote-ref"):
            li = cuerpo.find(id=a["href"][1:])
            num = a.get_text(strip=True)
            if li:
                li2 = BeautifulSoup(str(li), "html.parser")
                for v in li2.select("a.footnote-back"):
                    v.decompose()
                inter = "".join(_interior(p) + " " for p in li2.find_all("p")) or _interior(li2.li)
                a.insert_after(self.nuevo("span", "al-margen", f"<b>{num}</b> {inter}", aria_hidden="true"))
            a["class"] = "llamada"; a.attrs.pop("role", None)
            a.string = num
        for s in cuerpo.select("section.footnotes"):
            s["class"] = "pie-notas"; s.attrs.pop("role", None)
            for h in s.find_all("hr"):
                h.decompose()

    def encabezados(self, cuerpo, num=True):
        for h in cuerpo.find_all(re.compile(r"^h[1-6]$")):
            n = int(h.name[1]); h.name = f"h{min(n + 1, 6)}"
            sec = h.parent if h.parent.name == "section" else None
            sp = h.select_one("span.header-section-number")
            numero = sp.get_text(strip=True) if sp else None
            if sp:
                sp.extract()
            h.attrs = {}
            tit = _interior(h)
            h.clear()
            if numero:
                h.append(self.nuevo("span", "num", numero))
            for x in list(BeautifulSoup(tit, "html.parser").contents):
                h.append(x)
            if sec:
                sec["class"] = f"n{n}"; sec.attrs.pop("data-number", None)
                if numero:
                    sec["data-num"] = numero


def normaliza(html: str):
    s = BeautifulSoup(html, "html.parser")
    L = Limpieza(s)
    cab = s.find(id="title-block-header")
    datos = {"titulo": "", "subtitulo": "", "autor": [], "fecha": "", "resumen": ""}
    if cab:
        datos["titulo"] = _interior(cab.select_one("h1.title"))
        datos["subtitulo"] = _interior(cab.select_one(".subtitle"))
        datos["autor"] = [a.get_text(" ", strip=True) for a in cab.select(".author")]
        datos["fecha"] = (cab.select_one(".date").get_text(strip=True) if cab.select_one(".date") else "")
        r = cab.select_one(".abstract")
        if r:
            for t in r.select(".abstract-title"):
                t.decompose()
            datos["resumen"] = _interior(r)
        cab.decompose()
    cuerpo = s.body
    for t in cuerpo.find_all(["script", "style", "link"]):
        if not t.find_parent("div", class_="cell-output"):
            t.decompose()
    L.encabezados(cuerpo)
    L.codigo(cuerpo)
    L.flotantes(cuerpo)
    L.imagenes_sueltas(cuerpo)
    L.tablas(cuerpo)
    L.teoremas(cuerpo)
    L.referencias(cuerpo)
    for c in cuerpo.select("div.cell"):
        c.attrs = {"class": "celda"}
        for d in c.select("div.cell-output, div.cell-output-display"):
            d.unwrap()
        if not c.get_text(strip=True) and not c.find(["img", "svg", "iframe", "canvas", "script"]):
            c.decompose()
    for e in cuerpo.select("span[id^=eq-]"):
        e.attrs = {"id": e["id"], "class": "ancla-ec"}
    for t in cuerpo.find_all(True):
        for k in [k for k in t.attrs if k.startswith("data-quarto") or k in ("aria-describedby", "data-ref-parent", "data-execution_count")]:
            del t.attrs[k]
        if t.get("class") == []:
            del t.attrs["class"]
    return datos, cuerpo, s


# ------------------------------------------------------------------ 3. fórmulas, imágenes y cuentas

def pon_formulas(piezas: list, trabajo: Path, macros=None, physics=False, pase=None):
    """piezas: fragmentos BeautifulSoup. Sustituye todas las fórmulas de una sola pasada."""
    renglon = laminas.renglon(pase) if pase else 31.9       # en em: más ancha que eso, una ecuación se parte
    sitios = [m for p in piezas for m in p.select("span.math")]
    lista = []
    for m in sitios:
        t = m.get_text(); bloque = "display" in m.get("class", [])
        t = re.sub(r"^\s*\\[\(\[]|\\[\)\]]\s*$", "", t.strip())
        if "\\qed" in t: t = re.sub(r"\\qed(?:here|symbol)?(?![A-Za-z])", lambda _: "" if any("t-proof" in laminas.clases(p) for p in m.parents) else r"\quad\square", t)      # en una demostración, el cuadrito lo pone el tema
        dentro = [p for p in m.parents if isinstance(p, Tag)] if bloque else []      # un recuadro o una lista angostan la columna
        mio = renglon
        for p in dentro if pase else []:
            if p.get("data-w"): mio *= float(p["data-w"])
            elif "recuadro" in (p.get("class") or []): mio -= 2
        lista.append((t, bloque, mio - 2.5 * any("teorema" in (p.get("class") or []) or "aviso" in (p.get("class") or []) for p in dentro)
                      - 1.45 * sum(p.name == "li" for p in dentro)))
    hechas, defs, errores = formulas.convierte(lista, trabajo.resolve(), macros, physics)
    for m, (h, dibujo) in zip(sitios, hechas):
        n = BeautifulSoup(h, "html.parser"); pasos = " data-p=" in dibujo or " data-a=" in dibujo      # con pasos, hay que poder verlos
        n.find("mjx-x").replace_with(BeautifulSoup(dibujo, "html.parser") if pasos else formulas.Crudo(dibujo)); m.replace_with(n)
    return defs, errores, sum(b for _, b, _ in lista), len(lista)


def clase_imagen(ruta: Path):
    """(ancho, alto, 'grafica'|'foto'): una gráfica tiene el borde blanco."""
    from PIL import Image
    im = Image.open(ruta)
    w, h = im.size
    if im.mode in ("RGBA", "LA", "P"):
        fondo = Image.new("RGB", im.size, "white"); im = im.convert("RGBA"); fondo.paste(im, mask=im.split()[3]); im = fondo
    im = im.convert("L")
    d = max(2, min(w, h) // 100)
    orilla = b"".join(im.crop(c).tobytes() for c in ((0, 0, w, d), (0, h - d, w, h), (0, 0, d, h), (w - d, 0, w, h)))
    blancos = sum(1 for b in orilla if b > 244) / len(orilla)
    return w, h, "grafica" if blancos > 0.97 else "foto"


def como_svg(pdf: Path, trabajo: Path):
    """Una figura en PDF (como las que ROOT exporta para LaTeX) pasa a SVG sin perder nitidez."""
    svg = trabajo / f"{slug(pdf.stem)}-{hashlib.sha1(str(pdf).encode()).hexdigest()[:6]}.svg"
    if svg.exists() and svg.stat().st_mtime >= pdf.stat().st_mtime:
        return svg
    h = shutil.which("pdftocairo")
    if h and pdf.suffix.lower() == ".pdf":
        subprocess.run([h, "-svg", "-f", "1", "-l", "1", str(pdf), str(svg)], capture_output=True, timeout=120)
    if svg.exists():
        return svg
    raise NotaError(f"No pude convertir {pdf.name} a imagen web. Falta poppler: corre ./instalar en la carpeta de este programa")


def busca_imagen(limpio: str, trabajo: Path, original: Path):
    """La ruta de la imagen; como LaTeX, acepta el nombre sin extensión."""
    if limpio.startswith("nota_files/"):
        return trabajo / limpio
    base = original.parent / limpio
    if base.is_file():
        return base
    for d in (original.parent, *(p for p in original.parent.iterdir() if p.is_dir() and not p.name.startswith("."))):
        for t in ("", ".svg", ".pdf", ".png", ".jpg", ".jpeg"):
            if (d / (limpio + t)).is_file():
                return d / (limpio + t)
    return base


def pon_imagenes(cuerpo, trabajo: Path, original: Path, con_root: bool):
    """Anota cada imagen con su tamaño y devuelve la lista de archivos que hay que publicar."""
    archivos, faltan, graficas, huellas, insumos, vivas = {}, [], 0, {}, {}, {}
    for im in cuerpo.find_all(["img", "embed"]):
        im.name = "img"
        src = im.get("src", "")
        if re.match(r"(https?:)?//|data:", src):
            im["loading"] = "lazy"; continue
        from urllib.parse import unquote
        limpio = unquote(src.split("?")[0])
        ruta = busca_imagen(limpio, trabajo, original)
        if not ruta.exists():
            faltan.append(limpio); im["alt"] = f"Falta la imagen {limpio}"
            insumos.update({str(ruta) + t: None for t in ("", ".pdf", ".png", ".svg", ".jpg")}); continue      # cuando aparezca, la nota se relee
        ruta = ruta.resolve(); lienzo = ruta.with_suffix(".json")
        if trabajo.resolve() not in ruta.parents:
            for p in (ruta, lienzo):
                insumos[str(p)] = [p.stat().st_mtime_ns, p.stat().st_size] if p.exists() else None
        if ruta.suffix.lower() in (".pdf", ".eps"):
            ruta = como_svg(ruta, trabajo).resolve()
        fig = im.find_parent("figure")
        base = slug((fig.get("id") if fig and fig.get("id") else ruta.stem).replace("fig-", "", 1))
        datos = ruta.read_bytes(); h = hashlib.sha1(datos).hexdigest()[:8]
        nombre = f"{base}.{h}{ruta.suffix.lower()}"
        archivos[nombre] = str(ruta)
        viejo = {k: im.get(k) for k in ("alt", "style", "width", "title")}
        im.attrs = {"src": "img/" + nombre, "loading": "lazy", "decoding": "async", **{k: v for k, v in im.attrs.items() if k in ("data-p", "data-s", "data-marca")}}
        if re.fullmatch(r"\d+", viejo.get("width") or "") and im.find_parent("section", class_="lam"): im["data-px"] = viejo["width"]
        m = re.search(r"width:\s*([\d.]+)%", viejo.get("style") or "") or re.match(r"([\d.]+)%", viejo.get("width") or "")
        try:
            if ruta.suffix.lower() == ".svg":
                w, hh = (round(float(x) * 4 / 3) for x in re.search(r'<svg[^>]*?\swidth="([\d.]+)(?:pt)?"[^>]*?\sheight="([\d.]+)', datos[:3000].decode("utf-8", "ignore"), re.S).groups())
                clase = "grafica"
            else:
                w, hh, clase = clase_imagen(ruta)
            im["width"], im["height"] = str(w), str(hh)
        except Exception:
            w, hh, clase = None, None, "grafica" if ruta.suffix.lower() == ".svg" else "foto"
        im["class"] = clase
        graficas += 1
        etq = fig.select_one(".etq").get_text() if fig and fig.select_one(".etq") else ""
        im["alt"] = viejo.get("alt") or (f"{etq} (descrita en el pie)" if etq else "")
        if fig:
            if w and hh and w / hh > 1.9 and w >= 1100 and "sub" not in fig.get("class", []):
                fig["class"] = "fig ancha"
            if m and float(m[1]) < 100:
                im["data-ancho"] = m[1]
            if con_root and clase == "grafica" and ruta.suffix.lower() == ".png":
                huellas[nombre] = lienzos.huella(datos)
        # c.SaveAs("figura.json") junto a figura.pdf o figura.png: la gráfica también queda viva
        if lienzo.exists() and lienzo.parent == original.parent or lienzo.exists() and str(lienzo) in insumos:
            j = lienzo.read_text(encoding="utf-8", errors="replace")
            if '"TCanvas"' in j or "TCanvasWebSnapshot" in j:
                clave = hashlib.sha1(j.encode()).hexdigest()[:16]; huellas[nombre], vivas[clave] = clave, j
    return archivos, faltan, graficas, huellas, insumos, vivas


def peso(sec):
    """(palabras, minutos) de un pedazo, en un solo recorrido: las fórmulas, figuras y celdas cuentan aparte."""
    pal = ec = fi = cod = 0; pila = [(sec, True, False)]
    while pila:
        t, se_lee, en_figura = pila.pop(); junto = ""
        for h in (*t.contents, None):
            if type(h) is NavigableString:
                junto += h; continue
            if se_lee: pal += len(junto.split())
            junto = ""
            if not isinstance(h, Tag): continue
            c = clases(h); ec += "ec" in c; fi += h.name == "figure"; cod += h.name == "details" and "codigo" in c
            if "m" in c or "ec" in c: continue
            calla = h.name == "pre" or "leer" in c or "al-margen" in c or h.name == "table" and en_figura
            pila.append((h, se_lee and not calla, en_figura or h.name == "figure"))
    return pal, pal / 190 + ec * 0.18 + fi * 0.25 + cod * 0.06


def cuenta(cuerpo):
    """Secciones con su peso de lectura: con ellas se dibuja el mapa de la nota."""
    secciones, total_pal, total_min = [], 0, 0.0
    tops = cuerpo.find_all("section", class_="n1", recursive=True)
    nivel = 1
    if not tops:
        tops, nivel = cuerpo.find_all("section", class_="n2"), 2
    for sec in tops:
        h = sec.find(re.compile("^h[2-6]$"))
        tit = BeautifulSoup(_interior(h), "html.parser")
        for n in tit.select(".num"):
            n.decompose()
        pal, mins = peso(sec)
        total_pal += pal; total_min += mins
        subs = []
        for s2 in sec.find_all("section", class_=f"n{nivel + 1}"):
            h2 = BeautifulSoup(_interior(s2.find(re.compile("^h[2-6]$"))), "html.parser")
            for n in h2.select(".num"):
                n.decompose()
            subs.append({"id": s2.get("id"), "num": s2.get("data-num"), "titulo": str(h2).strip(), "min": round(peso(s2)[1], 3)})
        secciones.append({"id": sec.get("id"), "num": sec.get("data-num"), "titulo": str(tit).strip(),
                          "min": round(mins, 3), "subs": subs})
    if not tops:
        total_pal, total_min = peso(cuerpo)
    return secciones, total_pal, total_min


# ------------------------------------------------------------------ 4. todo junto

APOYO = {".tex", ".bib", ".sty", ".cls", ".tikz", ".qmd", ".md", ".csv", ".dat", ".txt", ".json", ".py", ".csl", ".yml"}


def apoyos(ruta: Path) -> list:
    """Los archivos que la nota nombra (\\input, bibliografía, include, datos): si uno cambia, hay que releerla."""
    if ruta.suffix == ".ipynb": return []
    junto, usados = ruta.parent, set()
    if ruta.suffix == ".tex":
        import leer_tex
        texto = leer_tex.junta(ruta, usados=usados)
    else:
        texto = ruta.read_text(encoding="utf-8", errors="replace")
    nombra = lambda p: p.name in texto or ruta.suffix == ".tex" and re.search(r"[{,/]\s*" + re.escape(p.stem) + r"\s*[},]", texto)
    candidatos = [p for p in junto.iterdir() if p.suffix in APOYO]
    for t in set(re.findall(r"[{\"' ]([^{}\"'\s,]{1,200}/[^{}\"'\s,]{1,200})(?=[}\"' ,])", texto)):        # en una subcarpeta
        candidatos += [q for q in (junto / t, junto / (t + ".bib"), junto / (t + ".sty")) if q.suffix in APOYO]
    for p in candidatos:
        try:
            if p != ruta and p.is_file() and (p.parent != junto or nombra(p)): usados.add(p)
        except OSError: pass
    return sorted(usados)


def firma(ruta: Path, opciones: dict, otros: list) -> str:
    h = hashlib.sha1(VERSION.encode() + MOTOR)
    h.update(json.dumps(opciones, sort_keys=True).encode())
    for p in [ruta, *otros]:
        h.update(p.read_bytes())
    return h.hexdigest()


_intentadas = set()                                         # notas a medias que en esta corrida ya se volvieron a intentar


def lee(ruta: Path, obra: Path, opciones: dict = None, avisa=print) -> dict:
    """Devuelve la nota lista para componer; usa lo guardado si el original no ha cambiado."""
    opciones = opciones or {}
    ruta = ruta.resolve()
    if not ruta.exists():
        raise NotaError(f"No encuentro el archivo {ruta}")
    if ruta.suffix not in TIPOS:
        raise NotaError(f"No sé leer archivos {ruta.suffix or 'sin extensión'}; sirven {', '.join(TIPOS)}.")
    otros = apoyos(ruta); sello, guardado = firma(ruta, opciones, otros), obra / "nota.json"
    if guardado.exists():
        n = json.loads(guardado.read_text())
        if n.get("firma") == sello and not (n.get("a_medias") and str(ruta) not in _intentadas) and all(Path(p).exists() for p in n["archivos"].values()) and all(
                ([Path(p).stat().st_mtime_ns, Path(p).stat().st_size] if Path(p).exists() else None) == m for p, m in n.get("insumos", {}).items()):
            return n
    trabajo = obra / "trabajo"; _intentadas.add(str(ruta))
    trabajo.mkdir(parents=True, exist_ok=True)         # se escribe encima; no se borra nada
    macros, avisos = {}, []
    if ruta.suffix == ".tex":
        import leer_tex
        datos, cuerpo, meta, macros, avisos = leer_tex.convierte(ruta, trabajo)
        interactivas, root = {}, False
    else:
        if ruta.suffix == ".ipynb":
            meta, interactivas, root = prepara_ipynb(ruta, trabajo, opciones); archivo = "nota.ipynb"
        else:
            meta, interactivas, root = prepara_qmd(ruta, trabajo, opciones); archivo = "nota.qmd"
        registro = corre_quarto(archivo, trabajo, ruta)
        avisos += [f"referencia sin destino: @{x}" for x in sorted(set(re.findall(r"Unable to resolve crossref @?([\w-]+)", registro)))]
        for p in sorted((trabajo / "lienzos").glob("*.png")) if (trabajo / "lienzos").exists() else []:
            if p.with_suffix(".json").exists():
                interactivas[lienzos.huella(p.read_bytes())] = p.with_suffix(".json").read_text()
        datos, cuerpo, s = normaliza((trabajo / "nota.html").read_text(encoding="utf-8"))
        if es_presentacion(meta) is not None:
            cuerpo, pase = laminas.de_quarto(cuerpo, es_presentacion(meta), meta, datos, Limpieza(s)); meta = {**meta, "pase": pase}
    pase = meta.get("pase"); firman = datos.get("firman") or []; inst = datos.get("institucion") or (instituciones(meta) if pase and ruta.suffix != ".tex" else [])
    cab = {k: BeautifulSoup(datos[k], "html.parser") for k in ("titulo", "subtitulo", "resumen")}
    defs, errores, bloques, todas = pon_formulas([cuerpo, *cab.values()], trabajo, macros, bool(meta.get("physics")), pase)
    for tex, e in errores:
        avisos.append(f"fórmula con error ({e}): {tex[:70]}")
    archivos, faltan, graficas, huellas, insumos, vivas = pon_imagenes(cuerpo, trabajo, ruta, root or bool(interactivas))
    interactivas.update(vivas)
    avisos += [f"falta la imagen {f}" for f in faltan]
    if pase:
        laminas.remata(cuerpo, pase, meta.get("imagenes") or {}, archivos); secciones, palabras, minutos = laminas.cuenta(cuerpo, pase)
    else:
        secciones, palabras, minutos = cuenta(cuerpo)
    lz = obra / "lienzos"; lz.mkdir(exist_ok=True)
    for k, j in interactivas.items():
        (lz / f"{k}.json").write_text(j)
    nota = {
        "firma": sello, "fuente": str(ruta), "tipo": ruta.suffix[1:],
        "titulo": str(cab["titulo"]) or ruta.stem.replace("_", " "), "subtitulo": str(cab["subtitulo"]),
        "titulo_plano": _texto(BeautifulSoup(datos["titulo"], "html.parser")) or ruta.stem.replace("_", " "),
        "subtitulo_plano": _texto(BeautifulSoup(datos["subtitulo"], "html.parser")),
        "resumen_plano": _texto(BeautifulSoup(datos["resumen"], "html.parser")),
        "autor": datos["autor"], "fecha": datos["fecha"] or datetime.date.fromtimestamp(ruta.stat().st_mtime).isoformat(),
        "orden": next((d for d in [datos["fecha"][:10]] if re.match(r"\d{4}-\d\d-\d\d$", d)), datetime.date.fromtimestamp(ruta.stat().st_mtime).isoformat()),
        "resumen": str(cab["resumen"]), "idioma": str(meta.get("lang", "es")),
        "cuerpo": "".join(str(x) for x in cuerpo.contents).strip(), "simbolos": defs, "secciones": secciones,
        "archivos": archivos, "huellas": huellas, "insumos": insumos, "apoyos": [str(p) for p in otros], "usa_root": root or bool(vivas), "de_root": meta.get("de_root", []), "avisos": avisos,
        "cuentas": {"palabras": palabras, "minutos": max(1, round(minutos)), "minutos_exactos": round(minutos, 3),
                    "secciones": len(secciones), "graficas": graficas, "ecuaciones": bloques, "formulas": todas},
    }
    if any(a.startswith(("hay dibujos de TikZ", "no pude compilar el dibujo", "a tu LaTeX le falta")) for a in avisos):
        nota["a_medias"] = True                             # quizá mañana ya tengas el LaTeX que le faltó
    if pase:
        nota["pase"] = {"razon": pase["razon"], "letra": pase["letra"], "laminas": len(pase["laminas"]), "firman": firman, "institucion": inst, "sin_fecha": bool(datos.get("sin_fecha")), "con_secciones": pase["con_secciones"]}
        nota["cuentas"]["secciones"] = len(secciones) if pase["con_secciones"] else 0
    guardado.write_text(json.dumps(nota, ensure_ascii=False))
    return nota


if __name__ == "__main__":
    import sys, time
    t = time.time()
    n = lee(Path(sys.argv[1]), Path(sys.argv[2]))
    print({k: (v if len(str(v)) < 300 else f"…{len(str(v))} caracteres") for k, v in n.items()}, f"{time.time() - t:.1f} s")
