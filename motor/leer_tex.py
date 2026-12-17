"""Lee un .tex y lo deja igual que un cuaderno: mismas figuras, teoremas, ecuaciones y referencias.

Pandoc entiende la estructura (y tus \\newcommand); aquí se ponen los números como los pondría LaTeX
y se resuelven \\ref, \\eqref y \\cite. Si algo no se puede traducir, queda un aviso, no un hueco.
"""
import datetime, re, subprocess
from pathlib import Path

from bs4 import BeautifulSoup, NavigableString, Tag

import formulas
from entorno import PANDOC
from laminas import codigo, hereda
from tikz import Colores, Dibujante, hasta
from traduce import MACROS, traduce, unidades

PLANTILLA = '''<div id="p-titulo">$title$</div><div id="p-sub">$subtitle$</div>$for(author)$<div class="p-autor">$author$</div>$endfor$
<div id="p-fecha">$date$</div><div id="p-resumen">$abstract$</div><div id="p-cuerpo">$body$</div>'''

# por el nombre que se imprime («Teorema», «Lema»…) se sabe qué tipo de recuadro es
CLASES = [("theorem", r"teorema|theorem"), ("lemma", r"lema|lemma"), ("corollary", r"corolario|corollary"), ("proposition", r"proposici|proposition"),
          ("conjecture", r"conjetura|conjecture"), ("definition", r"definici|definition"), ("example", r"ejemplo|example"),
          ("exercise", r"ejercicio|problema|exercise|problem"), ("solution", r"soluci|solution"), ("remark", r"observaci|nota|remark|comentario")]
NUMERADOS = r"equation|align|gather|multline|eqnarray|alignat|flalign"


# ------------------------------------------------------------------ el texto fuente

def texto_de(ruta: Path) -> str:
    """El archivo en la codificación en que esté: los .tex viejos suelen venir en Latin-1 (o en la de las Mac de antes)."""
    b = ruta.read_bytes()
    try: t = b.decode("utf-8-sig")
    except UnicodeDecodeError: t = b.decode("mac_roman" if re.search(rb"\\usepackage\[applemac\]\{inputenc\}", b) else "cp1252", errors="replace")
    return t.replace("\r\n", "\n").replace("\r", "\n")


def junta(ruta: Path, hondo=0, usados=None, casa=None) -> str:
    """El .tex con sus \\input, \\include, \\import y \\subfile ya dentro."""
    casa = casa or ruta.parent                              # LaTeX busca desde la carpeta del archivo principal
    def trae(m):
        dentro, nombre = (m[2], m[3]) if m[3] else ("", m[1] or m[4]); nombre = nombre.strip()
        for c in dict.fromkeys((casa / dentro, ruta.parent / dentro)):
            for q in (c / nombre, c / (nombre + ".tex")):
                if q.is_file() and hondo < 8:
                    if usados is not None: usados.add(q)
                    t = junta(q, hondo + 1, usados, c if dentro else casa); return t.split("\\begin{document}", 1)[-1].split("\\end{document}")[0]
        return m[0]
    return re.sub(r"\\(?:input|include|subfile)\s*\{([^}]+)\}|\\(?:sub)?(?:import|inputfrom|includefrom)\*?\s*\{([^}]*)\}\s*\{([^}]+)\}|\\input\s+([\w./-]+)", trae, sin_comentarios(texto_de(ruta)))


def sin_comentarios(t: str) -> str:
    """Como LaTeX: el % se lleva el resto del renglón y el salto, salvo dentro del código."""
    return re.sub(r"(\\begin\{((?:verbatim|Verbatim|BVerbatim|LVerbatim|lstlisting|minted|semiverbatim|alltt)\*?)\}[\s\S]*?\\end\{\2\}|\\(?:verb\*?|lstinline(?:\[[^\]]*\])?)([^\w\s*{\[]).*?\3|\\[\s\S])"
                  r"|%[^\n]*(?:\n[ \t]*(?=\S))?", lambda m: m[1] or "", t)


def dibujos(fuente: str, trabajo: Path, avisos: list) -> str:
    """Los tikzpicture entran como imagen."""
    d = Dibujante(fuente.split(r"\begin{document}")[0], trabajo, avisos); patron = re.compile(r"\\begin\{(tikzpicture|circuitikz|tikzcd)\}.*?\\end\{\1\}", re.S)
    fuente = patron.sub(lambda m: f"\\bmdibujo{{{d.pide(m[0])}}}", fuente)
    if d.pedidos: d.compila()
    return re.sub(r"\\bmdibujo\{(\w+)\}", lambda m: f"\\includegraphics{{{d.hechos[m[1]][0]}}}" if d.hechos.get(m[1]) else "", fuente)


# ------------------------------------------------------------------ bibliografía escrita a mano

def bibliografia(fuente: str):
    """\\begin{thebibliography}: cada \\bibitem queda como un bloque que pandoc respeta. Devuelve (fuente, {clave: número})."""
    citas = {}
    def pone(m):
        fuera = []
        for x in re.split(r"\\bibitem(?![A-Za-z])", m[1])[1:]:
            k = re.match(r"\s*(?:<[^>]*>)?\s*(?:\[((?:[^\[\]{}]|\{[^{}]*\})*)\])?\s*\{([^}]*)\}(.*)", x, re.S)
            if k:
                citas[k[2].strip()] = re.sub(r"[{}]", "", k[1]).strip() if k[1] else str(sum(v.isdigit() for v in citas.values()) + 1)
                fuera.append(f"\\begin{{bmentrada-{len(citas)}}}{re.sub(chr(92) * 2 + 'newblock(?![A-Za-z])', '', k[3]).strip()}\\end{{bmentrada-{len(citas)}}}")
        return "\n\n\\begin{bmbiblio}" + "\n\n".join(fuera) + "\\end{bmbiblio}\n\n"
    return re.sub(r"\\begin\{thebibliography\}(?:\{[^}]*\})?(.*?)\\end\{thebibliography\}", pone, fuente, flags=re.S), citas


def con_lenguaje(fuente: str) -> str:
    """\\lstset{language=Python} vale para los lstlisting que siguen; pandoc no lo arrastra, así que se les escribe."""
    estilos, vigente, fuera, i = {}, "", [], 0
    def lengua(t):
        m = re.search(r"language\s*=\s*(\{[^{}]*\}|[^,\]}\s]+)", t)
        return m[1] if m else next((estilos[x] for x in re.findall(r"style\s*=\s*\{?([\w-]+)", t) if estilos.get(x)), "")
    for m in re.finditer(r"\\lstdefinestyle\s*\{([^}]*)\}\s*(?=\{)|(\\lstset)\s*(?=\{)|(\\begin\{lstlisting\}|\\lstinputlisting)(\[(?:[^\[\]]|\[[^\]]*\])*\])?", fuente):
        if not m[3]:
            t = fuente[m.end():hasta(fuente, m.end())]
            if m[2]: vigente = lengua(t) or vigente
            else: estilos[m[1]] = lengua(t)
            continue
        ops = (m[4] or "[]")[1:-1]; suyo = lengua(ops) or vigente
        if suyo and "language" not in ops:
            fuera.append(fuente[i:m.start()] + m[3] + "[" + ", ".join(x for x in (ops.strip(), f"language={suyo}") if x) + "]"); i = m.end()
    return "".join(fuera) + fuente[i:]


def fecha_iso(t: str):
    """«16 de diciembre de 2026» → 2026-12-16; None si no es una fecha completa."""
    from leer import MESES
    m = re.search(r"(\d{1,2})\s+de\s+([a-zñ]+)\s+(?:de\s+|del\s+)?(\d{4})", t.lower())
    if m and m[2] in MESES:
        return datetime.date(int(m[3]), MESES.index(m[2]) + 1, int(m[1])).isoformat()
    m = re.search(r"\d{4}-\d{2}-\d{2}", t)
    return m[0] if m else None


# ------------------------------------------------------------------ ecuaciones

def renglones(t: str) -> list:
    """Parte por los \\\\ de fuera (no los de una matriz o un cases interior)."""
    fuera, hondo, llaves, i, ini = [], 0, 0, 0, 0
    while i < len(t):
        if t.startswith(r"\begin{", i): hondo += 1
        elif t.startswith(r"\end{", i): hondo -= 1
        elif t.startswith(r"\\", i):
            if hondo == 0 and llaves == 0:
                fuera.append(t[ini:i]); m = re.match(r"\\\\\*?(\s*\[[^\]]*\])?", t[i:]); i += m.end(); ini = i; continue
            i += 2; continue
        elif t[i] == "\\": i += 2; continue
        elif t[i] == "{": llaves += 1
        elif t[i] == "}": llaves -= 1
        i += 1
    fuera.append(t[ini:])
    return fuera if fuera[-1].strip() else fuera[:-1]


class Ecuaciones:
    """Numera en el orden de lectura, con la misma regla que LaTeX."""

    def __init__(self, ambito: int):
        self.ambito, self.n, self.donde, self.etiquetas, self.previo = ambito, 0, "", {}, ("", 0)
        self.base, self.letra = "", 0                       # dentro de subequations: (2a), (2b)…

    def siguiente(self, seccion: str) -> str:
        if self.base:
            self.letra += 1; return self.base + chr(96 + self.letra)
        pre = ".".join(seccion.split(".")[:self.ambito]) if self.ambito and seccion else ""
        if pre != self.donde:
            self.donde, self.n = pre, 0
        self.n += 1
        return f"{pre}.{self.n}" if pre else str(self.n)

    def limpia(self, trozo: str, numera: bool, seccion: str):
        """(tex sin etiquetas, número o None)"""
        etqs = re.findall(r"\\label\{([^}]*)\}", trozo); t = re.sub(r"\s*\\label\{[^}]*\}", "", trozo)
        m = re.search(r"\\tag(\*?)\s*\{(" + formulas.ANIDADO + r")\}", t)
        if m:
            num = "\u2060" * bool(m[1]) + m[2].strip(); t = t[:m.start()] + t[m.end():]
        else:
            num = self.siguiente(seccion) if numera and not re.search(r"\\(?:nonumber|notag)\b", t) else None
        for e in etqs:
            self.etiquetas[e] = formulas.letrero(num or "")
        return re.sub(r"\\(?:nonumber|notag)\b", "", t), num

    def pone(self, tex: str, seccion: str):
        """Devuelve (tex listo para MathJax, [números])."""
        ini, fin = re.search(r"\\bmsubini\{([^}]*)\}", tex), r"\bmsubfin{}" in tex
        if ini or fin: tex = re.sub(r"\\bmsub(?:ini\{[^}]*\}|fin\{\})", "", tex)
        if ini:
            self.base, self.letra = self.siguiente(seccion), 0; self.etiquetas.update({e: self.base for e in ini[1].split(",") if e})
        try: return self._pone(tex, seccion)
        finally: self.base = "" if fin else self.base

    def _pone(self, tex: str, seccion: str):
        if r"\bmigual{}" in tex:                           # la misma ecuación en otro paso de la lámina: conserva su número
            tex = tex.replace(r"\bmigual{}", ""); self.donde, self.n = self.previo
        self.previo = (self.donde, self.n)
        m = re.match(rf"\s*\\begin\{{({NUMERADOS})(\*?)\}}(\{{\d+\}})?(.*)\\end\{{\1\2\}}\s*$", tex, re.S)
        if not m:
            t, num = self.limpia(tex, False, seccion)
            return t + (rf"\tag{{{num}}}" if num else ""), [num] if num else []
        tipo, estrella, cols, dentro = m[1], bool(m[2]), m[3] or "", m[4]
        if tipo in ("equation", "multline"):
            t, num = self.limpia(dentro, not estrella, seccion)
            t = t.strip() if tipo == "equation" else "\\begin{multline*}" + t + "\\end{multline*}"
            return t + (rf"\tag{{{num}}}" if num else ""), [num] if num else []
        if tipo == "eqnarray":
            dentro = re.sub(r"&\s*([^&\\]*?)\s*&", r"&\1 ", dentro)
        partes = [self.limpia(r, not estrella, seccion) for r in renglones(dentro)]
        nums = [n for _, n in partes]
        caja = {"gather": "gathered", "alignat": "alignedat"}.get(tipo, "aligned")
        t = f"\\begin{{{caja}}}{cols if caja == 'alignedat' else ''}" + r"\\".join(p for p, _ in partes) + f"\\end{{{caja}}}"
        return t + (r"\tag{" + ";".join(n or "" for n in nums) + "}" if any(nums) else ""), nums


class Contadores:
    """Los números de teoremas, figuras y tablas, con las reglas de LaTeX: [section], [otro teorema], \\numberwithin, capítulos."""

    def __init__(self, pre: str, libro: bool):
        self.teo, self.dentro, self.como, self.cuenta, self.ultimo = {}, {}, {}, {}, {}
        for m in re.finditer(r"\\newtheorem(\*?)\s*\{([^}]+)\}\s*(?:\[([^\]]*)\])?\s*\{(?:[^{}]|\{[^{}]*\})*\}\s*(?:\[([^\]]*)\])?", pre):
            self.teo[m[2]] = not m[1]; self.como[m[2]] = (m[3] or "").strip(); self.dentro[m[2]] = (m[4] or "").strip()
        if libro: self.dentro.update(figure="chapter", table="chapter")
        for m in re.finditer(r"\\(?:numberwithin|counterwithin\*?)\s*\{([^}]+)\}\s*\{([^}]+)\}", pre): self.dentro[m[1]] = m[2]
        self.nivel = {"part": 0, **({"chapter": 1, "section": 2, "subsection": 3, "subsubsection": 4} if libro else {"section": 1, "subsection": 2, "subsubsection": 3})}

    def siguiente(self, que: str, seccion: str) -> str:
        while self.como.get(que) in self.teo: que = self.como[que]
        d = self.dentro.get(que, ""); k = self.nivel.get(d, 0); pre = ""
        if k: pre = ".".join((seccion.split(".") if seccion else [])[:k] + ["0"] * max(0, k - len(seccion.split(".") if seccion else []))); pre = "" if que in ("figure", "table") and set(pre) <= set("0.") else pre
        elif d in self.teo:
            while self.como.get(d) in self.teo: d = self.como[d]
            pre = self.ultimo.get(d, "0")
        antes, n = self.cuenta.get(que, ("", 0)); n = n + 1 if antes == pre else 1; self.cuenta[que] = (pre, n)
        self.ultimo[que] = f"{pre}.{n}" if pre else str(n); return self.ultimo[que]

    def teoremas(self, cuerpo):
        seccion = ""
        for x in cuerpo.find_all(["section", "div"]):
            if x.name == "section": seccion = x.get("data-number") or seccion; continue
            env = next((c for c in x.get("class") or [] if c in self.teo), None)
            if env: x["data-cual"] = self.siguiente(env, seccion) if self.teo[env] else "-"       # \\newtheorem* no lleva número


def idioma_de(pre: str) -> str:
    """El idioma principal del documento (el último de babel); sin decir nada, español."""
    m = re.search(r"\\usepackage\[([^\]]*)\]\{babel\}", pre) or re.search(r"\\set(?:main|default)language(?:\[[^\]]*\])?\{([^}]*)\}", pre)
    lenguas = [x.split("=")[-1].strip() for x in m[1].split(",")] if m else []
    lenguas = [x for x in lenguas if x in ("english", "USenglish", "american", "british", "UKenglish", "spanish")]
    return "es" if not lenguas or lenguas[-1] == "spanish" else "en"


def palabras(pre: str, lang: str) -> dict:
    """Cómo se llaman aquí las figuras y las tablas. Babel dice «Cuadro», salvo con es-tabla o mexico."""
    p = {"fig": "Figura", "tbl": "Tabla", "sec": "Sección", "ec": "Ecuación", "dem": "Demostración", "refs": "Referencias", "alg": "Algoritmo"} if lang == "es" else \
        {"fig": "Figure", "tbl": "Table", "sec": "Section", "ec": "Equation", "dem": "Proof", "refs": "References", "alg": "Algorithm"}
    b = re.search(r"\\usepackage\[([^\]]*spanish[^\]]*)\]\{babel\}", pre)
    if b and not re.search(r"es-tabla|mexico", b[1] + " ".join(re.findall(r"\\documentclass\[([^\]]*)\]", pre))):
        p["tbl"] = "Cuadro"
    for clave, orden in (("tbl", r"(?:spanish)?tablename"), ("fig", r"(?:spanish)?figurename"), ("dem", "proofname"), ("refs", r"(?:refname|bibname)")):
        m = re.search(r"\\(?:renewcommand\*?|def)\s*\{?\\" + orden + r"\}?\s*\{([^{}\\]+)\}", pre)
        if m:
            p[clave] = m[1].strip()
    if m := re.search(r"\\floatname\s*\{algorithm\}\s*\{([^}]*)\}|\\renewcommand\*?\s*\{?\\(?:ALG@name|algorithmcfname)\}?\s*\{([^}]*)\}", pre): p["alg"] = (m[1] or m[2]).strip()
    return p


def suelto(d) -> str:
    """Lo de adentro, sin el párrafo que lo envuelve."""
    q = [h for h in d.contents if isinstance(h, Tag) or str(h).strip()]
    return _dentro(q[0]) if len(q) == 1 and isinstance(q[0], Tag) and q[0].name == "p" else " ".join(_dentro(h) if isinstance(h, Tag) and h.name == "p" else str(h) for h in q)


def con_numeros(pre: str, estilo: str) -> str:
    """¿Las citas van como [1]? «por autor» (plain), «como se citan» (unsrt) o "" si van con autor y año."""
    paquete = lambda n: re.search(r"\\usepackage\s*(?:\[([^\]]*)\])?\s*\{[^}]*\b" + n + r"\b[^}]*\}", pre); b, n = paquete("biblatex"), paquete("natbib")
    if b:
        o = b[1] or ""; return "" if re.search(r"authoryear|authortitle|apa|chicago|mla|verbose|harvard", o) else "como se citan" if re.search(r"sorting\s*=\s*none|ieee|phys|nature|science", o) else "por autor"
    if paquete("apacite") or re.search(r"apa|chicago|harvard|agsm|dcu", estilo) or n and not re.search(r"number|super", n[1] or "") and "\\setcitestyle{num" not in pre: return ""
    return "como se citan" if re.search(r"unsrt|ieee|^aps|^aip|JHEP|iop|vancouver", estilo) else "por autor"


def en_utf8(b: Path, trabajo: Path) -> Path:
    """Un .bib viejo en Latin-1, pasado a lo que pandoc sabe leer."""
    try: b.read_bytes().decode("utf-8"); return b
    except UnicodeDecodeError: f = trabajo / ("bib-" + b.name); f.write_text(texto_de(b), encoding="utf-8"); return f.resolve()


def perdidas(original: str, dichas: str) -> list:
    """Palabras del .tex que no llegaron a la página. Es la red de seguridad: lo que pandoc no entiende, lo borra sin avisar."""
    import unicodedata
    llano = lambda x: "".join(c for c in unicodedata.normalize("NFD", x) if not unicodedata.combining(c)).lower()
    G = r"\s*\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}"; O = r"(?:\s*<[^<>\n]*>)?(?:\[[^\]]*\])*"
    t = original.split("\\begin{document}", 1)[-1].split("\\end{document}")[0]
    if "{beamer}" in original: t = re.sub(r"\\begin\{frame\}<0>[\s\S]*?\\end\{frame\}|\\mode\s*<article>" + G, " ", t); t = re.sub(r"(?<=[A-Za-z}\]+*])<[^<>\n]{1,40}>", "", t)
    t = re.sub(r"\\begin\{(tikzpicture|circuitikz|tikzcd|comment|note|titlepage|filecontents\*?)\}[\s\S]*?\\end\{\1\}|\\iffalse[\s\S]*?\\fi", " ", t)
    # órdenes cuyos argumentos no son texto
    t = re.sub(r"\\(?:(?:re|provide)?newcommand|def|(?:re)?newenvironment|newtheorem|DeclareMathOperator|newtcolorbox|newtcbtheorem|hypersetup|lstset|lstdefinestyle|tikzset|titleformat|captionsetup|definecolor|pgfplotsset|setbeamer\w+|usebeamer\w+|AtBegin\w+|note|todo|"
               r"graphicspath|inputminted|addcontentsline|addtocontents|import|subimport|markboth)\*?(?![A-Za-z])" + O + r"(?:\s*\\[A-Za-z]+)?(?:" + G + O + ")*", " ", t)
    t = re.sub(r"\\begin\s*\{(?:tabular\*?|tabularx\*?|tabulary|longtable|tabu|array|minipage|multicols|wrapfigure|wraptable|adjustbox|textblock\*?|column|overlayarea|tasks)\}" + O + "(?:" + G + O + "){0,2}|" + r"\\fcolorbox" + G + G, " ", t)
    t = re.sub(r"\\(?:label|ref|eqref|[Cc]ref|autoref|nameref|pageref|vref|cite\w*|\w*cite|nocite|includegraphics|bibliography|bibliographystyle|addbibresource|begin|end|vspace|hspace|setcounter|addtocounter|setlength|addtolength|color|textcolor|colorbox|pagecolor|rowcolor|cellcolor|"
               r"rowcolors|pagestyle|thispagestyle|pagenumbering|input|include|subfile|lstinputlisting|usetheme|usetikzlibrary|index|gls\w*|bibitem|hypertarget|hyperlink|url|href|hyperref|markright|fontfamily|selectlanguage|foreignlanguage|SI|si|qty|unit|captionof|documentclass|usepackage|"
               r"resizebox|scalebox|raisebox|rotatebox|multirow|cline|cmidrule|againframe|transition\w*|alt|temporal)\*?(?![A-Za-z])" + O + "(?:" + G + ")?" + O, " ", t)
    t = re.sub(r"\\[`'^\"~=.]\s*\{?\s*\\?([A-Za-z])\s*\}?|\\[uvHckr]\s*\{\s*\\?([A-Za-z])\s*\}", lambda m: m[1] or m[2], t); t = re.sub(r"\\-", "", t); t = re.sub(r"\\[A-Za-z@]+\*?(?:\[[^\]]*\])?", " ", t)
    hay = re.sub(r"[^a-z]+", " ", llano(dichas)); pegado = hay.replace(" ", "")
    return [w for w in dict.fromkeys(re.findall(r"[^\W\d_]{4,}", t)) if llano(w) not in hay and llano(w) not in pegado]


def numerico(trabajo: Path, ordena: bool) -> Path:
    """El estilo de citas [1] de LaTeX: por autor, como plain, o en el orden en que se citan, como unsrt."""
    t = (Path(__file__).resolve().parent / "numerico.csl").read_text(encoding="utf-8"); f = trabajo / "citas.csl"
    f.write_text(t if ordena else re.sub(r"\s*<sort>.*?</sort>", "", t, flags=re.S), encoding="utf-8")
    return f.resolve()


def cabeza_centrada(cuerpo, datos):
    """Sin \\title, el título suele ser el primer bloque centrado: nombre grande, autor y materia."""
    d = next((x for x in cuerpo.contents if isinstance(x, Tag) or str(x).strip()), None)
    while isinstance(d, Tag) and d.name in ("div", "section") and "center" not in (d.get("class") or []) and d.find(True, recursive=False):
        d = d.find(True, recursive=False)
    if not isinstance(d, Tag) or "center" not in (d.get("class") or []) or d.find(["img", "embed", "table"]) or d.select_one("span.math.display"):
        return
    partes = [x for p in (d.find_all(["p", re.compile("^h[1-6]$")], recursive=False) or [d]) for x in re.split(r"<br\s*/?>", _dentro(p))]
    llano = lambda h: re.sub(r"\s+", " ", BeautifulSoup(h, "html.parser").get_text(" ")).strip()
    partes = [(h.strip(), llano(h)) for h in partes if llano(h)]
    if not partes or len(partes) > 10 or not 3 <= len(partes[0][1]) <= 140 or sum(len(t) for _, t in partes) > 500:
        return
    datos["titulo"] = re.sub(r"</?(?:strong|span|em|b)\b[^>]*>", "", partes[0][0]); resto = partes[1:]
    for i, (h, t) in enumerate(resto):                      # «Nombre Apellido», quizá con «Autor:» delante
        if re.match(r"(?:Universidad|Instituto|Facultad|Escuela|Departamento|Colegio|Centro|Laboratorio|Maestr[oa]|Profesora?|Tarea|Pr[aá]ctica|Proyecto|Materia|Curso|Reporte|Licenciatura|Ingenier[ií]a|University|Department|Faculty|School|Institute)\b", t): continue
        m = re.fullmatch(r"(?:(?:Autora?|Alumn[oa]|Nombre|Por|Elabor[oó]|Presenta|By|Author)\s*:?\s*)?((?:[A-ZÁÉÍÓÚÑ][\wáéíóúñü.’'-]*|de|del|la|y|los)(?:\s+(?:[A-ZÁÉÍÓÚÑ][\wáéíóúñü.’'-]*|de|del|la|y|los)){1,6})", t)
        if m and not datos["autor"]:
            datos["autor"] = [m[1]]; resto.pop(i); break
    for i, (h, t) in enumerate(resto):
        if not datos["fecha"] and fecha_iso(t) and len(t) < 45:
            datos["fecha"] = fecha_iso(t); resto.pop(i); break
    datos["subtitulo"] = datos["subtitulo"] or " · ".join(re.sub(r"\s*—\s*", " — ", re.sub(r"</?(?:strong|span)\b[^>]*>", "", h)) for h, _ in resto)
    d.extract()


def _dentro(t) -> str:
    return "".join(str(x) for x in t.contents).strip()


def ancla(num: str) -> str:
    n = re.sub(r"<[^>]*>", "", num); return "ec-" + (re.sub(r"[^A-Za-z0-9]+", "-", n).strip("-") or "-".join(f"{ord(x):x}" for x in n) or "s")


def tono(s, cuerpo, colores):
    """\\textcolor{miazul}: el color tal como está definido en el archivo; el tema lo ajusta para que se lea."""
    for x in [s, cuerpo] if cuerpo not in s.descendants else [s]:
        for t in x.find_all(style=re.compile(r"(?:^|;)\s*(?:background-)?color:")):
            m = re.search(r"(background-)?color:\s*([^;]+)", t["style"]); h = colores.hex(m[2].strip()); t.attrs.pop("style")
            if h and not m[1]: t["class"] = [*(t.get("class") or []), "color"]; t["style"] = f"--c:{h}"


def escrita_a_mano(cuerpo, citas, L, DICE, en_lamina):
    """La lista de \\begin{thebibliography} y sus \\cite."""
    claves = list(citas)
    for d in cuerpo.find_all("div", class_="bmbiblio"):
        lista = L.nuevo("div", "refs")
        for e in d.find_all("div", class_=re.compile(r"^bmentrada-\d+$")):
            k = claves[int(e["class"][0].split("-")[1]) - 1]; ps = e.find_all("p", recursive=False)
            for p in ps: p.insert_after(" "); p.unwrap()
            x = L.nuevo("div", "entrada-ref", f"[{citas[k]}] ", id="ref-" + k)
            for h in list(e.contents): x.append(h.extract())
            lista.append(hereda(e, x))
        if en_lamina: d.replace_with(hereda(d, lista)); continue
        sec = L.nuevo("section", "n1 bibliografia", id="referencias"); sec.append(L.nuevo("h2", None, DICE["refs"])); sec.append(lista); d.replace_with(sec)
    for c in cuerpo.select("span.citation[data-cites]") if citas else []:
        ks = c["data-cites"].split()
        if all(k in citas for k in ks):
            c.replace_with(L.nuevo("span", "citation", "[" + ", ".join(f'<a class="ref cita" href="#ref-{k}">{citas[k]}</a>' for k in ks) + "]"))


# ------------------------------------------------------------------ todo junto

def convierte(ruta: Path, trabajo: Path):
    from leer import Limpieza, NotaError, _interior
    avisos = []
    fuente = junta(ruta)
    if r"\begin{document}" not in fuente:
        raise NotaError("Este .tex no tiene \\begin{document}: parece un pedazo de otro. Abre el archivo principal.")
    fuente, citas = bibliografia(con_lenguaje(fuente)); pre = fuente.split(r"\begin{document}", 1)[0]; lang = idioma_de(pre); DICE = palabras(pre, lang); pase = None
    bibs = [ruta.parent / (b.strip() + ("" if b.strip().endswith(".bib") else ".bib")) for m in re.findall(r"\\(?:bibliography|addbibresource)(?:\[[^\]]*\])?\{([^}]+)\}", fuente) for b in m.split(",")]
    estilo = re.search(r"\\bibliographystyle\s*\{([^}]*)\}", fuente); beamer = bool(re.search(r"\\documentclass\s*(\[[^\]]*\])?\s*\{beamer\}", fuente))
    original = fuente; fuente, algos = traduce(fuente, lang, beamer, avisos); pre = fuente.split(r"\begin{document}", 1)[0]
    if beamer:
        import laminas, leer_beamer
        pase = leer_beamer.Pase(fuente, trabajo, avisos, DICE, lang); fuente = pase.para_pandoc(); colores, crudos = pase.colores, pase.crudos
    else:
        colores, crudos = Colores(fuente), []
        def guarda(m): crudos.append(("Highlighting", m[1])); return f"\n\n\\begin{{bmcrudo-{len(crudos)}}}\\end{{bmcrudo-{len(crudos)}}}\n\n"
        fuente = re.sub(r"(?:\\begin\{Shaded\}\s*)?\\begin\{Highlighting\}(?:\[[^\]]*\])?\n?([\s\S]*?)\\end\{Highlighting\}(?:\s*\\end\{Shaded\})?", guarda, fuente)
        fuente = dibujos(fuente, trabajo, avisos)
    (trabajo / "nota.tex").write_text(fuente, encoding="utf-8"); (trabajo / "plantilla.html").write_text(PLANTILLA, encoding="utf-8")
    orden = [PANDOC, "-f", "latex", "-t", "html5", "--mathjax", "--section-divs", "--wrap=none", "--template", str((trabajo / "plantilla.html").resolve()),
             "--resource-path", str(ruta.parent), "-M", f"lang={lang}"]
    if not pase and not re.search(r"\\setcounter\{secnumdepth\}\{(?:0|-\d)\}", pre):
        orden.append("--number-sections")
    for b in bibs:
        if b.exists(): orden += ["--bibliography", str(en_utf8(b, trabajo))]
        else: avisos.append(f"no encontré la bibliografía {b.name}")
    if any(b.exists() for b in bibs):
        orden += ["--citeproc", "-M", "link-citations=true"]
        como = con_numeros(pre, estilo[1] if estilo else "")
        if como: orden += ["--csl", str(numerico(trabajo, como == "por autor"))]
    r = subprocess.run([*orden, str((trabajo / "nota.tex").resolve())], cwd=ruta.parent, capture_output=True, text=True, timeout=300)
    if r.returncode:
        raise NotaError("No pude leer el LaTeX:\n    " + "\n    ".join([l for l in r.stderr.splitlines() if l.strip()][:8]))
    s = BeautifulSoup(r.stdout, "html.parser"); L = Limpieza(s)
    pieza = lambda i: s.find(id=i)
    cuerpo = pieza("p-cuerpo").extract()
    if pase: laminas.antes(cuerpo, pase, L)

    # -- portada: \title, \author, \date; el título puede traer la segunda línea tras un \\
    tit = pieza("p-titulo")
    for n in [*tit.select("a.footnote-ref"), *(x for a in s.select(".p-autor") for x in a.select("a.footnote-ref"))]:
        n.decompose()
    partes = [p for p in re.split(r"<br\s*/?>", _interior(tit)) if BeautifulSoup(p, "html.parser").get_text(strip=True)]
    limpio = lambda h: re.sub(r"^(?:<(?:strong|span|em)[^>]*>)+(.*?)(?:</(?:strong|span|em)>)+$", r"\1", h.strip(), flags=re.S)
    fecha = pieza("p-fecha").get_text(" ", strip=True)
    partes = [limpio(p) for p in partes]
    while len(partes) > 1 and (re.search(r"\b(?:de|del|la|el|los|las|y|e|o|u|a|al|en|para|por|con|sobre|the|of|and|to|in|for|with)$", partes[0].strip(), re.I) or re.match(r"[a-záéíóúñ]", partes[1].strip())):
        partes[:2] = [partes[0].strip() + " " + partes[1].strip()]          # un \\ a media frase no es un subtítulo
    datos = {"titulo": partes[0] if partes else "", "subtitulo": _interior(pieza("p-sub")) or " · ".join(partes[1:]),
             "autor": [re.split(r"<br\s*/?>", _interior(a))[0].strip() for a in s.select(".p-autor") if a.get_text(strip=True)],
             "fecha": fecha_iso(fecha) or fecha, "resumen": _interior(pieza("p-resumen"))}
    if pase: datos["firman"], datos["institucion"], datos["sin_fecha"] = list(datos["autor"]), [laminas.interior(x.extract()) for x in cuerpo.select(".bminst") if x.get_text(strip=True)], bool(re.search(r"\\date\s*(?:\[[^\]]*\])?\s*\{\s*\}", pase.pre))
    datos["autor"] = [BeautifulSoup(re.sub(r"<sup>.*?</sup>", "", a), "html.parser").get_text(" ", strip=True) for a in datos["autor"]]
    if not datos["titulo"] and not pase:
        cabeza_centrada(cuerpo, datos)
    tono(s, cuerpo, colores)
    for d in cuerpo.find_all("div", class_=re.compile(r"^bmcrudo-\d+$")) if not pase else []:
        d.replace_with(codigo(*crudos[int(d["class"][0].split("-")[1]) - 1], L))

    if ap := cuerpo.find("div", class_="bmapendice"):
        base = next((int(x["data-number"].split(".")[0]) for x in ap.find_all_previous("section") if x.get("data-number")), 0)
        for x in ap.find_all_next("section"):
            if x.get("data-number"):
                a, *r = x["data-number"].split("."); x["data-number"] = ".".join([chr(64 + max(1, int(a) - base)), *r]); q = x.find("span", class_="header-section-number")
                if q is not None: q.string = x["data-number"]
        for x in cuerpo.find_all("div", class_="bmapendice"): x.decompose()
    seccion_de = lambda x: next((p["data-number"] for p in x.parents if isinstance(p, Tag) and p.name == "section" and p.get("data-number")), "")
    num, nombre = {}, {}                                    # etiqueta → número y palabra («Figura»)
    for sec in cuerpo.find_all("section"):
        if sec.get("id") and sec.get("data-number"):
            num[sec["id"]], nombre[sec["id"]] = sec["data-number"], DICE["sec"]

    # -- ecuaciones
    libro = bool(re.search(r"\\documentclass(\[[^\]]*\])?\{(?:report|book|scrreprt|scrbook|memoir)\}", pre))
    m = re.search(r"\\(?:numberwithin|counterwithin\*?)\{equation\}\{(\w+)\}", pre)
    ambito = ({"chapter": 1, "section": 2, "subsection": 3} if libro else {"section": 1, "subsection": 2}).get(m[1], 0) if m else int(libro)
    ecs = Ecuaciones(ambito); puestas, sitio = set(), {}       # sitio: etiqueta → a dónde lleva (puede haber muchas (∗))
    for e in cuerpo.select("span.math.display"):
        t = re.sub(r"^\s*\\\[|\\\]\s*$", "", e.get_text()); antes = set(ecs.etiquetas)
        t, nums = ecs.pone(t, seccion_de(e)); e.string = "\\[" + t + "\\]"
        nums = [n for n in map(formulas.letrero, (n or "" for n in nums)) if n]
        if nums and re.fullmatch(r"[\d.]+a", nums[0]): nums.insert(0, nums[0][:-1])       # a (2) se llega por (2a)
        for n in reversed(nums):
            k = ancla(n); k = next(x for x in (k, *(f"{k}-{j}" for j in range(2, 9999))) if x not in puestas); puestas.add(k)
            e.insert_before(L.nuevo("span", "ancla-ec", id=k)); sitio.update({x: k for x in set(ecs.etiquetas) - antes if ecs.etiquetas[x] == n})
    num.update(ecs.etiquetas)

    # -- figuras y cuadros, en el orden en que aparecen
    cuentas = Contadores(pre, libro); toca = lambda clase, x: cuentas.siguiente({"fig": "figure", "tbl": "table"}[clase], seccion_de(x))
    anchos = {Path(a[1]).stem: a[0] for a in re.findall(r"\\includegraphics\s*\[[^\]]*?width\s*=\s*([\d.]*)\s*\\(?:text|line|column)width[^\]]*\]\s*\{([^}]+)\}", fuente)}
    for em in cuerpo.find_all("embed"):
        em.name = "img"
    for im in cuerpo.find_all("img"):
        a = anchos.get(Path(im.get("src", "")).stem)
        if a and not im.get("style"):
            im["style"] = f"width:{float(a) * 100:.0f}%"
    def cuadro(numero, palabra, cap):
        return f'<b class="etq">{palabra} {numero}</b> {_interior(cap)}' if cap and cap.get_text(strip=True) else f'<b class="etq">{palabra} {numero}</b>'
    for x in cuerpo.find_all(["figure", "table"]):
        if x.name == "figure":
            if x.find_parent("figure"):
                continue
            cap = next((c for c in x.find_all("figcaption") if c.find_parent("figure") is x), None)
            tabla = x.find("table")
            clase = "tbl" if tabla and not x.find("img") else "fig"; palabra = DICE[clase]
            n = toca(clase, x) if cap else ""; nueva = L.nuevo("figure", "tabla" if clase == "tbl" else "fig", id=x.get("id"))
            lam = L.nuevo("div", "rueda" if clase == "tbl" else "lamina")
            subs = [f for f in x.find_all("figure")]
            for k, f in enumerate(subs):
                f2 = L.nuevo("figure", "sub", id=f.get("id")); letra = chr(97 + k)
                c2 = f.find("figcaption"); c2 = c2.extract() if c2 else None
                for h in f.find_all("img") or list(f.contents): f2.append(h.extract())
                f2.append(L.nuevo("figcaption", None, f"({letra}) {_interior(c2) if c2 else ''}"))
                if f.get("id"): num[f["id"]], nombre[f["id"]] = f"{n}{letra}", palabra
                lam.append(f2)
            if len(subs) > 1: lam["class"] = "lamina varias"
            pie = cap.extract() if cap else None
            for h in list(x.contents):
                if isinstance(h, Tag) and h.name != "figure": lam.append(h.extract())
            p = L.nuevo("figcaption", None, cuadro(n, palabra, pie)) if cap else None
            for h in ([p, lam] if clase == "tbl" else [lam, p]):
                if h: nueva.append(h)
            if x.get("id"): num[x["id"]], nombre[x["id"]] = n, palabra
            x.replace_with(hereda(x, nueva))
        elif not x.find_parent("figure"):
            cap = x.find("caption"); r = L.nuevo("div", "rueda", tabindex="0"); ident = x.attrs.pop("id", None)
            if cap:
                n = toca("tbl", x); cap.extract()
                f = hereda(x, L.nuevo("figure", "tabla", id=ident)); x.replace_with(f); r.append(x); f.append(L.nuevo("figcaption", None, cuadro(n, DICE["tbl"], cap))); f.append(r)
                if ident: num[ident], nombre[ident] = n, DICE["tbl"]
            else:
                x.wrap(hereda(x, r))

    # -- teoremas y demostraciones
    if not pase: cuentas.teoremas(cuerpo)
    for d in cuerpo.find_all("div"):
        clases = d.get("class") or []; p = d.find("p", recursive=False); cual = d.attrs.pop("data-cual", None)
        if "proof" in clases:
            em = p.find("em") if p else None; dicho = em.get_text(" ", strip=True).rstrip(" .") if em else ""
            if em: em.extract()
            n = L.nuevo("section", "teorema t-proof"); n.append(L.nuevo("header", None, f"<b>{DICE['dem'] if dicho in ('Proof', 'Demostración', '') else dicho}</b>"))
            for x in d.find_all(id="bmx-sinqed"): x.extract(); n["class"] = "teorema t-proof sin-qed"
            if p and not p.get_text(strip=True) and not p.find(True) and getattr(p.find_next_sibling(), "name", "") == "p": p.extract()      # el texto sigue al título
            for h in list(d.contents): n.append(h.extract())
            for q in list(n.find_all(string=re.compile("◻\\s*$")))[-1:]:
                q.replace_with(NavigableString(re.sub(r"\s*◻\s*$", "", q)))
            d.replace_with(hereda(d, n)); continue
        st = p.find("strong", recursive=False) if p else None; em = p.contents[0] if p and cual and p.contents and getattr(p.contents[0], "name", None) == "em" else None
        if em and (m2 := re.match(r"(.*?)\s*([\d.]+)$", em.get_text(" ", strip=True))):      # \\theoremstyle{remark}: sin recuadro, como en LaTeX
            em.string = m2[1] if cual == "-" else f"{m2[1]} {cual}"
            if d.get("id") and cual != "-": num[d["id"]], nombre[d["id"]] = cual, m2[1]
            continue
        if not st or not clases or p.contents.index(st) != 0 or not isinstance(st.next_sibling, NavigableString) or not re.match(r"\s*(\(|\.)", st.next_sibling):
            continue
        rot = st.get_text(" ", strip=True); m2 = re.match(r"(.*?)\s*([\d.]+)?$", rot); palabra = m2[1] or rot; cual = cual or (m2[2] or "").rstrip(".")
        if not pase and m2[2]: rot = palabra if cual == "-" else f"{palabra} {cual}"
        tipo = next((c for c, pat in CLASES if re.match(pat, palabra, re.I)), "definition")
        st.extract(); titulo = ""; cabeza = []
        for h in list(p.contents):                          # « (Título). » hasta donde empieza el enunciado
            if isinstance(h, NavigableString) and re.search(r"\.\s*\xa0?\s*$|\.\s\s", h) or isinstance(h, Tag) and h.name == "em":
                if isinstance(h, NavigableString):
                    corte = re.search(r"\.(?=\s|\xa0|$)", h); cabeza.append(str(h)[:corte.start()] if corte else str(h)); h.replace_with(NavigableString(str(h)[corte.end():].lstrip() if corte else ""))
                break
            cabeza.append(str(h)); h.extract()
        titulo = re.sub(r"^\s*\(|\)\s*$", "", "".join(cabeza).strip())
        n = L.nuevo("section", f"teorema t-{tipo}", id=d.get("id"))
        n.append(L.nuevo("header", None, f"<b>{rot}</b>" + (f" <span>{titulo}</span>" if titulo else "")))
        for h in list(d.contents): n.append(h.extract())
        for q in n.find_all("p"):                           # el estilo «plain» llega todo en cursiva: la pone el tema
            hs = [h for h in q.contents if isinstance(h, Tag) or str(h).strip()]
            if len(hs) == 1 and isinstance(hs[0], Tag) and hs[0].name == "em": hs[0].unwrap()
        if d.get("id") and m2[2] and cual != "-": num[d["id"]], nombre[d["id"]] = cual, palabra
        d.replace_with(hereda(d, n))
    for d in cuerpo.select("div.bmcuadro"):                 # tcolorbox, mdframed, un \\fbox con párrafos…
        tit = d.find("div", class_="bmtitulo"); firme = d.find("div", class_="bmfirme"); cab = suelto(tit) if tit else ""
        for x in (tit, firme):
            if x: x.decompose()
        n = L.nuevo("section", "recuadro") if pase else L.nuevo("aside", "aviso a-note" + (" firme" if firme else ""))
        if cab: n.append(L.nuevo("header", None, f"<b>{cab}</b>"))
        for h in list(d.contents): n.append(h.extract())
        d.replace_with(hereda(d, n))
    for d in cuerpo.find_all("div", class_=re.compile(r"^bmalgoritmo-\d+$")):
        a = algos[int(d["class"][0].split("-")[1]) - 1]; tit = d.find("div", class_="bmtitulo"); n = L.nuevo("figure", "algoritmo")
        if a["n"]: num.update({e: str(a["n"]) for e in a["etqs"]}); nombre.update({e: DICE["alg"] for e in a["etqs"]})
        if a["etqs"]: n["id"] = a["etqs"][0]
        if tit: cab = suelto(tit); tit.decompose(); n.append(L.nuevo("figcaption", None, f'<b class="etq">{DICE["alg"]} {a["n"]}</b>' + (f" {cab}" if cab else "")))
        caja = L.nuevo("div", "renglones", tabindex="0"); n.append(caja)
        for r in d.find_all("div", class_=re.compile(r"^bmr-\d+-\d+$")):
            _, sangria, k = r["class"][0].split("-"); p = L.nuevo("p", None, suelto(r)); caja.append(hereda(r, p))
            if sangria != "0": p["style"] = f"--s:{sangria}"
            if k != "0": p["data-n"] = k
        if any(p.get("data-n") for p in caja.find_all("p")): caja["class"] = "renglones con-num"
        d.replace_with(hereda(d, n))
    for x in cuerpo.find_all(id=re.compile("^bmx-")):
        x["class"] = x["id"][4:]; del x["id"]

    # -- \ref, \eqref, \autoref, \cref
    PALABRA = re.compile(r"((?:la |el |las |los )?)((?:[Ff]ig(?:ura|\.)?|[Tt]abla|[Cc]uadro|[Ss]ecci[oó]n|[Cc]ap[ií]tulo|[Ee]cuaci[oó]n|[Ee]c\.|[Tt]eorema|[Ll]ema|[Cc]orolario|[Pp]roposici[oó]n|[Dd]efinici[oó]n|[Ee]jemplo|[Ee]jercicio|[Oo]bservaci[oó]n|[Aa]lgoritmo|[Aa]lgorithm|[Ff]igure|[Tt]able|[Ss]ection|[Ee]quation|[Ee]q\.|[Tt]heorem|[Ll]emma|[Cc]orollary|[Dd]efinition|[Ee]xample))[\s\xa0]+$")
    for a in cuerpo.select("a[data-reference]"):
        e, tipo = a["data-reference"], a.get("data-reference-type", "ref")
        if e not in num or not num[e]:
            avisos.append(f"referencia sin destino: {e}"); a.replace_with(L.nuevo("span", "sin-destino", "??")); continue
        eq = e in ecs.etiquetas
        visto = f"({num[e]})" if eq and tipo != "ref" and num[e][0] not in "([" else num[e]
        if tipo not in ("ref", "eqref"):
            visto = f"{DICE['ec'] if eq else nombre.get(e, '')} {visto}".strip()
        n = L.nuevo("a", "ref", visto, href="#" + (sitio.get(e) or ancla(num[e]) if eq else e))
        antes = a.previous_sibling
        if isinstance(antes, NavigableString) and tipo in ("ref", "eqref"):     # «Figura~\ref{…}»: toda la frase es el enlace
            mm = PALABRA.search(antes)
            if mm:
                n.insert(0, NavigableString(mm[2] + "\xa0")); antes.replace_with(NavigableString(str(antes)[:mm.start(2)]))
        a.replace_with(n)
    for e in cuerpo.select("span.math"):                    # referencias dentro de una fórmula
        t = e.get_text(); t2 = re.sub(r"\\(eq)?ref\{([^}]*)\}", lambda m: r"\text{" + (f"({num.get(m[2], '?')})" if m[1] else num.get(m[2], "?")) + "}", t)
        if t2 != t: e.string = t2

    # -- lo demás, con las mismas reglas que un cuaderno
    for d in cuerpo.select("div.center, div.flushright, div.flushleft, div.minipage"):
        if d.find("img") or d.find("table") or d.get("class") == ["minipage"]: d.unwrap()
        else: d["class"] = "centro" if "center" in d["class"] else "a-la-derecha" if "flushright" in d["class"] else "bloque"
    for x in cuerpo.find_all(string=re.compile(r"\d\s°(?!C)")): x.replace_with(re.sub(r"(?<=\d)\s°(?!C)", "°", x))      # \\SI{90}{\\degree}: 90°, sin espacio
    L.encabezados(cuerpo); L.codigo(cuerpo)
    for p in cuerpo.find_all("pre"):
        if not p.get("class") or "fuente" not in p["class"] and "salida" not in p["class"]: p.attrs = {"class": "salida", "tabindex": "0", **{k: v for k, v in p.attrs.items() if k in ("data-p", "data-s")}}
    if pase: laminas.grupo_imagenes(cuerpo, L)
    escrita_a_mano(cuerpo, citas, L, DICE, bool(pase))
    L.imagenes_sueltas(cuerpo); L.tablas(cuerpo); L.referencias(cuerpo)
    refs = cuerpo.find(id="refs")
    if refs:
        for a in cuerpo.select("span.citation a"): a["class"] = "ref cita"; a.attrs.pop("role", None)
        sec = L.nuevo("section", "n1 bibliografia", id="referencias"); sec.append(L.nuevo("h2", None, DICE["refs"])); refs.attrs = {"class": "refs"}
        for x in refs.find_all("div"): x.attrs = {"id": x.get("id"), "class": "entrada-ref"}
        sec.append(refs.extract()); pie = cuerpo.select_one("section.pie-notas")
        pie.insert_before(sec) if pie else cuerpo.append(sec)
    for t in cuerpo.find_all(True):
        for k in [k for k in t.attrs if k.startswith("data-latex") or k in ("data-number", "role")]: del t.attrs[k]
    if not pase:                                            # como numera LaTeX: (a) dentro de 1., i. dentro de (a); tras \\appendix, A, B…
        for o in cuerpo.find_all("ol"):
            if k := sum(p.name == "ol" for p in o.parents) if not o.get("type") else 0: o["type"] = "aiA"[min(k, 3) - 1]
    sin = perdidas(original, " ".join([s.get_text(" "), cuerpo.get_text(" "), *(str(v) for v in datos.values()), *(x for _, x in crudos)]))
    if sin: avisos.append(f"revisa la página: del .tex no llegó «{'», «'.join(sin[:6])}»" + (f" y {len(sin) - 6} palabras más" if len(sin) > 6 else ""))
    coma = bool(re.search(r"output-decimal-marker\s*=\s*\{?,|locale\s*=\s*(?:DE|FR|ES)", pre))
    for e in s.select("span.math"):
        t = e.get_text(); t2 = unidades(re.sub(r"(?:\{\})?\\hypertarget\{bmx-marcada\}", r"\\fbox", t), coma)
        if t2 != t: e.string = t2
    for e in cuerpo.select("span.math"):
        t = e.get_text(); t2 = unidades(re.sub(r"(?:\{\})?\\hypertarget\{bmx-marcada\}", r"\\fbox", t), coma)
        if t2 != t: e.string = t2
    meta = {"lang": lang, "physics": bool(re.search(r"\\usepackage(\[[^\]]*\])?\{[^}]*\bphysics\b", pre))}
    if pase:
        for a in cuerpo.select("a.ref.sin-numero"): a["class"] = "ref"
        cuerpo, meta["pase"] = laminas.final(cuerpo, pase, L, DICE); meta["imagenes"] = {k: m for k, m in pase.marcas.items() if m["t"] == "img"}
    return datos, cuerpo, meta, MACROS, avisos
