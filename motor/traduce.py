"""Lo que pandoc no entiende, o borra sin avisar, dicho de otro modo antes de dárselo.

Vale para notas y presentaciones: cajas (\\fbox, \\resizebox…), recuadros de tcolorbox, algoritmos,
listas con su propia numeración, tablas con adornos, notas al margen, \\NewDocumentCommand y unidades.
El código y los dibujos se apartan primero y vuelven intactos; las fórmulas solo se tocan donde se dice.
"""
import re

from tikz import hasta

ORDEN = re.compile(r"\\([A-Za-z@]+\*?|[\s\S])")
INTACTO = re.compile(r"\\begin\{((?:verbatim|Verbatim|BVerbatim|LVerbatim|lstlisting|minted|semiverbatim|alltt|comment|Highlighting|filecontents|tikzpicture|circuitikz|tikzcd|thebibliography)\*?)\}[\s\S]*?\\end\{\1\}"
                     r"|\\(?:verb\*?|lstinline(?:\[[^\]]*\])?|mintinline(?:\[[^\]]*\])?\{[^}]*\})([^A-Za-z\s{*\[]).*?\2")
MATE = r"(?:equation|align|gather|multline|eqnarray|alignat|flalign|displaymath|math|IEEEeqnarray|dmath|empheq)\*?"


# ------------------------------------------------------------------ leer argumentos

def blanco(t, i):
    """Salta espacios, sin pasar de un renglón en blanco."""
    return re.compile(r"[ \t]*(?:\n[ \t]*(?!\n))?").match(t, i).end()


def arg(t, i):
    j = blanco(t, i)
    if t[j:j + 1] == "{":
        k = hasta(t, j); return t[j + 1:k - 1], k
    m = ORDEN.match(t, j) if t[j:j + 1] == "\\" else None
    return (m[0], m.end()) if m else (t[j:j + 1], j + 1)


def opcion(t, i):
    j = blanco(t, i)
    if t[j:j + 1] == "[":
        k = hasta(t, j, "[", "]"); return t[j + 1:k - 1], k
    return None, i


def fin_de(t, i, env):
    """Con i después de \\begin{env}: (donde empieza su \\end, donde termina)."""
    hondo = 1
    for m in re.compile(r"\\(begin|end)\s*\{" + re.escape(env) + r"\}").finditer(t, i):
        hondo += 1 if m[1] == "begin" else -1
        if not hondo:
            return m.start(), m.end()
    return len(t), len(t)


def valores(opciones: str) -> dict:
    """«width=.5\\textwidth,angle=90» → diccionario."""
    fuera = {}
    for x in re.findall(r"(?:[^,{}]|\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\})+", opciones or ""):
        k, _, v = x.partition("="); v = v.strip(); fuera[k.strip()] = v[1:-1].strip() if v[:1] == "{" and hasta(v, 0) == len(v) else v
    return fuera


def llena(x, args):
    """#1, #2… por sus valores, sin que \\orden#1 se pegue con una letra."""
    def pon(m):
        v = args[int(m[2]) - 1] if int(m[2]) <= len(args) else ""
        return (m[1] or "") + (" " if m[1] and v[:1].isalpha() else "") + v
    return re.sub(r"(\\[A-Za-z]+)?#(\d)", pon, x)


def cambia(t, nombres, f, mate=False):
    """En cada \\nombre de la lista pone lo que diga f(nombre, t, j) → (texto, dónde sigue). Con mate=False no entra a las fórmulas."""
    if not nombres: return t
    patron = re.compile(r"\\(" + "|".join(sorted(map(re.escape, nombres), key=len, reverse=True)) + r")(?![A-Za-z@])|(\$\$?|\\\(|\\\[|\\begin\{(" + MATE + r")\})|\\[^A-Za-z]"); fuera, i, p = [], 0, 0
    while m := patron.search(t, p):
        p = m.end()
        if m[2] and not mate:
            if m[3]: p = fin_de(t, p, m[3])[1]
            else:
                fin = {"$": "$", "$$": "$$", "\\(": "\\)", "\\[": "\\]"}[m[2]]
                while p < len(t) and not t.startswith(fin, p): p += 2 if t[p] == "\\" else 1
                p += len(fin)
        if not m[1] or re.search(r"(?:command|[gex]def|\\def|\\let|MathOperator|Command)\*?\s*\{?\s*$", t[max(0, m.start() - 30):m.start()]): continue
        x, j = f(m[1], t, m.end()); fuera += [t[i:m.start()], x]; i = p = j
    return "".join(fuera) + t[i:]


def entornos(t, nombres, f):
    """Igual, con \\begin{nombre}…\\end{nombre}: f(nombre, lo de adentro) → texto."""
    patron = re.compile(r"\\begin\s*\{(" + nombres + r")\}"); fuera, i = [], 0
    while m := patron.search(t, i):
        a, b = fin_de(t, m.end(), m[1]); fuera += [t[i:m.start()], f(m[1], t[m.end():a])]; i = b
    return "".join(fuera) + t[i:]


# ------------------------------------------------------------------ órdenes propias que pandoc no sabe definir

def nuevas(t):
    """\\NewDocumentCommand y los pares de \\DeclarePairedDelimiter: aquí mismo se ponen en su lugar."""
    defs = {}
    def define(o, t, j):
        x, j = arg(t, j); nombre = x.strip().strip("{}\\ "); spec, j = arg(t, j); y, j = arg(t, j)
        partes = re.findall(r"\+?([mosvb]|[OGEeRrDdtu])((?:\{(?:[^{}]|\{[^{}]*\})*\}|[^\sA-Za-z{}+])*)", re.sub(r"[>!]\s*(?:\{[^{}]*\})?", "", spec)); defs[nombre] = ("x", partes, y); return "", j
    def pares(o, t, j):
        x, j = arg(t, j); nombre = x.strip().strip("{}\\ "); n, j = opcion(t, j) if o.endswith(("X", "XPP")) else ("1", j); pre = post = ""
        if o.endswith("XPP"): pre, j = arg(t, j)
        a, j = arg(t, j); b, j = arg(t, j)
        if o.endswith("XPP"): post, j = arg(t, j)
        y, j = arg(t, j) if o.endswith(("X", "XPP")) else ("#1", j)
        defs[nombre] = ("p", int(n or 1), pre, a, b, post, y); return "", j
    t = cambia(t, ("NewDocumentCommand", "RenewDocumentCommand", "ProvideDocumentCommand", "DeclareDocumentCommand"), define, True)
    t = cambia(t, ("DeclarePairedDelimiter", "DeclarePairedDelimiterX", "DeclarePairedDelimiterXPP"), pares, True)
    t = re.sub(r"\\(New|Renew|Provide|Declare)DocumentEnvironment\s*\{([^}]*)\}\s*\{([^{}]*(?:\{[^{}]*\})?[^{}]*)\}", lambda m: (lambda s: f"\\{'re' if m[1] == 'Renew' else ''}newenvironment{{{m[2]}}}" + (f"[{len(s)}]" if s else "") + (f"[{s[0][1:].strip('{}')}]" if s and s[0][0] in "oO" else ""))(re.findall(r"[mo]|O\{[^{}]*\}", m[3])), t)

    def usa(o, t, j):
        d = defs[o]; estrella = t[j:j + 1] == "*"
        if d[0] == "p":
            j += estrella; tam, j = opcion(t, j) if not estrella else (None, j); args = []
            for _ in range(d[1]): x, j = arg(t, j); args.append(x)
            abre, cierra, medio = ("\\left", "\\right", "\\middle") if estrella else (f"{tam}l", f"{tam}r", tam) if tam and re.fullmatch(r"\\[bB]igg?", tam.strip()) else (tam or "",) * 3
            return f"{d[2]}{abre}{d[3]} {llena(d[6], args)}{cierra}{d[4]} {d[5]}".replace("\\delimsize", medio), j
        args, hay = [], []
        for tipo, mas in d[1]:
            if tipo == "s": args.append("*" if t[j:j + 1] == "*" else ""); hay.append(t[j:j + 1] == "*"); j += t[j:j + 1] == "*"
            elif tipo in "oO": x, j = opcion(t, j); hay.append(x is not None); args.append(x if x is not None else arg(mas, 0)[0] if tipo == "O" else "")
            elif tipo in "dDrR" and len(mas) >= 2:
                k = blanco(t, j); si = t[k:k + 1] == mas[0]; hay.append(si)
                if si: f = hasta(t, k, mas[0], mas[1]); args.append(t[k + 1:f - 1]); j = f
                else: args.append(arg(mas, 2)[0] if tipo == "D" else "")
            elif tipo == "t": si = t[j:j + 1] == mas[:1]; hay.append(si); args.append(""); j += si
            else: x, j = arg(t, j); hay.append(True); args.append(x)
        def si(o2, y, k):
            q = re.match(r"\s*\{?\s*#(\d)\s*\}?", y[k:]); cual = hay[int(q[1]) - 1] if q and int(q[1]) <= len(hay) else False; k += q.end() if q else 0
            if "NoValue" in o2: cual = not cual
            a = b = ""
            if o2.endswith("TF"): a, k = arg(y, k); b, k = arg(y, k)
            elif o2.endswith("T"): a, k = arg(y, k)
            else: b, k = arg(y, k)
            return a if cual else b, k
        y = d[2]
        for _ in range(4): y = cambia(y, [a + b for a in ("IfBoolean", "IfNoValue", "IfValue") for b in ("TF", "T", "F")], si, True)
        y = llena(y, args); return y + (" " if re.search(r"\\[A-Za-z]+$", y) and t[j:j + 1].isalpha() else ""), j
    for _ in range(5 if defs else 0):
        antes = t; t = cambia(t, list(defs), usa, True)
        if t == antes: break
    return t


# ------------------------------------------------------------------ cajas

LLEVAN = {"makebox": "oo", "raisebox": "moo", "scalebox": "mo", "rotatebox": "om", "resizebox": "mm", "adjustbox": "m", "reflectbox": "", "llap": "", "rlap": "", "clap": "", "pbox": "om", "turnbox": "m", "centerline": "",
          "leftline": "", "rightline": "", "framebox": "oo", "fbox": "", "shadowbox": "", "doublebox": "", "ovalbox": "", "Ovalbox": "", "fcolorbox": "omm", "colorbox": "om", "tcbox": "o", "boxed": ""}
CON_RAYA = {"framebox", "fbox", "shadowbox", "doublebox", "ovalbox", "Ovalbox", "fcolorbox", "colorbox", "tcbox"}
BLOQUE = re.compile(r"\\begin\s*\{|\\\[|\$\$|\n\s*\n|\\par(?![A-Za-z])|\\parbox|\\\\")


def marcada(x):
    """Algo en un marco: en el renglón si cabe en él; si trae párrafos o fórmulas aparte, en su propio recuadro."""
    if re.fullmatch(r"\s*\\includegraphics\s*(?:<[^>]*>)?(?:\[[^\]]*\])?\s*\{[^}]*\}\s*|\s*", x): return x
    if not BLOQUE.search(x): return f"{{}}\\hypertarget{{bmx-marcada}}{{{x}}}"
    while m := re.match(r"\s*\\parbox(?![A-Za-z])", x):
        j = m.end()
        for _ in range(3): _, j = opcion(x, j)
        _, j = arg(x, j); y, j = arg(x, j); x = y + x[j:]
    if re.fullmatch(r"\s*\\begin\{tabular[\s\S]*\\end\{tabular\*?x?\}\s*", x): return x
    return f"\n\n\\begin{{bmcuadro}}\\begin{{bmfirme}}\\end{{bmfirme}}\n\n{x}\n\n\\end{{bmcuadro}}\n\n"


def cajas(t):
    def f(o, t, j):
        j += t[j:j + 1] == "*"
        for q in LLEVAN[o]: _, j = opcion(t, j) if q == "o" else arg(t, j)
        x, j = arg(t, j)
        if o == "boxed": return f"\\(\\boxed{{{x}}}\\)", j     # fuera de una fórmula, amsmath la pone solo
        x = cajas(x); return (marcada(x) if o in CON_RAYA else f"\n\n\\begin{{center}}{x}\\end{{center}}\n\n" if o == "centerline" else x), j
    t = entornos(t, r"adjustbox|turn|rotate", lambda o, x: cajas(x[arg(x, 0)[1]:]))
    return entornos(cambia(t, list(LLEVAN), f), r"sideways|landscape|boxedminipage|fminipage", lambda o, x: marcada(cajas(x[arg(x, opcion(x, 0)[1])[1]:])) if "mini" in o else cajas(x))


def al_margen(t):
    """Lo que iba al margen, como nota: así no se pierde en una pantalla angosta."""
    def f(o, t, j):
        op, j = opcion(t, j); x, j = arg(t, j); _, j = opcion(t, j) if o == "marginnote" else (None, j)
        return marcada(x) if o == "todo" and "inline" in (op or "") else "" if o == "missingfigure" else f"\\footnote{{{x}}}", j
    return cambia(t, ("marginpar", "marginnote", "sidenote", "todo", "missingfigure"), f)


# ------------------------------------------------------------------ recuadros y teoremas de otros paquetes

def cuadro(titulo, x):
    x = re.sub(r"\\tcblower(?![A-Za-z])", r"\n\n\\hrule\n\n", x)
    return "\n\n\\begin{bmcuadro}" + (f"\\begin{{bmtitulo}}{titulo}\\end{{bmtitulo}}" if titulo.strip() else "") + f"\n\n{x}\n\n\\end{{bmcuadro}}\n\n"


def titulo_de(op):
    v = valores(op); return next((v[k] for k in ("title", "frametitle", "adjusted title", "title*") if v.get(k)), "")


def recuadros(t):
    """tcolorbox, mdframed, thmtools: los que son teoremas pasan a \\newtheorem; los demás, a un recuadro con su título."""
    propios, teos = {}, {}
    def nueva(o, t, j):
        _, j = opcion(t, j); x, j = arg(t, j)
        if o in ("newmdenv", "newframedtheorem"):           # \newmdenv[opciones]{nombre}
            propios[x] = (0, None, _ or ""); return "", j
        if "ColorBox" in o: spec, j = arg(t, j); n, d = spec.count("m") + spec.count("o") + spec.count("O"), None; m = re.match(r"\s*(?:o|O\{([^}]*)\})", spec); d = (m[1] or "") if m else None
        else: n, j = opcion(t, j); d, j = opcion(t, j)
        y, j = arg(t, j); propios[x] = (int(n or 0), d, y); return "", j
    def teorema(o, t, j):
        ini, j = opcion(t, j); x, j = arg(t, j); nombre, j = arg(t, j); estilo, j = arg(t, j); pre, j = arg(t, j); v = valores(ini); teos[x] = pre.strip()
        como = v.get("use counter from") or v.get("use counter*"); dentro = v.get("number within")
        return f"\\newtheorem{{{x}}}" + (f"[{como}]" if como else "") + f"{{{nombre}}}" + (f"[{dentro}]" if dentro and not como else "") + f"\\newtheorem*{{{x}*}}{{{nombre}}}", j
    def md(o, t, j): return "\\newtheorem", opcion(t, j)[1]
    def declara(o, t, j):
        op, j = opcion(t, j); x, j = arg(t, j); op2, j = opcion(t, j); v = valores(op or op2); como = v.get("sibling") or v.get("sharenumber") or v.get("numberlike"); dentro = v.get("numberwithin") or v.get("parent") or v.get("within")
        return "".join(f"\\newtheorem{'*' if v.get('numbered') == 'no' else ''}{{{y}}}" + (f"[{como}]" if como and v.get("numbered") != "no" else "") + f"{{{v.get('name') or v.get('title') or y.capitalize()}}}" + (f"[{dentro}]" if dentro and not como and v.get("numbered") != "no" else "") for y in map(str.strip, x.split(","))), j
    t = cambia(t, ("newtcolorbox", "renewtcolorbox", "DeclareTColorBox", "NewTColorBox", "newmdenv"), nueva, True)
    t = cambia(t, ("newtcbtheorem", "renewtcbtheorem"), teorema, True); t = cambia(t, ("newmdtheoremenv",), md, True); t = cambia(t, ("declaretheorem",), declara, True)

    def usa(o, x):
        if o in teos or o[:-1] in teos:
            op, j = opcion(x, 0); tit, j = arg(x, j); eti, j = arg(x, j) if o in teos else ("", j); pre = teos.get(o, "")
            return f"\\begin{{{o}}}" + (f"[{tit}]" if tit.strip() else "") + (f"\\label{{{pre}:{eti.strip()}}}" if eti.strip() else "") + f" {recuadros(x[j:])}\\end{{{o}}}"
        n, d, estilo = propios[o]; args, j = [], 0
        if d is not None and n: a, j = opcion(x, j); args.append(d if a is None else a)
        while len(args) < n: a, j = arg(x, j); args.append(a)
        return cuadro(titulo_de(llena(estilo, args)), entornos(x[j:], cuales, usa) if cuales else x[j:])
    cuales = "|".join(re.escape(x) + (r"\*?" if x in teos else "") for x in sorted([*propios, *teos], key=len, reverse=True))
    if cuales: t = entornos(t, cuales, usa)
    def suyo(o, x):
        op, j = opcion(x, 0)
        if o in ("shaded", "leftbar", "framed", "snugshade"): op, j = None, 0
        return cuadro(titulo_de(op), recuadros(x[j:]))
    t = entornos(t, r"tcolorbox|mdframed|framed|shaded|snugshade|leftbar", suyo)
    def mitad(m):                                           # la mitad de una definición: \newenvironment{x}{\begin{tcolorbox}}{\end{tcolorbox}}
        op = m[2] or ""; tit = titulo_de(op[1:-1]); return "\\end{bmcuadro}" if m[1] == "end" else "\\begin{bmcuadro}" + (f"\\begin{{bmtitulo}}{tit}\\end{{bmtitulo}}" if tit else "") + "\n\n"
    return re.sub(r"\\(begin|end)\{(?:tcolorbox|mdframed)\}(\[(?:[^\[\]{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\])?", mitad, t)


# ------------------------------------------------------------------ tablas, figuras y listas

def columnas_tabla(t, dentro=lambda x: x):
    """«l|S[table-format=2.1]<{…}X» → lo que pandoc entiende."""
    s, i = [], 0
    while i < len(t):
        c = t[i]; i += 1
        if c in "<>": x, i = arg(t, i); x = dentro(x); s.append(f"{c}{{{x}}}" if x.strip() else "")
        elif c in "@!": _, i = arg(t, i)
        elif c == "*": k, i = arg(t, i); x, i = arg(t, i); s.append(columnas_tabla(x, dentro) * (int(k) if k.strip().isdigit() else 1))
        elif c in "pmbwW":
            if c in "wW": a, i = arg(t, i); s.append(a.strip() if a.strip() in "lcr" else "l")
            _, i = arg(t, i); s.append("" if c in "wW" else "l")
        elif c == "D":
            for _ in range(3): _, i = arg(t, i)
            s.append("r")
        elif c.isalpha(): _, i = opcion(t, i); s.append({"S": "r", "R": "r", "r": "r", "C": "c", "c": "c", "Y": "c"}.get(c, "l"))
    return "".join(s)


def tablas(t):
    """Fuera rayas parciales y colores de renglón (la página pone las suyas); celdas con varios renglones, con \\newline."""
    if "\\begin{tab" not in t and "\\begin{longtab" not in t and "\\begin{sideways" not in t and "\\begin{wrap" not in t and "\\begin{SC" not in t and "\\begin{margin" not in t: return t
    def celda(o, t, j):
        j += t[j:j + 1] == "*"; _, j = opcion(t, j); _, j = opcion(t, j); x, j = arg(t, j); x = re.sub(r"\\\\\*?(?:\[[^\]]*\])?", r"\\newline ", x)
        return f"\\textbf{{{x}}}" if o == "thead" else x, j
    def raya(o, t, j):
        j += t[j:j + 1] == "*"; j = re.compile(r"(?:<[^<>\\\n]*>)?").match(t, j).end()
        if o == "addlinespace" or o == "rowcolors": _, j = opcion(t, j)
        if o in ("cmidrule", "cline", "hhline", "rowcolor", "arrayrulecolor", "noalign"):
            _, j = opcion(t, j); j = (re.compile(r"\s*\([^)]*\)").match(t, j) or re.compile("").match(t, j)).end(); _, j = arg(t, j)
            if o == "rowcolor": _, j = opcion(t, j); _, j = opcion(t, j)
        for _ in range({"specialrule": 3, "rowcolors": 3}.get(o, 0)): _, j = arg(t, j)
        return " ", j
    def fusion(o, t, j):
        _, j = opcion(t, j); n, j = arg(t, j); _, j = opcion(t, j); w, j = arg(t, j); _, j = opcion(t, j); x, j = arg(t, j)
        return f"\\multirow{{{n.strip().lstrip('-')}}}{{*}}{{{x}}}", j
    t = cambia(t, ("makecell", "thead", "shortstack", "specialcell", "Centerstack"), celda); t = cambia(t, ("multirow",), fusion)
    t = cambia(t, ("cline", "cmidrule", "hhline", "specialrule", "addlinespace", "rowcolor", "rowcolors", "arrayrulecolor", "noalign", "morecmidrules"), raya); t = re.sub(r"\\tabularnewline(?![A-Za-z])", r"\\\\", t)
    def tabla(o, x):
        i = 0
        if o in ("tabular*", "tabularx", "tabulary", "tabularx*", "xltabular"): _, i = arg(x, i)
        if m := re.compile(r"\s*(?:to|spread)\s*(?:-?[\d.]*\\?[a-z]+)?").match(x, i) if o in ("tabu", "longtabu") else None: i = m.end()
        pos, i = opcion(x, i); cols, i = arg(x, i); n = "longtable" if o.startswith(("long", "xl")) else "tabular"
        return f"\\begin{{{n}}}{{{columnas_tabla(cols)}}}{entornos(x[i:], T, tabla)}\\end{{{n}}}"
    T = r"tabular\*?|tabularx\*?|tabulary|longtable|xltabular|tabu|longtabu"
    def flota(o, x):
        n = {"w": 2, "m": 0, "S": 0, "s": 0}[o[0]]; j = 0
        for _ in range(3): _, j = opcion(x, j)
        for _ in range(n): _, j = opcion(x, j); _, j = arg(x, j)
        cual = "table" if "table" in o else "figure"; return f"\\begin{{{cual}}}{flotantes(x[j:])}\\end{{{cual}}}"
    flotantes = lambda t: entornos(t, r"wrapfigure|wraptable|marginfigure|margintable|SCfigure|SCtable|sidewaysfigure|sidewaystable", flota)
    return flotantes(entornos(t, T, tabla))


def rotulo_lista(op):
    """«label=(\\alph*)» → «(a)», que es como lo entiende pandoc."""
    if not op or not op.strip(): return ""
    v = re.search(r"label\*?\s*=\s*(\{(?:[^{}]|\{[^{}]*\})*\}|[^,]*)", op); m = re.search(r"\\(alph|Alph|roman|Roman|arabic)", op); letra = {"alph": "a", "Alph": "A", "roman": "i", "Roman": "I", "arabic": "1"}
    if "=" in op and not (v and m): return ""
    limpio = re.sub(r"\\(?:alph|Alph|roman|Roman|arabic)\s*\*?(?:\{[^}]*\})?", letra[m[1]], v[1] if v else op) if m else op
    m = re.search(r"\(?(?<![A-Za-z])([aAiI1])(?![A-Za-z])[.)]?", re.sub(r"[{}]|\\[A-Za-z]+\s*", "", limpio)); return f"[{m[0]}]" if m else ""


def listas(t):
    """enumerate con label=, start= y resume (enumitem); las de la clase exam y el paquete tasks son listas como las demás."""
    examen = lambda m: f"\\{m[1]}{{enumerate}}" + ({"parts": "[(a)]", "subparts": "[i.]", "subsubparts": "[A.]"}.get(m[2], "") if m[1] == "begin" else "")
    if "\\begin{questions}" in t:
        t = re.sub(r"\\(begin|end)\{(questions|parts|subparts|subsubparts)\}", examen, t)
        t = re.sub(r"\\(?:question|part|subpart|subsubpart)(?![A-Za-z])(?:\[([^\]]*)\])?", lambda m: "\\item " + (f"({m[1]} pts.) " if (m[1] or "").strip().isdigit() else ""), t)
    if "\\task" in t: t = entornos(t, "tasks", lambda o, x: (lambda op, j: f"\\begin{{enumerate}}{rotulo_lista(op) or '[(a)]'}" + re.sub(r"\\task\*?(?![A-Za-z])", r"\\item ", x[re.compile(r"\s*(?:\(\d+\))?").match(x, j).end():]) + "\\end{enumerate}")(*opcion(x, 0)))
    fuera, i, pila, ultimo = [], 0, [], {}
    for m in re.compile(r"\\(?:(begin|end)\s*\{(enumerate|itemize|description)\*?\}|(item)(?![A-Za-z]))").finditer(t):
        if m[3]:
            if pila and not re.match(r"\s*\[", t[m.end():]): pila[-1][1] += 1
        elif m[1] == "end":
            if pila:
                n = pila.pop()
                if n[0] == "enumerate": ultimo[len(pila)] = n[1]
        else:
            op, j = opcion(t, m.end()); pila.append([m[2], 0])
            for k in [k for k in ultimo if k >= len(pila)]: del ultimo[k]
            if not op or re.fullmatch(r"\s*<[^<>]*>\s*", op): continue
            if m[2] != "enumerate": fuera.append(t[i:m.end()]); i = j; continue
            v = valores(op); desde = int(v["start"]) - 1 if v.get("start", "").isdigit() else ultimo.get(len(pila) - 1, 0) if any(k.startswith("resume") for k in v) else 0; pila[-1][1] = desde
            fuera += [t[i:m.end()], rotulo_lista(op), f"\\setcounter{{enum{'i' * len([x for x in pila if x[0] == 'enumerate'])}}}{{{desde}}}" if desde else ""]; i = j
    return "".join(fuera) + t[i:]


# ------------------------------------------------------------------ algoritmos

DICEN = {"for": "for", "forall": "for all", "do": "do", "while": "while", "if": "if", "then": "then", "else": "else", "end": "end", "repeat": "repeat", "until": "until", "loop": "loop", "function": "function", "procedure": "procedure",
         "return": "return", "require": "Require:", "ensure": "Ensure:", "print": "print", "true": "true", "false": "false", "and": "and", "or": "or", "not": "not", "to": "to", "input": "Input:", "output": "Output:", "globals": "Globals:"}
ALG2E = {"en": ("Data", "Result", "Input", "Output", "for", "foreach", "forall", "while", "do", "if", "then", "else", "else if", "end", "repeat", "until", "return", "switch", "case", "otherwise", "begin"),
         "es": ("Datos", "Resultado", "Entrada", "Salida", "para", "para cada", "para todo", "mientras", "hacer", "si", "entonces", "en otro caso", "si no, si", "fin", "repetir", "hasta que", "devolver", "seleccionar", "caso", "en otro caso", "inicio")}
RENGLON = r"State|Statex|For|ForAll|EndFor|While|EndWhile|If|ElsIf|Else|EndIf|Repeat|Until|Loop|EndLoop|Function|EndFunction|Procedure|EndProcedure|Require|Ensure|Input|Output|Globals|" \
          r"STATE|STATEX|FOR|FORALL|ENDFOR|WHILE|ENDWHILE|IF|ELSIF|ELSE|ENDIF|REPEAT|UNTIL|LOOP|ENDLOOP|REQUIRE|ENSURE|RETURN|PRINT|INPUTS|OUTPUTS|ENDINPUTS|ENDOUTPUTS|item"
negra = lambda x: f"\\textbf{{{x}}}" if x else ""
comentario = lambda x, marca="$\\triangleright$ ": f" \\hypertarget{{bmx-coment}}{{{marca}{x}}}"


def algoritmos(t, lang):
    """algorithm con algorithmic, algpseudocode o algorithm2e: cada renglón con su sangría y su número. Devuelve (texto, [datos])."""
    hechos = []
    if not re.search(r"\\begin\{(?:algorithm|algorithmic)\*?\}|\\begin\{algorithm2e\}", t): return t, hechos
    pre = t.partition("\\begin{document}")[0]; dice = dict(DICEN); dos = re.search(r"\\usepackage(?:\[([^\]]*)\])?\{[^}]*algorithm2e[^}]*\}", pre)
    for m in re.finditer(r"\\(?:algrenewcommand|algnewcommand|renewcommand|newcommand)\*?\s*\{?\s*\\algorithmic([a-z]+)\s*\}?\s*(?:\[\d\])?\s*(?=\{)", t): dice[m[1]] = re.sub(r"^\s*\\textbf\s*\{(.*)\}\s*$", r"\1", arg(t, m.end())[0]).strip()
    sinfin = bool(re.search(r"\\usepackage\[[^\]]*noend[^\]]*\]\{[^}]*algo?\w*[^}]*\}", pre)); atajos = {}
    for m in re.finditer(r"\\(?:algnewcommand|algrenewcommand|newcommand|renewcommand)\*?\s*(?:\{\s*\\([A-Za-z]+)\s*\}|\\([A-Za-z]+))", pre):
        n, j = opcion(t, m.end()); x, _ = arg(t, j)
        if re.search(r"\\(?:item\s*\[|State|STATE|algorithmic[a-z])", x) and not (m[1] or m[2]).startswith("algorithmic"): atajos[m[1] or m[2]] = (int(n or 0), x)
    t = re.sub(r"\\(?:algnewcommand|algrenewcommand|algdef|algblock\w*|algtext|algloop)(?![A-Za-z])\*?(?:\s*\\[A-Za-z]+|\s*\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}|\s*\[[^\]]*\]|<[^>]*>)*", "", t)

    def clasico(x, paso):
        """algorithmic y algpseudocode."""
        def corto(o, t, j):
            args = []
            for _ in range(atajos[o][0]): a, j = arg(t, j); args.append(a)
            return llena(atajos[o][1], args) + " ", j
        x = cambia(x, list(atajos), corto, True); x = re.sub(r"\\algorithmic([a-z]+)(?![A-Za-z])", lambda m: negra(dice.get(m[1], m[1])), x)
        while m := re.search(r"\\(?:uncover|onslide|visible|only)\s*(<[^<>]*>)\s*(?=\{)", x):           # pasos que abarcan renglones enteros
            k = hasta(x, m.end()); d = x[m.end() + 1:k - 1]
            if not re.search(r"\\(?:" + RENGLON + r")(?![A-Za-z])", d): break
            x = x[:m.start()] + f"\\onslide{m[1]} " + d + "\\onslide<1-> " + x[k:]
        filas, hondo, i, n = [], 0, 0, 0; patron = re.compile(r"\\(" + RENGLON + r")(?![A-Za-z])|\\(Return|Call|Comment|COMMENT|LComment|TRUE|FALSE|AND|OR|NOT|TO|True|False|And|Or|Not|To|Print|XOR)(?![A-Za-z])|\$(?:\\.|[^$\\])*\$|\\[^A-Za-z]")
        def nueva(txt, s, numerada=True):
            nonlocal n
            n += numerada; filas.append([s, n if numerada and paso and n % paso == 0 else 0, txt])
        def suma(y):
            if filas: filas[-1][2] += y
            elif y.strip(): nueva(y, hondo, False)
        while m := patron.search(x, i):
            suma(x[i:m.start()]); i = m.end(); o = m[1]
            if not o and not m[2]: suma(m[0]); continue
            if m[2]:
                p = m[2].lower()
                if p in ("comment", "lcomment"): y, i = arg(x, i); suma(comentario(y))
                elif p == "call": a, i = arg(x, i); b, i = arg(x, i); suma(f"\\textsc{{{a}}}({b})")
                else: suma(negra(dice.get(p, p)) + " ")
                continue
            b = o.lower()
            if o == "item": y, i = opcion(x, i); nueva(f"{y or ''} ", 0, False); continue
            if b in ("state", "statex"): nueva("", hondo, b == "state")
            elif b in ("require", "ensure", "input", "output", "globals", "inputs", "outputs"): nueva(negra(dice.get(b.rstrip("s") if b != "globals" else b, b)) + " ", 0, False)
            elif b in ("endinputs", "endoutputs"): pass
            elif b in ("return", "print"): nueva(negra(dice[b]) + " ", hondo)
            elif b in ("for", "forall", "while", "if"): y, i = arg(x, i); nueva(f"{negra(dice[b])} {y} {negra(dice['then' if b == 'if' else 'do'])} ", hondo); hondo += 1
            elif b == "elsif": y, i = arg(x, i); nueva(f"{negra(dice['else'] + ' ' + dice['if'])} {y} {negra(dice['then'])} ", max(0, hondo - 1))
            elif b == "else": nueva(negra(dice["else"]) + " ", max(0, hondo - 1))
            elif b in ("repeat", "loop"): nueva(negra(dice[b]) + " ", hondo); hondo += 1
            elif b == "until": y, i = arg(x, i); hondo = max(0, hondo - 1); nueva(f"{negra(dice['until'])} {y} ", hondo)
            elif b in ("function", "procedure"): a, i = arg(x, i); y, i = arg(x, i); nueva(f"{negra(dice[b])} \\textsc{{{a}}}({y}) ", hondo); hondo += 1
            elif b.startswith("end"):
                hondo = max(0, hondo - 1)
                if not sinfin: nueva(negra(f"{dice['end']} {dice[b[3:]]}") + " ", hondo)
        suma(x[i:]); filas = [[s, k, re.sub(r"\\(?:small|footnotesize|scriptsize|tiny|normalsize|centering)(?![A-Za-z])|\\setstretch\{[^}]*\}", "", re.sub(r"\n\s*\n", "\n", y)).strip()] for s, k, y in filas]
        return [f for f in filas if f[1] or f[2]]

    es = "es" if dos and re.search(r"spanish", dos[1] or "") else "en"; P = dict(zip(("data", "result", "in", "out", "for", "foreach", "forall", "while", "do", "if", "then", "else", "elseif", "end", "repeat", "until", "ret", "switch", "case", "other", "begin"), ALG2E[es]))
    entradas = {"KwData": P["data"], "KwResult": P["result"], "KwIn": P["in"], "KwOut": P["out"]}; palabras, progs, ciclos = {}, {}, {}
    for m in re.finditer(r"\\SetKw(InOut|Input|Data|Function|Prog|For|Repeat|If)?\s*(?=\{)", t if dos else ""):
        a, j = arg(t, m.end()); b, j = arg(t, j)
        if m[1] in ("InOut", "Input"): entradas[a] = b
        elif m[1] == "Prog": c, j = arg(t, j); d, j = arg(t, j); progs[a] = (b, c, d)
        elif m[1] == "For": c, j = arg(t, j); d, j = arg(t, j); ciclos[a] = (b, c, d)
        elif m[1] in (None, "Data", "Function"):
            for q, r in zip(a.split(","), b.split(",")): palabras[q.strip()] = (f"\\texttt{{{r.strip()}}}" if m[1] == "Function" else f"\\textsf{{{r.strip()}}}" if m[1] == "Data" else negra(r.strip()), m[1] == "Function")

    def a2e(x, numera):
        """algorithm2e: cada \\; cierra un renglón y los cuerpos van entre llaves."""
        filas = []; abiertos = {"While": ("while", "do"), "For": ("for", "do"), "ForEach": ("foreach", "do"), "ForAll": ("forall", "do"), "If": ("if", "then"), "uIf": ("if", "then"), "ElseIf": ("elseif", "then"), "uElseIf": ("elseif", "then"), "Switch": ("switch", "do"), "Case": ("case", "do"), "uCase": ("case", "do")}
        nombres = [*entradas, *palabras, *progs, *ciclos, *abiertos, "lIf", "lElseIf", "lElse", "lFor", "lForEach", "lWhile", "eIf", "Else", "uElse", "Other", "Repeat", "Begin", "Return", "KwRet", "KwTo", "tcp", "tcc", "Fn"]
        patron = re.compile(r"\\(" + "|".join(sorted(map(re.escape, nombres), key=len, reverse=True)) + r")(?![A-Za-z])\*?|\\(;)|\\(?:SetAlgoLined|DontPrintSemicolon|LinesNumbered|LinesNotNumbered|SetKw\w*|SetAlgo\w+|BlankLine|Indp|Indm|RestyleAlgo|SetNlSty|nl|ShowLn)(?![A-Za-z])|\$(?:\\.|[^$\\])*\$|\\[^A-Za-z]|\{")
        def corto(o, t, j):
            if o == "KwTo": return negra("to" if es == "en" else "a") + " ", j
            y, k = arg(t, j) if palabras[o][1] and t[j:j + 1] == "{" else ("", j); return palabras[o][0] + (f"({y})" if y or k > j else ""), k
        def cond(x, i): y, i = arg(x, i); return cambia(y, ["KwTo", *palabras], corto, True), i
        def cuerpo(x, s):
            corr, i = [], 0
            def suelta(tam=s):
                y = "".join(corr).strip(); corr.clear()
                if y: filas.append([tam, 1, y])
            while m := patron.search(x, i):
                corr.append(x[i:m.start()]); i = m.end(); o = m[1]
                if m[0] == "{": k = hasta(x, m.start()); corr.append(x[m.start():k]); i = k; continue
                if m[2]: suelta(); continue
                if not o:
                    if m[0][:1] == "$" or not m[0][1:2].isalpha(): corr.append(m[0])
                    else:
                        while x[blanco(x, i):blanco(x, i) + 1] == "{": _, i = arg(x, i)
                    continue
                if o in entradas: suelta(); y, i = arg(x, i); filas.append([0, 0, f"{negra(entradas[o] + ':')} {y}"]); continue
                if o in palabras:
                    corr.append(palabras[o][0])
                    if palabras[o][1] and x[i:i + 1] == "{": y, i = arg(x, i); corr.append(f"({y})")
                    continue
                if o in ("tcp", "tcc"):
                    op, i = opcion(x, i); y, i = arg(x, i); z = comentario(y, "// " if o == "tcp" else "/* ") + ("" if o == "tcp" else " */"); (corr.append(z) if "".join(corr).strip() else filas.append([s, 1, z]) if not (m[0].endswith("*") and filas) else filas[-1].__setitem__(2, filas[-1][2] + z)); continue
                if o == "KwTo": corr.append(corto(o, x, i)[0]); continue
                if o in ("Return", "KwRet"): y, i = arg(x, i) if x[blanco(x, i):blanco(x, i) + 1] == "{" else ("", i); corr.append(f"{negra(P['ret'])} {y}"); continue
                suelta(); op, i = opcion(x, i)
                if x[i:i + 1] == "(": i = hasta(x, i, "(", ")")
                if o[0] == "l" and o[1].isupper():
                    c, i = cond(x, i) if o != "lElse" else ("", i); y, i = arg(x, i); p = {"lIf": ("if", "then"), "lElseIf": ("elseif", "then"), "lElse": ("else", ""), "lFor": ("for", "do"), "lForEach": ("foreach", "do"), "lWhile": ("while", "do")}[o]
                    filas.append([s, 1, " ".join(filter(None, (negra(P[p[0]]), c, negra(P.get(p[1], "")), re.sub(r"\\;\s*$", "", y))))]); continue
                if o == "eIf": c, i = cond(x, i); a, i = arg(x, i); b, i = arg(x, i); filas.append([s, 1, f"{negra(P['if'])} {c} {negra(P['then'])}"]); cuerpo(a, s + 1); filas.append([s, 1, negra(P["else"])]); cuerpo(b, s + 1); filas.append([s, 1, negra(P["end"])]); continue
                if o in ("Else", "uElse", "Other", "Begin"): a, i = arg(x, i); filas.append([s, 1, negra(P[{"Other": "other", "Begin": "begin"}.get(o, "else")])]); cuerpo(a, s + 1); filas.append([s, 1, negra(P["end"])]); continue
                if o == "Repeat": c, i = cond(x, i); a, i = arg(x, i); filas.append([s, 1, negra(P["repeat"])]); cuerpo(a, s + 1); filas.append([s, 1, f"{negra(P['until'])} {c}"]); continue
                c, i = cond(x, i); a, i = arg(x, i)
                if o in progs or o == "Fn": p = progs.get(o, ("Function", ":", "end")); filas.append([s, 1, f"{negra(p[0])} {c}{p[1]}"]); fin = p[2]
                elif o in ciclos: p = ciclos[o]; filas.append([s, 1, f"{negra(p[0])} {c} {negra(p[1])}"]); fin = p[2]
                else: p = abiertos[o]; filas.append([s, 1, f"{negra(P[p[0]])} {c} {negra(P[p[1]])}"]); fin = "" if o[0] == "u" else P["end"]
                cuerpo(a, s + 1)
                if fin: filas.append([s, 1, negra(fin)])
            corr.append(x[i:]); suelta()
        cuerpo(x, 0); n = 0
        for f in filas:
            if f[1]: n += 1; f[1] = n if numera else 0
        return filas

    def pinta(filas, cap, etqs, flota):
        n = 1 + sum(h["n"] is not None for h in hechos) if cap is not None else None; hechos.append({"n": n, "etqs": etqs})
        return f"\n\n\\begin{{bmalgoritmo-{len(hechos)}}}" + (f"\\begin{{bmtitulo}}{cap}\\end{{bmtitulo}}" if cap is not None else "") + "".join(f"\n\n\\begin{{bmr-{s}-{k}}}{'{}' if y.startswith('\\hypertarget') else ''}{y}\\end{{bmr-{s}-{k}}}" for s, k, y in filas) + f"\n\n\\end{{bmalgoritmo-{len(hechos)}}}\n\n"
    def suelto(o, x): op, j = opcion(x, 0); return pinta(clasico(x[j:], int(op) if op and op.strip().isdigit() else 0), None, [], False)
    def flota(o, x):
        _, j = opcion(x, 0); x = x[j:]; cap, etqs = None, re.findall(r"\\label\s*\{([^}]*)\}", x); x = re.sub(r"\\label\s*\{[^}]*\}", "", x)
        if m := re.search(r"\\caption\*?\s*(?:\[[^\]]*\])?\s*(?=\{)", x): cap, j = arg(x, m.end()); x = x[:m.start()] + x[j:]
        if a := re.search(r"\\begin\{algorithmic\}", x): f, g = fin_de(x, a.end(), "algorithmic"); op, j = opcion(x, a.end()); return pinta(clasico(x[j:f], int(op) if op and op.strip().isdigit() else 0), cap, etqs, True) + re.sub(r"\\centering|\\(?:small|footnotesize|scriptsize)(?![A-Za-z])", "", x[:a.start()] + x[g:]).strip()
        return pinta(a2e(x, "\\LinesNumbered" in t or bool(dos and "linesnumbered" in (dos[1] or ""))), cap, etqs, True)
    return entornos(entornos(t, r"algorithm2e|algorithm\*?", flota), r"algorithmic", suelto), hechos


# ------------------------------------------------------------------ portada, leyendas y órdenes sueltas

SIN_ARG = ("centering raggedright raggedleft noindent bigskip medskip smallskip doublespacing onehalfspacing singlespacing maketitle frontmatter mainmatter backmatter selectfont normalfont sloppy fussy justifying pagebreak nopagebreak newpage "
           "clearpage cleardoublepage protect null leavevmode flushleft flushright samepage columnbreak break linebreak nolinebreak allowbreak hrulefill dotfill quad qquad indent sc boldmath displaystyle tableofcontents listoffigures listoftables printindex "
           "makeatletter makeatother filbreak goodbreak eject unskip ignorespaces relax endgroup begingroup bgroup unboldmath mdseries upshape ttfamily sffamily rmfamily flushbottom raggedbottom twocolumn onecolumn vfill hfill").split()


def cuadritos(t):
    """\\qed: pandoc lo escribe «0◻» con un carácter invisible. En una demostración el cuadrito lo pone el tema; \\renewcommand{\\qedsymbol}{} la deja sin él."""
    sin, pila, fuera, i = False, [], [], 0
    for m in re.finditer(r"\\(begin|end)\s*\{proof\}|\\renewcommand\*?\s*(?:\{\s*\\qedsymbol\s*\}|\\qedsymbol(?![A-Za-z]))", t):
        if m.start() < i: continue
        fuera.append(t[i:m.start()]); i = m.end()
        if m[1] == "begin": i = opcion(t, i)[1]; fuera += [t[m.start():i], ""]; pila.append((sin, len(fuera) - 1))
        elif m[1]:
            antes, k = pila.pop() if pila else (sin, 0)
            if sin and k: fuera[k] = "{}\\hypertarget{bmx-sinqed}{}"
            sin = antes; fuera.append(m[0])
        else: x, i = arg(t, i); sin = not re.sub(r"\\(?:relax|empty|mbox|hbox|null)(?![A-Za-z])|[{}\s]", "", x)
    t = "".join(fuera) + t[i:]
    dentro = lambda j: len(re.findall(r"\\begin\s*\{proof\}", t[:j])) > len(re.findall(r"\\end\s*\{proof\}", t[:j]))
    return cambia(t, ("qed", "qedhere", "qedsymbol"), lambda o, t, j: ("{}" if dentro(j) else "{}\\hypertarget{bmx-qed}{}", j))


def sueltas(t, beamer=False):
    """\\noindent {\\bf Problema 1}: pandoc cree que las llaves son argumento de \\noindent y las borra. Sin la orden no se pierde nada."""
    def f(o, t, j):
        if o.endswith("break") and t[j:j + 1] == "[": j = hasta(t, j, "[", "]")
        return (" " if t[blanco(t, j):][:1] in ("{", "[") else "\\" + o), j
    t = cambia(t, [x for x in SIN_ARG if not beamer or x not in ("vfill", "hfill", "centering", "newpage", "clearpage", "pagebreak", "maketitle", "tableofcontents")], f); return re.sub(r"\\(?:text)?euro(?![A-Za-z])(?:\{\})?", "€", t)


TAMANO = {"Huge": 9, "huge": 8, "LARGE": 7, "Large": 6, "large": 5}
LETRA = r"textbf|textit|textsc|textsl|textsf|texttt|textrm|textup|textmd|emph|underline|uppercase|MakeUppercase"


def portada(t, avisos):
    """La hoja de portada hecha a mano (titlepage): su letrero más grande es el título de la nota; lo demás, sus datos."""
    if not (m := re.search(r"\\begin\{titlepage\}", t)): return t
    a, b = fin_de(t, m.end(), "titlepage"); x = t[m.end():a]
    if re.search(r"\\title\s*[\[{]", t): return t[:m.start()] + f"\n\n\\begin{{center}}{sueltas(x)}\\end{{center}}\n\n" + t[b:]
    if n := len(re.findall(r"\\includegraphics", x)): avisos.append(f"la portada trae {n} imagen{'es' if n > 1 else ''} (¿el escudo?) que la página no muestra")
    x = re.sub(r"\\includegraphics\s*(?:\[[^\]]*\])?\s*\{[^}]*\}|\\(?:begin|end)\{(?:center|minipage|flushright|flushleft|large|Large|tabular)\}(?:\[[^\]]*\])?(?:\{[^}]*\})*|\\(?:vspace|hspace|thispagestyle|color)\*?\s*\{[^}]*\}|\\(?:rule|setlength|fontsize)\s*(?:\[[^\]]*\])?\s*\{[^}]*\}\s*\{[^}]*\}", "\\\\\\\\", x)
    x = re.sub(r"\\(?:" + LETRA + r")(?![A-Za-z])", "", x); piezas, pila, tam, grupo, n, i = [], [], 0, 0, 0, 0; va = ["", 0, 0]
    ficha = re.compile(r"(\\\\\*?(?:\s*\[[^\]]*\])?|\\(?:par|vfill|newline|bigskip|medskip|smallskip|newpage|clearpage|hrule|HRule|hfill)(?![A-Za-z])|\n\s*\n)|\\(Huge|huge|LARGE|Large|large|normalsize|small)(?![A-Za-z])|(\$(?:\\.|[^$\\])*\$|\\[`'^\"~=.]\s*(?:\{\\?[A-Za-z]\}|\\?[A-Za-z])|\\(?:textsuperscript|href|url|today|LaTeX)(?![A-Za-z])(?:\{[^{}]*\})*)|\\[A-Za-z@]+\*?|\\.|[{}]|[^\\{}$\n]+|\n|\$")
    while q := ficha.match(x, i):
        i = q.end(); s = q[0]
        if q[1]:
            if va[0].strip(): piezas.append(va)
            va = ["", 0, grupo]
        elif q[2]: tam = TAMANO.get(q[2], 0)
        elif s == "{": pila.append((tam, grupo)); n += 1; grupo = n
        elif s == "}":
            if pila: tam, grupo = pila.pop()
        elif q[3] or s[0] != "\\" or s in ("\\&", "\\%", "\\_", "\\#", "\\ ", "\\,"): va[0] += s; va[1] = max(va[1], tam * bool(s.strip())); va[2] = grupo if s.strip() else va[2]
    if va[0].strip(): piezas.append(va)
    if not piezas: return t[:m.start()] + t[b:]
    k = max(range(len(piezas)), key=lambda k: (piezas[k][1], -k)); fin = k + 1
    while fin < len(piezas) and piezas[fin][1] == piezas[k][1] > 0 and piezas[fin][2] == piezas[k][2]: fin += 1       # un título en dos renglones
    titulo = " ".join(p[0].strip() for p in piezas[k:fin]); otros = [re.sub(r"\s+", " ", p[0]).strip() for p in piezas[:k] + piezas[fin:]]
    return t[:m.start()] + "\n\n\\begin{center}" + " \\\\ ".join([titulo, *otros]) + "\\end{center}\n\n" + t[b:]


def leyendas(t):
    """\\captionof{figure}{…}, en un center o un minipage: lo mismo, pero como figura de verdad, con su número."""
    while m := re.search(r"\\captionof\*?\s*\{(figure|table)\}", t):
        pila = []
        for q in re.finditer(r"\\(begin|end)\s*\{([A-Za-z*]+)\}", t[:m.start()]):
            if q[1] == "begin": pila.append((q[2], q.end()))
            elif pila: pila.pop()
        donde, ini = pila[-1] if pila else ("document", 0)
        if donde.startswith(("figure", "table")): t = t[:m.start()] + "\\caption" + t[m.end():]; continue
        if donde in ("document", "frame", "columns"):
            ini = max(t.rfind("\n\n", 0, m.start()) + 2, ini); _, j = opcion(t, m.end()); _, j = arg(t, j); fin = min([x for x in (t.find("\n\n", j), t.find("\\end{" + donde, j)) if x >= 0] or [len(t)])
        else:
            fin = fin_de(t, ini, donde)[0]
            if donde in ("minipage", "column"):
                for _ in range(3): _, ini = opcion(t, ini)
                _, ini = arg(t, ini)
        t = t[:ini] + f"\\begin{{{m[1]}}}" + t[ini:m.start()] + "\\caption" + t[m.end():fin] + f"\\end{{{m[1]}}}" + t[fin:]
    return t


def nombres(t, lang):
    """\\nameref pone el nombre de la sección; \\today, la fecha como la escribe LaTeX; \\appendix avisa que siguen letras."""
    import datetime
    if "\\nameref" in t:
        titulos = {}
        for m in re.finditer(r"\\(?:chapter|section|subsection|subsubsection|paragraph)\*?\s*(?:\[[^\]]*\])?\s*(?=\{)", t):
            x, j = arg(t, m.end()); k = re.compile(r"\s*\\label\{([^}]*)\}").match(t, j)
            if k: titulos[k[1]] = x
        t = cambia(t, ("nameref", "Nameref"), lambda o, t, j: (lambda x, k: (f"\\hyperref[{x}]{{{titulos.get(x, x)}}}", k))(*arg(t, j)))
    if "\\today" in t:
        h = datetime.date.today(); mes = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split() if lang == "es" else "January February March April May June July August September October November December".split()
        hoy = f"{h.day} de {mes[h.month - 1]} de {h.year}" if lang == "es" else f"{mes[h.month - 1]} {h.day}, {h.year}"; t = re.sub(r"(\\date\s*\{[^{}]*)?\\today(?![A-Za-z])(?:\{\})?", lambda m: m[0] if m[1] else hoy, t)
    t = re.sub(r"\\(begin|end)\{threeparttable\}(?:\[[^\]]*\])?", "", t); t = cambia(t, ("tnote",), lambda o, t, j: (lambda x, k: (f"\\textsuperscript{{{x}}}", k))(*arg(t, j)))
    return entornos(t, "tablenotes", lambda o, x: "".join(f"\n\n\\textsuperscript{{{r or ''}}} {y.strip()}" for r, y in re.findall(r"\\item(?![A-Za-z])\s*(?:\[([^\]]*)\])?((?:(?!\\item(?![A-Za-z]))[\s\S])*)", x)) + "\n\n")


# ------------------------------------------------------------------ fórmulas

def subecuaciones(t):
    """subequations: (1a), (1b)… leer_tex.py numera con estas marcas, que viajan dentro de las fórmulas."""
    def f(o, x):
        k = re.match(r"\s*((?:\\label\s*\{[^}]*\}\s*)*)", x); etqs = ",".join(re.findall(r"\{([^}]*)\}", k[1])); x = x[k.end():]; abre = list(re.finditer(r"\\begin\{(?:equation|align|gather|multline|eqnarray|flalign)\*?\}|\\begin\{alignat\*?\}\{\d+\}", x))
        if not abre: return x
        u = abre[-1].end(); x = x[:u] + "\\bmsubfin{}" + x[u:]; p = abre[0].end(); return x[:p] + f"\\bmsubini{{{etqs}}}" + x[p:]
    return entornos(t, "subequations", f)


def intertexto(t):
    """\\intertext parte la ecuación en dos, con el texto en medio."""
    def f(m):
        if "intertext" not in m[0]: return m[0]
        cab = m[1] + (m[3] or ""); partes = re.split(r"(?:\\\\(?:\[[^\]]*\])?\s*)?\\(?:short)?intertext\s*(?=\{)", m[4]); fuera = [partes[0]]
        for x in partes[1:]: y, j = arg(x, 0); fuera += [y, x[j:]]
        return "".join((f"\\begin{{{m[2]}}}{m[3] or ''}{x}\\end{{{m[2]}}}" if x.strip() else "") if k % 2 == 0 else f"\n{x}\n" for k, x in enumerate(fuera))
    return re.sub(r"(\\begin\{((?:align|gather|alignat|flalign|eqnarray)\*?)\})(\{\d+\})?([\s\S]*?)\\end\{\2\}", f, t)


UNIDAD = {"meter": "m", "metre": "m", "second": "s", "gram": "g", "ampere": "A", "kelvin": "K", "mole": "mol", "candela": "cd", "hertz": "Hz", "newton": "N", "pascal": "Pa", "joule": "J", "watt": "W", "coulomb": "C", "volt": "V",
          "farad": "F", "ohm": "\\Omega", "siemens": "S", "weber": "Wb", "tesla": "T", "henry": "H", "lumen": "lm", "lux": "lx", "becquerel": "Bq", "gray": "Gy", "sievert": "Sv", "katal": "kat", "radian": "rad", "steradian": "sr",
          "degreeCelsius": "{}^{\\circ}C", "celsius": "{}^{\\circ}C", "minute": "min", "hour": "h", "day": "d", "year": "yr", "degree": "{}^{\\circ}", "arcminute": "'", "arcsecond": "''", "hectare": "ha", "litre": "L", "liter": "L", "tonne": "t", "electronvolt": "eV", "eV": "eV",
          "dalton": "Da", "atomicmassunit": "u", "astronomicalunit": "au", "bohr": "a_{0}", "clight": "c_{0}", "electronmass": "m_{e}", "elementarycharge": "e", "hartree": "E_{h}", "planckbar": "\\hbar", "angstrom": "Å", "bar": "bar", "barn": "b",
          "mmHg": "mmHg", "knot": "kn", "bel": "B", "decibel": "dB", "neper": "Np", "percent": "\\%", "parsec": "pc", "lightyear": "ly", "Hz": "Hz", "kWh": "kWh", "amu": "u", "gauss": "G", "erg": "erg", "dyne": "dyn", "calorie": "cal", "bit": "bit", "byte": "B", "atmosphere": "atm", "atm": "atm"}
PREFIJO = {"yocto": "y", "zepto": "z", "atto": "a", "femto": "f", "pico": "p", "nano": "n", "micro": "\\upmu ", "milli": "m", "centi": "c", "deci": "d", "deca": "da", "deka": "da", "hecto": "h", "kilo": "k", "mega": "M", "giga": "G", "tera": "T", "peta": "P", "exa": "E", "zetta": "Z", "yotta": "Y", "kibi": "Ki", "mebi": "Mi", "gibi": "Gi"}
for _p, _us in {"f": "m s g mol A V W J N F H", "p": "m s g mol A V W F H", "n": "m s g mol A V W J F H C T", "u": "m s g mol A V W J F H C T l L Pa N Sv Gy", "m": "m s g mol A V W J F H C T l L Pa N Hz K Sv Gy ohm eV bar rad", "c": "m", "d": "m B",
                "k": "m g mol A V W J Pa N Hz ohm eV C bar", "M": "Pa N Hz ohm eV W J V", "G": "Pa Hz eV W J", "T": "Hz eV W J", "": "m s g mol A V W J F H C T l L Pa N K B"}.items():
    for _u in _us.split(): UNIDAD.setdefault(_p + _u, {"u": "\\upmu "}.get(_p, _p) + {"ohm": "\\Omega", "l": "L"}.get(_u, _u))


def cifra(x, coma=False):
    """«3.2e-5», «1.2 +- 0.1», «12345,6» como los escribe siunitx."""
    x = x.strip(); m = re.fullmatch(r"([^eEdD]*)[eEdD]\s*([-+]?\d+)", x); base, exp = (m[1].strip(), m[2].lstrip("+")) if m else (x, None); base = re.sub(r"\\pm|\+-|±", r"\\pm ", re.sub(r"\s+", "", base))
    def grupo(n):
        e, _, d = n.replace(",", ".").partition("."); e2 = re.sub(r"(?<=\d)(?=(?:\d{3})+$)", r"\\,", e) if len(e) > 4 else e; d2 = re.sub(r"(\d{3})(?=\d)", r"\1\\,", d) if len(d) > 4 else d
        return e2 + (("{,}" if coma else ".") + d2 if d else "")
    y = re.sub(r"\d[\d.,]*\d|\d", lambda q: grupo(q[0]), base)
    return (y + ("\\times " if y not in ("", "-") else "") if y != "1" else "") + f"10^{{{exp}}}" if exp is not None else y


def unidad(x):
    """\\kilo\\meter\\per\\second\\squared → km s⁻²"""
    if "\\" not in x: return "\\mathrm{" + re.sub(r"\^(-?\d+)", r"^{\1}", x.strip().replace("~", "\\,").replace(".", "\\,")) + "}"
    fuera, signo, potencia, pre = [], 1, None, ""
    for m in re.finditer(r"\\([A-Za-z]+)(?:\s*\{([^{}]*)\})?|\^\{?(-?\d+)\}?|([A-Za-z%°/]+)", x):
        o = m[1]
        if m[3] and fuera: fuera[-1][1] = int(m[3]) * (-1 if fuera[-1][1] < 0 else 1); continue
        if m[4]: fuera.append([m[4], signo]); signo = 1; continue
        if o == "per": signo = -1
        elif o in ("squared", "cubed") and fuera: fuera[-1][1] *= 2 if o == "squared" else 3
        elif o == "tothe" and fuera: fuera[-1][1] = (f"{'-' if fuera[-1][1] < 0 else ''}{m[2]}")
        elif o in ("square", "cubic", "raiseto"): potencia = {"square": 2, "cubic": 3}.get(o) or m[2]
        elif o in ("of", "highlight", "cancel"): fuera and fuera[-1].__setitem__(0, fuera[-1][0] + (f"_{{{m[2]}}}" if o == "of" else ""))
        elif o in PREFIJO and not (o in UNIDAD): pre += PREFIJO[o]
        elif o in UNIDAD: fuera.append([pre + UNIDAD[o], f"{'-' if signo < 0 else ''}{potencia}" if potencia else signo]); pre, signo, potencia = "", 1, None
        else: fuera.append([o, signo]); signo = 1
    return "\\mathrm{" + "\\,".join(u + (f"^{{{p}}}" if str(p) != "1" else "") for u, p in fuera) + "}"


def unidades(t, coma=False):
    """Las órdenes de siunitx dentro de una fórmula, que MathJax no conoce."""
    if not re.search(r"\\(?:SI|si|num|qty|unit|ang|SIrange|numrange|qtyrange|numlist|SIlist|qtylist|complexnum|bmunidad)(?![A-Za-z])", t): return t
    junta = lambda n, u: n + ("" if u.startswith(("\\mathrm{{}^{\\circ}}", "\\mathrm{'")) else "\\," if n else "") + u
    def f(o, t, j):
        k0 = j; _, j = opcion(t, j)
        if o == "qty" and (t[j:j + 1] != "{" or t[blanco(t, arg(t, j)[1]):][:1] != "{" or not re.match(r"\s*[-+]?[\d.,]", arg(t, j)[0])): return "\\qty", k0     # la de physics
        if o == "unit" and t[j:j + 1] != "{": return "\\unit", k0
        x, j = arg(t, j)
        if o in ("si", "unit"): return unidad(x), j
        if o in ("num", "complexnum"): return "{" + cifra(x, coma) + "}", j
        if o == "ang": ps = x.split(";"); return "{" + "".join(cifra(p, coma) + s for p, s in zip(ps, ("^{\\circ}", "'", "''")) if p.strip()) + "}", j
        if "list" in o: ns = [cifra(n, coma) for n in x.split(";")]; u, j = arg(t, j) if o != "numlist" else ("", j); return ",\\ ".join(junta(n, unidad(u)) if u else n for n in ns), j
        if "range" in o: b, j = arg(t, j); u, j = arg(t, j) if o != "numrange" else ("", j); return "\\text{–}".join(junta(cifra(n, coma), unidad(u)) if u else cifra(n, coma) for n in (x, b)), j
        _, j = opcion(t, j); u, j = arg(t, j); return "{" + junta(cifra(x, coma), unidad(u)) + "}", j
    return cambia(t, ("SI", "si", "num", "qty", "unit", "ang", "SIrange", "numrange", "qtyrange", "numlist", "SIlist", "qtylist", "complexnum"), f, True)


# órdenes de paquetes comunes que MathJax no trae; si la nota las define, manda la suya
MACROS = {"bm": ["\\boldsymbol{#1}", 1], "slashed": ["{\\rlap{\\kern.12em/}#1}", 1], "vv": ["\\overrightarrow{#1}", 1], "sfrac": ["{}^{#1}\\!/_{#2}", 2],
          "llbracket": "\\mathopen{\\unicode{x27E6}}", "rrbracket": "\\mathclose{\\unicode{x27E7}}", "iddots": "\\mathinner{\\unicode{x22F0}}"}


# ------------------------------------------------------------------ todo junto

def traduce(t: str, lang: str, beamer: bool, avisos: list):
    """Devuelve (el .tex con todo dicho de modo que pandoc lo entienda, los datos de sus algoritmos)."""
    aparte = []
    def guarda(m): aparte.append(m[0]); return f"\x02{len(aparte) - 1}\x03"
    t = INTACTO.sub(guarda, t); t = cuadritos(nuevas(t)); t = recuadros(t); t = subecuaciones(intertexto(t)); t = nombres(t, lang)
    if not beamer: t = portada(t, avisos); t = re.sub(r"\\appendix(?![A-Za-z])", r"\n\n\\begin{bmapendice}\\end{bmapendice}\n\n", t)
    t, hechos = algoritmos(t, lang); t = leyendas(listas(t)); t = tablas(t)
    t = cambia(t, ("textquote", "textcquote"), lambda o, t, j: (lambda x, k: (f"\\enquote{{{x}}}", k))(*arg(t, opcion(t, arg(t, j)[1] if o == "textcquote" else j)[1])))
    t = cambia(t, ("ce", "pu"), lambda o, t, j: (lambda x, k: (f"\\(\\{o}{{{x}}}\\)", k))(*arg(t, j)))
    t = al_margen(t)
    if beamer: pre, sep, resto = t.partition("\\begin{document}"); t = cajas(pre) + sep + resto      # las del cuerpo, con sus pasos, las ve leer_beamer.py
    else: t = cajas(t)
    t = sueltas(t, beamer)
    while "\x02" in t: t = re.sub("\x02(\\d+)\x03", lambda m: aparte[int(m[1])], t)
    return t, hechos
