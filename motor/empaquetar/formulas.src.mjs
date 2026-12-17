// Convierte TeX en SVG al construir el sitio (MathJax 4, tipo New Computer Modern).
// Uso: formulas.mjs entrada.json salida.json
import {readFileSync, writeFileSync} from 'node:fs';
import process from 'node:process';
import {mathjax} from '#js/mathjax.js';
import {TeX} from '#js/input/tex.js';
import {SVG} from '#js/output/svg.js';
import {liteAdaptor} from '#js/adaptors/liteAdaptor.js';
import {RegisterHTMLHandler} from '#js/handlers/html.js';
import {SerializedMmlVisitor} from '#js/core/MmlTree/SerializedMmlVisitor.js';
import {STATE} from '#js/core/MathItem.js';
import {MathJaxNewcmFont} from '#default-font/svg.js';
import '#js/input/tex/base/BaseConfiguration.js';
import '#js/input/tex/ams/AmsConfiguration.js';
import '#js/input/tex/newcommand/NewcommandConfiguration.js';
import '#js/input/tex/configmacros/ConfigMacrosConfiguration.js';
import '#js/input/tex/mathtools/MathtoolsConfiguration.js';
import '#js/input/tex/boldsymbol/BoldsymbolConfiguration.js';
import '#js/input/tex/physics/PhysicsConfiguration.js';
import '#js/input/tex/braket/BraketConfiguration.js';
import '#js/input/tex/cancel/CancelConfiguration.js';
import '#js/input/tex/cases/CasesConfiguration.js';
import '#js/input/tex/color/ColorConfiguration.js';
import '#js/input/tex/dsfont/DsfontConfiguration.js';
import '#js/input/tex/bbm/BbmConfiguration.js';
import '#js/input/tex/empheq/EmpheqConfiguration.js';
import '#js/input/tex/enclose/EncloseConfiguration.js';
import '#js/input/tex/extpfeil/ExtpfeilConfiguration.js';
import '#js/input/tex/gensymb/GensymbConfiguration.js';
import '#js/input/tex/mhchem/MhchemConfiguration.js';
import '#js/input/tex/textcomp/TextcompConfiguration.js';
import '#js/input/tex/textmacros/TextMacrosConfiguration.js';
import '#js/input/tex/unicode/UnicodeConfiguration.js';
import '#js/input/tex/upgreek/UpgreekConfiguration.js';
import '#js/input/tex/units/UnitsConfiguration.js';
import '#js/input/tex/noundefined/NoUndefinedConfiguration.js';
import './dinamicas.mjs';

mathjax.asyncLoad = () => ({});          // todos los alfabetos ya vienen en este archivo
mathjax.asyncIsSynchronous = true;

const [entrada, salida] = process.argv.slice(2);
const {items, macros = {}, physics = false, columna = 31.9} = JSON.parse(readFileSync(entrada, 'utf8'));

const adaptor = liteAdaptor();
RegisterHTMLHandler(adaptor);
const paquetes = ['base', 'ams', 'newcommand', 'configmacros', 'mathtools', 'boldsymbol', 'braket',
  'cancel', 'cases', 'color', 'dsfont', 'bbm', 'empheq', 'enclose', 'extpfeil', 'gensymb', 'mhchem',
  'textcomp', 'textmacros', 'unicode', 'upgreek', 'units', 'noundefined'];
if (physics) paquetes.push('physics');

const errores = [];
const tex = new TeX({packages: paquetes, macros, tags: 'none',
  formatError: (jax, err) => { errores.push(err.message); return jax.formatError(err); }});
const svg = new SVG({fontData: new MathJaxNewcmFont(), fontCache: 'global', mtextInheritFont: false,
  linebreaks: {inline: true}, displayOverflow: 'overflow'});
svg.font.loadDynamicFilesSync();
const doc = mathjax.document('', {InputJax: tex, OutputJax: svg});
const visitor = new SerializedMmlVisitor();

// Una ecuación más ancha que la columna se parte donde la partiría un libro (antes de un = o un +).
const EX = 8, porEm = EX / svg.font.params.x_height;
const compone = (t, display, em) => {
  svg.options.displayOverflow = em ? 'linebreak' : 'overflow';
  return doc.convert(t, {display, em: 16, ex: EX, containerWidth: em ? em * porEm : 1280});
};
const anchoDe = nodo => Math.max(...[...adaptor.outerHTML(nodo).matchAll(/<svg[^>]*? width="([\d.]+)ex"/g)].map(m => +m[1] * svg.font.params.x_height), 0);

const fuera = items.map(({tex: t, display, columna: c = columna}) => {
  errores.length = 0;
  let nodo = compone(t, display, 0), ancho = anchoDe(nodo); const error = errores[0] || null;
  if (display && ancho > c) {
    const partida = compone(t, display, c), a = anchoDe(partida);
    if (a && a < ancho) { nodo = partida; ancho = a; }
  }
  const mml = visitor.visitTree(doc.convert(t, {display, end: STATE.CONVERT}));
  return {html: adaptor.outerHTML(nodo), mml: mml.replace(/\s*\n\s*/g, ''), ancho: +ancho.toFixed(2), error};
});
const hoja = adaptor.textContent(svg.styleSheet(doc));
const cache = svg.fontCache ? adaptor.outerHTML(svg.fontCache.getCache()) : '';
writeFileSync(salida, JSON.stringify({items: fuera, css: hoja, defs: cache}));
