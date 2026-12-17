// Lo que la página usa de JSROOT (el visor de ROOT para navegador). @JSROOT se cambia por su carpeta al empaquetar.
export { settings, gStyle, parse } from '@JSROOT/modules/core.mjs';
export { draw, redraw, cleanup } from '@JSROOT/modules/draw.mjs';
export { resize } from '@JSROOT/modules/base/ObjectPainter.mjs';
