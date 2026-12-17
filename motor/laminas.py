"""Arma las láminas de una presentación, venga de Beamer o de Quarto.

Cada lámina es una <section class="lam"> con sus pasos: data-p dice en cuáles se ve algo (deja su hueco),
data-s en cuáles existe (sin hueco, como \\only) y data-a en cuáles se resalta. La página sale en el
último paso, así se lee completa en un teléfono, en papel o sin JavaScript; tema/pase.js la presenta.
"""
import re

from bs4 import BeautifulSoup, NavigableString, Tag

EN_LINEA = {"span", "em", "strong", "a", "code", "img", "br", "sub", "sup", "b", "i", "u", "s", "del", "small", "q", "mark"}
FIJAS = re.compile(r"^bm(crudo|indice|refs|aire|corte)(-|$)")
NADA, MIXTO = object(), object()
TAMANOS = {"tiny", "scriptsize", "footnotesize", "small", "normalsize", "large", "Large", "LARGE", "huge", "Huge"}


# ------------------------------------------------------------------ pasos

def en(rangos, n) -> frozenset:
    return frozenset(k for k in range(1, n + 1) if any(a <= k and (b is None or k <= b) for a, b in rangos))


def escrito(pasos) -> str:
    """{2, 3, 4, 6} → «2-4,6»"""
    fuera = []
    for k in sorted(pasos):
        if fuera and fuera[-1][1] == k - 1: fuera[-1][1] = k
        else: fuera.append([k, k])
    return ",".join(str(a) if a == b else f"{a}-{b}" for a, b in fuera)


def leido(t: str, n: int) -> frozenset:
    """«2-,5» → {2, 3…}; al revés de escrito."""
    r = [x.partition("-") for x in (t or "").split(",") if x.strip()]
    return en([[int(a or 1), int(b) if b else None if g else int(a)] for a, g, b in r], n)


def clases(t) -> list:
    c = t.get("class") or []; return c.split() if isinstance(c, str) else list(c)


def pon_clase(t, *cs):
    t["class"] = list(dict.fromkeys([*clases(t), *cs]))


def num(t, pre="bmk"):
    """El número de la marca que hay en este elemento, si es una."""
    if not isinstance(t, Tag): return None
    i = t.get("id") or ""
    if pre == "bmk" and i.startswith("bmk") and i[3:].isdigit(): return int(i[3:])
    return next((int(m[1]) for c in clases(t) if (m := re.fullmatch(r"bm(?:caja|columna|columnas|envuelto|titulo|sub|multi|indice)-(\d+)", c))), None) if pre != "bmk" else None


def es_hoja(t):
    if isinstance(t, NavigableString): return bool(t.strip()) and type(t) is NavigableString
    return t.name in ("img", "embed", "hr", "pre", "svg", "video") or "math" in clases(t) or any(FIJAS.match(c) for c in clases(t))


def resuelve(lam, M, n, nuevo):
    """Lee las marcas de una lámina y deja en cada elemento en qué pasos se ve. n: cuántos pasos tiene."""
    todo = frozenset(range(1, n + 1)); propios = {}         # elemento → [(cómo, pasos)]
    def de_capas(t, capas):
        for c, r in capas or []:
            if c == "a": t["data-a"] = escrito(en(r, n)); pon_clase(t, "alerta")
            else: propios.setdefault(id(t), []).append((c, en(r, n)))
    for t in lam.find_all(True):
        k = num(t); m = M.get(k) if k else None
        if m and m["t"] == "li":
            li = t.find_parent(["li", "dd"])
            if li is None or lam not in li.parents: continue
            de_capas(li, m["capas"]); d = li.find_previous_sibling() if li.name == "dd" else None
            if d is not None and d.name == "dt": de_capas(d, m["capas"])
        k = num(t, "clase"); m = M.get(k) if k else None
        if m and m.get("capas"): de_capas(t, m["capas"])
    estado, abiertas, hojas = todo, [], []
    for t in list(lam.descendants):
        k = num(t)
        if k and M[k]["t"] in ("estado", "abre", "cierra"):
            m = M[k]
            if m["t"] == "estado": estado = todo if m["v"] is None else en(m["v"], n)
            elif m["t"] == "abre": abiertas.append((k, m["que"], en(m["v"], n) if m["que"] in "sp" else m["v"]))
            else: abiertas = [a for a in abiertas if a[0] != m["de"]]
            continue
        if not es_hoja(t) or any(p is not lam and isinstance(p, Tag) and es_hoja(p) for p in t.parents if lam in p.parents or p is lam): continue
        v = {"p": estado, "s": todo, "t": None, "c": None, "n": None}
        for _, que, x in abiertas: v[que] = v[que] & x if que in "sp" else x
        for p in t.parents:
            for que, x in propios.get(id(p), ()): v[que] = v[que] & x
            if p is lam: break
        hojas.append((t, v))
    for que in "sptcn":
        de = {id(t): (None if v[que] is None or que in "sp" and v[que] >= todo else v[que]) for t, v in hojas}
        if any(x is not None for x in de.values()): reparte(lam, de, que, nuevo, raiz=True)
    for t in lam.find_all(True):                            # las marcas ya dijeron lo suyo
        k = num(t)
        if not k or t.parent is None: continue
        m = M[k]
        if m["t"] != "como": t.unwrap(); continue
        del t["id"]; c = m["clase"]
        if c.startswith("#"): pon_clase(t, "color"); t["style"] = f"--c:{c}"
        else: pon_clase(t, c)
        if m.get("a"): t["data-a"] = escrito(en(m["a"], n))
    limpia(lam)


def reparte(t, de, que, nuevo, raiz=False):
    """Pone el valor en el elemento más grande que lo comparte entero; si no, en cada pedazo."""
    if es_hoja(t) or isinstance(t, NavigableString): return de.get(id(t), NADA)
    hijos = [(h, reparte(h, de, que, nuevo)) for h in list(t.contents)]
    valores = {v for _, v in hijos if v is not NADA}
    if not valores: return NADA
    if len(valores) == 1 and MIXTO not in valores and not raiz: return valores.pop()
    grupo = []                                              # pedazos seguidos de un renglón con el mismo valor: un solo span
    def cierra():
        while grupo and grupo[-1][1] is NADA: grupo.pop()
        if grupo:
            s = nuevo("span"); grupo[0][0].insert_before(s)
            for h, _ in grupo: s.append(h.extract())
            aplica(s, grupo[0][1], que, nuevo)
        grupo.clear()
    for h, v in hijos:
        linea = isinstance(h, NavigableString) or h.name in EN_LINEA
        if v is NADA and grupo and linea: grupo.append((h, v)); continue
        if v is NADA or v is None or v is MIXTO or not linea or grupo and grupo[0][1] != v: cierra()
        if v is NADA or v is None or v is MIXTO: continue
        if linea: grupo.append((h, v))
        else: aplica(h, v, que, nuevo)
    cierra()
    return MIXTO


def aplica(t, v, que, nuevo):
    if que in "sp":
        if t.name in ("td", "th") and que == "s":           # una celda que se va descuadra la tabla: se va su contenido
            s = nuevo("span")
            for h in list(t.contents): s.append(h.extract())
            t.append(s); t = s
        if not v: t.decompose() if que == "s" else t.__setitem__("data-p", "0")
        else: t["data-" + que] = escrito(v)
    elif que == "t": pon_clase(t, "t-" + {"LARGE": "LARGE", "Large": "Large", "Huge": "Huge"}.get(v, v))
    elif que == "n": pon_clase(t, v)
    elif v.startswith("#"): pon_clase(t, "color"); t["style"] = f"--c:{v}"
    else: pon_clase(t, v)


def limpia(lam):
    """Sin párrafos vacíos ni renglones de tabla que solo tenían una marca."""
    for x in lam.find_all(["p", "div", "span", "tr"]):
        if x.parent is None or x.get_text(strip=True) or x.find(["img", "embed", "hr", "pre", "video", "svg"]) or x.get("id") or x.get("data-cites") or x.find(attrs={"data-cites": True}): continue
        if x.name == "div" and (clases(x) or x.find(class_=FIJAS)): continue
        if x.name == "tr" and len(x.find_all(["td", "th"])) > 1 and not x.get("data-p"): continue
        if x.name in ("p", "span") and x.find("br") and x.name == "span": continue
        x.decompose()
    for li in lam.find_all(["li", "dd", "td", "th"]):
        hs = [h for h in li.contents if isinstance(h, Tag) or str(h).strip()]; ps = [h for h in hs if isinstance(h, Tag) and h.name == "p"]
        if len(ps) == 1 and hs[0] is ps[0] and (li.name != "li" or all(isinstance(h, Tag) and h.name in ("ul", "ol", "p") for h in hs)):
            p = ps[0]
            for k in ("data-p", "data-s", "data-a"):
                if p.get(k): break
            else: p.unwrap()
    lam.smooth()


def hereda(viejo, nuevo):
    """Al cambiar un elemento por otro, el nuevo se ve en los mismos pasos."""
    for k in ("data-p", "data-s", "data-a"):
        if viejo is not None and viejo.get(k) and not nuevo.get(k): nuevo[k] = viejo[k]
    return nuevo


# ------------------------------------------------------------------ de las marcas de Beamer a las láminas

def antes(cuerpo, pase, L):
    """Justo después de pandoc: pasos e imágenes, para que lo demás se trate como en una nota."""
    M = pase.marcas
    for im in cuerpo.find_all(["img", "embed"]):
        k = re.fullmatch(r"bmimg-(\d+)", im.get("src", ""))
        if not k: continue
        im.name = "img"; m = M[int(k[1])]; im.attrs = {"src": m["src"]}; im["data-marca"] = k[1]
        if m.get("dibujo"):
            hojas = pase.dibujante.hechos.get(m["src"], [])
            if not hojas: im.decompose(); continue
            tramos = []                                     # un dibujo con pasos: una imagen por cada paso que cambia
            for s, h in enumerate(hojas, 1):
                x = open(h, "rb").read()
                if tramos and tramos[-1][2] == x: tramos[-1][1] = s
                else: tramos.append([s, s, x, h])
            im["src"] = tramos[0][3]
            if len(tramos) > 1:
                tramos[-1][1] = None; im["data-s"] = f"1-{tramos[0][1]}"; ultimo = im
                for a, b, _, h in tramos[1:]:
                    otra = L.nuevo("img", None, src=h); otra["data-marca"] = k[1]; otra["data-s"] = f"{a}-{b or ''}"; ultimo.insert_after(otra); ultimo = otra
    for l in pase.laminas:
        d = cuerpo.find("div", class_=f"bmlamina-{l.n}")
        if d is None: continue
        for im in d.find_all("img", attrs={"data-s": True}): im["data-s"] = escrito(leido(im["data-s"], l.tope))
        resuelve(d, M, l.tope, L.nuevo)


def grupo_imagenes(cuerpo, L):
    """Imágenes solas en un párrafo: una es una figura; varias, una fila; las de un dibujo con pasos, una encima de otra."""
    for p in cuerpo.find_all("p"):
        ims = p.find_all("img")
        if not ims or p.get_text(strip=True) or p.find_parent("figure"): continue
        fila = hereda(p, L.nuevo("div", "fila")); visto = {}
        for im in ims:
            s = im.parent if im.parent is not p and im.parent.name == "span" else None
            f = L.nuevo("figure", "fig"); la = L.nuevo("div", "lamina"); hereda(im, f)
            q = s
            while q is not None and q is not p: hereda(q, f); q = q.parent
            for k in ("data-p", "data-s", "data-a"): im.attrs.pop(k, None)
            la.append(im.extract()); f.append(la); fila.append(f); visto.setdefault(im.get("data-marca"), []).append(f)
        if len(visto) == 1 or len(fila.contents) == 1 or all(f.get("data-s") for f in fila.contents):
            for f in list(fila.contents): hereda(fila, f); p.insert_before(f.extract())
            p.decompose()
        else: p.replace_with(fila)


def final(cuerpo, pase, L, dice):
    """Después de tratar el contenido como en una nota: arma las láminas y las junta por secciones."""
    M, s = pase.marcas, L.s
    for d in cuerpo.find_all("div", class_=re.compile(r"^bm(caja|columnas|columna|multi|envuelto)-\d+$")):
        k = num(d, "clase"); m = M[k]; t = m["t"]
        if t == "envuelto":
            h = d.find(True, recursive=False)
            if h is not None: hereda(d, h); d.unwrap()
            continue
        if t == "caja":
            n = hereda(d, L.nuevo("section", "recuadro" + (f" r-{m['clase']}" if m["clase"] else ""))); r = d.find("div", class_="bmrotulo")
            if r is not None:
                q = [h for h in r.contents if isinstance(h, Tag) or str(h).strip()]
                if len(q) == 1 and isinstance(q[0], Tag) and q[0].name == "p": q[0].unwrap()
                b = L.nuevo("b")
                for h in list(r.contents): b.append(h.extract())
                c = L.nuevo("header"); c.append(b); n.append(c); r.decompose()
            for h in list(d.contents): n.append(h.extract())
            d.replace_with(n); continue
        if t == "multi": d["class"] = "multi"; d["style"] = f"columns:{m['k']}" if str(m["k"]).isdigit() else "columns:2"; continue
        d["class"] = ["columnas" if t == "columnas" else "columna"] + ([f"a-{m['alinea']}"] if m.get("alinea") in ("t", "c", "b") else [])
        if t == "columna" and m.get("w"): d["style"] = f"--w:{m['w']:.4g}%"; d["data-w"] = f"{m['w'] / 100:.3g}"
    for d in cuerpo.find_all("div", class_=re.compile(r"^bmcrudo-\d+$")):
        forma, x = pase.crudos[int(d["class"][0].split("-")[1]) - 1]; d.replace_with(hereda(d, codigo(forma, x, L)))
    for d in cuerpo.find_all("div", class_="bmaire"): d["class"] = "aire"
    if not pase.numera_teoremas:
        for b in cuerpo.select(".teorema > header > b"):
            x = re.sub(r"\s+[\d.]+$", "", b.get_text())
            if x != b.get_text(): b.string = x
    citadas = {a["href"][1:] for a in cuerpo.select("a.ref[href^='#']")}
    if not pase.numera_figuras:
        for e in cuerpo.select("figcaption > .etq"):
            if e.find_parent("figure").get("id") not in citadas: e.string = re.sub(r"\s+\d+$", "", e.get_text())
    tabla = cuerpo.find("table"); items, vistas = [], {l.n: l for l in pase.laminas}
    for d in list(cuerpo.children):
        if not isinstance(d, Tag): continue
        c = (clases(d) or [""])[0]; m = re.fullmatch(r"bm(nivel|subnivel|lamina)-(\d+)(?:-(\d+))?", c)
        if not m: continue
        if m[1] == "nivel":
            q = pase.secciones[int(m[2])]; q["html"] = interior(d); items.append({"t": "seccion", "titulo": q["html"], "subs": [], "etiqueta": q["etiqueta"], "suelta": q["suelta"]})
        elif m[1] == "subnivel": items[-1 if items and items[-1]["t"] == "seccion" else next(i for i in range(len(items) - 1, -1, -1) if items[i]["t"] == "seccion")]["subs"].append({"titulo": interior(d), "antes_de": len(items)})
        else:
            l = vistas[int(m[2])]; items.append(de_beamer(d, l, pase, L))
    refs = cuerpo.select_one("section.bibliografia"); notas = cuerpo.select_one("section.pie-notas")
    return arma(items, L, dice, notas=notas, refs=refs, papel=pase.papel, letra=pase.letra, tapado=pase.tapado, indices={k: m for k, m in M.items() if m["t"] == "indice"})


def de_beamer(d, l, pase, L):
    """Una lámina, en la forma que entiende arma()."""
    cab = {"titulo": [], "sub": []}
    for k, pre in (("titulo", "bmtitulo-"), ("sub", "bmsub-")):
        for x in d.find_all("div", class_=re.compile("^" + pre)):
            r = pase.marcas[num(x, "clase")]["v"]; cab[k].append((None if r == [[1, None]] else escrito(en(r, l.tope)), interior(x))); x.decompose()
    ve = sorted(en(l.ve, l.tope)) if l.ve is not None else list(range(1, l.tope + 1))
    if l.ve is not None and not ve: ve = [l.ve[0][0]]
    ops = l.opciones; tipo = l.tipo
    if tipo == "refs": tipo = ""
    return {"t": "lamina", "n": l.n, "titulos": cab["titulo"], "subs": cab["sub"], "nodos": list(d.contents), "tipo": tipo, "nivel": getattr(l, "nivel", ""), "pasos": ve,
            "ids": l.etiquetas, "alinea": next((x for x in "tbc" if x in ops), ""), "parte": "allowframebreaks" in ops or bool(d.find("div", class_="bmcorte")), "llena": "destaca" if "standout" in ops else "llena" if "plain" in ops else "", "sub": l.sub,
            "sin_numero": "noframenumbering" in ops}


# ------------------------------------------------------------------ de las láminas a la página

def interior(t) -> str:
    hs = [h for h in t.contents if isinstance(h, Tag) or str(h).strip()]
    if len(hs) == 1 and isinstance(hs[0], Tag) and hs[0].name == "p": t = hs[0]
    return "".join(str(x) for x in t.contents).strip()


def llano(h: str) -> str:
    return re.sub(r"\s+", " ", BeautifulSoup(h, "html.parser").get_text()).strip()


def renglones(t) -> float:
    """Cuánto ocupa, más o menos, en renglones de una lámina: solo para partir las que llevan allowframebreaks."""
    if isinstance(t, NavigableString): return len(t.strip()) / 80
    if t.name in ("figure", "img") or t.find("img"): return 8
    if t.name == "table" or t.find("table"): return 1.2 * len(t.find_all("tr")) + 1
    if t.name == "pre" or t.find("pre"): return t.get_text().count("\n") * .8 + 1.5
    if "bmcorte" in clases(t): return 0
    return sum(max(1, -(-len(x.get_text()) // 80)) for x in (t.find_all("li") or [t])) + 2 * len(t.select("span.math.display")) + .4


def parte(nodos, L, tope=13.5):
    """Reparte el contenido en varias láminas, como allowframebreaks; una lista larga se corta entre puntos."""
    hojas, lleno = [[]], 0.0
    for x in nodos:
        if not isinstance(x, Tag) and not str(x).strip(): continue
        if isinstance(x, Tag) and "bmcorte" in clases(x): hojas.append([]); lleno = 0; continue
        hijos = [h for h in x.contents if isinstance(h, Tag)] if isinstance(x, Tag) and (x.name in ("ul", "ol") or "refs" in clases(x)) else []
        if not hijos or lleno + renglones(x) <= tope:
            r = renglones(x)
            if hojas[-1] and lleno + r > tope: hojas.append([]); lleno = 0
            hojas[-1].append(x); lleno += r; continue
        lista, empieza = None, int(x.get("start", 1) or 1)
        for i, h in enumerate(hijos):
            r = renglones(h)
            if lista is None or lleno + r > tope:
                if lleno + r > tope and hojas[-1]: hojas.append([]); lleno = 0
                lista = L.nuevo(x.name); lista.attrs = {k: v for k, v in x.attrs.items() if k != "id"}; hojas[-1].append(lista)
                if x.name == "ol": lista["start"] = str(empieza + i)
            lista.append(h.extract()); lleno += r
    return [h for h in hojas if h] or [[]]


def arma(items, L, dice, notas=None, refs=None, papel=(16, 9), letra="11pt", tapado="", indices=None):
    """Devuelve (cuerpo, ficha de la presentación)."""
    s, cuerpo = L.s, L.s.new_tag("div"); h_lam = "h3" if any(it["t"] == "seccion" for it in items) else "h2"; donde, n, sec, laminas, destinos, secciones = cuerpo, 0, None, [], {}, []
    if refs is not None:                                    # la bibliografía, en su lámina
        lista = refs.find(class_="refs") or refs; sitio = next((x for it in items if it["t"] == "lamina" for h in it["nodos"] if isinstance(h, Tag) for x in ([h] if "bmrefs" in clases(h) else h.find_all("div", class_="bmrefs"))), None)
        if sitio is None:
            items.append({"t": "lamina", "titulos": [(None, dice["refs"])], "subs": [], "nodos": [lista.extract()], "tipo": "", "pasos": [1], "ids": [], "alinea": "t", "parte": True})
        else:
            it = next(it for it in items if it["t"] == "lamina" and any(h is sitio or isinstance(h, Tag) and sitio in h.descendants for h in it["nodos"])); lista.extract()
            if any(h is sitio for h in it["nodos"]): it["nodos"] = [lista if h is sitio else h for h in it["nodos"]]
            sitio.replace_with(lista) if sitio.parent is not None else None
            it["parte"] = True; it["alinea"] = it["alinea"] or "t"
    for it in items:
        if it["t"] == "seccion":
            k = len(secciones) + 1; cifra = None if it.get("suelta") else str(sum(bool(q["num"]) for q in secciones) + 1)      # \section* no lleva número ni sale en el índice
            sec = L.nuevo("section", "n1", id=f"s{k}"); cuerpo.append(sec); donde = sec
            if cifra: sec["data-num"] = cifra
            secciones.append({"id": f"s{k}", "num": cifra, "titulo": it["titulo"], "subs": [], "pag": n + 1, "partes": it["subs"], "min": 0})
            if it.get("etiqueta"): destinos[it["etiqueta"]] = f"s{k}"
            h = L.nuevo("h2"); h.append(L.nuevo("span", "num", cifra)) if cifra else None; [h.append(x) for x in list(BeautifulSoup(it["titulo"], "html.parser").contents)]; sec.append(h); continue
        hojas = parte(it["nodos"], L) if it["parte"] else [it["nodos"]]
        for j, nodos in enumerate(hojas):
            n += 1; tipo = it["tipo"]
            if not tipo and nodos and all(isinstance(x, Tag) and any(c.startswith("bmindice") for c in clases(x)) for x in nodos if isinstance(x, Tag) or str(x).strip()): tipo = "indice"
            como = ["lam"] + ([f"es-{tipo}"] if tipo else []) + ([f"a-{it['alinea']}"] if it.get("alinea") else []) + ([it["llena"]] if it.get("llena") else []) + (["tenue"] if tapado else [])
            lam = L.nuevo("section", None, id=f"l{n}"); lam["class"] = como; lam["data-n"] = str(n)
            pasos = it["pasos"]; lam["data-pasos"] = escrito(pasos); plano = L.nuevo("div", "plano"); lam.append(plano)
            tit = it["titulos"]; texto = next((h for r, h in reversed(tit)), "")
            for r, h in tit:
                if not llano(h) and "math" not in h: continue
                e = L.nuevo(h_lam, "titulo", h + (f' <span class="parte">({j + 1})</span>' if len(hojas) > 1 and j else ""))
                if r is not None: e["data-s"] = r
                plano.append(e)
            for r, h in it["subs"]:
                if not llano(h) and "math" not in h: continue
                e = L.nuevo("p", "subtitulo", h)
                if r is not None: e["data-s"] = r
                plano.append(e)
            if tipo == "seccion" and secciones and not tit:  # \sectionpage: el número y el nombre, en grande
                entera = (f'<span class="num">{secciones[-1]["num"]}</span>' if secciones[-1]["num"] else "") + secciones[-1]["titulo"]
                parte_de = it.get("nivel", "").startswith("sub") and it.get("sub") is not None and it["sub"] < len(secciones[-1]["partes"])
                if parte_de: plano.append(L.nuevo("p", "seccion-de", entera))
                plano.append(L.nuevo("h2", "titulo", secciones[-1]["partes"][it["sub"]]["titulo"] if parte_de else entera))
                texto = secciones[-1]["titulo"]
            cosas = L.nuevo("div", "cosas"); plano.append(cosas)
            for x in nodos: cosas.append(x.extract() if x.parent is not None else x)
            if tipo in ("portada", "seccion") and not (cosas.get_text(strip=True) or cosas.find(["img", "svg", "pre"])): cosas.decompose()
            if notas is not None: pies(lam, plano, notas, L)
            donde.append(lam)
            for e in it.get("ids", ()) if not j else (): destinos.setdefault(e, f"l{n}")
            if secciones: secciones[-1]["min"] += 1
            laminas.append({"id": f"l{n}", "n": n, "titulo": texto, "plano": llano(texto), "tipo": tipo, "sec": len(secciones), "parte": j, "pasos": len(pasos), "sub": it.get("sub"), "nivel": it.get("nivel", "")})
            if secciones and not tipo and llano(texto) and not j and not (secciones[-1]["subs"] and secciones[-1]["subs"][-1]["titulo"] == texto):
                secciones[-1]["subs"].append({"id": f"l{n}", "num": None, "titulo": texto, "min": 1, "pag": n})
    if secciones: secciones[0]["min"] += sum(1 for l in laminas if not l["sec"])
    else:                                                   # una plática corta, sin secciones: sus láminas hacen de secciones
        for x in laminas:
            t = cuerpo.find(id=x["id"])
            if x["tipo"] in ("portada", "indice"): continue
            pon_clase(t, "n1"); secciones.append({"id": x["id"], "num": None, "titulo": x["titulo"] or f"Lámina {x['n']}", "subs": [], "pag": x["n"], "min": 1})
    indice(cuerpo, secciones, laminas, indices or {}, L)
    for a in cuerpo.select("a[href^='#']"):                 # \hyperlink y \ref a una lámina
        d = destinos.get(a["href"][1:])
        if d: a["href"] = "#" + d; pon_clase(a, "ref")
    for t in cuerpo.find_all(["div", "span"], class_=re.compile("^bm(corte|refs)$")): t.decompose()
    ultimo_paso(cuerpo)
    return cuerpo, {"razon": round(papel[0] / papel[1], 4), "cm": papel[1], "letra": letra, "laminas": laminas, "secciones": secciones, "con_secciones": bool(secciones and secciones[0]["id"][0] == "s")}


def pies(lam, plano, notas, L):
    """Las notas al pie van en su lámina."""
    ol = L.nuevo("ol", "pies")
    for a in lam.select("a.llamada"):
        li = notas.find(id=a.get("href", "#")[1:])
        for m in a.find_next_siblings("span", class_="al-margen", limit=1): m.decompose()
        if li is None: continue
        for v in li.select("a.footnote-back"): v.decompose()
        x = L.nuevo("li", None, interior(li), id=li.get("id"), data_marca=a.get_text(strip=True)); q = a
        while q is not None and q is not lam: hereda(q, x); q = q.parent
        ol.append(x); li.decompose()
    if ol.contents: plano.append(ol)


def indice(cuerpo, secciones, laminas, indices, L):
    """\\tableofcontents: la lista de secciones con el número de su lámina, y la vigente resaltada."""
    for d in cuerpo.find_all("div", class_=re.compile(r"^bmindice-\d+$")):
        k = num(d, "clase"); m = indices.get(k, {"opciones": {}, "desde": None, "seccion": None}); v = m["opciones"]; ol = L.nuevo("ol", "contenido")
        actual = m["seccion"] if any(x.startswith("current") for x in v) else None
        cuales = v.get("sections"); pasos = int(cuerpo.find(id=d.find_parent("section", class_="lam")["id"])["data-pasos"].split("-")[-1].split(",")[-1])
        van = 0
        for i, q in enumerate(secciones):
            if q["id"][0] != "s" or not q["num"] or cuales and q["num"] not in {str(y) for a, _, b in (x.partition("-") for x in str(cuales).split(",")) for y in range(int(a or 1), int(b or (a if not _ else 99)) + 1)}: continue
            li = L.nuevo("li", "otra" if actual is not None and i != actual else None)
            li.append(L.nuevo("a", None, f'<span class="num">{q["num"]}</span><span>{q["titulo"]}</span><span class="guia"></span><span class="min">{q["pag"]}</span>', href="#" + q["id"]))
            if m["desde"]:
                r = frozenset(range(m["desde"] + van, pasos + 1)); van += 1
                if len(r) < pasos: li["data-p"] = escrito(r)
            partes = [x for x in q.get("partes", [])]
            if partes and "hideallsubsections" not in v and not (actual is not None and i != actual and any(x in v for x in ("hideothersubsections", "currentsubsection", "sectionstyle", "subsectionstyle"))):
                sub = L.nuevo("ul")
                for x in partes: sub.append(L.nuevo("li", None, x["titulo"]))
                li.append(sub)
            ol.append(li)
        d.replace_with(hereda(d, ol)) if ol.contents else d.decompose()


def ultimo_paso(cuerpo):
    """Como se ve sin JavaScript: cada lámina en su último paso."""
    for lam in cuerpo.find_all("section", class_="lam"):
        s = max(leido(lam["data-pasos"], 999) or {1}); hay = False
        for k, clase in (("data-p", "tapada"), ("data-s", "fuera"), ("data-a", "ahora")):
            for t in lam.find_all(attrs={k: True}):
                dentro = s in leido(t[k], s); t["class"] = [c for c in clases(t) if c != clase] + ([clase] if dentro == (k == "data-a") else [])
                hay = hay or not dentro and k != "data-a"
                if not t["class"]: del t["class"]
        if hay: lam["data-cambia"] = ""                     # algo de un paso anterior ya no está: en la lectura se puede volver a él


# ------------------------------------------------------------------ una presentación escrita en Quarto

def de_quarto(cuerpo, ops, meta, datos, L):
    """format: beamer o revealjs. La portada, las secciones y las láminas salen de los títulos, como en pandoc."""
    for x in cuerpo.select("div.notes, aside.notes"): x.decompose()
    for x in cuerpo.select("div.celda"):
        if not x.find_parent(["li", "td"]): x.unwrap()
    for sec in cuerpo.find_all("section", class_=re.compile(r"^n\d$")): sec["data-n"] = clases(sec)[0][1:]
    directo = lambda sec: any(not (isinstance(h, Tag) and (h.name == "section" and h.get("data-n") or re.match(r"h\d$", h.name))) and (isinstance(h, Tag) or str(h).strip()) for h in sec.contents)
    niveles = sorted(int(x["data-n"]) for x in cuerpo.find_all("section", attrs={"data-n": True}) if directo(x))
    nivel = int(ops.get("slide-level") or meta.get("slide-level") or (niveles[0] if niveles else 2)); beamer = ops["formato"] == "beamer"
    poco_a_poco = bool(ops.get("incremental", meta.get("incremental", False))); items, dice = [], {"refs": "Referencias"}
    if datos["titulo"]: items.append({"t": "lamina", "titulos": [], "subs": [], "nodos": [], "tipo": "portada", "pasos": [1], "ids": [], "alinea": "", "parte": False})
    if ops.get("toc", meta.get("toc")):
        items.append({"t": "lamina", "titulos": [(None, str(ops.get("toc-title") or meta.get("toc-title") or "Contenido"))], "subs": [], "nodos": [L.nuevo("div", "bmindice-0")], "tipo": "", "pasos": [1], "ids": [], "alinea": "", "parte": False})

    def lamina(titulo, nodos, ident=None, tipo="", clases=()):
        hojas, actual = [], []                              # --- empieza otra lámina
        for h in nodos:
            if isinstance(h, Tag) and h.name == "hr": hojas.append(actual); actual = []
            else: actual.append(h)
        for k, hs in enumerate([*hojas, actual]):
            if k and not any(isinstance(h, Tag) or str(h).strip() for h in hs): continue
            caja = L.nuevo("div")
            for h in hs: caja.append(h.extract())
            n = pasos_quarto(caja, L, poco_a_poco, beamer)
            items.append({"t": "lamina", "titulos": [(None, titulo)] if titulo and not k else [], "subs": [], "nodos": list(caja.contents), "tipo": tipo if not k else "", "pasos": list(range(1, n + 1)), "ids": [ident] if ident and not k else [], "alinea": "", "parte": False})

    def recorre(t):
        sueltos = []
        def suelta():
            if any(isinstance(h, Tag) or str(h).strip() for h in sueltos): lamina("", list(sueltos))
            sueltos.clear()
        for h in list(t.contents):
            if not isinstance(h, Tag): sueltos.append(h); continue
            if h.name in ("div", "main") and h.find("section", attrs={"data-n": True}): suelta(); recorre(h); continue
            if h.name == "section" and ("pie-notas" in clases(h) or "bibliografia" in clases(h)) or h.get("id") == "refs": continue
            if not (h.name == "section" and h.get("data-n")): sueltos.append(h); continue
            suelta(); k = int(h["data-n"]); e = h.find(re.compile(r"^h\d$"), recursive=False); titulo = interior(e) if e else ""
            if e: e.extract()
            dentro = [x for x in h.contents if not (isinstance(x, Tag) and x.name == "section" and x.get("data-n"))]; hijas = [x for x in h.contents if isinstance(x, Tag) and x.name == "section" and x.get("data-n")]
            if k < nivel:
                if k == 1: items.append({"t": "seccion", "titulo": titulo, "subs": [], "etiqueta": h.get("id")})
                lamina("" if k == 1 else titulo, dentro, None if k == 1 else h.get("id"), "seccion")
                for x in hijas: recorre(envuelta(x, L))
            elif k == nivel:
                for x in h.find_all("section", attrs={"data-n": True}): bloque(x, L, beamer)
                lamina(titulo, list(h.contents), h.get("id"))
        suelta()
    refs = cuerpo.find(id="refs"); caja = None
    if refs is not None:
        sec = refs.find_parent("section", attrs={"data-n": True}); refs.attrs = {"class": "refs"}
        for x in refs.find_all("div"): x.attrs = {"id": x.get("id"), "class": "entrada-ref"}
        if sec is None: caja = L.nuevo("section", "bibliografia"); caja.append(refs.extract())
    notas = cuerpo.find("section", class_="pie-notas")
    if notas is not None: notas.extract()
    recorre(cuerpo)
    for it in items:
        for x in [y for h in it.get("nodos", ()) if isinstance(h, Tag) for y in [h, *h.find_all("div")] if y.name == "div"]:
            c = clases(x)
            if "columns" in c: x["class"] = "columnas a-t"
            elif "column" in c:
                m = re.search(r"width:\s*([\d.]+)%", x.get("style", "")); x["class"] = "columna"; x.attrs.pop("style", None)
                if m: x["style"] = f"--w:{m[1]}%"; x["data-w"] = f"{float(m[1]) / 100:.3g}"
    ar = str(ops.get("aspectratio") or meta.get("aspectratio") or ("43" if beamer else "169")); from_ = PAPELES.get(ar, (16, 9))
    if not beamer and str(ops.get("width", "")).isdigit() and str(ops.get("height", "")).isdigit(): from_ = (9 * int(ops["width"]) / int(ops["height"]), 9)
    return arma(items, L, dice, notas=notas, refs=caja, papel=from_, letra=str(ops.get("fontsize") or meta.get("fontsize") or "11pt"), indices={0: {"opciones": {}, "desde": None, "seccion": None}})


PAPELES = {"43": (12.8, 9.6), "169": (16, 9), "1610": (16, 10), "149": (14, 9), "141": (14.85, 10.5), "54": (12.5, 10), "32": (13.5, 9)}


def envuelta(x, L):
    d = L.nuevo("div"); x.insert_before(d); d.append(x.extract()); return d


def bloque(sec, L, beamer):
    """Un título dentro de una lámina: en Beamer es un bloque; en revealjs, un subtítulo."""
    if sec.parent is None: return
    e = sec.find(re.compile(r"^h\d$"), recursive=False); titulo = interior(e) if e else ""
    if e: e.extract()
    if not beamer:
        sec.insert(0, L.nuevo("h4", None, titulo)); sec.unwrap(); return
    n = L.nuevo("section", "recuadro", id=sec.get("id"))
    if titulo: c = L.nuevo("header"); c.append(L.nuevo("b", None, titulo)); n.append(c)
    for h in list(sec.contents): n.append(h.extract())
    sec.replace_with(n)


def pasos_quarto(caja, L, poco_a_poco, beamer) -> int:
    """«. . .», .incremental y .fragment → los mismos pasos que en Beamer. Devuelve cuántos hay."""
    cuenta, propios, estado, hojas = 1, {}, {}, []
    listas = [x for x in caja.find_all(["ul", "ol"]) if (poco_a_poco or x.find_parent(class_="incremental")) and not x.find_parent(class_="nonincremental")]
    def toma():                                             # beamer: [<+->] empieza en el paso 1; revealjs: cada uno pide un clic
        nonlocal cuenta
        if beamer: cuenta += 1; return cuenta - 1
        cuenta += 1; return cuenta
    vigente, tope, li_de = 1, 1, {id(y) for x in listas for y in x.find_all("li", recursive=False)}
    for t in list(caja.descendants):
        if isinstance(t, Tag):
            if t.name == "p" and re.fullmatch(r"\.\s\.\s\.|…", t.get_text().strip()):
                cuenta += 1; vigente = cuenta; tope = max(tope, cuenta); t["data-fuera"] = ""; continue
            if id(t) in li_de or "fragment" in clases(t): propios[id(t)] = toma(); tope = max(tope, propios[id(t)])
        if not es_hoja(t) or any(isinstance(p, Tag) and (es_hoja(p) or p.get("data-fuera") is not None) for p in t.parents if caja in p.parents): continue
        desde = vigente
        for p in t.parents:
            desde = max(desde, propios.get(id(p), 1))
            if p is caja: break
        hojas.append((t, desde))
    todo = frozenset(range(1, tope + 1)); reparte(caja, {id(t): None if d <= 1 else frozenset(k for k in todo if k >= d) for t, d in hojas}, "p", L.nuevo, raiz=True) if tope > 1 else None
    for t in caja.find_all(attrs={"data-fuera": True}): t.decompose()
    return tope


# ------------------------------------------------------------------ al final: medidas y cuenta

ALTO = 33.8                                                 # la lámina mide esto de alto, en rem; el ancho sale de su proporción
CUERPO = {"8pt": 1.0, "9pt": 1.1, "10pt": 1.2, "11pt": 1.3, "12pt": 1.42, "14pt": 1.65, "17pt": 2.0, "20pt": 2.35}


def margen(razon): return 4.6 if razon > 1.5 else 3.5


def renglon(pase) -> float:
    """Ancho del texto de una lámina, en em."""
    return (ALTO * pase["razon"] - 2 * margen(pase["razon"])) / CUERPO.get(pase["letra"], 1.3)


def remata(cuerpo, pase, marcas, archivos):
    """Con las fórmulas ya dibujadas y las imágenes medidas: el tamaño de cada una, en proporción a la hoja de Beamer."""
    por_cm, texto = ALTO / pase["cm"], ALTO * .945    # \textheight es casi toda la hoja: 243 de 256 pt
    for im in cuerpo.find_all("img"):
        lam = im.find_parent("section", class_="lam")
        if lam is None: continue
        m = marcas.get(int(im.attrs.pop("data-marca", 0) or 0), {}); px = im.attrs.pop("data-px", None)
        try: w, h = float(im["width"]), float(im["height"])
        except (KeyError, ValueError): continue
        razon = w / h; pide = None
        for medida, a_lo_ancho in ((m.get("w"), True), (m.get("h"), False)):
            if not medida: continue
            if medida[0] == "%" and a_lo_ancho: v = ("%", medida[1])
            else: v = ("rem", (medida[1] * texto if medida[0] == "alto" else medida[1] / 100 * texto if medida[0] == "%" else medida[1] * por_cm) * (1 if a_lo_ancho else razon))
            pide = v if pide is None or pide[0] == "%" and v[0] == "rem" and a_lo_ancho is False and False else pide
        if pide is None:                                    # tamaño natural: puntos en un PDF, pulgadas en un PNG
            if px: cm = float(px) / 96 * 2.54
            elif im["src"].endswith(".svg"): cm = w * .75 * .03528
            else: cm = w / puntos(archivos.get(im["src"].split("/")[-1])) * 2.54
            pide = ("rem", cm * por_cm * m.get("escala", 1))
        tope = f"{24.5 * razon:.4g}rem"; talla = f"min({pide[1]:.4g}{pide[0]},{tope},100%)"
        f = im.find_parent("figure"); la = im.find_parent("div", class_="lamina")
        im.attrs.pop("data-ancho", None); im.attrs.pop("style", None)
        if m.get("giro"): im["style"] = f"rotate:{-float(m['giro']):g}deg" if re.fullmatch(r"-?[\d.]+", m["giro"]) else ""
        if la is None or len(la.find_all("img")) > 1 and not f.get("data-s"): im["style"] = f"width:{talla};" + im.get("style", "")
        elif f.find_parent("div", class_="fila"): f["style"] = f"--an:{talla}"
        else: la["style"] = f"--an:{talla}"
    ultimo_paso(cuerpo)


def puntos(ruta) -> float:
    """Puntos por pulgada de una imagen; LaTeX supone 72 si no lo dice."""
    from PIL import Image
    try: d = Image.open(ruta).info.get("dpi"); return float(d[0]) if d and d[0] > 1 else 72.0
    except Exception: return 72.0


def cuenta(cuerpo, pase):
    """Secciones con sus láminas; los títulos se leen de la página, ya con sus fórmulas dibujadas."""
    por_id = {t["id"]: t for t in cuerpo.find_all(["section", "div"], id=True)}
    def titulo(i):
        t = por_id.get(i); e = t.find(["h2", "h3"]) if t is not None else None
        if t is not None and "lam" in clases(t): e = (t.select(".plano > .titulo") or [None])[-1]
        if e is None: return None
        x = BeautifulSoup("".join(str(y) for y in e.contents), "html.parser")
        for y in x.select(".num, .parte"): y.decompose()
        return str(x).strip()
    for q in pase["secciones"]:
        q["titulo"] = titulo(q["id"]) or q["titulo"]; q.pop("partes", None)
        for x in q["subs"]: x["titulo"] = titulo(x["id"]) or x["titulo"]
    c = BeautifulSoup(str(cuerpo), "html.parser")
    for x in c.select(".leer, .ec, pre"): x.decompose()
    n = len(c.get_text(" ").split())
    return pase["secciones"], n, max(1, n / 130 + len(cuerpo.select("figure")) * .25)


# ------------------------------------------------------------------ código con colores que ya venía hecho en LaTeX

FICHAS = {"Alert": "al", "Annotation": "an", "Attribute": "at", "BaseN": "bn", "BuiltIn": "bu", "Char": "ch", "Comment": "co", "CommentVar": "cv", "Constant": "cn", "ControlFlow": "cf", "DataType": "dt", "DecVal": "dv",
          "Documentation": "do", "Error": "er", "Extension": "ex", "Float": "fl", "Function": "fu", "Import": "im", "Information": "in", "Keyword": "kw", "Operator": "op", "Other": "ot", "Preprocessor": "pp",
          "RegionMarker": "re", "SpecialChar": "sc", "SpecialString": "ss", "String": "st", "Variable": "va", "VerbatimString": "vs", "Warning": "wa"}
LETRAS = {"textbackslash": "\\", "textasciitilde": "~", "textasciicircum": "^", "textquotesingle": "'", "textgreater": ">", "textless": "<", "textbar": "|", "textasciigrave": "`", "textquotedbl": '"', "ldots": "…", "dots": "…", "VerbBar": "|", "quad": " "}


def sin_tex(t: str) -> str:
    """\\textbackslash{}n\\_x\\{ → \\n_x{"""
    t = re.sub(r"\\([\^~])\{\}", r"\1", t)
    t = re.sub(r"\\([A-Za-z]+)\s?(?:\{\})?", lambda m: LETRAS.get(m[1], ""), re.sub(r"\{([-'`\"<>,]+)\}", r"\1", t).replace("\\ ", " "))
    return re.sub(r"\\([{}_#%&$ \\])", r"\1", t)


def codigo(forma, x, L):
    """Highlighting (el que escribe Quarto) y semiverbatim → el mismo bloque de código que en una nota."""
    from tikz import hasta
    if forma != "Highlighting":
        x = re.sub(r"^\\begin\{\w+\*?\}(?:\[[^\]]*\])?\n?|\n?\\end\{\w+\*?\}$", "", x)
        for _ in range(6): x = re.sub(r"\\(?:only|uncover|visible|onslide|alert|structure|textbf|textit|emph|color|textcolor\{[^}]*\})(?:<[^>]*>)?\{((?:[^{}\\]|\\.)*)\}", r"\1", x)
        p = L.nuevo("pre", "salida", tabindex="0"); p.append(NavigableString(sin_tex(x).strip("\n"))); return p
    pre = L.nuevo("pre", "fuente" + (" larga" if max((len(sin_tex(re.sub(r"\\[A-Z]\w*?Tok\{", "", r))) for r in x.split("\n")), default=0) > 80 else ""), tabindex="0"); code = L.nuevo("code"); pre.append(code)
    for i, r in enumerate(x.strip("\n").split("\n")):
        l = L.nuevo("span", "l"); j = 0
        while j < len(r):
            m = re.compile(r"\\([A-Z]\w*?)Tok\{").match(r, j)
            if m:
                k = hasta(r, m.end() - 1); y = sin_tex(r[m.end():k - 1]); c = FICHAS.get(m[1])
                if c and y.strip(): q = L.nuevo("span", c); q.append(NavigableString(y)); l.append(q)
                else: l.append(NavigableString(y))
                j = k; continue
            m = re.compile(r"(?:(?!\\[A-Z]\w*?Tok\{)[\s\S])+").match(r, j); l.append(NavigableString(sin_tex(m[0]))); j = m.end()
        if i: code.append(NavigableString("\n"))
        code.append(l)
    return pre
