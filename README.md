# notas-web

Convierte tus notas en páginas web y las publica con una orden. Lee LaTeX, presentaciones de Beamer, cuadernos de
Jupyter y documentos de Quarto.

![Una nota de LaTeX como página web](capturas/nota.png)

```bash
web tarea.tex      # la abre como página web; cada vez que guardas, se actualiza
melate             # publica tu sitio en internet
```

Tus archivos no cambian, y tus PDF los sigues haciendo como siempre.

## Instalarlo

En Linux o en Mac, con [conda](https://conda-forge.org/download/) instalado:

```bash
git clone https://github.com/Aloonso1/notas-web
cd notas-web
./instalar
```

Abre otra terminal, entra a la carpeta y prueba con un ejemplo: `web ejemplos/platica.tex`. Los ejemplos entran a tu
sitio como cualquier nota; para sacarlos: `web quitar platica.tex`.

- **Si haces gráficas con ROOT:** `./instalar --con-root`.
- **Si tus `.tex` traen dibujos de TikZ:** hace falta un LaTeX. Si no tienes uno: `conda activate apuntes` y luego
  `quarto install tinytex`. A ese LaTeX se le agregan solos los paquetes que falten.

Está probado en Linux. En Mac todavía no, aunque usa los mismos programas. En Windows haría falta WSL, y tampoco está
probado.

## Usarlo

`web archivo` abre la nota en tu navegador y la agrega a tu sitio. Déjalo corriendo mientras escribes: al guardar, la
página se actualiza sola y se queda en el lugar que estabas leyendo. Un `.tex` tarda menos de un segundo; un cuaderno,
unos tres. Se cierra con **Ctrl+C**.

De un cuaderno de Jupyter se toman los resultados que ya tiene guardados: no se vuelve a ejecutar. Un `.qmd` sí se
ejecuta, como siempre hace Quarto. Si el PDF está junto a la nota y al día, la página ofrece descargarlo.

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

Si algo de tu `.tex` no llega a la página, `web` lo dice en la terminal: *revisa la página: del .tex no llegó «…»*.

## Publicar tu sitio

Las páginas se guardan en un repositorio público de tu GitHub y las sirve [Render](https://render.com), donde los sitios
como este son gratis. Necesitas una cuenta en cada uno y la [orden de Render](https://render.com/docs/cli).

Escribe `melate` en la terminal y sigue lo que te dice. La primera vez:

1. Se abren GitHub y Render en tu navegador para que autorices. Solo se hace una vez por computadora.
2. Te pregunta cómo se va a llamar el sitio. Con **Enter** aceptas el nombre que propone.
3. Te enseña qué notas se van a hacer públicas y espera tu «s».

Queda en `https://el-nombre.onrender.com`. Después basta con `melate`, o con el botón **Me late** de la vista local. Si
algo se interrumpe a la mitad, vuelve a escribirlo: sigue donde se quedó. A algunas cuentas Render les pide verificar una
tarjeta antes de crear su primer sitio; si te toca, `melate` te lo dice y te da el enlace.

Se sube solo la carpeta `publico/`: las páginas (con el código que se ve en ellas), sus imágenes y tus PDF. Los cuadernos
y los `.tex` no salen de tu computadora, y las contraseñas no pasan por este programa.

## Tu lista de notas: `notas.yml`

`web archivo` agrega la nota a esta lista por ti. El orden de la lista es el orden del sitio.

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
| `direccion` | cómo termina su dirección: `tarea-3` → `…onrender.com/tarea-3/` |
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
web                        # abre el sitio completo
web quitar tarea.ipynb     # la saca del sitio (tu archivo no se toca); con melate se va también de internet
web construir              # hace las páginas sin abrir nada
web limpiar                # quita de publico/ lo que sobra de versiones anteriores; pregunta antes
melate --nombre mis-notas  # la primera vez, con el nombre ya decidido
```

**Dentro de VS Code:** con **Ctrl+,** (en Mac, **Cmd+,**) busca `openLocalhostLinks` y actívalo. Después, `web tarea.tex
--sin-navegador` y **Ctrl+clic** en el enlace que aparece en la terminal.

**En dos computadoras:** instálalo en las dos y copia de una a la otra `notas.yml` y `publicacion.json`, para que
publiquen en el mismo sitio. Se publica lo que tenga la computadora desde la que corres `melate`.

## Cómo está hecho

Es Python. Quarto convierte los cuadernos y los `.qmd`; pandoc, el LaTeX; MathJax dibuja las fórmulas, y JSROOT, las
gráficas de ROOT. Este programa une esas piezas, traduce el LaTeX que pandoc no entiende y pone el diseño.

| | |
|---|---|
| `motor/` | el programa. `leer.py` es la entrada; `traduce.py` y `leer_beamer.py`, lo que pandoc no entiende |
| `tema/` | el diseño: estilos, letras y lo que se mueve en la página |
| `ejemplos/` | una nota y una presentación para probar |
| `pruebas/` | con el entorno `apuntes` activo, `python pruebas/prueba.py` revisa que todo siga funcionando |
| `notas.yml`, `publicacion.json`, `publico/`, `.obra/` | lo tuyo. Git no lo sube |

¿Un `.tex` que no sale bien? Abre un *issue* con el pedazo más chico que falle. Si lo arreglas tú, agrega ese pedazo a
`pruebas/casos.txt`.

## Licencia

MIT (ver `LICENSE`). Incluye MathJax (Apache 2.0), JSROOT (MIT) y las letras Latin Modern, New Computer Modern y TeX Gyre
(GUST Font License); sus licencias están en `motor/`, `tema/root/` y `tema/fuentes/`.
