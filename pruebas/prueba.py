"""Revisa que el programa siga entendiendo LaTeX y Beamer. Con el entorno «apuntes» activo:

  python pruebas/prueba.py           todo
  python pruebas/prueba.py tabla     solo los casos cuyo nombre diga «tabla»; enseña en qué se convirtieron

En casos.txt, cada caso lleva palabras inventadas con «zz»: si alguna no llega a la página, o llega LaTeX sin
convertir, el caso falla. Lo que lleva «xx» no debe salir. Todos se prueban como nota y como lámina de Beamer.
"""
import re, sys, tempfile, unicodedata
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.dont_write_bytecode = True; sys.path.insert(0, str(AQUI.parent / "motor"))

from bs4 import BeautifulSoup                               # noqa: E402

import leer, servir, sitio, tikz                            # noqa: E402

tikz.instala = lambda *_: False                             # una prueba no le agrega paquetes a tu LaTeX

CASOS = [x.split("\n", 1) for x in re.split(r"(?m)^=== ", (AQUI / "casos.txt").read_text(encoding="utf-8"))[1:]]
PREAMBULO = (AQUI / "preambulo.tex").read_text(encoding="utf-8")
llano = lambda t: "".join(c for c in unicodedata.normalize("NFD", t) if not unicodedata.combining(c)).lower()


def lee(tmp: Path, nombre: str, tex: str) -> dict:
    (tmp / f"{nombre}.tex").write_text(tex, encoding="utf-8"); obra = tmp / f"{nombre}-obra"; obra.mkdir(exist_ok=True)
    return leer.lee(tmp / f"{nombre}.tex", obra)


def casos(tmp, modo, solo):
    """Todos los casos en un solo documento, cada uno entre dos marcas."""
    cuales = [c for c in CASOS if not solo or solo.lower() in c[0].lower()]
    uno = (lambda i, x: f"INICIO{i}.\n\n{x}\n\nFINAL{i}.") if modo == "nota" else (lambda i, x: f"\\begin{{frame}}[fragile]{{Caso}}\nINICIO{i}.\n\n{x}\n\nFINAL{i}.\n\\end{{frame}}")
    tex = f"\\documentclass{{{'article' if modo == 'nota' else 'beamer'}}}\n{PREAMBULO}\\begin{{document}}\n\\section{{Cosas}}\n" + "\n\n".join(uno(i, x.strip()) for i, (_, x) in enumerate(cuales)) + "\n\\end{document}\n"
    cuerpo = lee(tmp, modo, tex)["cuerpo"]; mal = 0
    pies = llano(" ".join(x.get_text(" ") for x in BeautifulSoup(cuerpo, "html.parser").select(".pie-notas, .al-pie, [id^=fn]:not([id^=fnref])")))      # una nota al pie no queda entre las marcas
    for i, (nombre, x) in enumerate(cuales):
        m = re.search(rf"INICIO{i}\.(.*?)FINAL{i}\.", cuerpo, re.S); trozo = m[1] if m else ""
        sin = BeautifulSoup(re.sub(r"<mjx-container[\s\S]*?</mjx-container>|<math[\s\S]*?</math>", lambda f: " merror " if "merror" in f[0] else "", trozo), "html.parser")
        todo = llano(BeautifulSoup(trozo, "html.parser").get_text(" ")) + llano(trozo) + pies
        for c in sin.select("pre, code"): c.decompose()     # el código sí puede traer LaTeX
        fallas = [f"falta {w}" for w in re.findall(r"[a-z]*zz[a-z]*", llano(x)) if w not in todo] + [f"sobra {w}" for w in re.findall(r"[a-z]{4,}xx\b", llano(x)) if w in todo]
        fallas += [f"sin convertir: {w}" for w in re.findall(r"merror|\\[A-Za-z]+\{?", sin.get_text(" "))]
        mal += bool(fallas)
        if fallas or solo: print(f"  {'✗' if fallas else '✓'} {nombre} ({modo})" + (f": {'; '.join(fallas[:4])}" if fallas else ""))
        if solo: print(re.sub(r"<mjx-container[\s\S]*?</mjx-container>", "⟦fórmula⟧", trozo).strip()[:1800], "\n")
    print(f"{'✓' if not mal else '✗'} {len(cuales) - mal} de {len(cuales)} casos, como {'nota' if modo == 'nota' else 'lámina de Beamer'}"); return mal


def numeros(tmp):
    """Teoremas, ecuaciones y tablas con el número que les pone LaTeX."""
    cuerpo = lee(tmp, "numeros", (AQUI / "numeros.tex").read_text(encoding="utf-8"))["cuerpo"]
    hay = ["".join(x).strip() for x in re.findall(r'<header><b>([^<]*)</b>|class="etq">([^<]*)<|<span class="ec-num">([^<]*)|class="ref"[^>]*>([^<]*)', cuerpo)]
    debe = ("Teorema 1.1.1, Lema 1.1.2, Corolario 1.1.2.1, Corolario 1.1.2.2, Definición 1, Observación, Ejemplo 1.1, (1.1), Cuadro 1.1, Teorema 1.2.1, Definición 2, "
            "Ejemplo 1.2, Teorema 2.1.1, 1.1.1, Teorema 1.2.1, Ejemplo 2.1, Cuadro 2.1, Teorema A.1.1, (A.1)").split(", ")
    print("✓ la numeración, como la de LaTeX" if hay == debe else f"✗ la numeración: {[x for x in zip(hay, debe) if x[0] != x[1]] or (len(hay), len(debe))}"); return hay != debe


def guardado(tmp):
    """Lo que guardas mientras la página se actualiza no se pierde."""
    nota = tmp / "viva.tex"; pon = lambda t: nota.write_text(f"\\documentclass{{article}}\\begin{{document}}{t}\\end{{document}}", encoding="utf-8")
    sitio.CONF, sitio.OBRA, sitio.PUBLICO = tmp / "notas.yml", tmp / "sitio-obra", tmp / "sitio"; sitio.CONF.write_text(f"notas:\n  - '{nota}'\n", encoding="utf-8")
    pon("Uno."); v = servir.Vista(dice=lambda t: None); v.rehace(primera=True); quieta = v._base() == v.vigilados(); construye = sitio.construye
    def y_guardas_otra_vez(*a):
        r = construye(*a); pon("Uno, dos y tres."); return r
    pon("Uno y dos."); sitio.construye = y_guardas_otra_vez; v.rehace(); sitio.construye = construye
    bien = quieta and v._base() != v.vigilados()
    print("✓ lo que guardas a media actualización también llega" if bien else "✗ se pierde lo que guardas a media actualización"); return not bien


if __name__ == "__main__":
    solo = " ".join(sys.argv[1:])
    with tempfile.TemporaryDirectory() as d:
        mal = casos(Path(d), "nota", solo) + casos(Path(d), "beamer", solo)
        if not solo: mal += numeros(Path(d)) + guardado(Path(d))
    sys.exit(1 if mal else 0)
