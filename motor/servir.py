"""Vista local: sirve el sitio en esta computadora y lo actualiza en cuanto guardas tu archivo.

Lo que se ve aquí es exactamente lo que se publica; lo único añadido es la barrita de abajo
(motor/local.js), que nunca se escribe en publico/.
"""
import json, mimetypes, os, queue, secrets, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

import componer, leer, sitio

AQUI = Path(__file__).resolve().parent
mimetypes.add_type("text/javascript", ".js"); mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("font/woff2", ".woff2"); mimetypes.add_type("image/svg+xml", ".svg")


class Vista:
    """El sitio en construcción: lo rehace cuando algo cambia y avisa a las páginas abiertas."""

    def __init__(self, dice=lambda t: print(t, flush=True)):
        self.dice, self.ficha = dice, secrets.token_urlsafe(18)
        self.paginas, self.cerrojo = [], threading.Lock()
        self.notas, self.errores, self.conf = [], [], {}
        self.ocupada = ""                                  # «publicar» o «vivas» mientras dura
        self.leido = {}                                     # cómo estaban tus archivos cuando se empezó a rehacer

    # -- construir
    def rehace(self, primera=False):
        with self.cerrojo:
            antes = self._marcas()
            t = time.time()
            try:
                self.conf = sitio.configuracion(); self.leido = self.vigilados()
                self.notas, self.errores = sitio.construye(self.conf)
            except Exception as e:                          # p. ej. notas.yml a medio escribir
                t = sitio.mal_escrito(e) if "yaml" in type(e).__module__ else f"{type(e).__name__}: {e}"
                self.dice(f"  ✗ {t}"); self.manda("falta", {"dice": t}); return
            cambio = [s for s, m in self._marcas().items() if antes.get(s) != m]
        for e, x in self.errores:
            self.dice(f"  ✗ {e['archivo'].name}: {x}")
        for n in self.notas:
            if n["slug"] in cambio or primera:
                for a in n["avisos"]:
                    self.dice(f"  ! {Path(n['fuente']).name}: {a}")
        if not primera and cambio:
            cuales = [c for c in cambio if c != "portada"] or cambio
            self.dice(f"  ✓ {time.strftime('%H:%M:%S')}  {'todo el sitio' if len(cuales) > 2 else ', '.join(cuales)}  ({time.time() - t:.1f} s)")
        self.manda("cambio", {"paginas": cambio, "errores": [f"{e['archivo'].name}: {x}" for e, x in self.errores]})

    def _marcas(self):
        r = {p.parent.name: p.stat().st_mtime_ns for p in sitio.PUBLICO.glob("*/index.html")}
        i = sitio.PUBLICO / "index.html"
        r["portada"] = i.stat().st_mtime_ns if i.exists() else 0
        return r

    # -- vigilar
    def vigilados(self):
        fs = [sitio.CONF, *(p for p in componer.TEMA.rglob("*") if p.is_file() and p.parent.name != "root")]
        for e in self.conf.get("entradas", []):
            a = e["archivo"]; fs.append(a)
            if a.suffix in (".tex", ".qmd", ".md"):          # sus imágenes, bibliografía y archivos incluidos
                fs += [p for p in a.parent.glob("*") if p.suffix in leer.APOYO | {".png", ".jpg", ".jpeg", ".svg", ".pdf"} and p.stem != a.stem]
        for n in self.notas:
            fs += [Path(p) for p in n["archivos"].values() if str(sitio.OBRA) not in p] + [Path(p) for p in (*n.get("insumos", {}), *n.get("apoyos", []))]
        fs += [p for p in (sitio.OBRA / n["slug"] / "lienzos" for n in self.notas)]
        hay = {str(p): tuple(q.name for q in sitio.notas_en(p)) for p in self.conf.get("carpetas", []) if p.is_dir()}      # notas que llegan o se van
        return {**{str(p): (p.stat().st_mtime_ns, p.stat().st_size) for p in fs if p.exists()}, **hay}

    def _base(self):
        """Contra qué comparar: lo que guardaste mientras se rehacía cuenta como cambio nuevo. Lo demás, como quedó: un .qmd puede volver a escribir sus imágenes."""
        tuyos = {str(sitio.CONF), *map(str, self.conf.get("carpetas", [])), *(str(e["archivo"]) for e in self.conf.get("entradas", [])), *(str(p) for n in self.notas if n["tipo"] == "tex" for p in (*n.get("insumos", {}), *n.get("apoyos", [])))}
        return {k: self.leido.get(k, v) if k in tuyos or k.startswith(str(componer.TEMA)) else v for k, v in self.vigilados().items()}

    def vigila(self):
        antes = self._base()
        while True:
            time.sleep(.15)
            try:
                ahora = self.vigilados()
                if ahora == antes:
                    continue
                while True:                                 # espera a que termine de guardarse
                    time.sleep(.1); otra = self.vigilados()
                    if otra == ahora:
                        break
                    ahora = otra
                self.manda("trabajo", {"dice": "Actualizando…"}); self.rehace(); antes = self._base()
            except OSError:                                 # el editor estaba cambiando el archivo
                continue

    # -- avisar a las páginas
    def manda(self, evento, datos):
        for q in list(self.paginas):
            q.put(f"event: {evento}\ndata: {json.dumps(datos, ensure_ascii=False)}\n\n")

    # -- lo que piden los botones
    def publica(self):
        import publicar
        def avisa(t):
            self.dice(f"  {t}"); self.manda("trabajo", {"dice": t})
        try:
            with self.cerrojo:
                url = publicar.publica(avisa=avisa); publicar.respalda(avisa)
            self.manda("publicada", {"url": url})
        except publicar.Falta as e:
            self.dice(f"  {e}"); self.manda("falta", {"dice": str(e).strip().splitlines()[0]})
        except Exception as e:
            self.dice(f"  ✗ {e}"); self.manda("falta", {"dice": f"No se pudo: {e}"})
        finally:
            self.ocupada = ""

    def aviva(self, slug):
        e = next((e for e in self.conf["entradas"] if e["slug"] == slug), None)
        try:
            n = aviva(e, self.dice) if e else 0
            self.manda("trabajo", {"dice": f"{n} {'gráfica lista' if n == 1 else 'gráficas listas'} para explorar" if n else "No salió ninguna gráfica idéntica a las guardadas", "fin": True})
        except Exception as x:
            self.dice(f"  ✗ {x}"); self.manda("falta", {"dice": f"No se pudo: {x}"})
        finally:
            self.ocupada = ""


def fijas(nota) -> int:
    """Cuántas gráficas de ROOT de la nota son solo imagen y vale la pena intentar volver interactivas."""
    ya = sitio.OBRA / nota["slug"] / "intentadas.json"
    return len(set(nota.get("de_root", [])) & set(nota["huellas"].values()) - nota["lienzos"] - set(json.loads(ya.read_text()) if ya.exists() else []))


def aviva(entrada, dice=print) -> int:
    """Vuelve a ejecutar una copia del cuaderno para guardar sus lienzos de ROOT (motor/lienzos.py)."""
    import lienzos
    obra = sitio.OBRA / entrada["slug"]; destino = obra / "lienzos"; destino.mkdir(parents=True, exist_ok=True)
    dice(f"  Ejecutando una copia de {entrada['archivo'].name}; el original no se toca…")
    t = time.time(); r = lienzos.captura(entrada["archivo"], obra / "captura")
    n = leer.lee(entrada["archivo"], obra); quiere = set(n["huellas"].values()); hechas = 0
    for h, j in r.items():
        if h in quiere:                                     # solo si la imagen salió idéntica
            (destino / f"{h}.json").write_text(j, encoding="utf-8"); hechas += 1
    (obra / "intentadas.json").write_text(json.dumps(sorted(quiere)), encoding="utf-8")       # a las que no salieron no se les insiste
    dice(f"  ✓ {hechas} {'gráfica' if hechas == 1 else 'gráficas'} de ROOT se {'puede' if hechas == 1 else 'pueden'} explorar ({time.time() - t:.0f} s)")
    return hechas


def atiende(vista: Vista):
    class Manejador(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        def responde(self, cuerpo: bytes, tipo="text/plain; charset=utf-8", codigo=200, **mas):
            self.send_response(codigo)
            for k, v in {"Content-Type": tipo, "Content-Length": str(len(cuerpo)), "Cache-Control": "no-store", **mas}.items():
                self.send_header(k.replace("_", "-"), v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(cuerpo)

        def es_local(self):
            """Solo esta computadora, y solo desde la propia página."""
            casa = self.headers.get("Host", "")
            origen = self.headers.get("Origin")
            return casa.split(":")[0] in ("localhost", "127.0.0.1") and (origen is None or urlsplit(origen).netloc == casa)

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            if not self.es_local():
                return self.responde(b"", codigo=403)
            ruta = unquote(urlsplit(self.path).path)
            if ruta == "/_local/eventos":
                return self.eventos()
            if ruta == "/_local/local.js":
                return self.responde((AQUI / "local.js").read_bytes(), "text/javascript; charset=utf-8")
            p = (sitio.PUBLICO / ruta.lstrip("/")).resolve()
            if sitio.PUBLICO.resolve() not in (p, *p.parents) or any(x.startswith(".") for x in p.relative_to(sitio.PUBLICO.resolve()).parts):
                return self.responde(b"", codigo=403)
            if p.is_dir():
                if not ruta.endswith("/"):
                    return self.responde(b"", codigo=301, Location=ruta + "/")
                p = p / "index.html"
            if not p.is_file():
                return self.responde("No está aquí. Vuelve a la portada: /".encode(), codigo=404)
            cuerpo, tipo = p.read_bytes(), mimetypes.guess_type(p.name)[0] or "application/octet-stream"
            if p.suffix == ".html":
                n = next((n for n in vista.notas if n["slug"] == p.parent.name), None)
                datos = {"ficha": vista.ficha, "pagina": n["slug"] if n else "portada", "fijas": fijas(n) if n else 0, "avisos": n["avisos"] if n else []}
                extra = f'<script type="application/json" id="local">{json.dumps(datos).replace("</", "<\\/")}</script><script type="module" src="/_local/local.js"></script></body>'
                cuerpo = cuerpo.replace(b"</body>", extra.encode(), 1); tipo = "text/html; charset=utf-8"
            elif tipo.startswith("text/") or tipo.endswith(("json", "svg+xml")):
                tipo += "; charset=utf-8"
            self.responde(cuerpo, tipo)

        def do_POST(self):
            largo = int(self.headers.get("Content-Length") or 0)
            datos = self.rfile.read(min(largo, 4096))
            if not self.es_local() or not secrets.compare_digest(self.headers.get("X-Ficha", ""), vista.ficha):
                return self.responde(b"", codigo=403)
            ruta = urlsplit(self.path).path
            if vista.ocupada:
                return self.responde("Ya estoy en eso".encode(), codigo=409)
            if ruta == "/_local/publicar":
                vista.ocupada = "publicar"; threading.Thread(target=vista.publica, daemon=True).start()
            elif ruta == "/_local/vivas":
                vista.ocupada = "vivas"; threading.Thread(target=vista.aviva, args=(json.loads(datos or b"{}").get("nota"),), daemon=True).start()
            else:
                return self.responde(b"", codigo=404)
            self.responde(b"ok", codigo=202)

        def eventos(self):
            self.send_response(200)
            for k, v in (("Content-Type", "text/event-stream"), ("Cache-Control", "no-store"), ("Connection", "close")):
                self.send_header(k, v)
            self.end_headers(); self.close_connection = True
            q = queue.Queue(); vista.paginas.append(q)
            try:
                if vista.errores:
                    q.put("event: cambio\ndata: " + json.dumps({"paginas": [], "errores": [f"{e['archivo'].name}: {x}" for e, x in vista.errores]}, ensure_ascii=False) + "\n\n")
                while True:
                    try:
                        t = q.get(timeout=15)
                    except queue.Empty:
                        t = ": sigo aquí\n\n"
                    self.wfile.write(t.encode()); self.wfile.flush()
            except OSError:
                pass
            finally:
                vista.paginas.remove(q)
    return Manejador


def apaga_sola(vista: Vista, servidor, minutos=5):
    """El botón de VS Code no usa terminal que cerrar: la vista se apaga cuando ya nadie tiene abierta la página."""
    t = time.monotonic()
    while time.monotonic() - t < 60 * minutos:
        time.sleep(2)
        if vista.paginas or vista.ocupada:
            t = time.monotonic()
    servidor.shutdown()


class Servidor(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"                   # en Windows, dos programas podrían quedarse con el mismo puerto


def abre_servidor(vista: Vista, puerto: int):
    """El primer puerto libre a partir del pedido; solo visible desde esta computadora."""
    for p in range(puerto, puerto + 30):
        try:
            s = Servidor(("127.0.0.1", p), atiende(vista)); s.daemon_threads = True
            return s, p
        except OSError:
            continue
    raise SystemExit("  No encontré un puerto libre para la vista local.")
