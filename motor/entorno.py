"""Dónde están las herramientas (todas vienen en el entorno conda «apuntes»)."""
import functools, os, shutil, subprocess, sys
from pathlib import Path

PREFIJO = Path(os.environ.get("CONDA_PREFIX") or sys.prefix)


def busca(nombre):
    donde = [PREFIJO / d for d in (("Library/bin", "Scripts", "bin", "") if os.name == "nt" else ("bin",))]
    return shutil.which(nombre, path=os.pathsep.join(map(str, donde))) or shutil.which(nombre)


DENO = os.environ.get("QUARTO_DENO") or busca("deno")
QUARTO = busca("quarto")
PANDOC = os.environ.get("QUARTO_PANDOC") or busca("pandoc")


@functools.lru_cache
def latex():
    """El pdflatex que sí trae TikZ: suele ser el de Quarto (TinyTeX), no el del sistema."""
    casa, primero = Path.home(), None
    for c in (*sorted((casa / ".TinyTeX/bin").glob("*/pdflatex")), *sorted((casa / "Library/TinyTeX/bin").glob("*/pdflatex")),
              *sorted((Path(os.environ.get("APPDATA") or casa) / "TinyTeX/bin").glob("*/pdflatex.exe")), shutil.which("pdflatex"), "/Library/TeX/texbin/pdflatex"):
        if c and Path(c).exists():
            primero = primero or str(c); k = Path(c).with_name("kpsewhich" + Path(c).suffix)
            if k.exists() and subprocess.run([str(k), "tikz.sty"], capture_output=True, text=True).stdout.strip():
                return str(c)
    return primero
