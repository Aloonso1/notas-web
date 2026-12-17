#!/usr/bin/env bash
# Vuelve a armar las dos piezas que ya vienen armadas. No hace falta para usar el sitio:
# solo si algún día quieres una versión más nueva de MathJax o de JSROOT.
#
#   conda activate apuntes
#   ./empaqueta.sh carpeta-nueva
#
# Deja ahí formulas.mjs (va en motor/) y root/ (va en tema/root/). No toca ni borra nada más.
set -eu
aqui="$(cd "$(dirname "$0")" && pwd)"
[ $# = 1 ] || { echo "Di en qué carpeta nueva lo dejo: ./empaqueta.sh carpeta-nueva"; exit 1; }
[ ! -e "$1" ] || { echo "$1 ya existe; elige un nombre nuevo."; exit 1; }
mkdir -p "$1/mathjax"; sal="$(cd "$1" && pwd)"

# -- fórmulas: MathJax con todos sus alfabetos en un solo archivo
npm install --prefix "$sal/mathjax" --ignore-scripts --no-audit --no-fund "@mathjax/src@${MATHJAX:-4.1.3}"
src="$sal/mathjax/node_modules/@mathjax/src"
cp "$aqui/formulas.src.mjs" "$aqui/dinamicas.mjs" "$src/"
(cd "$src" && esbuild formulas.src.mjs --bundle --platform=node --format=esm --minify --outfile="$sal/formulas.mjs")

# -- gráficas: el JSROOT que viene con tu ROOT, sin las partes 3D ni las que piden otros programas
js="${JSROOT:-$CONDA_PREFIX/js}"
sed "s|@JSROOT|$js|" "$aqui/root.src.mjs" > "$sal/root.src.mjs"
fuera=()
for m in jsdom canvas fs 'node:*' mathjax 'mathjax/*' 'mathjax-full*' '@mathjax/*' gl '@oneidentity/zstd-js' http https url path os crypto zlib xhr2 atob btoa tmp three 'three/*' '@resvg/resvg-js'; do
  fuera+=("--external:$m")
done
esbuild "$sal/root.src.mjs" --bundle --format=esm --splitting --minify --target=es2022 --outdir="$sal/root" --entry-names=root \
  '--chunk-names=p-[hash]' --legal-comments=none --log-limit=0 --log-level=warning "${fuera[@]}"
cp "$aqui/../../tema/root/LICENCIA-JSROOT.txt" "$sal/root/"
echo "Listo: $sal/formulas.mjs y $sal/root/"
