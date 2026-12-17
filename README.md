# notas-web

Convierte tus notas en páginas web y las publica con una orden. Lee LaTeX, presentaciones de Beamer, cuadernos de
Jupyter y documentos de Quarto.

![Una nota de LaTeX como página web](capturas/nota.png)

```bash
web tarea.tex      # la abre como página web; cada vez que guardas, se actualiza
publicar           # pone tu sitio en internet
```

Tus archivos no cambian, y tus PDF los sigues haciendo como siempre.

¿Empiezas de cero? Sigue la [guía paso a paso](guia/guia.qmd); con `web guia/guia.qmd` la ves como página.

## Instalarlo

En Linux, Mac o Windows, con [conda](https://conda-forge.org/download/) instalado:

```bash
git clone https://github.com/Aloonso1/notas-web
cd notas-web
./instalar            # en Windows: .\instalar.cmd
```

Abre otra terminal, entra a la carpeta y prueba con un ejemplo: `web ejemplos/platica.tex`. Los ejemplos entran a tu
sitio como cualquier nota; para sacarlos: `web quitar platica.tex`.

- **Si haces gráficas con ROOT:** `./instalar --con-root`.
- **Si tus `.tex` traen dibujos de TikZ:** hace falta un LaTeX. Si no tienes uno: `conda activate apuntes` y luego
  `quarto install tinytex`. A ese LaTeX se le agregan solos los paquetes que falten.

Cada cambio se instala y se prueba desde cero en Linux, Mac y Windows. En Windows no están las gráficas interactivas de
ROOT: ROOT no se instala ahí con conda. Si las necesitas, usa WSL.

## Usarlo

`web archivo` abre la nota en tu navegador y la agrega a tu sitio. Déjalo corriendo mientras escribes: al guardar, la
página se actualiza sola y se queda en el lugar que estabas leyendo. Un `.tex` tarda menos de un segundo; un cuaderno,
unos tres. Se cierra con **Ctrl+C**.

De un cuaderno de Jupyter se toman los resultados que ya tiene guardados: no se vuelve a ejecutar. Un `.qmd` sí se
ejecuta, como siempre hace Quarto. Si el PDF está junto a la nota y al día, la página ofrece descargarlo.

### El botón de VS Code

![Una nota en VS Code y, a un lado, su página](capturas/vscode.png)

Si escribes en VS Code, el instalador te ofrece un botón **Web**: arriba a la derecha en un `.tex` o un `.qmd`, y en la
barra de arriba en un cuaderno. Guarda tu archivo, abre la página a un lado y la actualiza cada vez que guardas. Al
cerrar esa pestaña, se apaga solo. Para quitarlo, desinstala la extensión `notas-web`, como cualquier otra.

### Presentaciones

![Una lámina de Beamer en modo pizarrón](capturas/lamina.png)

Una presentación de Beamer se abre lista para exponer, con sus pasos (`\pause`, `\only<2>`, `\item<3->`…). También
sirven las de Quarto con `format: beamer` o `format: revealjs`.

| Tecla | Qué hace |
|---|---|
| **→**, **↓**, **espacio** o un clic | avanza un paso |
| **←**, **↑** | regresa |
| **F** | pantalla completa |
| **O** o **Esc** | ver todas las láminas; con **Enter** entras a la que elijas |
| **Inicio**, **Fin** | la primera y la última |

El botón **Leer** la muestra corrida, como una nota: es más cómoda en el teléfono. Con **P** vuelves a presentar.

## Qué entiende de LaTeX

Título, autor y fecha; secciones; ecuaciones numeradas y sus referencias; teoremas y demostraciones, con la numeración
que les pone LaTeX; tablas y figuras en PDF, PNG o JPG; recuadros (`tcolorbox`, `\fbox`); algoritmos; unidades de
`siunitx`; bibliografía `.bib`; notas al pie; dibujos de TikZ; tus `\newcommand` y archivos con `\input`.

La página lleva su propio diseño, así que de Beamer no se conservan los temas, los colores del tema ni el logo de cada
lámina. Tampoco salen las `\note` ni los dibujos hechos con `remember picture`.

Si algo de tu `.tex` no llega a la página, `web` lo dice en la terminal y en la esquina de la página: *del .tex no
llegó «…»*.

## Publicar tu sitio

Las páginas se guardan en un repositorio público de tu GitHub y las sirve GitHub Pages. Solo necesitas una cuenta gratis.

En la carpeta de tus notas, escribe `publicar` y sigue lo que te dice. La primera vez:

1. Se abre GitHub en tu navegador para que autorices. Solo se hace una vez por computadora.
2. Te pregunta cómo se va a llamar el sitio. Con **Enter** aceptas el nombre que propone.
3. Te enseña qué notas se van a hacer públicas y espera tu «s».

Queda en `https://tu-usuario.github.io/el-nombre`. Después basta con `publicar`, o con el botón **Publicar** de la vista local.
Si algo se interrumpe a la mitad, vuelve a escribirlo: sigue donde se quedó.

¿Prefieres [Render](https://render.com)? La primera vez escribe `publicar --render`. Hace falta una cuenta ahí y la
[orden de Render](https://render.com/docs/cli); la dirección es `https://el-nombre.onrender.com`.

Al sitio se sube solo la carpeta `publico/`: las páginas (con el código que se ve en ellas), sus imágenes y tus PDF. Las
contraseñas no pasan por este programa.

**Respaldo.** Si el sitio es una carpeta, la primera vez te ofrece guardar también los originales (cuadernos, `.qmd`,
`.tex`) en un repositorio **privado** de tu GitHub. Si aceptas, se actualiza cada vez que publicas.

## Tu lista de notas: `notas.yml`

`web archivo` agrega la nota a esta lista por ti. 

Cada carpeta con su `notas.yml` es un sitio aparte, con su propia dirección. Para estrenar uno, entra a la carpeta de tus
notas y escribe `web`, o `web mis-apuntes` desde afuera: sale todo lo que pongas en ella. Las notas sueltas, que no están
en la carpeta de ningún sitio, van a uno que vive en la carpeta de este programa. El orden de la lista es el orden del sitio.

```yaml
titulo: Apuntes de Física
autor: Ana Muestra
lema: Notas, tareas y presentaciones

notas:
  - ../fisica/caminante.ipynb
  - archivo: ~/Documents/tarea3.tex      # así, cuando quieres cambiarle algo
    titulo: Tarea 3
    codigo: oculto
```

| En una nota | Para qué |
|---|---|
| `titulo`, `subtitulo` | cambiar los que trae el archivo |
| `direccion` | cómo termina su dirección: `tarea-3` → `…/tarea-3/` |
| `codigo` | `plegado` (lo normal), `visible` u `oculto` |
| `figura` | cuál sale en la portada, por su etiqueta: `fig-campana` |
| `pdf: false` | no ofrecer el PDF |

Arriba, junto a `titulo`, también se puede poner `codigo` (para todas las notas), `interactivas: no` (todas las gráficas
como imagen) y `url` (si tienes tu propio dominio).

## Gráficas de ROOT que se exploran en la página

En la computadora pasas el cursor para leer valores y arrastras para acercar. En el teléfono van como imagen, con **Ver en
grande**.

- **Cuaderno:** `web vivas tarea.ipynb`. Ejecuta una copia y guarda las gráficas; tu cuaderno no se toca. Si una gráfica
  no sale idéntica (por ejemplo, porque usa números al azar sin semilla fija), se queda como imagen.
- **LaTeX:** guarda la gráfica dos veces con el mismo nombre y usa el PDF como siempre:

  ```python
  c.SaveAs("campana.pdf"); c.SaveAs("campana.json")
  ```
  ```latex
  \includegraphics{campana.pdf}
  ```

## Otras órdenes

```bash
web                          # abre el sitio de la carpeta donde estás
publicar tarea.tex           # la agrega al sitio, si no estaba, y lo publica
publicar --nombre mis-notas  # la primera vez, con el nombre ya decidido
web quitar tarea.ipynb       # la saca del sitio (tu archivo no se toca); se va de internet cuando vuelves a publicar
web construir                # hace las páginas sin abrir nada
web limpiar                  # quita lo que sobra de versiones anteriores; pregunta antes
```

**En dos computadoras:** instálalo en las dos y copia de una a la otra tu carpeta de notas, con su `notas.yml` y su `publicacion.json`, para que
publiquen en el mismo sitio. Se publica lo que tenga la computadora desde la que corres `publicar`.

## Cómo está hecho

Es Python. Quarto convierte los cuadernos y los `.qmd`; pandoc, el LaTeX; MathJax dibuja las fórmulas, y JSROOT, las
gráficas de ROOT. Este programa une esas piezas, traduce el LaTeX que pandoc no entiende y pone el diseño.

| | |
|---|---|
| `motor/` | el programa. `leer.py` es la entrada; `traduce.py` y `leer_beamer.py`, lo que pandoc no entiende |
| `tema/` | el diseño: estilos, letras y lo que se mueve en la página |
| `vscode/` | el botón **Web** |
| `guia/` | la guía para empezar, hecha con el mismo programa |
| `ejemplos/` | una nota y una presentación para probar |
| `pruebas/` | con el entorno `apuntes` activo, `python pruebas/prueba.py` revisa que todo siga funcionando |
| `notas.yml`, `publicacion.json`, `publico/`, `.obra/`, `.sitios/` | lo tuyo. Git no lo sube |

¿Un `.tex` que no sale bien? Abre un *issue* con el pedazo más chico que falle. Si lo arreglas tú, agrega ese pedazo a
`pruebas/casos.txt`.

## Licencia

MIT (ver `LICENSE`). Incluye MathJax (Apache 2.0), JSROOT (MIT) y las letras Latin Modern, New Computer Modern y TeX Gyre
(GUST Font License); sus licencias están en `motor/`, `tema/root/` y `tema/fuentes/`.
