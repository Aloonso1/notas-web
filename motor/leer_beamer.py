"""Lee una presentación de Beamer y la deja en láminas, cada una con sus pasos.

Pandoc entiende el texto, las listas y las fórmulas, pero pierde lo que la hace presentación: láminas,
pausas, columnas y bloques. Aquí, antes de dársela, cada una de esas cosas se cambia por una marca que
pandoc sí respeta; laminas.py lee después las marcas. Los pasos se cuentan como los cuenta Beamer
(\\pause, <2->, <+->, <.->, \\only, \\alt…), recorriendo cada lámina en el orden en que LaTeX la ejecuta.
"""
import re
from pathlib import Path

from tikz import Colores, Dibujante, hasta
from traduce import BLOQUE, CON_RAYA, LLEVAN, ORDEN, arg, blanco, cajas, columnas_tabla, fin_de, opcion, rotulo_lista, valores

TODO = [[1, None]]
ESPEC = re.compile(r"\s*<([^<>{}$\\\n]*)>")
LLANO = re.compile(r"[^\\{$&~]+")
CRUDOS = r"verbatim\*?|Verbatim\*?|BVerbatim|LVerbatim|lstlisting|minted|semiverbatim|alltt|comment"
MATE_ENV = r"(?:equation|align|gather|multline|eqnarray|alignat|flalign|displaymath|math|IEEEeqnarray)\*?"
LISTAS = ("itemize", "enumerate", "description")
CAJAS = {"block": "", "alertblock": "alerta", "exampleblock": "ejemplo"}
TEOREMAS = {"theorem": ("Teorema", "Theorem"), "corollary": ("Corolario", "Corollary"), "fact": ("Hecho", "Fact"), "lemma": ("Lema", "Lemma"), "problem": ("Problema", "Problem"),
            "solution": ("Solución", "Solution"), "definition": ("Definición", "Definition"), "definitions": ("Definiciones", "Definitions"), "example": ("Ejemplo", "Example"), "examples": ("Ejemplos", "Examples")}
TAMANOS = ("tiny", "scriptsize", "footnotesize", "small", "normalsize", "large", "Large", "LARGE", "huge", "Huge")
COMO_SE_VE = {"only": "s", "onlyenv": "s", "uncover": "p", "uncoverenv": "p", "visible": "p", "visibleenv": "p", "action": "p", "actionenv": "p", "onslide": "p",
              "invisible": "i", "invisibleenv": "i", "alert": "a"}
# en centímetros, como los pone la clase
PAPEL = {"43": (12.8, 9.6), "169": (16, 9), "1610": (16, 10), "149": (14, 9), "141": (14.85, 10.5), "54": (12.5, 10), "32": (13.5, 9), "2013": (14, 9.1)}


# ------------------------------------------------------------------ rangos de pasos: [[1, 2], [4, None]]

def junta(r):
    """Ordena y une los tramos que se tocan."""
    fuera = []
    for a, b in sorted(([max(1, a), b] for a, b in r if b is None or b >= max(1, a)), key=lambda x: (x[0], x[1] or 10 ** 9)):
        if fuera and (fuera[-1][1] is None or a <= fuera[-1][1] + 1):
            fuera[-1][1] = None if fuera[-1][1] is None or b is None else max(fuera[-1][1], b)
        else:
            fuera.append([a, b])
    return fuera


def resto(r):
    """Los pasos que no están en r."""
    fuera, a = [], 1
    for x, y in junta(r):
        if x > a: fuera.append([a, x - 1])
        if y is None: return fuera
        a = y + 1
    return fuera + [[a, None]]


def escrito(r) -> str:
    return ",".join(str(a) if a == b else f"{a}-{'' if b is None else b}" for a, b in junta(r))


# ------------------------------------------------------------------ leer argumentos

def espec(t, i):
    m = ESPEC.match(t, i)
    return (m[1], m.end()) if m and re.fullmatch(r"[\s\w+.,()|:@*-]*", m[1]) else (None, i)


# ------------------------------------------------------------------ una lámina

class Lamina:
    def __init__(self, pase, n, opciones="", ve=None, defecto=None, etiqueta=None):
        self.pase, self.n, self.opciones = pase, n, opciones
        self.pausas, self.tope, self.estado = 1, 1, None      # contador beamerpauses, paso más alto que se menciona, \onslide vigente
        self.defecto, self.titulos, self.subtitulos, self.tipo = defecto, [], [], ""
        self.cola, self.espera = [], ""                       # marcas que aguardan al primer \item o a que pase un \hline
        self.etiquetas = [etiqueta] if etiqueta else []
        self.ve, self.dibujos, self.seccion, self.sub, self.modelo = ve, [], pase.seccion, pase.subseccion, None

    # -- los pasos
    def lee(self, texto: str) -> dict:
        """'+-|alert@+' → {'': [[1, None]], 'alert': [[1, 1]]}. Avanza el contador igual que Beamer."""
        mas, fuera, ajeno = False, {}, False
        def num(x):
            m = re.fullmatch(r"([+.])\s*(?:\(\s*(-?\d+)\s*\))?", x)
            return int(x) if not m else self.pausas - (m[1] == ".") + int(m[2] or 0)
        for parte in texto.split("|"):
            parte = re.sub(r"\s+", "", parte); m = re.match(r"(beamer|presentation|all|handout|second|trans|article)(?::(.*))?$", parte)
            if m:
                if m[1] not in ("beamer", "presentation", "all"):
                    ajeno = ajeno or m[2] is None; continue
                parte = m[2] if m[2] is not None else "*"
            accion, _, parte = parte.rpartition("@"); r = fuera.setdefault(accion, [])
            for x in filter(None, parte.split(",")):
                if x == "*":
                    r.append([1, None]); continue
                m = re.fullmatch(r"(\d+|[+.](?:\(-?\d+\))?)?(-)?(\d+|[+.](?:\(-?\d+\))?)?", x)
                if not m or not (m[1] or m[3] or m[2]): continue
                mas = mas or "+" in x
                a, b = (num(m[1]) if m[1] else None), (num(m[3]) if m[3] else None)
                if not m[2]: b = a
                self.tope = max(self.tope, a or 0, b or 0); r.append([a if a is not None else 0, b])
        if mas: self.pausas += 1
        if "" not in fuera: fuera[""] = [] if ajeno else TODO
        return {k: junta(v) for k, v in fuera.items()}

    def capas(self, texto, orden):
        """Lo que pide <…> en esa orden: [(cómo, pasos)]. Vacío: siempre a la vista. None: nunca."""
        if texto is None: return []
        fuera = []
        for accion, r in self.lee(texto).items():
            c = COMO_SE_VE.get(accion or orden, "p")
            if c == "a" and not accion and orden != "alert": continue
            if c == "i": c, r = "p", resto(r)
            if c == "a": fuera.append(("a", r))
            elif not r: return None
            elif r != TODO: fuera.append((c, r))
        return fuera

    # -- las marcas
    def marca(self, **que) -> str:
        n = len(self.pase.marcas) + 1; self.pase.marcas[n] = {**que, "lamina": self.n}
        return f"\\hypertarget{{bmk{n}}}{{}}"

    def caja(self, nombre, **que):
        n = len(self.pase.marcas) + 1; self.pase.marcas[n] = {**que, "t": nombre, "lamina": self.n}
        return f"bm{nombre}-{n}"

    def envuelve(self, que, dentro: str, **at) -> str:
        n = len(self.pase.marcas) + 1; self.pase.marcas[n] = {"t": "como", "clase": que, **at, "lamina": self.n}
        return f"{{}}\\hypertarget{{bmk{n}}}{{{dentro}}}"      # sin el {}, al empezar un párrafo pandoc lo haría aparte

    # -- recorrer el texto
    def texto(self, t: str) -> str:
        """El mismo trozo, con las órdenes de Beamer cambiadas por marcas."""
        s, i, n, cierres, centrado = [], 0, len(t), [], False

        def pon(x, vale=True):
            if self.cola and self.espera == "tabla" and vale and x.strip():
                s.extend(self.cola); self.cola.clear(); self.espera = ""
            elif self.espera == "tabla" and vale and x.strip():
                self.espera = ""
            s.append(x)

        def marca(x):
            (self.cola if self.espera else s).append(x)

        def abre(capas):
            """Marcas alrededor de un argumento; devuelve las que lo cierran."""
            fin = []
            for c, r in capas:
                if c != "a":
                    m = self.marca(t="abre", que=c, v=r); marca(m); fin.append(self.marca(t="cierra", de=len(self.pase.marcas)))
            return fin[::-1]

        while i < n:
            c = t[i]
            if c == "{":
                j = hasta(t, i); pon("{" + self.texto(t[i + 1:j - 1]) + "}"); i = j; continue
            if c == "$":
                dos = t.startswith("$$", i); fin = "$$" if dos else "$"; j = i + len(fin)
                while j < n and not t.startswith(fin, j): j += 2 if t[j] == "\\" else 1
                self.formula(t[i + len(fin):j], fin, fin, pon, marca, abre); i = j + len(fin); continue
            if c != "\\":
                m = LLANO.match(t, i); x = m[0] if m else c; pon(x); i += len(x); continue
            m = ORDEN.match(t, i)
            if not m: break
            o, j = m[1], m.end(); limpio = o.rstrip("*")

            # ---- renglones y reglas de una tabla
            if o == "\\":
                m2 = re.compile(r"\*?(?:\[[^\]]*\])?").match(t, j); pon("\\\\" + m2[0])
                if self.espera != "lista": self.espera = "tabla"
                i = m2.end(); continue
            if o in ("hline", "toprule", "midrule", "bottomrule", "cline", "cmidrule", "addlinespace", "specialrule", "hhline", "rowcolor", "morecmidrules"):
                m2 = re.compile(r"(?:\s*\([^)]*\)|\s*\[[^\]]*\]|\s*\{[^}]*\})*").match(t, j) if o not in ("hline",) else None
                if o not in ("rowcolor", "hhline", "specialrule", "morecmidrules"): pon(t[i:m2.end() if m2 else j], False)
                i = m2.end() if m2 else j; continue

            # ---- fórmulas
            if o in ("(", "["):
                fin = "\\)" if o == "(" else "\\]"; k = t.find(fin, j); k = n if k < 0 else k
                self.formula(t[j:k], "\\" + o, fin, pon, marca, abre); i = k + 2; continue

            # ---- pasos
            if o == "pause":
                x, j = opcion(t, j); self.pausas = int(x) if x and x.strip().isdigit() else self.pausas + 1
                self.tope = max(self.tope, self.pausas); self.cambia([[self.pausas, None]], marca); i = j; continue
            if limpio == "onslide":
                como = "only" if o.endswith("*") else "onslide"
                if t[j:j + 1] == "+": como, j = "uncover", j + 1
                e, j = espec(t, j); k = blanco(t, j)
                if t[k:k + 1] != "{":
                    c2 = self.capas(e, "onslide") if e is not None else []
                    self.cambia(None if c2 == [] else [r for _, r in c2][0] if c2 else [], marca); i = j; continue
                o = limpio = como; x, j = arg(t, k); self.con_pasos(e, o, x, marca, abre, pon); i = j; continue
            if limpio in ("only", "uncover", "visible", "invisible", "action"):
                e, j = espec(t, j); x, j = arg(t, j)
                if e is None and limpio == "only": e, j = espec(t, j)
                self.con_pasos(e, limpio, x, marca, abre, pon); i = j; continue
            if limpio in ("alt", "temporal"):
                e, j = espec(t, j); partes = []
                for _ in range(2 if limpio == "alt" else 3): x, j = arg(t, j); partes.append(x)
                if e is None: e, j = espec(t, j)
                r = self.lee(e)[""] if e is not None else TODO
                cuando = [r, resto(r)] if limpio == "alt" else [[[1, r[0][0] - 1]] if r and r[0][0] > 1 else [], r, [x for x in resto(r) if r and x[0] > r[0][0]]]
                for x, v in zip(partes, cuando):
                    if junta(v):
                        fin = abre([("s", junta(v))] if junta(v) != TODO else []); pon(self.texto(x)); [marca(y) for y in fin]
                i = j; continue
            if o in ("setcounter", "addtocounter", "stepcounter", "refstepcounter"):
                x, j = arg(t, j); v, j = arg(t, j) if "step" not in o else ("1", j)
                if x == "beamerpauses" and re.fullmatch(r"\s*-?\d+\s*", v): self.pausas = int(v) if o == "setcounter" else self.pausas + int(v)
                i = j; continue

            # ---- resaltar, en todos los pasos o en algunos
            if limpio in ("alert", "structure", "textbf", "textit", "textsl", "emph", "textrm", "textsf", "texttt", "textsc", "underline", "textmd", "textup"):
                e, k = espec(t, j)
                if e is not None or limpio in ("alert", "structure"):
                    x, j = arg(t, k); capas = self.capas(e, "alert") if e is not None else []
                    r = next((r for c2, r in capas or [] if c2 == "a"), None) if capas is not None else []
                    clase = {"alert": "alerta", "structure": "estructura", "textbf": "negrita", "textit": "cursiva", "textsl": "cursiva", "emph": "cursiva"}.get(limpio)
                    dentro = self.texto(x)
                    pon(dentro if r == [] or not clase else self.envuelve(clase, dentro, a=None if r == TODO else r)); i = j; continue
            if limpio in ("textcolor", "color"):
                e, j = espec(t, j); modelo, j = opcion(t, j); nombre, j = arg(t, j)
                if e is None: e, j = espec(t, j)
                r = self.lee(e)[""] if e is not None else TODO; tono = self.pase.tono(nombre, modelo)
                if limpio == "color":
                    if tono is not None and r == TODO:
                        marca(self.marca(t="abre", que="c", v=tono)); cierres.append(self.marca(t="cierra", de=len(self.pase.marcas)))
                    i = j; continue
                x, j = arg(t, j); dentro = self.texto(x)
                pon(dentro if not tono or not r else self.envuelve(tono, dentro, a=None if r == TODO else r)); i = j; continue
            if o in TAMANOS:
                marca(self.marca(t="abre", que="t", v=o)); cierres.append(self.marca(t="cierra", de=len(self.pase.marcas))); i = j; continue
            if o == "centering":
                if not centrado: centrado = True; marca(self.marca(t="abre", que="n", v="centro")); cierres.append(self.marca(t="cierra", de=len(self.pase.marcas)))
                i = j; continue

            # ---- listas, entornos, imágenes
            if o == "item":
                e, j = espec(t, j); rot, j = opcion(t, j)
                if e is None: e, j = espec(t, j)
                if e is None: e = self.defecto
                capas = self.capas(e, "uncover"); s.append("\\item" + (f"[{self.texto(rot)}]" if rot is not None else " "))
                s.extend(self.cola); self.cola.clear(); self.espera = ""
                if capas is None: capas = [("s", [])]
                if capas: s.append(self.marca(t="li", capas=capas))
                i = j; continue
            if o == "begin":
                env, j = arg(t, j); a, b = fin_de(t, j, env); self.entorno(env, t[j:a], pon, marca, abre); i = b; continue
            if limpio in ("includegraphics", "pgfimage", "pgfuseimage", "includesvg"):
                e, j = espec(t, j); op, j = opcion(t, j)
                if e is None: e, j = espec(t, j)
                x, j = arg(t, j); capas = self.capas(e, "only") if e is not None else []
                if capas is not None:
                    fin = abre([("s" if c2 == "p" else c2, r) for c2, r in capas]); pon(self.imagen(x.strip(), valores(op))); [marca(y) for y in fin]
                i = j; continue
            if o == "tikz":
                op, k = opcion(t, j); k2 = blanco(t, k); f = hasta(t, k2) if t[k2:k2 + 1] == "{" else t.find(";", k2) + 1 or n
                pon(self.dibujo(t[i:f])); i = f; continue
            if limpio in ("newcommand", "providecommand", "DeclareMathOperator", "newtheorem"):      # una definición a media lámina: tal cual
                _, j = arg(t, j); _, j = opcion(t, j); _, j = opcion(t, j); _, j = arg(t, j); s.append(cajas(t[i:j])); i = j; continue
            if limpio in LLEVAN and limpio != "boxed" or o in ("pandocbounded", "mbox", "parbox"):
                self.encajada(o, t, j, pon); i = self._fin; continue

            # ---- lo que arma la lámina
            if o in ("frametitle", "framesubtitle"):
                e, j = espec(t, j); _, j = opcion(t, j); x, j = arg(t, j); r = self.lee(e)[""] if e is not None else TODO
                if r: (self.titulos if o == "frametitle" else self.subtitulos).append((r, self.aparte(x)))
                i = j; continue
            if o in ("titlepage", "maketitle", "inserttitlegraphic"):
                if o != "inserttitlegraphic" and not self.tipo:
                    self.tipo = "portada"; logo = self.pase.dato("titlegraphic", self) or self.pase.dato("logo", self)
                    if logo: pon("\n\n" + self.texto(logo) + "\n\n")
                i = j; continue
            if o in ("sectionpage", "subsectionpage", "partpage"):
                self.tipo, self.nivel = "seccion", o[:-4]; i = j; continue
            if o == "tableofcontents":
                op, j = opcion(t, j); self.indice(valores(op), pon); i = j; continue
            if o in ("framebreak", "pagebreak", "newpage", "clearpage"):
                pon("\n\n\\begin{bmcorte}\\end{bmcorte}\n\n"); i = j; continue
            if o == "vfill":
                pon("\n\n\\begin{bmaire}\\end{bmaire}\n\n"); i = j; continue
            if o in ("bibliography", "printbibliography"):
                _, j = opcion(t, j); j = arg(t, j)[1] if o == "bibliography" else j; self.tipo = self.tipo or "refs"; pon("\n\n\\begin{bmrefs}\\end{bmrefs}\n\n"); i = j; continue
            if o in ("note", "notes"):
                e, j = espec(t, j); _, j = opcion(t, j); _, j = arg(t, j); i = j; continue

            # ---- enlaces y lo que Beamer cambia de otras órdenes
            if o in ("beamerbutton", "beamergotobutton", "beamerreturnbutton", "beamerskipbutton"):
                x, j = arg(t, j); pon(self.envuelve("boton", self.texto(x))); i = j; continue
            if o in ("hyperlink", "hypertarget"):
                e, j = espec(t, j); donde, j = arg(t, j); x, j = arg(t, j); donde = re.sub(r"<.*?>", "", donde).strip()
                if donde.startswith("bmx-"): pon(f"{{}}\\hypertarget{{{donde}}}{{{self.texto(x)}}}"); i = j; continue
                if o == "hypertarget": self.etiquetas.append(donde); pon(self.texto(x))
                else: pon(f"\\hyperlink{{{donde}}}{{{self.texto(x)}}}")
                i = j; continue
            if re.fullmatch(r"hyperlink\w+", o):
                x, j = arg(t, j); pon(self.texto(x)); i = j; continue
            if o in ("footnote", "footnotetext"):
                e, j = espec(t, j); _, j = opcion(t, j); x, j = arg(t, j); fin = abre(self.capas(e, "uncover") or []) if e is not None else []
                pon(f"\\footnote{{{self.texto(x)}}}"); [marca(y) for y in fin]; i = j; continue
            if o == "cite" or o in ("citep", "citet", "parencite", "textcite"):
                e, j = espec(t, j); pon("\\" + o); i = j; continue
            if o == "label":
                x, j = arg(t, j); (pon(f"\\label{{{x}}}") if self.en_figura else self.etiquetas.append(x.strip())); i = j; continue
            if o in ("url", "href", "ref", "eqref", "pageref", "autoref", "cref", "Cref", "input", "include", "bmcrudo", "bmverb"):
                _, j = opcion(t, j); x, j = arg(t, j); pon(self.pase.crudo_dentro(o, x) if o.startswith("bm") else f"\\{o}{{{x}}}"); i = j; continue
            if o.startswith("insert") or o in ("secname", "subsecname", "today"):
                x = self.pase.dato(o, self); pon(x if x is not None else ""); i = j; continue

            # ---- adornos que en la página los pone el diseño
            if re.match(r"(?:setbeamer|usebeamer|beamertemplate|trans[a-z]|addtobeamer|defbeamer|usetheme|usecolortheme|usefonttheme|useinnertheme|useoutertheme|logo|hypersetup|thispagestyle|pagestyle|setlength|addtolength|vspace|hspace|phantomsection|protect|"
                        r"animate|animatevalue|tightlist|noindent|par$|captionsetup|renewcommand|vskip|hskip|bigskip|medskip|smallskip|hfill|hfil$|vfil$|linewidth$|nolinebreak|allowbreak|thefootnote|lstset|itemsep|parskip|topsep|parsep|partopsep|leftskip|rightskip|parindent|"
                        r"baselineskip|tabcolsep|arraystretch|abovedisplayskip|belowdisplayskip|abovecaptionskip|belowcaptionskip|selectfont|fontsize|usefont|strut$|null$|relax$|leavevmode$|nointerlineskip|penalty|unskip|ignorespaces|vphantom|hphantom|smash$|negthinspace)", limpio):
                i = self.adorno(limpio, t, j, pon); continue
            e, k = espec(t, j) if t[j:j + 1] == "<" else (None, j)
            pon(t[i:j]); i = k if e and re.search(r"[\d+]", e) else j
        for x in reversed(cierres): marca(x)
        return "".join(s)

    en_figura = False

    def aparte(self, t):
        """Un título se procesa sin que sus pasos cambien el estado de la lámina."""
        cola, espera, self.cola, self.espera = self.cola, self.espera, [], ""
        x = self.texto(t); self.cola, self.espera = cola, espera
        return x

    def cambia(self, r, marca):
        """\\pause y \\onslide sin llaves: valen desde aquí hasta el siguiente."""
        self.estado = None if r is None or junta(r) == TODO else junta(r)
        marca(self.marca(t="estado", v=self.estado))

    def con_pasos(self, e, orden, x, marca, abre, pon):
        capas = self.capas(e, orden)
        if capas is None: return
        fin = abre(capas); pon(self.texto(x)); [marca(y) for y in fin]

    def adorno(self, o, t, j, pon):
        """Se come la orden con sus argumentos."""
        if o in ("hspace", "hskip", "hfill", "hfil"): pon(" ")
        if o in ("par", "bigskip", "medskip", "smallskip"): pon("\n\n")
        if o == "vspace" and re.match(r"\*?\s*\{\s*\\(?:fill|stretch)", t[j:]): pon("\n\n\\begin{bmaire}\\end{bmaire}\n\n")
        if o in ("protect", "strut", "null", "relax", "leavevmode", "unskip", "ignorespaces", "nolinebreak", "allowbreak", "tightlist", "noindent", "par", "bigskip", "medskip", "smallskip", "hfill", "hfil", "vfil", "selectfont", "linewidth"): return j
        if o in ("vskip", "hskip", "itemsep", "parskip", "topsep", "parsep", "partopsep", "leftskip", "rightskip", "parindent", "baselineskip", "tabcolsep", "abovedisplayskip", "belowdisplayskip", "abovecaptionskip", "belowcaptionskip", "penalty"):
            m = re.compile(r"\s*=?\s*-?(?:[\d.,]+\s*(?:(?:true\s*)?(?:pt|em|ex|cm|mm|in|pc|bp|sp|mu|fil+)|\\[A-Za-z]+)?|\\[A-Za-z]+)(?:\s*(?:plus|minus)\s*-?[\d.]+\s*(?:pt|em|ex|cm|mm|in|fil+))*").match(t, j)
            return m.end() if m else j
        _, j = espec(t, j)
        if o in ("setlength", "addtolength"): return arg(t, arg(t, j)[1])[1]
        if o == "renewcommand": _, j = arg(t, j)
        while True:
            k = blanco(t, j); x = t[k:k + 1]
            if x == "[": j = hasta(t, k, "[", "]")
            elif x == "{": j = hasta(t, k)
            else: return j

    # -- entornos
    def lista(self, env, t):
        cola, espera, antes, self.cola, self.espera = self.cola, self.espera, self.defecto, [], "lista"
        op, i = opcion(t, 0); op2 = None
        if op is not None:
            m = re.fullmatch(r"\s*<([^<>]*)>\s*", op)
            if m: self.defecto = m[1] or None; op, i = opcion(t, i)
        x = self.texto(t[i:]); quedan = self.cola
        self.cola, self.espera, self.defecto = cola, espera, antes
        rot = rotulo_lista(op) if env == "enumerate" else ""
        if rot and (m := re.match(r"\s*\\setcounter\{enum[iv]+\}\{\d+\}", t[i:])): rot += m[0].strip()
        return f"\\begin{{{env}}}{rot}\n{x}\n\\end{{{env}}}" + "".join(quedan)

    def entorno(self, env, t, pon, marca, abre):
        base = env.rstrip("*")
        if re.fullmatch(MATE_ENV, env):
            return self.formula(t, f"\\begin{{{env}}}", f"\\end{{{env}}}", pon, marca, abre)
        if base in LISTAS:
            return pon(self.lista(base, t))
        if base in COMO_SE_VE:
            e, i = espec(t, 0); capas = self.capas(e, base) if e is not None else []
            if capas is not None:
                fin = abre(capas); pon("\n\n"); pon(self.texto(t[i:])); pon("\n\n"); [marca(y) for y in fin]
            return
        if base == "overprint" or base == "overlayarea":
            _, i = opcion(t, 0)
            if base == "overlayarea": _, i = arg(t, i); _, i = arg(t, i); return pon("\n\n" + self.texto(t[i:]) + "\n\n")
            partes = re.split(r"\\onslide(?![*+A-Za-z])", t[i:])
            for x in partes[1:]:
                e, k = espec(x, 0); capas = self.capas(e, "only") if e is not None else []
                if capas is not None: fin = abre([("s", r) for _, r in capas]); pon("\n\n" + self.texto(x[k:]) + "\n\n"); [marca(y) for y in fin]
            return
        if base in CAJAS:
            e, i = espec(t, 0); rot, i = arg(t, i) if t[blanco(t, i):blanco(t, i) + 1] == "{" else ("", i)
            if e is None: e, i = espec(t, i)
            return self.recuadro(CAJAS[base], e if e is not None else self.defecto, rot, t[i:], pon)
        if base in ("beamercolorbox", "beamerboxesrounded"):
            _, i = opcion(t, 0); rot, i = arg(t, i)
            return self.recuadro("", None, rot if base == "beamerboxesrounded" else "", t[i:], pon)
        if base in self.pase.teoremas or base == "proof":
            e, i = espec(t, 0); rot, i = opcion(t, i)
            if e is None: e, i = espec(t, i)
            if e is None: e = self.defecto
            capas = self.capas(e, "uncover")
            if capas is None: return
            antes, self.en_figura = self.en_figura, True
            dentro = f"\\begin{{{env}}}" + (f"[{self.texto(rot)}]" if rot is not None else "") + " " + self.texto(t[i:]) + f"\\end{{{env}}}"; self.en_figura = antes
            n = self.caja("envuelto", capas=capas) if capas else None
            return pon(f"\n\n\\begin{{{n}}}{dentro}\\end{{{n}}}\n\n" if n else f"\n\n{dentro}\n\n")
        if base == "columns":
            return self.columnas(t, pon)
        if base == "column":
            return self.columnas(f"\\begin{{column}}{t}\\end{{column}}", pon)
        if base == "minipage":                              # dos seguidas son columnas; una sola no necesita nada
            while True:
                op, i = opcion(t, 0) if t.lstrip().startswith("[") else (None, 0)
                if op is None: break
                t = t[i:]
            _, i = arg(t, 0); return pon("\n\n" + self.texto(t[i:]) + "\n\n")
        if base == "multicols":
            k, i = arg(t, 0); n = self.caja("multi", k=k); return pon(f"\n\n\\begin{{{n}}}{self.texto(t[i:])}\\end{{{n}}}\n\n")
        if base in ("tikzpicture", "circuitikz", "tikzcd"):
            return pon(self.dibujo(f"\\begin{{{env}}}{t}\\end{{{env}}}"))
        if base in ("tabular", "tabularx", "tabulary", "longtable", "array"):
            i = 0
            if env == "tabular*" or base in ("tabularx", "tabulary"): _, i = arg(t, i)
            pos, i = opcion(t, i); cols, i = arg(t, i)
            cola, espera, self.cola, self.espera = self.cola, self.espera, [], ""
            fija = columnas_tabla(cols, self.texto); self.espera = "tabla"
            x = self.texto(t[i:]); quedan = self.cola; self.cola, self.espera = cola, espera
            n = "longtable" if base == "longtable" else "tabular"; pon(f"\\begin{{{n}}}{{{fija}}}{x}\\end{{{n}}}" + "".join(quedan)); return
        if base in ("figure", "table", "wrapfigure", "SCfigure", "figurewrapper"):
            antes, self.en_figura = self.en_figura, True
            op, i = opcion(t, 0)
            if base == "wrapfigure": _, i = arg(t, i); _, i = arg(t, i)
            x = self.texto(re.sub(r"\\centering(?![A-Za-z])|\\(?:begin|end)\{center\}", " ", t[i:])); self.en_figura = antes
            return pon(f"\n\n\\begin{{{'table' if base == 'table' else 'figure'}}}{x}\\end{{{'table' if base == 'table' else 'figure'}}}\n\n")
        if base in ("textblock", "textblock*"):
            _, i = arg(t, 0); m = re.compile(r"\s*(?:\[[^\]]*\])?\s*\([^)]*\)").match(t, i); return pon("\n\n" + self.texto(t[m.end() if m else i:]) + "\n\n")
        if base in ("semiverbatim", "note", "comment"):
            return
        if base in ("adjustbox", "turn", "rotate"):
            return pon(self.texto(t[arg(t, 0)[1]:]))
        if base == "thebibliography":
            return pon(f"\\begin{{{env}}}{t}\\end{{{env}}}")
        pon(f"\\begin{{{env}}}{self.texto(t)}\\end{{{env}}}")

    def recuadro(self, clase, e, rot, t, pon):
        capas = self.capas(e, "uncover") if e is not None else []
        if capas is None: return
        n = self.caja("caja", clase=clase, capas=capas); titulo = self.texto(rot)
        pon(f"\n\n\\begin{{{n}}}" + (f"\\begin{{bmrotulo}}{titulo}\\end{{bmrotulo}}" if rot.strip() else "") + "\n\n" + self.texto(t) + f"\\end{{{n}}}\n\n")

    def columnas(self, t, pon):
        op, i = opcion(t, 0); v = valores(op); alinea = next((x for x in "Ttbc" if x in v), "")
        n = self.caja("columnas", alinea=alinea.lower()); s = [f"\n\n\\begin{{{n}}}\n"]
        antes, partes = None, []                            # \begin{column}{w}…\end{column} o \column{w}…
        for m in re.finditer(r"\\begin\{column\}|\\column(?![A-Za-z])", t[i:]):
            partes.append((m.start() + i, m.end() + i, m[0].startswith("\\begin")))
        pos = i
        for k, (a, b, larga) in enumerate(partes):
            if a < pos: continue                            # columnas dentro de columnas
            s.append(self.texto(t[pos:a])); e, b = espec(t, b); al, b = opcion(t, b); w, b = arg(t, b)
            if e is None: e, b = espec(t, b)
            if larga: f, pos = fin_de(t, b, "column")
            else:
                f = pos = next((x for x, _, _ in partes[k + 1:] if x > b and t.count("\\begin{columns}", b, x) == t.count("\\end{columns}", b, x)), len(t))
            capas = self.capas(e, "uncover") if e is not None else []
            if capas is None: continue
            c = self.caja("columna", w=self.pase.ancho(w), alinea=(al or "").strip().lower(), capas=capas)
            s.append(f"\\begin{{{c}}}{self.texto(t[b:f])}\\end{{{c}}}\n")
        pon("".join(s) + self.texto(t[pos:]) + f"\\end{{{n}}}\n\n")

    # -- imágenes y dibujos
    def imagen(self, archivo, v, **mas):
        n = len(self.pase.marcas) + 1; m = {"t": "img", "src": archivo, "lamina": self.n, **mas}
        for clave, k in (("width", "w"), ("totalheight", "h"), ("height", "h")):
            if v.get(clave): m[k] = self.pase.medida(v[clave])
        try: m["escala"] = float(v.get("scale", 1))
        except ValueError: pass
        if v.get("angle"): m["giro"] = v["angle"]
        self.pase.marcas[n] = m
        return f"\\includegraphics{{bmimg-{n}}}"

    def dibujo(self, codigo, **mas):
        """Un dibujo de TikZ. Los <+-> y las pausas se vuelven números; lo demás lo resuelve LaTeX (tikz.py)."""
        antes = self.tope; self.tope = 1
        if re.search(r"remember picture|current page", codigo):
            self.pase.avisa(f"en la lámina {self.n} hay un dibujo colocado respecto a la hoja de Beamer (remember picture) y no se puede convertir"); self.tope = antes; return ""
        def fija(m):
            if m[1]: self.pausas = int(m[2]) if m[2] else self.pausas + 1; self.tope = max(self.tope, self.pausas); return f"\\onslide<{self.pausas}->"
            if not re.search(r"[\d+.*]", m[4]) or "\\" in m[4]: return m[0]
            return f"{m[3]}<{escrito(self.lee(m[4]).get('', TODO)) or 0}>"
        con = re.search(r"\\pause\b|\\(?:only|uncover|visible|invisible|onslide|alt|temporal|action)\b|\\[a-z]+\*?\s*<[^<>]*>|=\s*<[^<>]*>", codigo)
        x = re.sub(r"\\(pause)(?![A-Za-z])(?:\[(\d+)\])?|(\\[A-Za-z]+\*?[+]?\s*|=\s*)<([^<>{}]*)>", fija, codigo) if con else codigo
        clave = self.pase.dibujante.pide(x, self.tope if con else 1); self.dibujos.append(clave); self.tope = max(antes, self.tope)
        return self.imagen(clave, {}, dibujo=True, **mas)

    def encajada(self, o, t, j, pon):
        """\\resizebox y compañía: se quedan con el contenido; si es una imagen o un dibujo, también con la medida."""
        ancho, escala = None, None
        o = o.rstrip("*")
        if o == "resizebox": w, j = arg(t, j); _, j = arg(t, j); ancho = w if w.strip() != "!" else None
        elif o == "scalebox": e, j = arg(t, j); _, j = opcion(t, j); escala = e
        elif o in ("adjustbox", "rotatebox"): _, j = opcion(t, j); e, j = arg(t, j); ancho = valores(e).get("width") or valores(e).get("max width") if o == "adjustbox" else None
        elif o == "parbox":
            for _ in range(3): _, j = opcion(t, j)
            _, j = arg(t, j)
        else:
            for q in LLEVAN.get(o, ""): _, j = opcion(t, j) if q == "o" else arg(t, j)
        x, j = arg(t, j); antes = len(self.pase.marcas); y = self.texto(x)
        for k in range(antes + 1, len(self.pase.marcas) + 1):
            m = self.pase.marcas[k]
            if m["t"] == "img" and ancho and "w" not in m: m["w"] = self.pase.medida(ancho)
            if m["t"] == "img" and escala and re.fullmatch(r"\s*[\d.]+\s*", escala): m["escala"] = m.get("escala", 1) * float(escala)
        if o in CON_RAYA and y.strip() and "bmimg" not in y and not re.match(r"\s*\\begin\{tabular", y):
            y = f"\n\n\\begin{{bmcuadro}}\n\n{y}\n\n\\end{{bmcuadro}}\n\n" if BLOQUE.search(x) else self.envuelve("marcada", y)
        pon(y); self._fin = j                               # al final: lo de adentro pudo traer otra caja

    def indice(self, v, pon):
        n = len(self.pase.secciones); pasos = None
        if "pausesections" in v or "pausesubsections" in v: pasos = self.pausas
        k = self.caja("indice", opciones=v, desde=pasos, seccion=self.seccion)
        self.pase.con_pausas.append((self, k)) if pasos else None
        pon(f"\n\n\\begin{{{k}}}\\end{{{k}}}\n\n")
        if pasos:                                           # cuántas secciones hay solo se sabe al final: se deja apuntado
            total = self.pase.total_secciones; self.pausas += max(0, total - 1); self.tope = max(self.tope, self.pausas)
            if total > 1: pon(self.marca(t="estado", v=[[self.pausas, None]])); self.estado = [[self.pausas, None]]

    # -- fórmulas
    def formula(self, x, ini, fin, pon, marca, abre):
        """Las partes con pasos viajan con un «color» (bmp2-): MathJax lo respeta y laminas.py lo vuelve pasos."""
        x = self.pase.colores_mate(x)
        if not re.search(r"\\(?:pause|only|uncover|visible|invisible|onslide|alt|temporal|action|alert|structure)(?![A-Za-z])|\\(?:textcolor|color)\s*<", x):
            return pon(ini + x + fin)
        nodos = Formula(self).arbol(x); r = Formula.variantes(nodos, self.estado, self)
        textos, estado = r
        for k, (v, tex) in enumerate(textos):
            cierra = abre([("s", v)] if v != TODO else [])
            pon(ini + ("\\bmigual{}" if k else "") + tex + fin); [marca(y) for y in cierra]
        if estado != self.estado: self.cambia(estado, marca)


class Formula:
    """Una fórmula con pasos, como árbol: texto, separadores (& y \\\\), grupos y capas."""
    PIEZA = re.compile(r"\\(?:begin|end)\s*\{[^}]*\}|\\(?:left|right)(?![A-Za-z])\s*(?:\\[A-Za-z]+|\\.|.)|\\\\\*?(?:\[[^\]]*\])?|\\[A-Za-z]+\*?|\\[\s\S]|[{}&]|[^\\{}&]+")

    def __init__(self, lamina):
        self.l = lamina

    def arbol(self, t):
        nodos, i, n, l = [], 0, len(t), self.l
        while i < n:
            m = self.PIEZA.match(t, i); x, j = m[0], m.end()
            if x == "{":
                k = hasta(t, i); nodos.append(("grupo", "{", self.arbol(t[i + 1:k - 1]), "}")); i = k; continue
            if x == "&" or x.startswith("\\\\"):
                nodos.append(("sep", x)); i = j; continue
            if x.startswith("\\begin"):
                env = re.search(r"\{([^}]*)\}", x)[1]; a, b = fin_de(t, j, env)
                _, k = opcion(t, j)
                if env.rstrip("*") in ("array", "alignedat", "alignat", "tabular", "subarray"): _, k = arg(t, k)
                nodos.append(("grupo", t[i:k], self.arbol(t[k:a]), t[a:b])); i = b; continue
            if re.match(r"\\left(?![A-Za-z])", x):
                hondo, k = 1, j
                for y in re.compile(r"\\(left|right)(?![A-Za-z])\s*(?:\\[A-Za-z]+|\\.|.)").finditer(t, j):
                    hondo += 1 if y[1] == "left" else -1
                    if not hondo: nodos.append(("grupo", x, self.arbol(t[j:y.start()]), y[0])); i = y.end(); break
                else: nodos.append(("texto", x)); i = j
                continue
            o = x[1:].rstrip("*") if x[0] == "\\" else ""
            if o == "pause":
                op, j = opcion(t, j); l.pausas = int(op) if op and op.isdigit() else l.pausas + 1; l.tope = max(l.tope, l.pausas); nodos.append(("estado", [[l.pausas, None]])); i = j; continue
            if o in ("only", "uncover", "visible", "invisible", "onslide", "action"):
                if o == "onslide" and x.endswith("*"): o = "only"
                if t[j:j + 1] == "+" and o == "onslide": j += 1
                e, j = espec(t, j); k = blanco(t, j)
                if o == "onslide" and t[k:k + 1] != "{":
                    c = l.capas(e, o) if e is not None else []; nodos.append(("estado", None if c == [] else [r for _, r in c][0] if c else [[10 ** 6, None]])); i = j; continue
                a, j = arg(t, j); c = l.capas(e, o)
                if c is not None:
                    dentro = self.arbol(a)
                    for como, r in c: dentro = [("capa", como, r, dentro)]
                    nodos += dentro
                i = j; continue
            if o in ("alt", "temporal"):
                e, j = espec(t, j); a, j = arg(t, j); b, j = arg(t, j); r = l.lee(e)[""] if e is not None else TODO
                if o == "temporal":
                    c, j = arg(t, j); ant = [[1, r[0][0] - 1]] if r and r[0][0] > 1 else []
                    partes = [(a, ant), (b, r), (c, [y for y in resto(r) if r and y[0] > r[0][0]])]
                else: partes = [(a, r), (b, resto(r))]
                for y, v in partes:
                    if v: nodos.append(("capa", "s", v, self.arbol(y)))
                i = j; continue
            if o in ("alert", "structure"):
                e, j = espec(t, j); a, j = arg(t, j); r = l.lee(e) if e is not None else {"": TODO}; nodos.append(("capa", "a" if o == "alert" else "e", r.get("alert") or r[""], self.arbol(a))); i = j; continue
            if o in ("textcolor", "color") and espec(t, j)[0] is not None:
                _, j = espec(t, j)
            nodos.append(("texto", x)); i = j
        return nodos

    @staticmethod
    def variantes(nodos, estado, l):
        """[(pasos, tex)] y el \\onslide que queda vigente. Hay más de una solo si algo aparece y desaparece sin dejar hueco."""
        def solos(ns): return [r for x in ns if x[0] == "capa" and x[1] == "s" for r in x[2]] + [r for x in ns if x[0] in ("grupo", "capa") for r in solos(x[2] if x[0] == "grupo" else x[3])]
        rs = solos(nodos)
        if not rs:
            tex, fin = Formula.rinde(nodos, 1, estado); return [(TODO, tex)], fin
        tope = max([a for a, _ in rs] + [b for _, b in rs if b]); fuera = []
        for s in range(1, tope + 2):
            tex, fin = Formula.rinde(nodos, s, estado)
            if fuera and fuera[-1][1] == tex: fuera[-1][0][0][1] = s
            else: fuera.append(([[s, s]], tex))
        fuera[-1][0][0][1] = None
        return fuera, fin

    @staticmethod
    def rinde(nodos, s, inicial):
        vigente = [inicial]

        def nivel(ns, base):
            fuera, corrida, con = [], [], [vigente[0]]

            def vacia(capas):
                x = "".join(corrida); corrida.clear()
                if x.strip():
                    cs = [("p", con[0])] if con[0] is not None and con[0] != base else []
                    for c, r in [*reversed(capas), *cs]: x = f"\\textcolor{{bm{c}{'' if r == TODO else escrito(r)}}}{{{x}}}"
                    if (capas or cs) and next((y for y in reversed(fuera) if y.strip()), "") == "&": x = "{}" + x      # «&= b»: el = conserva su espacio
                fuera.append(x); con[0] = vigente[0]

            def camina(ns, capas):
                for k, x in enumerate(ns):
                    if x[0] == "texto": corrida.append(x[1])
                    elif x[0] == "sep": vacia(capas); fuera.append(x[1])
                    elif x[0] == "estado": vacia(capas); vigente[0] = x[1] if x[1] is None or junta(x[1]) != TODO else None; con[0] = vigente[0]
                    elif x[0] == "grupo":
                        antes = vigente[0]; corrida.append(x[1] + nivel(x[2], con[0]) + x[3])
                        sig = ns[k + 1] if k + 1 < len(ns) else None
                        if vigente[0] != antes and not (sig and (sig[0] == "grupo" and sig[1] == "{" or sig[0] == "texto" and sig[1].lstrip()[:1] in "_^'")): vacia(capas)
                    elif x[1] == "s":
                        if any(a <= s and (b is None or s <= b) for a, b in x[2]): camina(x[3], capas)
                    else: vacia(capas); camina(x[3], [*capas, (x[1], x[2])]); vacia([*capas, (x[1], x[2])])
            camina(ns, []); vacia([])
            return "".join(fuera)
        return nivel(nodos, inicial), vigente[0]


# ------------------------------------------------------------------ la presentación completa

class Pase:
    def __init__(self, fuente: str, trabajo: Path, avisos: list, dice: dict, lang: str):
        self.trabajo, self.avisos, self.dice, self.lang = trabajo, avisos, dice, lang
        self.marcas, self.laminas, self.secciones, self.crudos, self.con_pausas = {}, [], [], [], []
        self.seccion = self.subseccion = None; self.salida, self.guardadas = [], {}
        fuente = self.protege(modos(fuente)); fuente = despliega(fuente)
        self.pre, self.cuerpo = fuente.split("\\begin{document}", 1); self.cuerpo = self.cuerpo.split("\\end{document}")[0]
        clase = re.search(r"\\documentclass\s*(?:\[([^\]]*)\])?\s*\{beamer\}", self.pre); v = valores(clase[1] if clase else "")
        self.papel = PAPEL.get(v.get("aspectratio", "43"), PAPEL["43"]); self.letra = next((x for x in v if re.fullmatch(r"(?:8|9|10|11|12|14|17|20)pt", x)), {"smaller": "10pt", "bigger": "12pt"}.get(next((x for x in v if x in ("smaller", "bigger")), ""), "11pt"))
        self.colores = Colores(self.pre + self.cuerpo); self.dibujante = Dibujante(self.pre, trabajo, avisos, self.letra if self.letra in ("10pt", "11pt", "12pt") else "10pt" if self.letra in ("8pt", "9pt") else "12pt")
        self.teoremas = set(TEOREMAS) | set(re.findall(r"\\newtheorem\*?\{([^}]+)\}", self.pre)) | set(re.findall(r"\\newmdtheoremenv(?:\[[^\]]*\])?\{([^}]+)\}", self.pre))
        self.numera_figuras = bool(re.search(r"\\setbeamertemplate\s*\{caption\}\s*\[numbered\]", self.pre)); self.numera_teoremas = bool(re.search(r"\\setbeamertemplate\s*\{theorems?\}\s*\[(?:ams style|numbered)\]", self.pre))
        m = re.search(r"\\setbeamercovered\s*\{([^}]*)\}", self.pre + self.cuerpo); self.tapado = "tenue" if m and re.search(r"transparent|dynamic|highly|still covered", m[1]) else ""
        self.al_empezar = {}
        for m in re.finditer(r"\\AtBegin(Section|Subsection|Part|Subsubsection)(?![A-Za-z])", self.pre):
            _, j = opcion(self.pre, m.end()); x, _ = arg(self.pre, j)
            self.al_empezar[m[1].lower()] = re.sub(r"\\ifbibliography([\s\S]*?)\\else([\s\S]*?)\\fi", r"\2", x)
        tema = re.search(r"\\usetheme\s*(?:\[([^\]]*)\])?\s*\{(?:metropolis|moloch|m)\}", self.pre)       # este tema pone solo una lámina por sección
        if tema and "section" not in self.al_empezar and not re.search(r"sectionpage\s*=\s*none", (tema[1] or "") + " ".join(re.findall(r"\\(?:metroset|molochset)\s*\{([^}]*)\}", self.pre))): self.al_empezar["section"] = "\\begin{frame}[plain]\\sectionpage\\end{frame}"
        self.total_secciones = len(re.findall(r"\\section\s*(?:\[[^\]]*\])?\s*\{", self.cuerpo))

    def avisa(self, t):
        if t not in self.avisos: self.avisos.append(t)

    # -- código: pandoc y mi lector no deben meterse con él
    def protege(self, t: str) -> str:
        def guarda(x, forma): self.crudos.append((forma, x)); return len(self.crudos)
        def bloque(m):
            return "" if m[1] == "comment" else f"\n\n\\bmcrudo{{{guarda(m[0], m[1].rstrip('*'))}}}\n\n"
        t = re.sub(r"\\begin\{(" + CRUDOS + r")\}[\s\S]*?\\end\{\1\}", bloque, t)
        t = re.sub(r"\\begin\{Shaded\}\s*(?=\\begin\{Highlighting\})|(?<=\\end\{Highlighting\})\s*\\end\{Shaded\}", "", t)
        t = re.sub(r"\\begin\{Highlighting\}(?:\[[^\]]*\])?\n?([\s\S]*?)\\end\{Highlighting\}", lambda m: f"\n\n\\bmcrudo{{{guarda(m[1], 'Highlighting')}}}\n\n", t)
        t = re.sub(r"\\(?:verb\*?|lstinline(?:\[[^\]]*\])?|mintinline(?:\[[^\]]*\])?\{[^}]*\})([^A-Za-z\s{*\[])(.*?)\1", lambda m: f"\\bmverb{{{guarda(m[2], 'verb')}}}", t)
        return re.sub(r"\\(?:lstinline(?:\[[^\]]*\])?|mintinline(?:\[[^\]]*\])?\{[^}]*\})\{([^{}]*)\}", lambda m: f"\\bmverb{{{guarda(m[1], 'verb')}}}", t)

    def crudo_dentro(self, o, k):
        forma, x = self.crudos[int(k) - 1]
        if o == "bmverb": return f"\\texttt{{{escapa(x)}}}"
        if forma in ("Highlighting", "semiverbatim", "alltt"): return f"\n\n\\begin{{bmcrudo-{k}}}\\end{{bmcrudo-{k}}}\n\n"
        return f"\n\n{x}\n\n"

    # -- medidas: todo se vuelve fracción del ancho del texto o centímetros de la hoja
    def medida(self, v: str):
        """«.5\\textwidth» → ('%', 50) · «.7\\textheight» → ('alto', .7) · «3cm» → ('cm', 3)"""
        m = re.match(r"\s*([\d.]*)\s*\*?\s*\\(textwidth|linewidth|columnwidth|hsize|paperwidth|textheight|paperheight)", v)
        if m:
            f = float(m[1] or 1); return ("alto", f) if "height" in m[2] else ("%", 100 * f * (1.12 if m[2] == "paperwidth" else 1))
        m = re.match(r"\s*([\d.]+)\s*(cm|mm|in|pt|bp|em|ex|pc)?", v)
        if not m or not float(m[1]): return None
        return ("cm", float(m[1]) * {"cm": 1, "mm": .1, "in": 2.54, "pt": .03515, "bp": .03528, "pc": .4218, "em": .385, "ex": .166, None: .03528}[m[2]])

    def ancho(self, w: str):
        m = self.medida(w)
        return None if not m else m[1] if m[0] == "%" else 100 * m[1] / (self.papel[0] - 2) if m[0] == "cm" else None

    def tono(self, nombre, modelo=None):
        n = nombre.strip()
        if not modelo and re.match(r"structure|titlelike|frametitle|block title$", n): return "estructura"
        if not modelo and re.match(r"alerted text|alert", n): return "alerta"
        return self.colores.hex(n, modelo)

    def colores_mate(self, x):
        def pone(m):
            t = self.tono(m[3], m[2])
            return f"\\{m[1]}{{{t}}}" if t and t[0] == "#" else "\\alert" if t == "alerta" and m[1] == "textcolor" else "\\structure" if t and m[1] == "textcolor" else m[0]
        return re.sub(r"\\(textcolor|color)\s*(?:\[(\w+)\])?\s*\{([^}]*)\}", pone, x)

    def dato(self, o, lam):
        """\\insertsection, \\insertframenumber…"""
        o = o.replace("insert", "").replace("short", "")
        s = self.secciones[lam.seccion] if lam.seccion is not None else None
        if o in ("section", "sectionhead", "secname"): return s["tex"] if s else ""
        if o in ("subsection", "subsectionhead", "subsecname"): return s["subs"][lam.sub]["tex"] if s and lam.sub is not None else ""
        if o == "sectionnumber": return str(lam.seccion + 1) if s else ""
        if o in ("framenumber", "slidenumber", "pagenumber"): return str(lam.n)
        if o in ("title", "author", "date", "institute", "subtitle", "titlegraphic", "logo"):
            m = re.search(r"\\" + o + r"\s*(?:\[[^\]]*\])?\s*(?=\{)", self.pre); return arg(self.pre, m.end())[0] if m else ""
        return "\\today" if o == "today" else None

    # -- recorrer el archivo
    FUERA = re.compile(r"\\begin\{frame\}|\\(frame|againframe|section|subsection|subsubsection|part|appendix|maketitle|AtBegin[A-Z]\w+|note|title|subtitle|author|institute|date|titlegraphic|logo|bibliographystyle|bmcrudo|label)(?![A-Za-z])\*?")

    def recorre(self, t, plantilla=False):
        i, sueltos = 0, []
        for m in iter(lambda: self.FUERA.search(t, i), None):
            sueltos.append(t[i:m.start()]); j = m.end(); o = m[1]
            if not o:
                a, i = fin_de(t, j, "frame"); self.marco(t[j:a]); continue
            if o == "frame": self.marco(t[j:], True); i = j + self._fin; continue
            if o == "againframe":
                e, j = espec(t, j); _, j = opcion(t, j); x, i = arg(t, j); g = self.guardadas.get(x.strip())
                if g: self.marco(re.sub(r"\\label\{[^}]*\}", "", g), ve=e, otra=True)
                else: self.avisa(f"\\againframe{{{x}}}: no encontré esa lámina")
                continue
            if o == "maketitle": self.marco("\\titlepage"); i = j; continue
            if o in ("section", "subsection", "part", "subsubsection"):
                _, j = opcion(t, j); x, i = arg(t, j); k = re.compile(r"\s*\\label\{([^}]*)\}").match(t, i); i = k.end() if k else i
                self.empieza(o, x, m[0].endswith("*"), k and k[1]); continue
            if o.startswith("AtBegin"): _, j = opcion(t, j); x, i = arg(t, j); self.al_empezar[o[7:].lower()] = x; continue
            if o in ("title", "subtitle", "author", "institute", "date", "titlegraphic"):
                _, j = opcion(t, j); _, i = arg(t, j); self.pre += "\n" + t[m.start():i]; continue
            if o == "note": _, j = espec(t, j); _, j = opcion(t, j)
            i = arg(t, j)[1] if o != "appendix" else j
        sueltos.append(t[i:])
        texto = re.sub(r"\\begin\{note\}[\s\S]*?\\end\{note\}|\\[A-Za-z@]+\*?(?:\[[^\]]*\]|\{[^{}]*\})*|[{}\[\]\s]", "", " ".join(sueltos))
        if len(texto) > 25 and not plantilla: self.avisa("hay texto fuera de las láminas; Beamer tampoco lo muestra y no se publica")

    def empieza(self, nivel, titulo, estrella, etiqueta):
        if nivel == "section":
            self.secciones.append({"tex": titulo, "subs": [], "etiqueta": etiqueta, "suelta": estrella}); self.seccion, self.subseccion = len(self.secciones) - 1, None
            self.salida.append(f"\n\n\\begin{{bmnivel-{self.seccion}}}{self.llano(titulo)}\\end{{bmnivel-{self.seccion}}}\n\n")
        elif nivel == "subsection" and self.seccion is not None:
            s = self.secciones[self.seccion]; s["subs"].append({"tex": titulo}); self.subseccion = len(s["subs"]) - 1
            self.salida.append(f"\n\n\\begin{{bmsubnivel-{self.seccion}-{self.subseccion}}}{self.llano(titulo)}\\end{{bmsubnivel-{self.seccion}-{self.subseccion}}}\n\n")
        if not estrella and self.al_empezar.get(nivel): self.recorre(self.al_empezar[nivel], True)

    def llano(self, t): return Lamina(self, 0).texto(t)

    def marco(self, t, orden=False, ve=None, otra=False):
        """Una lámina: \\begin{frame}<…>[<…>][opciones]{título}{subtítulo} o \\frame<…>[…]{…}"""
        e, i = espec(t, 0); defecto, ops = None, ""
        for _ in range(3):
            op, j = opcion(t, i)
            if op is None: break
            m = re.fullmatch(r"\s*<([^<>]*)>\s*", op); i = j
            if m: defecto = m[1] or None
            else: ops = op
        v = valores(ops); cabezas = []
        if orden: dentro, self._fin = arg(t, i)
        else:
            for _ in range(2):
                j = blanco(t, i)
                if t[j:j + 1] != "{": break
                x, i = arg(t, j); cabezas.append(x)
            dentro = t[i:]
        if v.get("label") and not otra: self.guardadas[v["label"]] = (f"[<{defecto}>]" if defecto else "") + f"[{re.sub(r'label=[^,]*,?', '', ops)}]" + "".join(f"{{{c}}}" for c in cabezas) + dentro
        l = Lamina(self, len(self.laminas) + 1, v, None, defecto, None if otra else v.get("label")); pide = ve if otra else e
        if pide is not None:
            l.ve = l.lee(pide)[""]                        # <1-5> da cinco pasos aunque el contenido use dos
            if not l.ve: return
        for c, donde in zip(cabezas, (l.titulos, l.subtitulos)):
            if c.strip(): donde.append((TODO, l.aparte(c)))
        x = l.texto(minipaginas(dentro)) + "".join(l.cola); l.cola = []
        self.laminas.append(l); cab = ""
        for r, y in l.titulos: k = l.caja("titulo", v=r); cab += f"\\begin{{{k}}}{y}\\end{{{k}}}\n"
        for r, y in l.subtitulos: k = l.caja("sub", v=r); cab += f"\\begin{{{k}}}{y}\\end{{{k}}}\n"
        self.salida.append(f"\n\n\\begin{{bmlamina-{l.n}}}\n{cab}\n{x}\n\\end{{bmlamina-{l.n}}}\n\n")

    def para_pandoc(self) -> str:
        """El .tex que sí entiende: el mismo preámbulo y las láminas con sus marcas."""
        self.recorre(self.cuerpo); self.dibujante.compila()
        for l in self.laminas:
            l.tope = max([l.tope, *(len(self.dibujante.hechos.get(k, [])) for k in l.dibujos)])
        k = 0 if self.lang == "es" else 1
        pre = re.sub(r"\\documentclass\s*(?:\[[^\]]*\])?\s*\{beamer\}", r"\\documentclass{article}", self.pre)
        pre = re.sub(r"\\inst\s*(?=\{)", r"\\textsuperscript", pre); inst = self.dato("institute", self.laminas[0]) if self.laminas else ""
        for x in re.split(r"\\and(?![A-Za-z])", inst or ""):           # pandoc no hace caso de \institute
            x = re.sub(r"\s*\\\\\*?(?:\[[^\]]*\])?\s*", ", ", re.sub(r"\\inst\s*(?=\{)", r"\\textsuperscript", x)).strip(" ,\n")
            if x: self.salida.append(f"\n\n\\begin{{bminst}}{x}\\end{{bminst}}\n\n")
        pre = quita_ordenes(pre, r"institute|titlegraphic|AtBegin[A-Z]\w+|setbeamer\w+|use(?:inner|outer|color|font)?theme|addtobeamertemplate|defbeamertemplate\*?|logo|newcommand<>|renewcommand<>")
        hechos = set(re.findall(r"\\newtheorem\*?\{([^}]+)\}", pre))
        nuevos = "".join(f"\\newtheorem{'' if self.numera_teoremas else '*'}{{{n}}}{{{d[k]}}}\n" for n, d in TEOREMAS.items() if n not in hechos)
        return pre + nuevos + "\\begin{document}\n" + "".join(self.salida) + "\n\\end{document}\n"


# ------------------------------------------------------------------ antes de empezar

def modos(t: str) -> str:
    """\\mode<article>{…} no es de la presentación; \\mode<presentation>{…} sí."""
    fuera, i = [], 0
    for m in iter(lambda: re.compile(r"\\mode\s*(?:<([^>]*)>|\*)").search(t, i), None):
        fuera.append(t[i:m.start()]); j = blanco(t, m.end()); i = m.end()
        if t[j:j + 1] == "{":
            k = hasta(t, j); i = k
            if m[1] is None or re.search(r"presentation|beamer|all", m[1]): fuera.append(t[j + 1:k - 1])
    return "".join(fuera) + t[i:]


def quita_ordenes(t: str, cuales: str) -> str:
    """Borra esas órdenes con sus argumentos."""
    fuera, i = [], 0
    for m in iter(lambda: re.compile(r"\\(?:" + cuales + r")(?![A-Za-z<])").search(t, i), None):
        fuera.append(t[i:m.start()]); j = m.end(); _, j = espec(t, j)
        if m[0].endswith("<>"):                             # \newcommand<>{\x}[n][def]{…}: justo eso, sin tocar lo que sigue
            k = blanco(t, j); j = hasta(t, k) if t[k:k + 1] == "{" else ORDEN.match(t, k).end()
            _, j = opcion(t, j); _, j = opcion(t, j); _, j = arg(t, j)
        while not m[0].endswith("<>"):
            k = blanco(t, j)
            if t[k:k + 1] == "{": j = hasta(t, k)
            elif t[k:k + 1] == "[": j = hasta(t, k, "[", "]")
            else: break
        i = max(j, m.end())
    return "".join(fuera) + t[i:]


ESTRUCTURA = re.compile(r"\\(?:begin|end)\s*\{|\\(?:pause|only|uncover|onslide|visible|invisible|alt|temporal|alert|item|column|frame|frametitle|includegraphics|tikz|centering|section)(?![A-Za-z])|#\d?<|<")


def despliega(t: str) -> str:
    """Sustituye las órdenes propias que esconden estructura (\\bi → \\begin{itemize}); las demás las entiende pandoc."""
    pre, sep, cuerpo = t.partition("\\begin{document}"); ordenes, entornos = {}, {}
    for m in re.finditer(r"\\(?:(?:re|provide)?newcommand|renewcommand|providecommand)\*?(<>)?\s*(\{\s*\\([A-Za-z]+)\s*\}|\\([A-Za-z]+))", t):
        k, j = opcion(t, m.end()); opt, j = opcion(t, j); x, _ = arg(t, j); n = int(k) if k and k.strip().isdigit() else 0
        if m[1] or ESTRUCTURA.search(x): ordenes[m[3] or m[4]] = (n, opt, x, bool(m[1]))
    for m in re.finditer(r"\\def\s*\\([A-Za-z]+)((?:#\d)*)\s*(?=\{)", t):
        x, _ = arg(t, m.end())
        if ESTRUCTURA.search(x): ordenes[m[1]] = (m[2].count("#"), None, x, False)
    for m in re.finditer(r"\\(?:re)?newenvironment\*?(<>)?\s*\{([A-Za-z*]+)\}", t):
        k, j = opcion(t, m.end()); opt, j = opcion(t, j); a, j = arg(t, j); b, _ = arg(t, j)
        if ESTRUCTURA.search(a + b) and m[2] != "Shaded": entornos[m[2]] = (int(k) if k and k.strip().isdigit() else 0, opt, a, b)
    ordenes = {k: v for k, v in ordenes.items() if k not in ("pandocbounded", "and", "item")}
    if not ordenes and not entornos: return t

    def llena(x, args):
        return re.sub(r"(\\[A-Za-z]+)?#(\d)", lambda m: (m[1] or "") + pega(m[1], args[int(m[2]) - 1] if int(m[2]) <= len(args) else ""), x)

    def pega(a, b):                                         # \pause + zona no es \pausezona
        return (" " if re.search(r"\\[A-Za-z]+$", a or "") and b[:1].isalpha() else "") + b

    def toma(x, j, n, opt):
        args = []
        if opt is not None and n: a, j = opcion(x, j); args.append(opt if a is None else a)
        while len(args) < n: a, j = arg(x, j); args.append(a)
        return args, j
    for _ in range(6):                                      # una orden puede usar otra
        antes = cuerpo; fuera, i = [], 0
        patron = re.compile((r"\\(" + "|".join(sorted(map(re.escape, ordenes), key=len, reverse=True)) + r")(?![A-Za-z])") if ordenes else r"(?!)")
        for m in iter(lambda: patron.search(cuerpo, i), None):
            if re.search(r"(?:newcommand|renewcommand|providecommand|def)\*?(?:<>)?\s*\{?\s*$", cuerpo[max(0, m.start() - 24):m.start()]): fuera.append(cuerpo[i:m.end()]); i = m.end(); continue
            n, opt, x, pasos = ordenes[m[1]]; fuera.append(cuerpo[i:m.start()]); e, j = espec(cuerpo, m.end()) if pasos else (None, m.end())
            args, j = toma(cuerpo, j, n, opt); args += [f"<{e}>" if e is not None else ""] if pasos else []
            if not n and not pasos: j = re.compile(r"[ \t]*").match(cuerpo, j).end()
            x = llena(x, args); fuera.append(x + pega(x, cuerpo[j:j + 1])[:-1]); i = j
        cuerpo = "".join(fuera) + cuerpo[i:]
        for env, (n, opt, a, b) in entornos.items():
            while (k := cuerpo.find(f"\\begin{{{env}}}")) >= 0:
                args, j = toma(cuerpo, k + len(env) + 8, n, opt); f, g = fin_de(cuerpo, j, env)
                cuerpo = cuerpo[:k] + llena(a, args) + cuerpo[j:f] + llena(b, args) + cuerpo[g:]
        if cuerpo == antes: break
    return pre + sep + cuerpo


def minipaginas(t: str) -> str:
    """Dos o más minipage seguidas son, en la página, columnas."""
    i = 0
    while True:
        k = t.find("\\begin{minipage}", i)
        if k < 0: return t
        juntas, j, alinea = [], k, ""
        while t.startswith("\\begin{minipage}", j):
            p = j + 16
            for q in range(3):
                op, p = opcion(t, p)
                if not q and op: alinea = op.strip()[:1]
            w, p = arg(t, p); a, b = fin_de(t, p, "minipage"); juntas.append((w, t[p:a]))
            j = b; s = re.compile(r"(?:\s|~|%|\\hfill|\\hfil|\\quad|\\qquad|\\hspace\*?\{[^}]*\}|\\,|\;|\\ )*").match(t, b).end()
            if not re.search(r"\n\s*\n", t[b:s]) and t.startswith("\\begin{minipage}", s): j = s
            else: break
        if len(juntas) > 1:
            nuevo = f"\n\\begin{{columns}}[{alinea or 'c'}]" + "".join(f"\\begin{{column}}{{{w}}}{minipaginas(x)}\\end{{column}}" for w, x in juntas) + "\\end{columns}\n"
            t = t[:k] + nuevo + t[j:]; i = k + len(nuevo)
        else: i = k + 16


def escapa(x: str) -> str:
    """Texto tal cual, para ir dentro de \\texttt."""
    t = {"\\": "\\textbackslash{}", "{": "\\{", "}": "\\}", "~": "\\textasciitilde{}", "^": "\\textasciicircum{}", "-": "{-}", " ": "\\ ", "'": "\\textquotesingle{}", "<": "\\textless{}", ">": "\\textgreater{}"}
    return "".join(t.get(c) or ("\\" + c if c in "#$%&_" else c) for c in x)
