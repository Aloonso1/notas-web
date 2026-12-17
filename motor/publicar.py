"""Publicar: pone en internet lo que ves en la vista local.

GitHub guarda las páginas ya hechas y las sirve con GitHub Pages; con --render, las sirve Render.
Solo sube la carpeta publico/: ni tus cuadernos, ni tus .tex, ni este programa. Las contraseñas no
pasan por aquí; cada servicio guarda su sesión (gh auth login, render login).
"""
import hashlib, json, os, re, shutil, subprocess, sys, time, urllib.request
from pathlib import Path

import leer, sitio

CREDENCIAL = ("-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential")


class Falta(Exception):
    """Falta un paso que solo puede dar la persona; el mensaje dice cuál."""


def _corre(*orden, cwd=None, entrada=None, limite=300, revisa=True):
    orden = (shutil.which(str(orden[0])) or orden[0], *orden[1:])      # en Windows, la orden puede ser un .cmd
    r = subprocess.run([str(x) for x in orden], cwd=cwd, input=entrada, capture_output=True, text=True, timeout=limite,
                       env={**os.environ, "RENDER_CLI_DISABLE_ANALYTICS": "1", "GIT_TERMINAL_PROMPT": "0", "NO_COLOR": "1", "GH_PROMPT_DISABLED": "1"})
    if revisa and r.returncode:
        raise RuntimeError(f"{Path(orden[0]).stem} {orden[1]}: " + ((r.stderr or r.stdout).strip().splitlines() or ["sin detalle"])[-1][:300])
    return r


def git(*a, **k):
    return _corre("git", *a, cwd=sitio.PUBLICO, **k).stdout.strip()


def datos() -> dict:
    return json.loads(sitio.DATOS.read_text(encoding="utf-8")) if sitio.DATOS.exists() else {}


def _guarda(**nuevo):
    d = {**datos(), **nuevo}
    sitio.DATOS.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return d


def en_render(d=None) -> bool:
    """¿Este sitio lo sirve Render? Los demás, GitHub Pages."""
    d = datos() if d is None else d
    return d.get("donde") == "render" or str(d.get("servicio", "")).startswith("srv-")


def falta(render=False):
    """Lo primero que falte por conectar: (qué es, orden que lo arregla o None). None si está todo."""
    instala = lambda que, sitio: f"Falta el programa de {que}. Instálalo: " + (f"brew install {sitio[0]}" if sys.platform == "darwin" else sitio[1])
    if not shutil.which("gh"):
        return "Falta el programa de GitHub. Corre ./instalar en la carpeta de este programa: lo agrega.", None
    if _corre("gh", "auth", "status", revisa=False).returncode:
        return "Falta conectar GitHub.", ("gh", "auth", "login", "--web", "--hostname", "github.com", "--git-protocol", "https")
    if not render:
        return None
    if not shutil.which("render"):
        return instala("Render", ("render", "https://render.com/docs/cli")), None
    r = _corre("render", "workspace", "current", "-o", "json", "--confirm", revisa=False)
    if not r.returncode:
        return None
    t = r.stderr + r.stdout
    if re.search(r"dial tcp|no such host|i/o timeout|connection refused|unreachable", t):
        return "No hay conexión con Render. Revisa tu internet.", None
    if "no workspace" in t:
        return "Falta elegir tu espacio de Render.", ("render", "workspace", "set")
    return "Falta conectar Render.", ("render", "login")


def conecta(dice=print, render=False) -> str:
    """Desde la terminal, conecta lo que falte: cada servicio abre su propia página. Devuelve lo que no se pudo, o «»."""
    antes = None
    while True:
        f = falta(render)
        if not f:
            return ""
        que, orden = f
        if not orden or not sys.stdin.isatty():
            return que + (f" Corre: {' '.join(orden[:3])}" if orden else "")
        if orden == antes:
            return f"{que} Lo intenté y sigue igual. Para ver por qué, corre: {' '.join(orden[:3])}"
        antes = orden
        if orden == ("render", "workspace", "set"):
            r = _corre("render", "workspaces", "-o", "json", "--confirm", revisa=False)
            ids = sorted(set(re.findall(r'"id":\s*"((?:tea|usr|own)-[\w-]+)"', r.stdout)))
            if len(ids) == 1:                               # solo hay uno: no hay nada que preguntar
                _corre(*orden, ids[0], "-o", "json", "--confirm", revisa=False); continue
            dice("\n  ¿En cuál de tus espacios de Render lo pongo?\n")
        else:
            dice(f"\n  {que} Se abre tu navegador: autoriza ahí y regresa a esta terminal. Solo se hace una vez.\n")
        if subprocess.call(orden, env={**os.environ, "RENDER_CLI_DISABLE_ANALYTICS": "1"}):
            return f"{que} No se completó. Cuando quieras, vuelve a escribir: publicar"


def _dentro(x):
    """Todos los objetos de una respuesta JSON, estén donde estén."""
    if isinstance(x, dict):
        yield x
        x = list(x.values())
    for y in x if isinstance(x, list) else []:
        yield from _dentro(y)


def _sitio_en_render(texto, repo=None):
    """(id, dirección) del sitio que venga en una respuesta de Render; con `repo`, el que use ese repositorio."""
    try:
        r = json.loads(texto)
    except ValueError:
        m = None if repo else re.search(r"srv-[a-z0-9]+", texto)
        return (m[0], (re.search(r"https://[\w.-]+\.onrender\.com", texto) or [""])[0]) if m else (None, "")
    for s in _dentro(r):
        if str(s.get("id", "")).startswith("srv-") and (not repo or str(s.get("repo", "")).removesuffix(".git").lower() == repo.lower()):
            return s["id"], next((str(y["url"]) for y in _dentro(s) if "onrender.com" in str(y.get("url", ""))), "")
    return None, ""


def prepara_archivos() -> tuple:
    """Lista de archivos del sitio de hoy y su huella (version.json permite saber cuándo ya está en línea)."""
    lista = json.loads((sitio.OBRA / "sitio.json").read_text(encoding="utf-8"))
    h = hashlib.sha1()
    for f in lista:
        h.update(f.encode()); h.update((sitio.PUBLICO / f).read_bytes())
    version = h.hexdigest()[:12]
    sitio.escribe(sitio.PUBLICO / "version.json", json.dumps({"version": version}) + "\n")
    if en_render():
        return lista + ["version.json"], version
    sitio.escribe(sitio.PUBLICO / ".nojekyll", "")           # que GitHub Pages sirva los archivos tal cual
    return lista + ["version.json", ".nojekyll"], version


def apunta(repo):
    """Deja publico/ ligado a ese repositorio y parado sobre lo último que se publicó, aunque haya sido desde otra computadora."""
    if not (sitio.PUBLICO / ".git").exists():
        sitio.PUBLICO.mkdir(parents=True, exist_ok=True)          # recién instalado: todavía no se ha abierto nada con «web»
        git("init", "-q", "-b", "main")
    if not repo:
        return
    lee = lambda *a: _corre("git", *a, cwd=sitio.PUBLICO, revisa=False)
    antes = lee("config", "remote.origin.url").stdout.strip()
    if antes != f"{repo}.git":
        git("remote", "set-url" if antes else "add", "origin", f"{repo}.git")
    if lee(*CREDENCIAL, "fetch", "-q", "origin", "main").returncode:
        return                                              # todavía está vacío, o no hay red (eso lo dirá el push)
    if lee("merge-base", "--is-ancestor", "FETCH_HEAD", "HEAD").returncode:
        git("update-ref", "refs/heads/main", "FETCH_HEAD")


def guarda_version(lista, autor, correo, mensaje) -> bool:
    """Un commit con exactamente esos archivos. En el disco no se borra nada."""
    git("read-tree", "--empty")
    git("--literal-pathspecs", "add", "-f", "--pathspec-from-file=-", "--pathspec-file-nul", entrada="\0".join(lista))
    arbol = git("write-tree")
    if _corre("git", "rev-parse", "-q", "--verify", "HEAD^{tree}", cwd=sitio.PUBLICO, revisa=False).stdout.strip() == arbol:
        return False
    git("-c", f"user.name={autor}", "-c", f"user.email={correo}", "commit", "-q", "-m", mensaje)
    return True


def en_linea(url, version) -> bool:
    try:
        p = urllib.request.Request(f"{url}/version.json?v={time.time():.0f}", headers={"User-Agent": "apuntes-web", "Cache-Control": "no-cache"})
        return json.load(urllib.request.urlopen(p, timeout=10)).get("version") == version
    except Exception:
        return False


def despliega(servicio, commit):
    orden = ("render", "deploys", "create", servicio, "--wait", "-o", "json", "--confirm")
    if _corre(*orden, "--commit", commit, limite=900, revisa=False).returncode:
        _corre(*orden, limite=900)                          # sin decir cuál: toma el último


def pages(repo) -> str:
    """Enciende GitHub Pages en ese repositorio, si no lo estaba. Devuelve la dirección."""
    r = _corre("gh", "api", f"repos/{repo}/pages", revisa=False)
    if r.returncode:
        r = _corre("gh", "api", "-X", "POST", f"repos/{repo}/pages", "-f", "build_type=legacy", "-f", "source[branch]=main", "-f", "source[path]=/", revisa=False)
    if r.returncode:
        dijo = " ".join((r.stderr or r.stdout).split())[:300]
        raise Falta(f"GitHub no encendió la página: {dijo or 'sin detalle'}\n"
                    f"  También se puede a mano: https://github.com/{repo}/settings/pages, Branch: main, Save. Después vuelve a escribir publicar.")
    return json.loads(r.stdout)["html_url"].rstrip("/")


def se_puede_respaldar() -> bool:
    """¿Vale la pena ofrecerlo? Solo en la carpeta de un sitio, y si todavía no está en un git que lleve la persona."""
    if sitio.BASE == sitio.RAIZ or "respaldo" in datos():
        return False
    r = _corre("git", "rev-parse", "--show-toplevel", cwd=sitio.BASE, revisa=False)
    return bool(r.returncode)


def estrena_respaldo(login):
    """Un repositorio privado para los originales de esta carpeta."""
    base = nombre = f"{leer.slug(sitio.BASE.name)}-originales"; i = 2
    while not _corre("gh", "repo", "view", f"{login}/{nombre}", "--json", "name", revisa=False).returncode:
        nombre = f"{base}-{i}"; i += 1
    _corre("gh", "repo", "create", f"{login}/{nombre}", "--private", "--description", f"Los originales de {sitio.configuracion()['titulo']}")
    _guarda(respaldo=f"https://github.com/{login}/{nombre}")


def respalda(avisa=print):
    """Guarda los originales en su repositorio privado, si la persona lo pidió. Si algo falla lo dice, pero la página ya quedó publicada."""
    repo = datos().get("respaldo")
    if not repo:
        return
    corre = lambda *a, **k: _corre("git", *a, cwd=sitio.BASE, **k).stdout.strip()
    try:
        quien = repo.removeprefix("https://github.com/")
        if json.loads(_corre("gh", "repo", "view", quien, "--json", "visibility").stdout)["visibility"] != "PRIVATE":
            return avisa(f"No actualicé el respaldo: {repo} ya no es privado.")
        if not (sitio.BASE / ".git").exists():
            corre("init", "-q", "-b", "main")
        if not (sitio.BASE / ".gitignore").exists():
            sitio.escribe(sitio.BASE / ".gitignore", ".ipynb_checkpoints/\n.quarto/\n*_files/\n__pycache__/\n.DS_Store\n")
        origen = corre("config", "remote.origin.url", revisa=False)
        if not origen:
            corre("remote", "add", "origin", f"{repo}.git")
        elif origen.removesuffix(".git") != repo:
            return avisa(f"No actualicé el respaldo: esta carpeta se guarda en {origen}, no en {repo}.")
        corre("add", "-A")
        if corre("status", "--porcelain"):
            yo = json.loads(_corre("gh", "api", "user").stdout)
            corre("-c", f"user.name={yo['login']}", "-c", f"user.email={yo['id']}+{yo['login']}@users.noreply.github.com", "commit", "-q", "-m", "Respaldo")
        corre(*CREDENCIAL, "push", "-q", "-u", "origin", "HEAD")
        avisa(f"Tus originales quedaron respaldados en {repo} (privado).")
    except Exception as e:
        avisa(f"La página sí se publicó, pero no pude actualizar el respaldo: {e}")


def publica(nombre=None, mensaje=None, avisa=print, primera=False, render=False) -> str:
    """Construye, sube y espera a que la versión nueva esté en línea. Devuelve la dirección."""
    d = datos()
    if not d.get("servicio") and not primera:
        raise Falta("La primera vez se publica desde la terminal: " + ("" if sitio.BASE == sitio.RAIZ else f"entra a la carpeta {sitio.BASE.name} y ") + "escribe publicar")
    render = en_render(d) or render and not d.get("servicio")
    f = falta(render)
    if f:
        raise Falta(f[0] + (" En la terminal escribe: publicar" if f[1] else ""))
    nombre = d["nombre"] if d.get("repo") else nombre or d.get("nombre")
    yo = json.loads(_corre("gh", "api", "user").stdout); login = yo["login"]
    esperada = f"https://{nombre}.onrender.com" if render else f"https://{login.lower()}.github.io/{nombre}"

    def prepara():
        # las páginas llevan escrita su propia dirección: sin ella, WhatsApp no muestra la imagen
        conf = sitio.configuracion(); conf["url"] = conf.get("url") or esperada
        notas, errores = sitio.construye(conf)
        if errores:
            raise Falta(f"No publiqué: {errores[0][0]['archivo'].name} tiene un problema. {errores[0][1]}")
        if not notas:
            raise Falta("No hay notas que publicar. Agrega una con: web tu_archivo.ipynb")
        lista, version = prepara_archivos()
        # el commit va firmado con la dirección privada de GitHub: tu correo no queda a la vista
        guarda_version(lista, login, f"{yo['id']}+{login}@users.noreply.github.com", mensaje or f"Publica el sitio: {len(notas)} {'nota' if len(notas) == 1 else 'notas'}")
        return conf["url"], version

    def sube():
        git(*CREDENCIAL, "push", "-q", "-u", "origin", "main")
        return git("rev-parse", "HEAD")

    if render and not d:
        d = _guarda(donde="render")
    avisa("Revisando las páginas…")
    apunta(d.get("repo")); escrita, version = prepara()
    if not d.get("repo"):
        avisa(f"Creando github.com/{login}/{nombre}…")
        v = _corre("gh", "repo", "view", f"{login}/{nombre}", "--json", "isEmpty,url", revisa=False)
        if v.returncode == 0 and not json.loads(v.stdout)["isEmpty"]:
            raise Falta(f"Ya tienes un repositorio llamado {nombre}. Elige otro nombre: publicar --nombre otro-nombre\n"
                        "  (Si es este mismo sitio, publicado desde otra computadora, copia de allá el archivo publicacion.json)")
        if v.returncode:
            _corre("gh", "repo", "create", f"{login}/{nombre}", "--public", "--description", sitio.configuracion()["titulo"])
        d = _guarda(nombre=nombre, repo=f"https://github.com/{login}/{nombre}"); apunta(d["repo"])
    avisa("Subiendo las páginas a GitHub…")
    commit, nuevo = sube(), False
    if not render:
        if not d.get("servicio"):
            avisa("Encendiendo la página en GitHub…")
            d = _guarda(servicio="github", url=pages(d["repo"].removeprefix("https://github.com/")))
            if escrita == esperada != d["url"]:             # p. ej. si tu cuenta usa un dominio propio
                escrita, version = prepara(); commit = sube()
        avisa("GitHub está poniendo la versión nueva en línea; puede tardar un par de minutos…")
    elif not d.get("servicio"):
        avisa("Creando el sitio en Render…")
        servicio, url = _sitio_en_render(_corre("render", "services", "-o", "json", "--confirm", revisa=False).stdout, d["repo"])
        if not servicio:                                    # si una vez anterior se quedó a medias, se aprovecha el que ya está
            r = _corre("render", "services", "create", "--name", d["nombre"], "--type", "static_site", "--repo", d["repo"], "--branch", "main",
                       "--publish-directory", ".", "--build-command", "true", "--auto-deploy=false", "-o", "json", "--confirm", revisa=False)
            servicio, url = _sitio_en_render(r.stdout) if not r.returncode else (None, "")
            dijo = " ".join((r.stderr or r.stdout).split())[:300]
            if not servicio and re.search(r"payment|credit card|billing|\bcard\b", dijo, re.I):
                raise Falta("Render pide verificar tu cuenta con una tarjeta antes de crear el sitio (los sitios estáticos son gratis).\n"
                            "  Se hace en https://dashboard.render.com/billing. Después vuelve a escribir publicar: sigue donde se quedó.")
            if not servicio:
                raise Falta(f"Render no creó el sitio: {dijo or 'sin detalle'}\n"
                            f"  También se puede a mano: https://dashboard.render.com, New, Static Site, Public Git Repository, y pega {d['repo']}\n"
                            "  (Build Command: true; Publish Directory: un punto). Después vuelve a escribir publicar: lo encuentra solo.")
        d = _guarda(servicio=servicio, url=(url or f"https://{d['nombre']}.onrender.com").rstrip("/")); nuevo = True
        avisa("Render está poniendo el sitio en línea…")
        if escrita == f"https://{d['nombre']}.onrender.com" != d["url"]:
            avisa(f"El nombre ya estaba tomado; tu dirección es {d['url']}")
            escrita, version = prepara(); despliega(d["servicio"], sube()); nuevo = False
    elif not en_linea(d["url"], version):
        avisa("Render está poniendo la versión nueva en línea…")
        despliega(d["servicio"], commit)
    for k in range(180):
        if en_linea(d["url"], version):
            return d["url"]
        if not render and k == 90:                          # a veces GitHub se salta una: se la volvemos a pedir
            _corre("gh", "api", "-X", "POST", f"repos/{d['repo'].removeprefix('https://github.com/')}/pages/builds", revisa=False)
        if nuevo and k == 60:                               # dos minutos sin aparecer: se lo pedimos nosotros
            despliega(d["servicio"], commit)
        time.sleep(2)
    raise RuntimeError(f"Las páginas ya se subieron, pero {d['url']} todavía no las muestra. Ve el avance en {'https://dashboard.render.com' if render else d['repo'] + '/actions'}")
