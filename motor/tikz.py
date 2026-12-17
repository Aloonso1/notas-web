"""Los dibujos de TikZ y los colores de un .tex.

Todos los dibujos se compilan juntos, uno por hoja, y cada uno se guarda como SVG con el nombre de su
huella: si no cambia, no se vuelve a compilar. En una presentación, un dibujo con pasos (\\node<2->,
\\only<3>{…}, \\pause) ocupa una hoja por paso; CAPAS le enseña a LaTeX a resolverlos sin Beamer.
"""
import hashlib, json, re, shutil, subprocess
from pathlib import Path

from entorno import latex

PAQUETES = r"tikz[\w-]*|pgf\w*|circuitikz|x?color|ams\w+|bm|physics|siunitx|mathtools|chemfig|fontawesome\d?|graphicx|calc|ifthen|xparse|etoolbox|braket|mhchem"

CAPAS = r"""\makeatletter
\newcount\bm@paso \newcount\bm@tope \newcount\bm@uno@ \newif\ifbm@si
\def\bm@mide#1{\ifnum#1>\bm@tope\global\bm@tope=#1\relax\fi}
\def\bm@fin{\bm@fin}
\def\bm@ve#1{\bm@sifalse\bm@uno@=99999 \edef\bm@e{#1}\expandafter\bm@lista\bm@e,\bm@fin,}
\def\bm@lista#1,{\ifx\bm@fin#1\else\bm@uno#1--\bm@fin\expandafter\bm@lista\fi}
\def\bm@uno#1-#2-#3\bm@fin{\def\bm@a{#1}\def\bm@b{#2}\def\bm@c{#3}%
  \ifx\bm@c\@empty\ifx\bm@a\@empty\else\bm@mide{#1}\ifnum#1<\bm@uno@\bm@uno@=#1\relax\fi\ifnum#1=\bm@paso\bm@sitrue\fi\fi
  \else\ifx\bm@a\@empty\@tempcnta=0 \else\@tempcnta=#1\relax\bm@mide{#1}\fi\ifnum\@tempcnta<\bm@uno@\bm@uno@=\@tempcnta\fi
    \ifx\bm@b\@empty\@tempcntb=99999 \else\@tempcntb=#2\relax\bm@mide{#2}\fi
    \ifnum\bm@paso<\@tempcnta\else\ifnum\bm@paso>\@tempcntb\else\bm@sitrue\fi\fi\fi}
\def\bm@elige{\ifbm@si\expandafter\@firstoftwo\else\expandafter\@secondoftwo\fi}
\def\bm@cubre{\pgfsetstrokeopacity{0}\pgfsetfillopacity{0}}\def\bm@muestra{\pgfsetstrokeopacity{1}\pgfsetfillopacity{1}}
\long\def\bm@tapa#1{\ifdim\fontdimen6\font=0pt \begin{pgfscope}\bm@cubre#1\end{pgfscope}\else\phantom{#1}\fi}
\def\bm@con#1{\@ifnextchar<{#1}{#1<1->}}
\long\def\bm@only<#1>#2{\bm@ve{#1}\bm@elige{#2}{}}
\long\def\bm@uncover<#1>#2{\bm@ve{#1}\bm@elige{#2}{\bm@tapa{#2}}}
\long\def\bm@invisible<#1>#2{\bm@ve{#1}\bm@elige{\bm@tapa{#2}}{#2}}
\long\def\bm@alt<#1>{\bm@ve{#1}\bm@elige}
\long\def\bm@temporal<#1>#2#3#4{\bm@ve{#1}\bm@elige{#3}{\ifnum\bm@paso<\bm@uno@#2\else#4\fi}}
\def\bm@onslide<#1>{\@ifnextchar\bgroup{\bm@uncover<#1>}{\bm@ve{#1}\bm@elige\bm@muestra\bm@cubre}}
\long\def\bm@alert<#1>#2{\bm@ve{#1}\bm@elige{\textcolor{alerted text.fg}{#2}}{#2}}
\def\only{\bm@con\bm@only}\def\uncover{\bm@con\bm@uncover}\let\visible\uncover\let\action\uncover\def\invisible{\bm@con\bm@invisible}
\def\alt{\bm@con\bm@alt}\def\temporal{\bm@con\bm@temporal}\def\alert{\bm@con\bm@alert}\let\pause\relax
\def\onslide{\@ifstar{\only}{\@ifnextchar+{\bm@onmas}{\bm@con\bm@onslide}}}\def\bm@onmas+{\uncover}
\providecommand\structure[1]{\textcolor{structure}{#1}}\providecommand\usebeamercolor[2][]{}\providecommand\usebeamerfont[1]{}
\definecolor{structure}{HTML}{1B34B8}\colorlet{structure.fg}{structure}\definecolor{alerted text.fg}{HTML}{D3201A}\colorlet{normal text.fg}{black}
\def\bmpaso#1{\bm@paso=#1\relax\global\bm@tope=0\relax}\def\bmtope{\the\bm@tope}
\tikzset{every picture/.append style={execute at end picture={\typeout{BMCAJA \the\pgf@picminx\space\the\pgf@picminy\space\the\pgf@picmaxx\space\the\pgf@picmaxy}}}}
\makeatother
"""


def hasta(t: str, i: int, abre="{", cierra="}") -> int:
    """Con t[i] en la llave que abre, el lugar siguiente a la que la cierra."""
    hondo, n = 0, len(t)
    while i < n:
        c = t[i]
        if c == "\\":
            i += 2; continue
        if c == "{" and abre != "{":                        # entre llaves, un ] no cierra el corchete
            i = hasta(t, i); continue
        if c == abre:
            hondo += 1
        elif c == cierra:
            hondo -= 1
            if not hondo:
                return i + 1
        i += 1
    return n


def utiles(pre: str) -> str:
    """Lo que un dibujo puede necesitar del preámbulo: paquetes de dibujo, estilos, colores y órdenes propias."""
    fuera = []
    for m in re.finditer(r"\\(usepackage|usetikzlibrary|usepgfplotslibrary|usepgflibrary|pgfplotsset|tikzset|tikzstyle|pgfdeclarelayer|pgfsetlayers|definecolor|colorlet|"
                         r"(?:re|provide)?newcommand|renewcommand|providecommand|DeclareMathOperator|pgfmathsetmacro|pgfmathdeclarefunction|def)(?![A-Za-z])\*?", pre):
        j = i = m.end()
        if m[1] == "def":
            j = pre.find("{", i); j = hasta(pre, j) if j >= 0 else i
        else:
            while True:
                k = re.compile(r"\s*").match(pre, j).end()
                if m[1] == "tikzstyle" and pre[k:k + 1] == "=": k = re.compile(r"=\s*").match(pre, k).end()
                if pre[k:k + 1] == "{": j = hasta(pre, k)
                elif pre[k:k + 1] == "[": j = hasta(pre, k, "[", "]")
                elif pre[k:k + 1] == "\\" and "command" in m[1] and j == i: j = re.compile(r"\\([A-Za-z@]+|.)").match(pre, k).end()
                else: break
        x = pre[m.start():j]
        if "command<>" in pre[m.start():i + 2]:
            continue
        if m[1].startswith("use"):                          # de \\usepackage{a,b,c}, solo los que sirven para dibujar; uno por renglón, por si falta alguno
            suyos = [q.strip() for q in x[x.rfind("{") + 1:-1].split(",")]; cab = x[:x.rfind("{")]
            x = "\n".join(f"{cab}{{{q}}}" for q in suyos if q and (m[1] != "usepackage" or re.fullmatch(PAQUETES, q)))
        fuera.append(x)
    return "\n".join(fuera)


_pedidos = set()


def instala(motor: str, archivo: str) -> bool:
    """El LaTeX de Quarto (TinyTeX) trae lo mínimo. Lo que falte se le agrega, igual que hace Quarto al sacar un PDF."""
    tlmgr = Path(motor).with_name("tlmgr.bat" if motor.endswith(".exe") else "tlmgr")
    if "TinyTeX" not in motor or not tlmgr.exists() or archivo in _pedidos: return False
    _pedidos.add(archivo)
    try:
        r = subprocess.run([str(tlmgr), "search", "--global", "--file", "/" + archivo], capture_output=True, text=True, timeout=120).stdout
        paquete = next((m[1] for m in re.finditer(r"(?m)^(\S+):\n((?:\t.*\n?)+)", r) if re.search(r"/" + re.escape(archivo) + r"$", m[2], re.M)), None)
        if not paquete: return False
        print(f"  A tu LaTeX le falta {paquete}; lo instalo…", flush=True)
        return not subprocess.run([str(tlmgr), "install", paquete], capture_output=True, timeout=600).returncode
    except (OSError, subprocess.TimeoutExpired):
        return False


class Dibujante:
    """pide() cada dibujo, compila() todos de una vez y en hechos[clave] queda un SVG por paso."""

    def __init__(self, pre: str, trabajo: Path, avisos: list, letra="10pt"):
        self.utiles, self.trabajo, self.avisos, self.letra = utiles(pre), trabajo, avisos, letra
        self.pedidos, self.hechos, self.sin, self.basta = {}, {}, [], False      # sin: paquetes que faltan; solo se dice si un dibujo sale mal

    def pide(self, codigo: str, pasos=1) -> str:
        clave = hashlib.sha1((self.letra + CAPAS + self.utiles + codigo).encode()).hexdigest()[:12]
        self.pedidos[clave] = {"codigo": codigo, "pasos": max(pasos, self.pedidos.get(clave, {}).get("pasos", 1)), "n": len(self.pedidos) + 1}
        return clave

    def _guardado(self, clave):
        f = self.trabajo / f"dibujo-{clave}.json"
        d = json.loads(f.read_text()) if f.exists() else None
        return d if d and d["pasos"] >= self.pedidos[clave]["pasos"] and all((self.trabajo / h).exists() for h in d["hojas"]) else None

    def compila(self):
        motor = latex(); faltan = [k for k in self.pedidos if not self._guardado(k)]
        if faltan and not (motor and shutil.which("pdftocairo")):
            self.avisos.append("hay dibujos de TikZ y no encontré " + ("un LaTeX para compilarlos. Con el entorno «apuntes» activo: quarto install tinytex" if not motor else "pdftocairo: corre ./instalar en la carpeta de este programa")); faltan = []
        for vuelta in range(9):                             # por si uno resulta tener más pasos, o le falta un paquete al LaTeX
            faltan = [k for k in faltan if not self._guardado(k)] if vuelta else faltan
            if not faltan or self.basta:
                break
            self._corre(motor, faltan)
        solos = [k for k in faltan if not self._guardado(k)] if not self.basta else []
        for k in solos if len(faltan) > 1 else []:          # uno con errores no arrastra a los demás
            self._corre(motor, [k])
        for k, p in self.pedidos.items():
            d = self._guardado(k); self.hechos[k] = [str((self.trabajo / h).resolve()) for h in d["hojas"]] if d else []
            if faltan and not d:
                self.avisos.append(f"no pude compilar el dibujo de TikZ número {p['n']}")
            elif d and d.get("error"):
                self.avisos.append(f"el dibujo de TikZ número {p['n']} tiene un error de LaTeX: {d['error']}")
            if (faltan and not d or d and d.get("error")) and self.sin: self.avisos += [x for x in dict.fromkeys(self.sin) if x not in self.avisos]; self.sin = []

    def _corre(self, motor, claves):
        t = [f"\\documentclass[{self.letra}]{{article}}\n\\usepackage{{tikz,amsmath,amssymb}}\n", self.utiles, "\n", CAPAS,
             "\\def\\bmsale{\\pdfpagewidth=\\wd0 \\pdfpageheight=\\dimexpr\\ht0+\\dp0\\relax\\hoffset=-1in\\voffset=-1in\\shipout\\box0 }\n\\begin{document}\n"]
        for k in claves:
            for s in range(1, self.pedidos[k]["pasos"] + 1):
                t.append(f"\\begingroup\\bmpaso{{{s}}}\\typeout{{BMHOJA {k} {s}}}\\setbox0\\hbox{{\\kern.8pt\\vbox{{\\kern.8pt\\hbox{{{self.pedidos[k]['codigo']}}}\\kern.8pt}}\\kern.8pt}}\\typeout{{BMTOPE {k} \\bmtope}}\\bmsale\\endgroup\n")
        n = "dibujos-" + hashlib.sha1("".join(claves).encode()).hexdigest()[:8]
        (self.trabajo / f"{n}.tex").write_text("".join(t) + "\\end{document}\n", encoding="utf-8")
        (self.trabajo / f"{n}.pdf").write_bytes(b"")
        try:
            subprocess.run([motor, "-interaction=nonstopmode", f"{n}.tex"], cwd=self.trabajo, capture_output=True, timeout=60 + 6 * len(t))
        except subprocess.TimeoutExpired:
            return
        r = self.trabajo / f"{n}.log"; registro = r.read_text(encoding="utf-8", errors="replace") if r.exists() else ""
        falta = re.search(r"File `([\w-]+)(\.sty|\.code\.tex)' not found", registro)
        if falta:
            if instala(motor, falta[1] + falta[2]): return
            de_quarto = "TinyTeX" in motor; n = {"tikz": "pgf"}.get(falta[1], falta[1])
            self.sin.append(f"a tu LaTeX le falta {falta[1]}. " + (f"Instálalo: {Path(motor).with_name('tlmgr')} install {n}" if de_quarto else "Instálalo, o usa el LaTeX de Quarto. Con el entorno «apuntes» activo: quarto install tinytex"))
            antes, self.utiles = self.utiles, re.sub(r"\\use(?:package|tikzlibrary)(?:\[[^\]]*\])?\{[^}]*\b" + re.escape(falta[1].replace("tikzlibrary", "")) + r"\b[^}]*\}", "", self.utiles)
            self.basta = antes == self.utiles; return       # era uno de los que siempre hacen falta: no hay más que intentar
        hojas, topes, errores, cajas = [], {}, {}, {}
        for trozo in re.split(r"(?=BMHOJA )", registro)[1:]:
            m = re.match(r"BMHOJA (\w+) (\d+)", trozo); hojas.append((m[1], int(m[2])))
            for k, v in re.findall(r"BMTOPE (\w+) (\d+)", trozo): topes[k] = max(topes.get(k, 0), int(v))
            c = re.findall(r"BMCAJA (-?[\d.]+)pt (-?[\d.]+)pt (-?[\d.]+)pt (-?[\d.]+)pt", trozo)
            if c: cajas[m[1], int(m[2])] = [float(x) for x in c[-1]]
            e = re.search(r"(?m)^! (.*)", trozo)
            if e: errores.setdefault(m[1], e[1][:90])
        for i, (k, s) in enumerate(hojas, 1):
            subprocess.run(["pdftocairo", "-svg", "-f", str(i), "-l", str(i), f"{n}.pdf", f"dibujo-{k}-{s}.svg"], cwd=self.trabajo, capture_output=True, timeout=120)
        for k in claves:
            p = self.pedidos[k]; h = [f"dibujo-{k}-{s}.svg" for s in range(1, p["pasos"] + 1)]
            if topes.get(k, 0) > p["pasos"]:                # p. ej. \foreach \x … \node<\x>: los pasos se saben al compilar
                p["pasos"] = topes[k]; continue
            if all((self.trabajo / x).exists() and (self.trabajo / x).stat().st_size > 200 for x in h):
                if len(h) > 1: self._misma_caja([self.trabajo / x for x in h], [cajas.get((k, s)) for s in range(1, len(h) + 1)])
                (self.trabajo / f"dibujo-{k}.json").write_text(json.dumps({"pasos": p["pasos"], "hojas": h, "error": errores.get(k)}))


    @staticmethod
    def _misma_caja(hojas, cajas):
        """Todos los pasos de un dibujo, del mismo tamaño y en el mismo lugar: al avanzar no brinca."""
        if any(c is None or c[0] > c[2] for c in cajas): return
        x0, y0, x1, y1 = min(c[0] for c in cajas), min(c[1] for c in cajas), max(c[2] for c in cajas), max(c[3] for c in cajas); bp = 72 / 72.27
        w, h = (x1 - x0 + 1.6) * bp, (y1 - y0 + 1.6) * bp
        for f, c in zip(hojas, cajas):
            f.write_text(re.sub(r'(<svg\b[^>]*?) width="[^"]*" height="[^"]*" viewBox="[^"]*"',
                                rf'\1 width="{w:.3f}pt" height="{h:.3f}pt" viewBox="{(x0 - c[0]) * bp:.3f} {(c[3] - y1) * bp:.3f} {w:.3f} {h:.3f}"', f.read_text(encoding="utf-8"), count=1), encoding="utf-8")


# ------------------------------------------------------------------ colores

DVIPS = dict(x.split(":") for x in ("Apricot:FBB982 Aquamarine:00B5BE Bittersweet:C04F17 Black:221E1F Blue:2D2F92 BlueGreen:00B3B8 BlueViolet:473992 BrickRed:B6321C Brown:792500 "
    "BurntOrange:F7921D CadetBlue:74729A CarnationPink:F282B4 Cerulean:00A2E3 CornflowerBlue:41B0E4 Cyan:00AEEF Dandelion:FDBC42 DarkOrchid:A4538A Emerald:00A99D ForestGreen:009B55 "
    "Fuchsia:8C368C Goldenrod:FFDF42 Gray:949698 Green:00A64F GreenYellow:DFE674 JungleGreen:00A99A Lavender:F49EC4 LimeGreen:8DC73E Magenta:EC008C Mahogany:A9341F Maroon:AF3235 "
    "Melon:F89E7B MidnightBlue:006795 Mulberry:A93C93 NavyBlue:006EB8 OliveGreen:3C8031 Orange:F58137 OrangeRed:ED135A Orchid:AF72B0 Peach:F7965A Periwinkle:7977B8 PineGreen:008B72 "
    "Plum:92268F ProcessBlue:00B0F0 Purple:99479B RawSienna:974006 Red:ED1B23 RedOrange:F26035 RedViolet:A1246B Rhodamine:EF559F RoyalBlue:0071BC RoyalPurple:613F99 RubineRed:ED017D "
    "Salmon:F69289 SeaGreen:3FBC9D Sepia:671800 SkyBlue:46C5DD SpringGreen:C6DC67 Tan:DA9D76 TealBlue:00AEB3 Thistle:D883B7 Turquoise:00B4CE Violet:58429B VioletRed:EF58A0 White:FFFFFF "
    "WildStrawberry:EE2967 Yellow:FFF200 YellowGreen:98CC70 YellowOrange:FAA21A").split())
XCOLOR = dict(x.split(":") for x in ("red:FF0000 green:00FF00 blue:0000FF cyan:00FFFF magenta:FF00FF yellow:FFFF00 black:000000 white:FFFFFF gray:808080 darkgray:404040 lightgray:BFBFBF "
    "brown:BF8040 lime:BFFF00 olive:808000 orange:FF8000 pink:FFBFBF purple:BF0040 teal:008080 violet:800080").split())


class Colores:
    """De «miazul!60!black» a «#0b1f6e», con los \\definecolor y \\colorlet del archivo."""

    def __init__(self, texto: str):
        self.propios = {}
        for n, modelo, v in re.findall(r"\\definecolor\*?(?:\[[^\]]*\])?\{([^}]+)\}\{([^}]+)\}\{([^}]+)\}", texto):
            c = self.modelo(modelo, v)
            if c: self.propios[n.strip()] = c
        for n, v in re.findall(r"\\colorlet\{([^}]+)\}\{([^}]+)\}", texto):
            c = self.de(v)
            if c: self.propios[n.strip()] = c

    @staticmethod
    def modelo(modelo: str, v: str):
        try:
            m = modelo.strip()
            if m == "HTML": return tuple(int(v.strip()[k:k + 2], 16) for k in (0, 2, 4))
            x = [float(a) for a in v.split(",")]
            if m == "RGB": return tuple(round(a) for a in x[:3])
            if m == "rgb": return tuple(round(255 * a) for a in x[:3])
            if m.lower() == "gray": return (round(x[0] * (255 if m == "gray" else 17)),) * 3
            if m == "cmyk": return tuple(round(255 * (1 - a) * (1 - x[3])) for a in x[:3])
        except (ValueError, IndexError):
            pass
        return None

    def de(self, expr: str):
        """(r, g, b), o None si es un color del tema (structure, fg…) o no se reconoce."""
        partes = expr.strip().split("!"); c = self._uno(partes[0])
        for k in range(1, len(partes), 2):
            try: p = float(partes[k]) / 100
            except ValueError: return c
            otro = self._uno(partes[k + 1]) if k + 1 < len(partes) else (255, 255, 255)
            if c is None or otro is None: return c
            c = tuple(round(a * p + b * (1 - p)) for a, b in zip(c, otro))
        return c

    def _uno(self, n: str):
        n = n.strip(); h = self.propios.get(n)
        if h: return h
        h = XCOLOR.get(n) or DVIPS.get(n)
        if not h:
            from PIL import ImageColor                      # los de svgnames: SteelBlue, DarkGreen…
            h = (ImageColor.colormap.get(n.lower()) or "").lstrip("#") if n.isalpha() and isinstance(ImageColor.colormap.get(n.lower(), ""), str) else ""
        return tuple(int(h[k:k + 2], 16) for k in (0, 2, 4)) if len(h) == 6 else None

    def hex(self, expr: str, modelo=None):
        c = self.modelo(modelo, expr) if modelo else self.de(expr)
        return "#%02x%02x%02x" % c if c else None
