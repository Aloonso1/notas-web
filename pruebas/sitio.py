"""Hace un sitio con una carpeta de notas, como alguien nuevo, y revisa cada página:  python pruebas/sitio.py"""
import os, re, shutil, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NOTA = '''---
title: "Tarea en Quarto"
lang: es
jupyter: python3
---

# Cuenta

La @eq-uno se comprueba abajo.

$$ a^2 + b^2 = c^2 $$ {#eq-uno}

```{python}
print("resultado", 6 * 7)
```
'''
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    c = Path(d).resolve() / "mis apuntes ñ"; c.mkdir()
    for f in ("platica.tex", "difusion.tex", "difusion.bib", "campanas.pdf", "campanas.json"):
        shutil.copy2(RAIZ / "ejemplos" / f, c)
    (c / "tarea 1.qmd").write_text(NOTA, encoding="utf-8")
    import nbformat
    from nbclient import NotebookClient
    v = nbformat.v4; nb = v.new_notebook(cells=[v.new_markdown_cell("# Un cuaderno\n\nCon $x^2$."), v.new_code_cell("print('del cuaderno', 1 + 1)")])
    NotebookClient(nb, kernel_name="python3").execute(); nbformat.write(nb, c / "cuaderno.ipynb")
    p = subprocess.Popen([sys.executable, str(RAIZ / "web.py"), str(c), "--sin-navegador", "--puerto", "4290"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"})
    dijo, url, mal = "", None, []
    while not url and (l := p.stdout.readline()):
        dijo += l; m = re.search(r"http://localhost:\d+/", l); url = m and m[0]
    if not url: raise SystemExit("✗ no arrancó:\n" + dijo)
    pide = lambda r: urllib.request.urlopen(url + r, timeout=20).read()
    try:
        for r, debe in (("", "difusion/"), ("platica/", "campana"), ("difusion/", "Teorema"), ("tarea-1/", "resultado 42"), ("cuaderno/", "del cuaderno 2")):
            h = pide(r).decode(); falta = [] if debe in h else [f"no dice «{debe}»"]
            falta += [f"falta {x}" for x in set(re.findall(r'(?:src|href)="((?:img|root)/[^"]+)"', h)) if not pide(r + x)]
            if "data-mjx-error" in h or "??" in re.sub(r"<script[\s\S]*?</script>", "", h): falta.append("una fórmula o una referencia salió mal")
            print("✓" if not falta else "✗", r or "portada", *falta); mal += falta
        t = c / "tarea 1.qmd"; t.write_text(NOTA.replace("6 * 7", "6 * 8"), encoding="utf-8"); fin = time.time() + 90
        while time.time() < fin and "resultado 48" not in pide("tarea-1/").decode(): time.sleep(.5)
        bien = "resultado 48" in pide("tarea-1/").decode(); print("✓ se actualiza al guardar" if bien else "✗ no se actualizó al guardar"); mal += [] if bien else ["guardar"]
    finally:
        p.kill(); resto = p.stdout.read()
    if mal: print(dijo + resto)
sys.exit(1 if mal else 0)
