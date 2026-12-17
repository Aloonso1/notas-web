"""Convierte todas las fórmulas de una nota en SVG de una sola vez (MathJax 4 sobre Deno)."""
import hashlib, html, json, re, subprocess
from pathlib import Path

from bs4.element import PreformattedString

from entorno import DENO

AQUI = Path(__file__).resolve().parent
ANIDADO = r"(?:[^{}]|\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\})*"                    # lo que va entre llaves, con llaves adentro
ETIQUETA = re.compile(r"\\tag(\*?)\s*\{(" + ANIDADO + r")\}\s*$")
SIGNOS = dict(zip("ast star dagger dag ddagger ddag bullet S P circ alpha beta gamma delta epsilon varepsilon zeta eta theta lambda mu pi rho sigma tau phi varphi chi psi omega Gamma Delta Lambda Sigma Omega".split(),
                  "∗⋆††‡‡•§¶°αβγδεεζηθλμπρστφφχψωΓΔΛΣΩ"), square='<i class="cuadro"></i>', blacksquare='<i class="cuadro lleno"></i>')
SIGNOS |= {"Box": SIGNOS["square"], "qed": SIGNOS["square"], "qedsymbol": SIGNOS["square"], "quad": " ", "qquad": " "}


def letrero(x: str) -> str:
    """Lo que dice un \\tag, en HTML: $\\ast$ es ∗."""
    x = html.escape(x.lstrip("\u2060"), quote=False); x = re.sub(r"\\(?:eq)?ref\s*\{[^{}]*\}", "", x)
    x = re.sub(r"\^\s*(?:\{\s*)?(?:\\prime(?![A-Za-z])|')(?:\s*\})?|'", "’", x); antes = ""
    while x != antes: antes = x; x = re.sub(r"\\(?:text|math|bm|boldsymbol|operatorname|emph|mbox|ensuremath)[a-z]*\s*\{([^{}]*)\}", r"\1", x)
    for s, k in (("_", "sub"), ("^", "sup")): x = re.sub(rf"(?<!\\)\{s}\s*(?:\{{([^{{}}]*)\}}|([^\s{{}}\\$]))", lambda m: f"<{k}>{m[1] or m[2] or ''}</{k}>", x)
    x = re.sub(r"\\([A-Za-z]+) ?", lambda m: SIGNOS.get(m[1], ""), x); x = re.sub(r"\\(.)", r"\1", x)
    return re.sub(r"\s+", " ", re.sub(r"[{}$]", "", x).replace("~", " ")).strip()


def con_marco(n: str) -> str:
    """(3), y sin paréntesis si era \\tag*."""
    return letrero(n) if n.startswith("\u2060") else f"({letrero(n)})"




def sin_marcas(tex: str) -> str:
    """El LaTeX que se copia: sin las marcas con las que viajan los pasos de una lámina."""
    from tikz import hasta
    while (m := re.search(r"(?:\{\})?\\textcolor\{bm[a-z][\d,-]*\}\{", tex)):
        k = hasta(tex, m.end() - 1); tex = tex[:m.start()] + tex[m.end():k - 1] + tex[k:]
    return tex


def _color(m) -> str:
    """\\textcolor en una fórmula: los «colores» bmp2- y bma2 son pasos; los demás se ajustan al fondo como en el texto."""
    c = m[1]
    if c in ("currentColor", "none"): return m[0]
    p = re.fullmatch(r"bm([pae])([\d,-]*)", c)
    if not p: return f'class="color" style="--c:{c}"'
    if p[1] == "p": return f'data-p="{p[2]}"'
    return ('class="alerta"' if p[1] == "a" else 'class="estructura"') + (f' data-a="{p[2]}"' if p[2] else "")


def _limpia(svg: str) -> str:
    svg = re.sub(r' (?:data-latex|data-mml-node|data-mjx-[\w-]+|data-c|data-semantic-[\w-]+|xmlns(?::xlink)?|role|'
                 r'focusable|jax|overflow)="[^"]*"', "", svg)
    svg = svg.replace("xlink:href", "href").replace(' stroke="currentColor" fill="currentColor" stroke-width="0"', "")
    svg = re.sub(r"<g>(<use [^>]*>(?:</use>)?)</g>", r"\1", svg)
    return re.sub(r'(?<=<g )fill="([^"]+)" stroke="\1"', _color, svg)


def _alturas(svg: str, cuantos: int):
    """Altura (en %) del renglón base de cada fila de un align, para poner su número enfrente."""
    from bs4 import BeautifulSoup
    s = BeautifulSoup(svg, "html.parser").find("svg"); t = s and s.find(attrs={"data-mml-node": "mtable"})
    if not t:
        return None
    y_de = lambda g: sum(float(m) for m in re.findall(r"translate\([-\d.]+,\s*([-\d.]+)\)", g.get("transform", "")))
    arriba = y_de(t) + sum(y_de(p) for p in t.parents if p.name == "g")
    filas = [f for f in t.find_all(attrs={"data-mml-node": re.compile("^ml?a?b?e?l?e?d?tr$")}) if f.find_parent(attrs={"data-mml-node": "mtable"}) is t]
    if len(filas) != cuantos:
        return None
    _, y0, _, h = (float(x) for x in s["viewbox"].split()) if s.get("viewbox") else (float(x) for x in s["viewBox"].split())
    def total(f):
        y, p = 0, f
        while p is not t:
            y += y_de(p); p = p.parent
        return y
    return [100 * (-(arriba + total(f)) - y0) / h for f in filas]


class Crudo(PreformattedString):
    """HTML ya terminado (el dibujo de una fórmula): viaja entero, sin volverse miles de nodos que recorrer."""
    PREFIX = SUFFIX = ""


PESADO = re.compile(r"<(mjx-container|math)\b.*?</\1>", re.S)


def aligera(h: str):
    """Aparta los dibujos de las fórmulas para revisar el resto rápido. Devuelve (html ligero, función que los repone)."""
    aparte = []
    def guarda(m): aparte.append(m[0]); return f'<mjx-x k="{len(aparte) - 1}"></mjx-x>'
    return PESADO.sub(guarda, h), lambda t: re.sub(r'<mjx-x k="(\d+)"></mjx-x>', lambda m: aparte[int(m[1])], t)


MOTOR = hashlib.sha1((AQUI / "formulas.mjs").read_bytes()).hexdigest()
DEFINE = re.compile(r"\\(?:(?:re|provide)?newcommand|[gex]?def|let|DeclareMathOperator|(?:re)?newenvironment|require)(?![A-Za-z])")


def _dibuja(items, carpeta: Path, macros, physics):
    """Pide a MathJax solo las fórmulas que no están ya dibujadas. Devuelve (una por cada item, trazos de las letras)."""
    comun = MOTOR + json.dumps([macros or {}, physics], sort_keys=True)
    if any(DEFINE.search(x["tex"]) for x in items):          # una fórmula que define órdenes afecta a las demás: van todas juntas
        comun += json.dumps([x["tex"] for x in items])
    claves = [hashlib.sha1((comun + json.dumps(x, sort_keys=True)).encode()).hexdigest()[:20] for x in items]
    e, s, guardado = carpeta / "formulas-entrada.json", carpeta / "formulas-salida.json", carpeta / "formulas-hechas.json"
    try: g = json.loads(guardado.read_text(encoding="utf-8"))
    except (OSError, ValueError): g = {"hechas": {}, "trazos": {}}
    hechas, trazos = g["hechas"], g["trazos"]
    faltan = {k: x for k, x in zip(claves, items) if k not in hechas}
    if faltan:
        e.write_text(json.dumps({"items": list(faltan.values()), "macros": macros or {}, "physics": physics}), encoding="utf-8")
        subprocess.run([DENO, "run", "--quiet", "--no-config", "--no-lock", f"--allow-read={carpeta},{AQUI}", f"--allow-write={carpeta}",
                        "--allow-env", str(AQUI / "formulas.mjs"), str(e), str(s)], check=True, capture_output=True, text=True)
        r = json.loads(s.read_text(encoding="utf-8"))
        trazos.update((m[2], m[0]) for m in re.finditer(r'<(\w+) id="([^"]+)"[^>]*>(?:</\1>)?', re.sub(r"^<defs[^>]*>|</defs>$", "", r["defs"])))
        hechas.update(zip(faltan, r["items"]))
        g["hechas"] = {k: hechas[k] for k in dict.fromkeys(claves)}
        guardado.write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")
    return [hechas[k] for k in claves], trazos


def convierte(formulas, carpeta: Path, macros=None, physics=False):
    """formulas: lista de (tex, es_bloque, ancho de su columna en em). Devuelve ([(html, dibujo)], definiciones_svg, [errores]);
    en el html, el dibujo va donde dice <mjx-x>."""
    if not formulas:
        return [], "", []
    items, tags = [], []
    for tex, bloque, columna in formulas:
        tex = tex.strip()
        m = ETIQUETA.search(tex) if bloque else None
        tags.append("\u2060" * bool(m[1]) + m[2] if m and letrero(m[2]) else None)
        lugar = max((len(re.sub(r"<[^>]*>", "", letrero(n))) for n in m[2].split(";")), default=0) * .5 + 1.7 if m else 0      # lo que ocupa su número
        items.append({"tex": tex[:m.start()].rstrip() if m else tex, "display": bloque, "columna": round(columna - lugar, 2)})
    dibujadas, trazos = _dibuja(items, carpeta, macros, physics)
    fuera, errores, usados = [], [], {}
    for (tex, bloque, _), tag, pedida, it in zip(formulas, tags, items, dibujadas):
        tex = tex.strip()
        if it["error"]:
            errores.append((tex, it["error"]))
        elif raras := dict.fromkeys(re.findall(r"<mtext[^>]*>(\\[A-Za-z]+)</mtext>", it["mml"])):      # MathJax las escribe tal cual, en rojo
            errores.append((tex, "no conozco " + ", ".join(raras)))
        mml = re.sub(r' (?:data-[\w-]+|mathcolor)="[^"]*"', "", it["mml"])
        mml = re.sub(r"&#x([0-9A-F]+);", lambda m: m[0] if int(m[1], 16) < 0xA1 else chr(int(m[1], 16)), mml)
        svg = _limpia(it["html"]).replace('class="MathJax"', 'aria-hidden="true"', 1)
        cuerpo = f'{svg}<span class="leer">{mml}</span>'; usados.update(dict.fromkeys(re.findall(r'href="#([^"]+)"', svg)))
        tx = html.escape(sin_marcas(tex).replace("\\tag{\u2060}", "").replace("\\tag{\u2060", "\\tag*{").replace("\u2060", ""), quote=True)
        if bloque:
            num = f'<span class="ec-num">{con_marco(tag)}</span>' if tag else ""
            if tag and ";" in tag:                              # un número por renglón
                nums = tag.split(";"); ys = _alturas(it["html"], len(nums))
                if ys:
                    num = '<span class="ec-num filas">' + "".join(f'<span style="top:{y:.1f}%">{con_marco(n)}</span>' for n, y in zip(nums, ys) if n) + f"<i>{con_marco(max(nums, key=lambda n: len(letrero(n))))}</i></span>"
                else:
                    num = f'<span class="ec-num">({", ".join(letrero(n) for n in nums if n)})</span>'
            sale = pedida["columna"] < it.get("ancho", 0) <= pedida["columna"] + 14.6       # no se pudo partir, pero cabe en el margen
            fuera.append((f'<span class="ec{" con-num" if tag else ""}{" sale" if sale else ""}" data-tex="{tx}"><span class="ec-caja"><mjx-x></mjx-x></span>{num}</span>', cuerpo))
        else:
            # una fórmula corta no se parte al final del renglón; una larga, donde LaTeX lo haría
            ancho = sum(float(x) for x in re.findall(r'<svg[^>]*? width="([\d.]+)ex"', svg))
            fuera.append((f'<span class="m{" junta" if ancho < 26 else ""}" data-tex="{tx}"><mjx-x></mjx-x></span>', cuerpo))
    return fuera, "<defs>" + "".join(trazos[i] for i in usados if i in trazos) + "</defs>", errores
