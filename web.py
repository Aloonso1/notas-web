"""web: convierte tus notas (.ipynb, .qmd, .tex) en páginas y las publica.

  web nota.ipynb      la abre como página web y la actualiza cada vez que guardas
                      (también .qmd y .tex; las presentaciones de Beamer salen como láminas)
  web carpeta         hace un sitio con todas las notas de esa carpeta, aparte de los demás
  web                 abre el sitio de la carpeta donde estás
  publicar            lo pone en internet (también con el botón «Publicar» de la página)
  publicar nota       antes la agrega al sitio, si no estaba

  web vivas nota      vuelve interactivas sus gráficas de ROOT (ejecuta una copia del cuaderno)
  web quitar nota     la saca del sitio; tu archivo no se toca
  web construir       solo genera las páginas
  web limpiar         quita lo que sobra de versiones anteriores
"""
import argparse, os, re, subprocess, sys, threading, time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "motor"))
sys.dont_write_bytecode = True
if sys.version_info < (3, 12):
    raise SystemExit("  Necesita Python 3.12 o más nuevo. Corre ./instalar en la carpeta de este programa.")

import leer, sitio                                          # noqa: E402

VERBOS = ("construir", "publicar", "vivas", "quitar", "limpiar", "ayuda")


def fuera(texto):
    raise SystemExit(f"  {texto}")


def situa(p=None):
    """Elige el sitio: el de la carpeta de la nota, el de donde estás, o el de las notas sueltas (la carpeta del programa)."""
    casa = p if p and p.is_dir() else p.parent if p else Path.cwd()
    sitio.usa(sitio.proyecto(casa) or sitio.proyecto(Path.cwd()) or RAIZ)


def funda(p: Path):
    """Una carpeta sin sitio estrena el suyo: se le pone un notas.yml con todo lo que hay en ella."""
    nombre = p.name.replace("-", " ").replace("_", " ").strip()
    (p / "notas.yml").write_text(f'titulo: "{nombre[:1].upper() + nombre[1:]}"\nautor:\nlema:\n\nnotas:\n  - .      # todo lo que pongas en esta carpeta\n', encoding="utf-8")
    sitio.usa(p); print(f"  Nuevo sitio en {p}. Su título y tu nombre se cambian en {p.name}/notas.yml")


def ofrece():
    """Sin decir cuál: si esta carpeta tiene notas pero no sitio, pregunta si se hace uno."""
    aqui = Path.cwd()
    if sitio.proyecto(aqui) or aqui == Path.home() or RAIZ in (aqui, *aqui.parents) or not sys.stdin.isatty():
        return
    n = len(sitio.notas_en(aqui))
    if n and input(f"  ¿Hago un sitio con {'la nota' if n == 1 else f'las {n} notas'} de esta carpeta? [S/n] ").strip().lower() in ("", "s", "si", "sí", "y"):
        funda(aqui)


def encuentra(texto: str) -> Path:
    """El archivo que pidió: por ruta, sin extensión, o por el nombre de una nota que ya está."""
    p = Path(os.path.expanduser(texto))
    for q in [p, *(p.with_name(p.name + t) for t in leer.TIPOS)]:
        if q.is_file() and q.suffix in leer.TIPOS or q.is_dir():
            return q.resolve()
    if p.exists():
        fuera(f"No sé convertir {p.name}. Sirven: {', '.join(leer.TIPOS)}")
    for e in sitio.configuracion()["entradas"]:
        if texto in (e["archivo"].name, e["archivo"].stem, e["slug"]):
            return e["archivo"]
    fuera(f"No encuentro «{texto}» en esta carpeta ({Path.cwd()}).")


def en_yml(p: Path) -> str:
    """La ruta como conviene escribirla en notas.yml: corta y que sirva en la otra computadora."""
    casa = Path.home()
    if sitio.BASE.parent in p.parents:
        return Path(os.path.relpath(p, sitio.BASE)).as_posix()
    return f"~/{p.relative_to(casa).as_posix()}" if casa in p.parents else p.as_posix()


def agrega(p: Path) -> bool:
    """Añade la nota a notas.yml sin tocar lo demás (ni tus comentarios). Una carpeta sin sitio estrena el suyo."""
    situa(p)
    if p.is_dir() and not sitio.proyecto(p):
        if not sitio.notas_en(p):
            fuera(f"En {p.name} no hay notas. Sirven: {', '.join(leer.TIPOS)}")
        funda(p); return False
    if any(e["archivo"].resolve() == p or p in e["archivo"].resolve().parents for e in sitio.configuracion()["entradas"]):
        return False
    texto = sitio.CONF.read_text(encoding="utf-8") if sitio.CONF.exists() else "titulo: Apuntes\n\nnotas:\n"
    ruta = en_yml(p); ruta = f'"{ruta}"' if re.search(r"[:#'\"{}\[\],&*?|<>=!%@`]|^\s|\s$", ruta) else ruta
    lineas = texto.rstrip("\n").split("\n")
    i = next((k for k, l in enumerate(lineas) if re.match(r"notas:\s*(\[\s*\])?\s*(#.*)?$", l)), None)
    if i is None:
        lineas += ["", "notas:"]; i = len(lineas) - 1
    lineas[i] = re.sub(r"\[\s*\]", "", lineas[i]).rstrip()
    fin = i + 1
    while fin < len(lineas) and (not lineas[fin].strip() or lineas[fin][0] in " \t-#"):
        fin += 1
    while fin > i + 1 and not lineas[fin - 1].strip():
        fin -= 1
    sangria = next((re.match(r"\s*", l)[0] for l in lineas[i + 1:fin] if l.lstrip().startswith("- ")), "  ")
    lineas.insert(fin, f"{sangria}- {ruta}")
    sitio.CONF.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return True


def quita(p: Path):
    situa(p)
    lineas = sitio.CONF.read_text(encoding="utf-8").split("\n"); n = len(lineas)
    for i, l in enumerate(lineas):
        m = re.match(r"(\s*)- (?:archivo:\s*)?[\"']?([^\"'#]+?)[\"']?\s*(#.*)?$", l)
        if m:
            q = Path(os.path.expanduser(m[2])); q = q if q.is_absolute() else sitio.BASE / q
            if Path(os.path.normpath(q)) == p or q.resolve() == p.resolve():
                j = i + 1
                while j < n and lineas[j].strip() and len(re.match(r"\s*", lineas[j])[0]) > len(m[1]):
                    j += 1
                sitio.CONF.write_text("\n".join(lineas[:i] + lineas[j:]), encoding="utf-8")
                return print(f"  {p.name} ya no está en el sitio. Tu archivo sigue igual. Si ya estaba en internet, se quita cuando vuelvas a publicar.")
    if any(e["archivo"].resolve() == p.resolve() for e in sitio.configuracion()["entradas"]):
        fuera(f"{p.name} está en el sitio porque vive en {p.parent}. Para sacarla, muévela a otra carpeta.")
    fuera(f"{p.name} no está en notas.yml.")


def navega(url):
    """Abre tu navegador sin que sus mensajes internos se mezclen con los de esta terminal."""
    nada = subprocess.DEVNULL
    subprocess.Popen([sys.executable, "-m", "webbrowser", url], stdin=nada, stdout=nada, stderr=nada, start_new_session=True)


def mira(destino, opciones):
    import servir
    nueva = agrega(destino) if destino else False
    v = servir.Vista()
    print("\n  Preparando las páginas…", flush=True)
    v.rehace(primera=True)
    slug = ""
    if destino:
        e = next((e for e in v.conf["entradas"] if e["archivo"].resolve() == destino or destino in e["archivo"].resolve().parents), None)
        slug = e["slug"] + "/" if e and destino.is_file() else ""
        if e and any(x["slug"] == e["slug"] for x, _ in v.errores) and not (sitio.PUBLICO / e["slug"] / "index.html").exists():
            slug = ""                                       # su error ya se imprimió; se muestra la portada
    s, puerto = servir.abre_servidor(v, opciones.puerto)
    url = f"http://localhost:{puerto}/{slug}"
    print(f"\n  {url}\n")
    if nueva:
        print(f"  Agregué {destino.name} a tu sitio (notas.yml).")
    if not v.conf.get("entradas"):
        print("  Tu sitio todavía no tiene notas. Agrega la primera: web tu_archivo.tex")
    print("  Guarda tu archivo y la página se actualiza sola.\n  Para ponerla en internet: el botón «Publicar» de la página, o la orden publicar en otra terminal.\n  Para cerrar: Ctrl+C\n", flush=True)
    for n in v.notas:
        k = servir.fijas(n)
        if k and destino and n["slug"] + "/" == slug:
            print(f"  {k} {'gráfica de ROOT se ve' if k == 1 else 'gráficas de ROOT se ven'} como imagen. Para poder explorarla{'' if k == 1 else 's'}: web vivas {Path(n['fuente']).name}\n", flush=True)
    threading.Thread(target=v.vigila, daemon=True).start()
    if opciones.apaga_sola:                                 # así la corre el botón de VS Code (vscode/)
        threading.Thread(target=servir.apaga_sola, args=(v, s), daemon=True).start()
    if not opciones.sin_navegador:
        threading.Timer(.3, navega, (url,)).start()
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        print("\n  Vista cerrada.")


def construye():
    t = time.time()
    notas, errores = sitio.construye(avisa=lambda e, n, x: print(f"  {'✗' if x else '✓'} {e['archivo'].name}" + (f": {x}" if x else "")
                                                                 + "".join(f"\n      ! {a}" for a in (n or {}).get("avisos", []))))
    print(f"  {len(notas)} {'nota' if len(notas) == 1 else 'notas'} ({time.time() - t:.1f} s)")
    return errores


def publica(o):
    import publicar
    if not sitio.configuracion()["entradas"]:
        fuera("Tu sitio todavía no tiene notas. Agrega la primera y publícala: publicar tu_archivo.tex")
    d = publicar.datos()
    render = publicar.en_render(d) or o.render and not d.get("servicio")
    f = publicar.conecta(render=render)
    if f:
        fuera(f)
    nombre, primera = None, not d.get("servicio")
    if primera:
        login = publicar._corre("gh", "api", "user", "--jq", ".login").stdout.strip()
        sugerido = leer.slug(sitio.configuracion()["titulo"] + (f" {login}" if render else ""))
        nombre = d["nombre"] if d.get("repo") else leer.slug(
            o.nombre or ("" if o.si else input(f"\n  Es la primera vez. ¿Cómo se va a llamar tu sitio? [{sugerido}] ")) or sugerido)
        print("\n  Se va a crear:\n" + ("" if d.get("repo") else f"    un repositorio público en GitHub   github.com/{login}/{nombre}\n")
              + (f"    un sitio público en Render         https://{nombre}.onrender.com\n"
                 "    (si ese nombre ya está tomado, Render le agrega unas letras)\n" if render else
                 f"    una página pública                 https://{login.lower()}.github.io/{nombre}/\n"))
        print("  Con estas notas, sus imágenes y sus PDF:")
        for e in sitio.configuracion()["entradas"]:
            print(f"    {e['archivo'].name}")
        if not o.si and input("\n  ¿Lo publico? [s/N] ").strip().lower() not in ("s", "si", "sí", "y"):
            fuera("No publiqué nada.")
    respalda = not o.si and sys.stdin.isatty() and publicar.se_puede_respaldar()
    if respalda:
        respalda = input("\n  ¿Guardo también tus originales (cuadernos, .qmd y .tex) en un repositorio privado, que solo ves tú? [S/n] ").strip().lower() in ("", "s", "si", "sí", "y")
    t = time.time()
    try:
        url = publicar.publica(nombre, o.mensaje, avisa=lambda x: print(f"  {x}", flush=True), primera=primera, render=render)
    except publicar.Falta as e:
        fuera(str(e))
    except RuntimeError as e:
        fuera(f"✗ {e}")
    try:
        if respalda:
            publicar.estrena_respaldo(publicar._corre("gh", "api", "user", "--jq", ".login").stdout.strip())
        elif respalda is False and not o.si and sys.stdin.isatty() and publicar.se_puede_respaldar():
            publicar._guarda(respaldo="")                   # dijo que no: no se le vuelve a preguntar
    except RuntimeError as e:
        print(f"  No pude crear el respaldo: {e}")
    publicar.respalda(lambda x: print(f"  {x}", flush=True))
    print(f"\n  En línea: {url}   ({time.time() - t:.0f} s)\n")
    if primera and not o.sin_navegador:
        navega(url)


def limpia():
    s = sitio.sobrantes()
    if not s:
        return print("  Ya está limpio.")
    print(f"  Sobran {len(s)} archivos ({sum(p.stat().st_size for p in s) / 1e6:.1f} MB) de versiones anteriores:")
    for p in s[:12]:
        print(f"    {p.relative_to(sitio.PUBLICO)}")
    if len(s) > 12:
        print(f"    … y {len(s) - 12} más")
    if input("  ¿Los quito? [s/N] ").strip().lower() in ("s", "si", "sí"):
        for p in s:
            p.unlink()
        print("  Listo.")


def main():
    a = argparse.ArgumentParser(prog="web", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, add_help=False)
    a.add_argument("que", nargs="*"); a.add_argument("-h", "--help", "--ayuda", action="store_true", dest="ayuda")
    a.add_argument("--puerto", type=int, default=4200); a.add_argument("--sin-navegador", action="store_true"); a.add_argument("--apaga-sola", action="store_true")
    a.add_argument("--nombre"); a.add_argument("--mensaje"); a.add_argument("--si", action="store_true"); a.add_argument("--render", action="store_true")
    o = a.parse_args(); que = o.que
    # «publicar» es también una orden: vale aunque en esta carpeta haya algo que se llame así
    verbo = que[0] if que and que[0] in VERBOS and (que[0] == "publicar" or not Path(que[0]).exists()) else None
    if o.ayuda or verbo == "ayuda":
        return print(__doc__)
    situa()
    if not que or que == ["publicar"]:
        ofrece()
    if verbo == "construir":
        return sys.exit(1 if construye() else 0)
    if verbo == "publicar":
        for p in [encuentra(q) for q in que[1:]]:
            if agrega(p):
                print(f"  Agregué {p.name} a tu sitio (notas.yml).")
        return publica(o)
    if verbo == "limpiar":
        return limpia()
    if verbo == "quitar":
        return quita(encuentra(" ".join(que[1:]))) if que[1:] else fuera("¿Cuál? Por ejemplo: web quitar tarea.ipynb")
    if verbo == "vivas":
        import servir
        es = sitio.configuracion()["entradas"]
        if que[1:]:
            p = encuentra(que[1]); agrega(p)
            es = [e for e in sitio.configuracion()["entradas"] if e["archivo"].resolve() == p.resolve()]
        for e in es:
            if e["archivo"].suffix == ".ipynb":
                servir.aviva(e)
        return construye() and None
    if len(que) > 1:                                        # varias notas de una vez
        for q in que:
            agrega(encuentra(q))
        return mira(None, o)
    mira(encuentra(que[0]) if que else None, o)


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print()
    except leer.NotaError as e:
        fuera(str(e))
    except Exception as e:
        if "yaml" not in type(e).__module__:
            raise
        fuera(sitio.mal_escrito(e))
