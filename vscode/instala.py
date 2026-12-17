"""Pone el botón «Web» en VS Code.   python vscode/instala.py [code]

Un .vsix es un zip con la extensión y una ficha: se arma aquí mismo, sin bajar nada.
"""
import json, shutil, subprocess, sys, tempfile, zipfile
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr as q

AQUI = Path(__file__).resolve().parent
code, *mas = sys.argv[1:] or ["code"]
code = shutil.which(code) or code                           # en Windows es code.cmd
p = json.loads((AQUI / "package.json").read_text(encoding="utf-8"))
ficha = f"""<?xml version="1.0" encoding="utf-8"?>
<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011">
  <Metadata>
    <Identity Language="es" Id={q(p["name"])} Version={q(p["version"])} Publisher={q(p["publisher"])}/>
    <DisplayName>{escape(p["displayName"])}</DisplayName>
    <Description xml:space="preserve">{escape(p["description"])}</Description>
    <Properties><Property Id="Microsoft.VisualStudio.Code.Engine" Value={q(p["engines"]["vscode"])}/></Properties>
  </Metadata>
  <Installation><InstallationTarget Id="Microsoft.VisualStudio.Code"/></Installation>
  <Dependencies/>
  <Assets><Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true"/></Assets>
</PackageManifest>
"""
tipos = """<?xml version="1.0" encoding="utf-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="json" ContentType="application/json"/><Default Extension="js" ContentType="application/javascript"/><Default Extension="vsixmanifest" ContentType="text/xml"/></Types>
"""
with tempfile.TemporaryDirectory() as d:
    vsix = Path(d) / f"{p['name']}-{p['version']}.vsix"
    with zipfile.ZipFile(vsix, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("extension.vsixmanifest", ficha); z.writestr("[Content_Types].xml", tipos)
        for f in ("package.json", "extension.js"):
            z.write(AQUI / f, f"extension/{f}")
    r = subprocess.run([code, *mas, "--install-extension", str(vsix), "--force"], capture_output=True, text=True)
if r.returncode:
    raise SystemExit(f"  VS Code no aceptó el botón: {(r.stderr or r.stdout).strip()[-400:]}")
print("  Listo: en VS Code, con una nota abierta, el botón «Web» está arriba a la derecha.")
