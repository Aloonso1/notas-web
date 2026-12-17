"""Arma las páginas: toma las notas ya leídas y les pone el diseño de tema/."""
import hashlib, html, json, math, os, re, shutil, zlib
from pathlib import Path

from bs4 import BeautifulSoup

from formulas import aligera
from leer import fecha_larga, slug

RAIZ = Path(__file__).resolve().parent.parent
TEMA = RAIZ / "tema"
PASOS = 400


# ------------------------------------------------------------------ el caminante de cada nota

def semilla(nombre: str) -> int:
    return zlib.crc32(nombre.encode()) % 100000


def pasos(sem: int, n: int = PASOS):
    """n pasos ±1 con el generador mulberry32 (el mismo que usa la portada en JavaScript)."""
    a, r = sem & 0xFFFFFFFF, []
    for _ in range(n):
        a = (a + 0x6D2B79F5) & 0xFFFFFFFF
        t = ((a ^ (a >> 15)) * (a | 1)) & 0xFFFFFFFF
        t ^= (t + ((t ^ (t >> 7)) * (t | 61) & 0xFFFFFFFF)) & 0xFFFFFFFF
        r.append(1 if ((t ^ (t >> 14)) & 0xFFFFFFFF) < 0x80000000 else -1)
    return r


def en_hex(ps):
    b = "".join("1" if p > 0 else "0" for p in ps)
    return f"{int(b, 2):0{len(b) // 4}x}"


def trazo(ps):
    """Los pasos como un solo trazo SVG: x = paso, y = -posición."""
    return "M0 0l" + " ".join(f"1 {-p}" for p in ps)


def alcance(ps):
    x, lo, hi = 0, 0, 0
    for p in ps:
        x += p; lo = min(lo, x); hi = max(hi, x)
    return lo, hi, x


def paso_bonito(total, cuantos):
    b = total / max(cuantos, 1)
    e = 10 ** math.floor(math.log10(b)) if b > 0 else 1
    return next((m * e for m in (1, 2, 5, 10) if m * e >= b), 10 * e)


# ------------------------------------------------------------------ piezas

def esc(t):
    return html.escape(str(t), quote=True)


def sin_enlaces(h):
    """Un título puede llevar fórmulas, pero no enlaces ni notas dentro de otro enlace."""
    s = BeautifulSoup(h, "html.parser")
    for a in s.find_all("a"):
        a.unwrap()
    for x in s.select(".al-margen, .leer"):
        x.decompose()
    return str(s)


def titulo_partido(h, plano):
    """«Valoración de opciones: payoff…» se parte en título y segunda línea."""
    m = re.match(r"(.{6,60}?):\s+(.{4,})$", h, re.S)
    principal = re.sub(r"<[^>]+>", "", m[1]) if m else plano
    clase = "corto" if len(principal) <= 26 else "medio" if len(principal) <= 60 else "largo"
    cuerpo = f'{m[1]}<span class="leer">:</span> <span class="segundo">{m[2]}</span>' if m else h
    return clase, cuerpo


def eje_y(abajo, arriba):
    """Las marcas y cifras de la posición, a los dos lados del marco."""
    marcas, y = [], lambda v: 100 * (arriba - v) / (arriba - abajo)
    py = paso_bonito(arriba - abajo, 5); v = math.ceil(abajo / (py / 5)) * (py / 5)
    while v < arriba:
        es = abs(v / py - round(v / py)) < 1e-6
        c = "" if es else " menor"
        marcas.append(f'<i class="marca y{c}" style="top:{y(v):.2f}%"></i><i class="marca y2{c}" style="top:{y(v):.2f}%"></i>')
        if es:
            marcas.append(f'<span class="cifra y" style="top:{y(v):.2f}%">{"−" if v < 0 else ""}{abs(v):g}</span>')
        v += py / 5
    return marcas


def envolvente():
    """±√n, por donde anda un caminante."""
    return "M0 0" + " ".join(f"L{i} {-math.sqrt(i):.2f}" for i in range(1, PASOS + 1, 3)) + "M0 0" + " ".join(f"L{i} {math.sqrt(i):.2f}" for i in range(1, PASOS + 1, 3))


def talla(s):
    """El ancho que pide la palabra más larga de un nombre de sección, en medios rem (ver .tramos en el CSS)."""
    n = max((len(w) for w in re.split(r"[ \n]+", junta_cifra(re.sub(r"<[^>]+>", " ", s["titulo"])))), default=0)
    return f"a{min(26, max(8, math.ceil(2 * (.469 * n + 1.5 + .45 * len(s['num'] or '')))))}"


def tramo(s):
    return (f'<li><a class="{talla(s)}" href="#{esc(s["id"])}">{"<b>" + s["num"] + "</b> " if s["num"] else ""}<span class="nombre">{junta_cifra(sin_enlaces(s["titulo"]))}</span></a></li>')


def mapa_pase(nota):
    """El mapa de una presentación: una marca por lámina. Al presentar, por aquí camina el punto."""
    ps = pasos(nota["semilla"]); lo, hi, _ = alcance(ps); con = nota["pase"]["con_secciones"]; n = nota["pase"]["laminas"]; tope = max(n - 1, 1)
    alto = max(hi - lo, 12); abajo = lo - 0.14 * alto; arriba = abajo + (hi + 0.08 * alto - abajo) / (0.68 if con else 0.9); y = lambda v: 100 * (arriba - v) / (arriba - abajo)
    cada = max(1, round(paso_bonito(n, 7))); marcas = []
    for k in range(1, n + 1):
        p, es = 100 * (k - 1) / tope, k == 1 or k % cada == 0
        if 0 < p < 99.9:
            marcas.append(f'<i class="marca x{" mayor" if es else ""}" style="left:{p:.3f}%"></i><i class="marca x2{" mayor" if es else ""}" style="left:{p:.3f}%"></i>')
        if es and (k > 1 or cada > 1 or n < 12):
            marcas.append(f'<span class="cifra x" style="left:{p:.3f}%">{k}</span>')
    lis = ""
    if con:
        inicios = [min(s["pag"], n) for s in nota["secciones"]] + [n]
        anchos = [inicios[0] - 1] + [b - a for a, b in zip(inicios, inicios[1:])]
        lis = (f'<ol class="tramos" style="grid-template-columns:{" ".join(f"minmax(0,{max(a, tope * .004):.3f}fr)" for a in anchos)}"><li aria-hidden="true"></li>' if inicios[0] > 1 else
               f'<ol class="tramos" style="grid-template-columns:{" ".join(f"minmax(0,{max(a, tope * .004):.3f}fr)" for a in anchos[1:])}">') + "".join(tramo(s) for s in nota["secciones"]) + "</ol>"
    d = trazo(ps)
    return f'''<nav class="mapa" aria-label="Mapa de la presentación">
<div class="marco"><div class="vuelo">
<svg viewBox="0 {-arriba:.2f} {PASOS} {arriba - abajo:.2f}" preserveAspectRatio="none" aria-hidden="true"><defs><clipPath id="visto"><rect x="-9" y="{-arriba - 60:.0f}" width="9" height="{arriba - abajo + 120:.0f}"/></clipPath></defs><path class="cero" d="M0 0H{PASOS}"/><path class="envolvente" d="{envolvente()}"/><path class="camino" d="{d}"/><path class="camino andado" clip-path="url(#visto)" d="{d}"/></svg>
<i class="punto" style="left:100%;top:{y(alcance(ps)[2]):.2f}%"></i><i class="punto aqui" style="left:0;top:{y(0):.2f}%"></i></div>
{lis}
{"".join(marcas + eje_y(abajo, arriba))}
<span class="globo"></span></div>
<span class="nombre-eje">lámina</span>
<div class="pie-eje"><span class="vas"></span><span class="mando"><button type="button" data-ve="-1" aria-label="Atrás"></button><span class="van" role="status">1 / {n}</span><button type="button" data-ve="1" aria-label="Adelante"></button></span></div>
</nav>'''


def mapa(nota):
    """El mapa de lectura: marco de ROOT, eje en minutos y una columna por sección."""
    ps = pasos(nota["semilla"]); lo, hi, _ = alcance(ps)
    alto = max(hi - lo, 12)
    abajo = lo - 0.14 * alto
    arriba = abajo + (hi + 0.08 * alto - abajo) / 0.68
    total = max(nota["cuentas"]["minutos_exactos"], 0.5)
    y = lambda v: 100 * (arriba - v) / (arriba - abajo)
    marcas = []
    mayor = max(paso_bonito(total, 6), .5); menor = mayor / 5 if mayor >= 5 else mayor / 2
    k = 0
    while k * menor <= total * 1.0001:
        v = k * menor; es = abs(v / mayor - round(v / mayor)) < 1e-6
        p = 100 * v / total
        if 0 < p < 99.9:
            marcas.append(f'<i class="marca x{" mayor" if es else ""}" style="left:{p:.3f}%"></i><i class="marca x2{" mayor" if es else ""}" style="left:{p:.3f}%"></i>')
        if es and p <= 97:
            marcas.append(f'<span class="cifra x" style="left:{p:.3f}%">{v:g}</span>')
        k += 1
    marcas += eje_y(abajo, arriba)
    cols = " ".join(f"minmax(0,{max(s['min'], total * 0.004):.3f}fr)" for s in nota["secciones"])
    lis = "".join(tramo(s) for s in nota["secciones"]) if len(nota["secciones"]) > 1 else ""
    fin = alcance(ps)[2]
    return f'''<nav class="mapa" aria-label="Mapa de lectura: {"secciones" if lis else "minutos"} de la nota">
<div class="marco">
<svg viewBox="0 {-arriba:.2f} {PASOS} {arriba - abajo:.2f}" preserveAspectRatio="none" aria-hidden="true"><path class="cero" d="M0 0H{PASOS}"/><path class="envolvente" d="{envolvente()}"/><path class="camino" d="{trazo(ps)}"/></svg>
{f'<ol class="tramos" style="grid-template-columns:{cols}">{lis}</ol>' if lis else ""}
{"".join(marcas)}
<i class="punto" style="left:100%;top:{y(fin):.2f}%"></i>
</div>
<span class="nombre-eje">minutos de lectura</span>
</nav>'''


def junta_cifra(t):
    """«Semana 12» no se parte: el número se queda con su palabra."""
    return re.sub(r" (\d{1,3}|[IVX]{1,4})$", "\xa0\\1", t.strip())


def caja(nota):
    c = nota["cuentas"]; p = nota.get("pase")
    filas = [("Láminas", p["laminas"]) if p else ("Lectura", f'{c["minutos"]} min'), ("Secciones", c["secciones"]), ("Gráficas", c["graficas"]),
             ("Ecuaciones", c["ecuaciones"]), ("Semilla", nota["semilla"])]
    filas = [(a, b) for a, b in filas if b not in (0, "0")]
    return (f'<section class="estadistica" aria-label="Datos de la nota"><h2>{esc(Path(nota["fuente"]).stem[:26])}</h2><dl>'
            + "".join(f"<dt>{a}</dt><dd>{b}</dd>" for a, b in filas) + "</dl></section>")


def indice(nota):
    def li(s, hijos=""):
        n = f'<span class="num">{s["num"]}</span>' if s["num"] else "<span></span>"
        return f'<li><a href="#{esc(s["id"])}">{n}<span>{sin_enlaces(s["titulo"])}</span></a>{hijos}</li>'
    return "<ol>" + "".join(li(s, ("<ol>" + "".join(li(x) for x in s["subs"]) + "</ol>") if s["subs"] else "") for s in nota["secciones"]) + "</ol>"


def contenido(nota):
    """El mismo índice con puntos guía y minuto de inicio (o número de lámina), como \\tableofcontents."""
    def li(s, t, hijos=""):
        n = f'<span class="num">{s["num"] or ""}</span>'
        return (f'<li><a href="#{esc(s["id"])}">{n}<span>{sin_enlaces(s["titulo"])}</span><span class="guia"></span>'
                f'<span class="min">{t}</span></a>{hijos}</li>')
    fuera, t = [], 0.0
    for s in nota["secciones"]:
        dentro = sum(x["min"] for x in s["subs"]); t2 = t + max(s["min"] - dentro, 0); sub = []
        for x in s["subs"]:
            sub.append(li(x, x.get("pag", int(t2)))); t2 += x["min"]
        fuera.append(li(s, s.get("pag", int(t)), "<ol>" + "".join(sub) + "</ol>" if sub else "")); t += s["min"]
    return '<ol class="contenido">' + "".join(fuera) + "</ol>"


def arregla_cuerpo(nota, opciones):
    """Últimos retoques al cuerpo: pies de figura, botón de ampliar y gráficas de ROOT."""
    ligero, repone = aligera(nota["cuerpo"]); s = BeautifulSoup(ligero, "html.parser")
    disponibles = nota.get("lienzos", set())
    for f in s.select("figure.fig"):
        lam, pie = f.select_one(".lamina"), f.find("figcaption", recursive=False)
        ims = lam.find_all("img") if lam else []
        caja_pie = s.new_tag("div"); caja_pie["class"] = "pie-fig"
        if pie:
            caja_pie.append(pie.extract())
        f.append(caja_pie)
        if len(ims) == 1:
            im = ims[0]
            b = s.new_tag("button"); b["class"] = "abre"; b["type"] = "button"
            et = f.select_one(".etq"); b["aria-label"] = f"Ampliar {et.get_text().lower() if et else 'la imagen'}"
            lam.append(b)
            k = nota.get("huellas", {}).get(im["src"].split("/")[-1])
            if k and k in disponibles:
                f["data-lienzo"] = f"root/{k}.json"
                im.attrs.pop("loading", None)
                im["loading"] = "lazy"
            if im.get("data-ancho"):
                im["style"] = f"width:{im.attrs.pop('data-ancho')}%"
        if not caja_pie.contents and "data-lienzo" not in f.attrs:
            caja_pie.decompose()
    for d in s.select(".t-proof:not(.sin-qed)"):                  # el cuadrito va al final del último renglón, como en LaTeX
        q = s.new_tag("span"); q["class"] = "qed"; q["aria-hidden"] = "true"
        ultimo = next((x for x in reversed(d.contents) if getattr(x, "name", None)), d)
        (ultimo if ultimo.name == "p" else d).append(q)
    for lam in s.select("section.lam") if nota.get("pase") else []:
        t = lam.select_one(".plano > .titulo"); n = s.new_tag("a", href=f'#{lam["id"]}'); n["class"] = "num cual"; n.string = lam["data-n"]; n["title"] = "Presentar desde esta lámina"
        (t if t is not None and "es-seccion" not in lam["class"] else lam.select_one(".plano")).insert(0, n)
    for p in s.select(".es-portada > .plano"):
        p.insert(0, BeautifulSoup(opciones["portada"], "html.parser"))
    modo = opciones.get("codigo", "plegado")
    for d in s.select("details.codigo"):
        if modo == "oculto":
            d.decompose()
        elif modo == "visible":
            d["open"] = ""
    return repone(str(s))


TIPO = {"ipynb": "Cuaderno de Jupyter", "qmd": "Quarto", "md": "Markdown", "tex": "LaTeX"}


def miniatura(nota, e):
    """La gráfica que representa a la nota en la portada (en notas.yml: figura: fig-…)."""
    s = BeautifulSoup(aligera(nota["cuerpo"])[0], "html.parser")
    llano = lambda i: str(i).lstrip("@#").lower().replace(":", "-")          # da igual fig:uno que fig-uno
    pedida = s.find(id=lambda i: i and llano(i) == llano(e["figura"])) if e.get("figura") else None
    visibles = [x for x in s.select(".lam img.grafica") if not x.find_parent(class_="fuera") and "fuera" not in x["class"]] if nota.get("pase") else []
    mejor = next((x for x in visibles if nota.get("huellas", {}).get(x["src"].split("/")[-1])), None) or next((x for x in visibles if not x["src"].startswith("img/dibujo")), None) or (visibles or [None])[-1]
    im = (pedida.find("img") if pedida else None) or mejor or s.select_one("img.grafica") or s.select_one("img.foto")
    if not im or not im["src"].startswith("img/"):
        return ""
    tam = f' width="{im["width"]}" height="{im["height"]}"' if im.get("width") else ""
    return f'<img class="{im["class"][0] if isinstance(im["class"], list) else im["class"]}" src="{nota["slug"]}/{im["src"]}"{tam} alt="" loading="lazy" decoding="async">'


def pagina_inicio(notas, sitio, v):
    """Portada: las notas son caminantes dentro de una nube de 2000 (la simulación vive en inicio.js)."""
    recientes = sorted(notas, key=lambda n: n["orden"], reverse=True)
    nube = recientes[:6]
    caminos = [(n, pasos(n["semilla"])) for n in nube]
    tope = max([62] + [max(abs(alcance(ps)[0]), alcance(ps)[1]) + 4 for _, ps in caminos])
    y = lambda p: 100 * (tope - p) / (2 * tope)
    marcas = []
    for k in range(0, PASOS + 1, 20):
        p, c = 100 * k / PASOS, " mayor" if k % 100 == 0 else ""
        if 0 < k < PASOS:
            marcas.append(f'<i class="marca x{c}" style="left:{p:g}%"></i><i class="marca x2{c}" style="left:{p:g}%"></i>')
        if k % 100 == 0:
            marcas.append(f'<span class="cifra x" style="left:{p:g}%">{k}</span>')
    alturas = [p for p in range(-int(tope // 5) * 5, int(tope) + 1, 5) if abs(p) < tope]
    for p in alturas:
        c = "" if p % 20 == 0 else " menor"
        marcas.append(f'<i class="marca y{c}" style="top:{y(p):.2f}%"></i><i class="marca y2{c}" style="top:{y(p):.2f}%"></i>')
        if p % 20 == 0:
            marcas.append(f'<span class="cifra y" style="top:{y(p):.2f}%">{"−" if p < 0 else ""}{abs(p)}</span>')
    lados = "".join(f'<i class="marca y{"" if p % 20 == 0 else " menor"}" style="top:{y(p):.2f}%"></i><i class="marca y2{"" if p % 20 == 0 else " menor"}" style="top:{y(p):.2f}%"></i>' for p in alturas)
    env = "M0 0" + " ".join(f"L{i} {-math.sqrt(i):.2f}" for i in range(1, PASOS + 1, 3)) + "M0 0" + " ".join(f"L{i} {math.sqrt(i):.2f}" for i in range(1, PASOS + 1, 3))
    # etiquetas al final de cada camino, separadas para que no se encimen
    sep, fines = 9.0, sorted(((y(alcance(ps)[2]), n) for n, ps in caminos), key=lambda t: t[0])
    sitios = []
    for p, n in fines:
        sitios.append([max(p, sitios[-1][0] + sep) if sitios else p, p, n])
    exceso = sum(b - a for b, a, _ in sitios) / max(len(sitios), 1)
    finales = "".join(f'<li data-nota="{esc(n["slug"])}"><i class="punto" style="top:{p:.2f}%"></i><a href="{esc(n["slug"])}/" style="top:{q - exceso:.2f}%">{sin_enlaces(corto(n))}</a></li>'
                      for q, p, n in sitios)
    svg = "".join(f'<path class="camino" data-nota="{esc(n["slug"])}" d="{trazo(ps)}"/>' for n, ps in caminos)
    filas = []
    for n in recientes:
        c = n["cuentas"]; clase, tit = titulo_partido(n["titulo"], n["titulo_plano"])
        p = n.get("pase"); datos = [f'{p["laminas"]} lámina{"s" if p["laminas"] != 1 else ""}' if p else f'{c["minutos"]} min'] + [f"{k} {a if k == 1 else b}" for k, a, b in ((c["graficas"], "gráfica", "gráficas"), (c["ecuaciones"], "ecuación", "ecuaciones")) if k]
        filas.append(f'''<li class="entrada" data-nota="{esc(n["slug"])}">
<p class="cuando"><time datetime="{esc(n["fecha"])}">{fecha_larga(n["fecha"])}</time><span>{"Presentación" if p else TIPO.get(n["tipo"], "")}</span></p>
<div class="que"><h2 class="{clase}"><a href="{esc(n["slug"])}/">{sin_enlaces(tit)}</a></h2>{f'<p class="bajada">{sin_enlaces(n["subtitulo"])}</p>' if n["subtitulo"] else ""}<p class="datos">{"".join(f"<span>{x}</span>" for x in datos)}</p></div>
<div class="vista">{n.get("miniatura", "")}</div></li>''')
    simbolos = "".join(n["simbolos"] for n in recientes if "<use" in n["titulo"] + n["subtitulo"])
    datos = json.dumps({"tope": tope, "pasos": PASOS, "notas": [{"slug": n["slug"], "semilla": n["semilla"]} for n in nube]})
    autor = sitio.get("autor", "")
    return cabeza(" · ".join(x for x in (sitio["titulo"], autor) if x), sitio.get("lema") or "Notas", "", v, sitio, imagen="tarjeta.png") + f'''
<body class="inicio">
<a class="saltar" href="#texto">Ir a las notas</a>
<div class="hoja">
<header class="membrete"><span class="firma">{esc(autor)}</span>{LUZ}</header>
<header class="portada"><div><h1 class="corto">{esc(sitio["titulo"])}</h1>{f'<p class="bajada">{esc(sitio["lema"])}</p>' if sitio.get("lema") else ""}</div>
<section class="estadistica" aria-label="Estadística de la simulación"><h2>caminantes</h2><dl><dt>Entries</dt><dd id="e-n">2000</dd><dt>Mean</dt><dd id="e-media">0</dd><dt>Std Dev</dt><dd id="e-sigma">20.00</dd><dt>χ² / ndf</dt><dd id="e-chi">–</dd></dl></section></header>
<figure class="nube">
<div class="marco plano"><canvas aria-hidden="true"></canvas>
<svg viewBox="0 {-tope} {PASOS} {2 * tope}" preserveAspectRatio="none" aria-hidden="true"><path class="cero" d="M0 0H{PASOS}"/><path class="envolvente" d="{env}"/>{svg}</svg>
{"".join(marcas)}<i class="hilo" hidden></i><ol class="finales" aria-label="Notas en la nube">{finales}</ol><span class="nombre-eje">pasos <em>n</em></span></div>
<div class="marco campana"><svg viewBox="0 {-tope} 100 {2 * tope}" preserveAspectRatio="none" aria-hidden="true"><path class="barras" d=""/><path class="normal" d=""/></svg>{lados}<span class="nombre-eje">caminantes</span></div>
<figcaption><span id="dicho">Dos mil caminantes que en cada paso suben o bajan uno; {"el azul es una nota" if len(nube) == 1 else "los azules son notas"}. A la derecha, dónde están en el paso <b id="paso">400</b> y la gaussiana de varianza <em>n</em>.</span> <button type="button" id="lanza">Lanzar otra vez</button></figcaption>
</figure>
<main id="texto"><h2 class="leer">Notas</h2><ol class="notas">{"".join(filas)}</ol></main>
</div>
<footer class="colofon hoja"><span>{esc(autor)}</span><span>Hechas con LaTeX, Quarto y ROOT</span></footer>
<svg width="0" height="0" style="position:absolute" aria-hidden="true">{simbolos}</svg>
<script type="application/json" id="datos">{datos}</script>
<script type="module" src="tema/inicio.js?v={v}"></script>
</body>
</html>
'''


def tarjetas(notas, sitio, obra: Path):
    """Las imágenes de vista previa (las que se ven al compartir un enlace): una por nota y la de la portada."""
    import tarjeta
    for n in notas:
        m = re.match(r"(.{6,60}?):\s+(.{4,})$", n["titulo_plano"], re.S); t, seg = (m[1], m[2]) if m else (n["titulo_plano"], "")
        n["tarjeta"] = f'{n["slug"]}/tarjeta.png'
        tarjeta.hace(obra / n["slug"] / "tarjeta.png", tarjeta.llano(t), tarjeta.llano(seg), sitio["titulo"],
                     (", ".join(n["autor"]) or sitio.get("autor", ""), f'{n["pase"]["laminas"]} láminas' if n.get("pase") else f'{n["cuentas"]["minutos"]} min de lectura'), pasos(n["semilla"]))
    caminos = [pasos(n["semilla"]) for n in sorted(notas, key=lambda n: n["orden"], reverse=True)[:6]]
    if caminos:
        cuantas = f'{len(notas)} nota{"s" if len(notas) != 1 else ""}'
        tarjeta.hace(obra / "tarjeta.png", sitio["titulo"], sitio.get("lema") or "", sitio.get("autor", ""), (cuantas, "LaTeX · Quarto · ROOT"), caminos,
                     nube=lambda: tarjeta.nube_de(1200, PASOS, lambda k, m: pasos(9000 + k, m)))


def corto(n):
    """El nombre de la nota para la nube: lo que va antes de los dos puntos."""
    return titulo_partido(n["titulo"], n["titulo_plano"])[1].split('<span class="leer">')[0]


def version():
    h = hashlib.sha1()
    for p in sorted(TEMA.rglob("*")):
        if p.is_file() and p.suffix in (".css", ".js"):
            h.update(p.read_bytes())
    return h.hexdigest()[:8]


def cabeza(titulo, descripcion, raiz, v, sitio, ruta="", extra="", imagen=None):
    og = ""
    if sitio.get("url"):
        u = sitio["url"].rstrip("/")
        og = f'<link rel="canonical" href="{u}/{ruta}"><meta property="og:url" content="{u}/{ruta}">'
        if imagen:
            og += (f'<meta property="og:image" content="{u}/{imagen}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">'
                   f'<meta property="og:site_name" content="{esc(sitio["titulo"])}"><meta name="twitter:card" content="summary_large_image">')
    return f'''<!doctype html>
<html lang="{esc(sitio.get("idioma", "es"))}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(titulo)}</title>
<meta name="description" content="{esc(descripcion[:300])}">
<meta property="og:title" content="{esc(titulo)}"><meta property="og:description" content="{esc(descripcion[:200])}"><meta property="og:type" content="article">{og}
<meta name="theme-color" content="#fbfcfd">
<link rel="icon" href="{raiz}tema/icono.svg" type="image/svg+xml">
<link rel="preload" href="{raiz}tema/fuentes/titulo.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="{raiz}tema/fuentes/texto.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{raiz}tema/estilo.css?v={v}">
<script>(function(){{var t;try{{t=localStorage.getItem("luz")}}catch(e){{}}if(!t)t=matchMedia("(prefers-color-scheme: dark)").matches?"pizarron":"papel";document.documentElement.dataset.tema=t}})()</script>
{extra}</head>'''


MODOS = '''<span class="modos" role="group" aria-label="Cómo verla"><button type="button" data-modo="pase">Presentar</button><button type="button" data-modo="todas">Ver todas</button><button type="button" data-modo="leer">Leer</button><button type="button" id="completa">Pantalla completa</button></span>'''
CUAL_MODO = '''<script>(function(){var m,r=document.documentElement;try{m=sessionStorage.getItem("modo")}catch(e){}r.classList.add("con-js");if((m||(innerWidth>innerHeight&&innerWidth>=640?"pase":"leer"))=="pase")r.classList.add("pase")})()</script>'''


def cabeza_pase(p, v):
    """Las medidas de la lámina: el alto es fijo (33.8 rem) y el ancho sale de su proporción."""
    import laminas
    r = p["razon"]; an = laminas.ALTO * r
    return (f'<link rel="stylesheet" href="../tema/pase.css?v={v}"><style>:root{{--W:{an:.3f};--m:{laminas.margen(r)}rem;--letra:{laminas.CUERPO.get(p["letra"], 1.3)}rem}}'
            f'@page{{size:{7.5 * r:.3f}in 7.5in;margin:0}}</style>\n{CUAL_MODO}\n')


LUZ = '''<span class="luz" role="group" aria-label="Fondo"><button type="button" data-luz="papel">Papel</button><button type="button" data-luz="pizarron">Pizarrón</button></span>'''


def pagina_nota(nota, sitio, v, antes=None, despues=None):
    clase, tit = titulo_partido(nota["titulo"], nota["titulo_plano"])
    p = nota.get("pase"); firma = [f"<span>{a}</span>" for a in (p["firman"] if p else [])] or [f"<span>{esc(a)}</span>" for a in (nota["autor"] or ([sitio["autor"]] if sitio.get("autor") else []))]
    firma += [f"<span>{x}</span>" for x in (p["institucion"] if p else [])]
    if not (p and p["sin_fecha"]):
        firma.append(f'<time datetime="{esc(nota["fecha"])}">{fecha_larga(nota["fecha"])}</time>')
    opciones = nota.get("opciones", {})
    if p:
        opciones = {**opciones, "portada": f'''<div class="que"><h1 class="{clase}">{tit}</h1>{f'<p class="bajada">{nota["subtitulo"]}</p>' if nota["subtitulo"] else ""}<p class="firma">{"".join(firma)}</p></div>{caja(nota)}'''}
    cuerpo = arregla_cuerpo(nota, opciones)
    if nota.get("pdf"):
        firma.append(f'<a href="{esc(nota["pdf"])}">Descargar PDF</a>')
    resumen = f'<div class="resumen"><h2>Resumen</h2>{nota["resumen"]}</div>' if nota["resumen"] else ""
    sigue = ""
    if antes or despues:
        a = f'<a href="../{antes["slug"]}/"><span class="rumbo">Nota anterior</span><span class="cual">{sin_enlaces(antes["titulo"])}</span></a>' if antes else "<span></span>"
        d = f'<a href="../{despues["slug"]}/"><span class="rumbo">Nota siguiente</span><span class="cual">{sin_enlaces(despues["titulo"])}</span></a>' if despues else ""
        sigue = f'<nav class="sigue hoja" aria-label="Otras notas">{a}{d}</nav>'
    tiene_secciones = len(nota["secciones"]) > 1
    ps = pasos(nota["semilla"]); lo, hi, _ = alcance(ps)
    barra = f'''<div class="barra" inert><div class="hoja">
<a class="sitio" href="../">{esc(sitio["titulo"])}</a>
<div class="riel" aria-hidden="true"><svg viewBox="0 {-hi - 2} {PASOS} {hi - lo + 4}" preserveAspectRatio="none"><defs><clipPath id="leido"><rect x="0" y="{-hi - 60}" width="0" height="{hi - lo + 120}"/></clipPath></defs><path class="camino" d="{trazo(ps)}"/><path class="camino andado" clip-path="url(#leido)" d="{trazo(ps)}"/></svg><i class="punto"></i><span class="globo"></span></div>
<button class="donde" type="button" aria-expanded="false" aria-controls="contenido"><span class="seccion">Contenido</span><span class="flecha"></span></button>
</div></div>
<nav class="panel" id="contenido" aria-label="Contenido" hidden>{contenido(nota)}</nav>'''
    if not tiene_secciones:                         # una nota de un solo tirón: el caminante avanza igual, pero no hay a dónde saltar
        barra = re.sub(r'<button class="donde".*?</button>', '<span class="donde"><span class="seccion"></span></span>', barra, flags=re.S).split('\n<nav class="panel"')[0]
    tramos = [{"id": s["id"], "min": s["min"]} for s in nota["secciones"]] if tiene_secciones else [{"id": "texto", "min": max(nota["cuentas"]["minutos_exactos"], .5)}]
    presenta = f'\n<script type="module" src="../tema/pase.js?v={v}"></script>' if p else ""
    datos = json.dumps({"secciones": tramos, "slug": nota["slug"], **({"laminas": p["laminas"]} if p else {})}, ensure_ascii=False)
    return cabeza(f'{nota["titulo_plano"]} · {sitio["titulo"]}', nota["subtitulo_plano"] or nota["resumen_plano"], "../", v, sitio,
                  ruta=nota["slug"] + "/", imagen=nota.get("tarjeta"), extra=cabeza_pase(p, v) if p else "") + f'''
<body class="nota{" platica" if p else ""}{" angosta" if p and p["razon"] < 1.5 else ""}" data-pasos="{en_hex(ps)}">
<a class="saltar" href="#texto">Ir al texto</a>
{barra}
<div class="hoja">
<header class="membrete"><a class="sitio" href="../">{esc(sitio["titulo"])}</a>{MODOS if p else ""}{LUZ}</header>
<header class="portada"><div><h1 class="{clase}">{tit}</h1>
{f'<p class="bajada">{nota["subtitulo"]}</p>' if nota["subtitulo"] else ""}
<p class="firma">{"".join(firma)}</p></div>
{caja(nota)}</header>
{mapa_pase(nota) if p else mapa(nota)}
<div class="cuerpo">
<nav class="indice" aria-label="Índice">{indice(nota) if tiene_secciones else ""}</nav>
<main id="texto">{resumen}{cuerpo}</main>
</div>
</div>
{sigue}
<footer class="colofon hoja"><span>{esc(sitio.get("autor", ""))}</span><span>Hecha con {"ROOT, " if nota["usa_root"] else ""}{"LaTeX" if nota["tipo"] == "tex" else "Quarto"}</span></footer>
<svg width="0" height="0" style="position:absolute" aria-hidden="true">{nota["simbolos"]}</svg>
<script type="application/json" id="datos">{datos.replace("</", "<\\/")}</script>
<script type="module" src="../tema/nota.js?v={v}"></script>{presenta}
</body>
</html>
'''
