"""Gráficas de ROOT que se pueden explorar en la página.

Un cuaderno guarda sus figuras como PNG. Para que en la web se puedan acercar y leer punto por
punto hace falta además el lienzo (TCanvas) en JSON, que dibuja JSROOT. Para conseguirlo se vuelve
a ejecutar una COPIA del cuaderno con un gancho en TCanvas.SaveAs («web vivas»), y solo se acepta
un lienzo si la imagen que produce es idéntica a la que ya estaba en el cuaderno; si no (por
ejemplo, por una semilla sin fijar), la figura se queda fija.

Cuando ROOT muestra el lienzo por su cuenta (c.Draw()), el cuaderno ya trae un JSON, pero si un
panel tiene más de 100 trazos (velas, líneas…) ROOT los deja fuera sin avisar. Por eso solo se usa
cuando no hay ninguna imagen con qué compararlo: entonces es lo mismo que se ve en el cuaderno.
"""
import base64, hashlib, io, json, re, shutil, sys, zlib
from pathlib import Path

GANCHO = r'''
def _de_cero():
    """Quarto reutiliza el kernel mientras editas: cada vez se empieza como si fuera nuevo, sin volver a cargar ROOT."""
    try: ip = get_ipython()
    except NameError: return
    ojs = ip.user_ns.get("ojs_define"); ip.reset(new_session=False)
    if ojs: ip.user_ns["ojs_define"] = ojs
_de_cero()

def _gancho_lienzos(destino):
    import os, ROOT
    ya = getattr(ROOT.TCanvas, "_apunte", None)
    if ya is not None:                                        # segunda vuelta: solo se limpia lo que dejó la anterior
        for c in list(ROOT.gROOT.GetListOfCanvases()): c.Close()
        for f in list(ROOT.gROOT.GetListOfFiles()): f.Close()
        ROOT.gROOT.cd(); ROOT.gROOT.GetList().Clear()
        ya["estilo"].Copy(ROOT.gStyle); ROOT.gRandom.SetSeed(4357); ya.update(cuenta=0, destino=destino, vistas=set())
        return
    ya = ROOT.TCanvas._apunte = {"cuenta": 0, "destino": destino, "vistas": set(), "estilo": ROOT.gStyle.Clone("deFabrica")}
    ROOT.gROOT.SetBatch(True); ROOT.gErrorIgnoreLevel = ROOT.kWarning       # sin «Info in <TCanvas::Print>…»
    if hasattr(ROOT, "enableJSVis"): ROOT.enableJSVis(False)      # lo que se ve con c.Draw() sale como imagen, y pasa por SaveAs
    # Con más de 100 trazos en un panel, ROOT los funde en uno y al exportar se pierden (velas,
    # líneas…). Declarándolos así viajan uno por uno.
    for clase in ("TLine", "TBox", "TMarker", "TArrow", "TEllipse", "TPolyLine", "TPolyMarker", "TText"):
        ROOT.TWebCanvas.AddCustomClass(clase, True)
    for nombre in ("SaveAs", "Print"):
        original = getattr(ROOT.TCanvas, nombre)
        def guarda(self, *a, _o=original):
            r = _o(self, *a)
            try:
                ruta = str(a[0]) if a else self.GetName() + ".png"
                if ruta.lower().endswith(".png") and os.path.exists(ruta):
                    ya["cuenta"] += 1
                    base = os.path.join(ya["destino"], f"{ya['cuenta']:04d}")
                    with open(ruta, "rb") as f, open(base + ".png", "wb") as g: g.write(f.read())
                    with open(base + ".json", "w") as g:
                        g.write(str(ROOT.TWebCanvas.CreateCanvasJSON(self, 23, True)))
            except Exception as e:
                print("lienzo no capturado:", e)
            return r
        setattr(ROOT.TCanvas, nombre, guarda)
    try: ip = get_ipython()
    except NameError: return
    formato = ip.display_formatter.format                     # c.Draw() y además Image(…) en la misma celda: una sola vez
    def una_vez(obj, *a, **k):
        datos, mas = formato(obj, *a, **k); png = datos.get("image/png")
        if png is not None:
            if hash(png) in ya["vistas"]: return {}, {}
            ya["vistas"].add(hash(png))
        return datos, mas
    ip.display_formatter.format = una_vez
    ip.events.register("pre_run_cell", lambda *a: ya["vistas"].clear())
try:
    _gancho_lienzos(%r)
except ImportError:
    pass
'''


def huella(png: bytes) -> str:
    """Huella de los píxeles (no del archivo: los metadatos no cuentan)."""
    from PIL import Image
    im = Image.open(io.BytesIO(png)).convert("RGB")
    return hashlib.sha1(repr(im.size).encode() + im.tobytes()).hexdigest()[:16]


def descomprime(html: str):
    """JSON del lienzo dentro de la salida HTML de ROOT (Core.unzipJSON(n, 'base64'))."""
    m = re.search(r"unzipJSON\(\d+,\s*'([A-Za-z0-9+/=]+)'\)", html)
    if not m:
        return None
    b, fuera, i = base64.b64decode(m[1]), b"", 0
    while i + 9 <= len(b):                      # bloques: "ZL" + método + 3 bytes + 3 bytes
        n = int.from_bytes(b[i + 3:i + 6], "little")
        fuera += zlib.decompress(b[i + 9:i + 9 + n])
        i += 9 + n
    return fuera.decode()


def vacio(j: str) -> bool:
    """Un lienzo sin nada dibujado (ROOT a veces deja uno al crear el TCanvas)."""
    ps = json.loads(j).get("fPrimitives") or []
    ps = ps if isinstance(ps, list) else ps.get("arr", [])
    return not any((p.get("fSnapshot") or p).get("_typename") not in ("TWebPainting", "TStyle", "TFrame", None)
                   or p.get("_typename") == "TPadWebSnapshot" for p in ps)


def usa_root(nb) -> bool:
    return any(c.cell_type == "code" and re.search(r"^\s*(import ROOT|from ROOT)|%jsroot|%%cpp", c.source, re.M)
               for c in nb.cells)


def captura(cuaderno: Path, destino: Path, limite=1200) -> dict:
    """Ejecuta una copia del cuaderno y devuelve {huella del PNG: json}."""
    import nbformat
    from nbclient import NotebookClient
    destino.mkdir(parents=True, exist_ok=True)
    nb = nbformat.read(cuaderno, 4)
    nb.cells.insert(0, nbformat.v4.new_code_cell(GANCHO % str(destino)))
    copia = destino / "carpeta"
    copia_carpeta(cuaderno.parent, copia)
    NotebookClient(nb, timeout=limite, kernel_name="python3", allow_errors=True,
                   resources={"metadata": {"path": str(copia)}}).execute()
    return {huella(p.read_bytes()): p.with_suffix(".json").read_text()
            for p in sorted(destino.glob("*.png")) if p.with_suffix(".json").exists()}


def copia_carpeta(origen: Path, destino: Path, grande=200_000_000):
    """Copia para ejecutar sin tocar los archivos del usuario. Lo enorme no se copia: se avisa."""
    destino.mkdir(parents=True, exist_ok=True)
    for p in origen.iterdir():
        if p.name.startswith(".") or p.is_symlink() or p.suffix in (".ipynb", ".pdf", ".html", ".zip", ".mp4") or p.name.endswith("_files"):
            continue
        q = destino / p.name
        if p.is_dir():
            copia_carpeta(p, q, grande)
        elif p.stat().st_size > grande:
            print(f"  (no copié {p.name}: pesa {p.stat().st_size / 1e6:.0f} MB)")
        elif not q.exists() or q.stat().st_mtime < p.stat().st_mtime:
            shutil.copy2(p, q)


if __name__ == "__main__":                      # python lienzos.py cuaderno.ipynb destino/
    r = captura(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
    print(json.dumps(sorted(r)))
