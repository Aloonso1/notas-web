"""La imagen que aparece al mandar el enlace por WhatsApp, Telegram o correo: título y caminante de la nota."""
import hashlib, math, re
from pathlib import Path

LETRAS = Path(__file__).resolve().parent / "letras"
W, H, K = 1200, 630, 2                                      # se dibuja al doble y se reduce: bordes suaves
PAPEL, TINTA, TINTA2, TINTA3, REJILLA, TRAZO, AQUI = "#fbfcfd", "#14181f", "#475062", "#687182", "#b9c2d0", "#1b34b8", "#d3201a"


def _renglones(texto, letra, ancho):
    lineas = [""]
    for p in texto.split():
        t = f"{lineas[-1]} {p}".strip()
        if letra.getlength(t) <= ancho or not lineas[-1]:
            lineas[-1] = t
        else:
            lineas.append(p)
    return lineas


def _reparte(texto, letra, ancho, cuantos):
    """En `cuantos` renglones o menos, lo más parejos posible; None si no cabe."""
    mejor = _renglones(texto, letra, ancho)
    if len(mejor) > cuantos or any(letra.getlength(l) > ancho for l in mejor):
        return None
    a, b = ancho * .3, ancho
    for _ in range(12):
        m = (a + b) / 2; r = _renglones(texto, letra, m)
        if len(r) <= len(mejor) and all(letra.getlength(l) <= m for l in r): mejor, b = r, m
        else: a = m
    return mejor


def _paleta():
    """Del papel a cada color del diseño, en pasos: la imagen pesa poco y el rojo no se pierde por ocupar poco lugar."""
    from PIL import Image
    n = 31; rgb = lambda c: [int(c[k:k + 2], 16) for k in (1, 3, 5)]; papel = rgb(PAPEL); tonos = [papel]
    for c in (TINTA, TINTA2, TINTA3, TRAZO, AQUI, REJILLA, "#6f7c93"):
        tonos += [[round(a + (b - a) * k / n) for a, b in zip(papel, rgb(c))] for k in range(1, n + 1)]
    for c in (TRAZO, AQUI):                                 # donde el trazo y el punto tocan el marco
        tonos += [[round(a + (b - a) * k / 6) for a, b in zip(rgb(TINTA), rgb(c))] for k in range(1, 6)]
    p = Image.new("P", (1, 1)); p.putpalette([v for c in (tonos + [papel] * 256)[:256] for v in c])
    return p


def hace(destino: Path, titulo, segundo, sitio, pie, pasos, nube=None) -> Path:
    """Dibuja la tarjeta (solo si algo cambió) y devuelve su ruta."""
    sello = hashlib.sha1(repr((titulo, segundo, sitio, pie, pasos, bool(nube), Path(__file__).read_bytes())).encode()).hexdigest()
    marca = destino.with_suffix(".sello")
    if destino.exists() and marca.exists() and marca.read_text() == sello:
        return destino
    from PIL import Image, ImageDraw, ImageFont
    nube = nube and nube()                                  # cuesta: solo si de verdad se va a dibujar
    letra = lambda n, t: ImageFont.truetype(str(LETRAS / f"{n}.ttf"), round(t * K))
    im = Image.new("RGB", (W * K, H * K), PAPEL); d = ImageDraw.Draw(im)
    pon = lambda x, y, t, l, c, ancla="ls": d.text((x * K, y * K), t, font=l, fill=c, anchor=ancla)
    M, arriba, abajo = 72, 352, 540
    pon(M, 78, sitio, letra("titulo", 36), TINTA)
    # -- título: el tamaño más grande que quepa
    for tam, n in ((118, 1), (104, 2), (92, 2), (80, 2), (66, 3), (56, 3), (46, 4)):
        l = letra("titulo", tam); lineas = _reparte(titulo, l, (W - 2 * M) * K, n)
        alto = (len(lineas) * tam * .98 + (64 if segundo else 0)) if lineas else 999
        if lineas and alto <= arriba - 124:
            break
    else:
        lineas = (lineas or _renglones(titulo, l, (W - 2 * M) * K))[:4]
    y = 108 + tam * .8 + max(0, (arriba - 134 - alto) * .35)
    for t in lineas:
        pon(M - tam * .03, y, t, l, TINTA); y += tam * .98
    if segundo:
        l2 = letra("titulo", 42)
        while l2.getlength(segundo) > (W - 2 * M) * K and " " in segundo:
            segundo = segundo.rsplit(" ", 1)[0].rstrip(",;:") + "…"
        pon(M, y - tam * .98 + 60, segundo, l2, TINTA2)
    # -- el marco y el caminante, como en la página
    caminos = pasos if nube else [pasos]; N = len(caminos[0]); X = []
    for ps in caminos:
        x = [0]
        for p in ps: x.append(x[-1] + p)
        X.append(x)
    hi, lo = max(max(x) for x in X), min(min(x) for x in X)
    if nube: hi = max(hi, -lo, 52); lo = -hi
    aire = max(hi - lo, 12) * .1; hi, lo = hi + aire, lo - aire
    px = lambda i: (M + (W - 2 * M) * i / N) * K
    py = lambda v: (arriba + (abajo - arriba) * (hi - v) / (hi - lo)) * K
    if nube:
        for (i, v, s), c in nube.items():
            t = 1 - math.exp(-c / 9); mezcla = tuple(round(int(PAPEL[k:k + 2], 16) * (1 - .62 * t) + int("6f7c93"[k - 1:k + 1], 16) * .62 * t) for k in (1, 3, 5))
            if lo < v < hi and lo < v + s < hi: d.line([(px(i), py(v)), (px(i + 1), py(v + s))], fill=mezcla, width=1)
    for s in () if nube else (1, -1):                       # la envolvente ±√n, a trazos; con la nube ya se ve sola
        for i in range(0, N, 10):
            if lo < s * math.sqrt(i + 5) < hi: d.line([(px(i), py(s * math.sqrt(i))), (px(i + 5), py(s * math.sqrt(i + 5)))], fill=REJILLA, width=K)
    for x in X:
        d.line([(px(i), py(v)) for i, v in enumerate(x)], fill=TRAZO, width=round(1.9 * K), joint="curve")
    d.rectangle([M * K, arriba * K, (W - M) * K, abajo * K], outline=TINTA, width=K)
    for k in range(1, 40):
        largo = (12 if k % 5 == 0 else 6) * K; x = px(N * k / 40)
        d.line([(x, abajo * K), (x, abajo * K - largo)], fill=TINTA, width=K); d.line([(x, arriba * K), (x, arriba * K + largo)], fill=TINTA, width=K)
    for x in X:
        r = 8 * K; d.ellipse([px(N) - r, py(x[-1]) - r, px(N) + r, py(x[-1]) + r], fill=AQUI)
    pon(M, 582, pie[0], letra("eje", 23), TINTA2); pon(W - M, 582, pie[1], letra("eje", 23), TINTA3, "rs")
    destino.parent.mkdir(parents=True, exist_ok=True)
    im.resize((W, H), Image.LANCZOS).quantize(palette=_paleta(), dither=Image.Dither.NONE).save(destino, optimize=True)
    marca.write_text(sello)
    return destino


def nube_de(cuantos, n, genera) -> dict:
    """Cuántos caminantes pasan por cada tramo de la red: {(paso, posición, ±1): cuenta}."""
    c = {}
    for k in range(cuantos):
        x = 0
        for i, p in enumerate(genera(k, n)):
            c[i, x, p] = c.get((i, x, p), 0) + 1; x += p
    return c


def llano(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()
