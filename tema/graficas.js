// Gráficas de ROOT vivas. Cada una es el mismo lienzo (TCanvas) del cuaderno: al llegar a ella se
// dibuja encima de la imagen, se puede acercar arrastrando y dice el valor de cada curva.
import { $, $$ } from './comun.js';

let visor = null;
const cargaVisor = () => visor ??= import('./root/root.js').then(m => {
  // la lectura de valores es propia (más abajo): la del visor solo responde al tocar la curva
  Object.assign(m.settings, { ToolBar: false, ContextMenu: false, ZoomWheel: false, HandleKeys: false, MoveResize: false, DragAndDrop: false, Tooltip: false, SmallPad: 0 });
  return m;
});
const textos = new Map();
const trae = u => textos.get(u) ?? textos.set(u, fetch(u).then(r => { if (!r.ok) throw new Error(r.status); return r.text(); })).get(u);

// «posici#acute{o}n» → «posición»: el visor pone el acento corrido; la letra ya acentuada sale bien
const ACENTO = { acute: '́', grave: '̀', tilde: '̃', ddot: '̈', hat: '̂' };
const conAcentos = t => t.replace(/#(acute|grave|tilde|ddot|hat)\{([A-Za-z])\}/g, (s, a, l) => {
  const c = (l + ACENTO[a]).normalize('NFC'); return c.length === 1 && c < 'ƀ' ? c : s;
});
// los grosores de ROOT son píxeles del lienzo original: se reducen igual que la imagen
const ajusta = (o, k, vistos = new Set()) => {
  if (!o || typeof o !== 'object' || vistos.has(o)) return;
  vistos.add(o);
  for (const c in o) {
    const v = o[c];
    if (typeof v === 'string') { if (v.includes('{') && v.length < 2000) o[c] = conAcentos(v); }
    else if (c === 'fLineWidth' && v > 1) o[c] = Math.max(1, v * k * 1.1);
    else if (c === 'fMarkerSize' && typeof v === 'number') o[c] = Math.max(.35, v * k * 1.1);
    else if (typeof v === 'object') ajusta(v, k, vistos);
  }
};

// ROOT escribe 0.005, 0.01…; el visor prefiere ×10⁻³. Se respeta lo que dibujó el cuaderno.
const SIN_EXPONENTE = 1 << 17;
const enteros = o => {
  const panel = /^T(Pad|Canvas)$/.test(o?._typename) ? o : o?.fSnapshot?._typename === 'TPad' || o?.fSnapshot?._typename === 'TCanvas' ? o.fSnapshot : null;
  const cosas = (o?.fPrimitives?.arr ?? o?.fPrimitives ?? []);
  if (!Array.isArray(cosas)) return;
  if (panel) for (const [a, b, eje, log] of [[panel.fUxmin, panel.fUxmax, 'fXaxis', panel.fLogx], [panel.fUymin, panel.fUymax, 'fYaxis', panel.fLogy]]) {
    if (log || !(b > a) || Math.max(Math.abs(a), Math.abs(b)) >= 1e5 || (b - a) / 10 < 1e-3) continue;
    for (const c of cosas) { const x = c?.fSnapshot ?? c, e = (x?.fHistogram ?? x)?.[eje]; if (e?._typename === 'TAxis') e.fBits |= SIN_EXPONENTE; }
  }
  cosas.forEach(enteros);
};

const tipo = p => p.getObject?.()?._typename ?? '';
const CURVA = /^(TH[123]|TProfile|TGraph|TF[123]$|TEfficiency|TScatter)/, SUELTO = /^T(Line|Box|Arrow|Ellipse|PolyLine)$/;
const soloEjes = p => /^TH1/.test(tipo(p)) && !p.getObject().fArray?.some(v => v);
const objetos = panel => { const r = []; panel.forEachPainterInPad(p => r.push(p), 'objects'); return r; };
const paneles = lienzo => {
  const r = [lienzo];
  lienzo.forEachPainterInPad(p => { if (p !== lienzo && p.getFramePainter && p.getPadName?.()) r.push(p); }, 'pads');
  return r.filter(p => p.getFramePainter?.()?.getG?.()?.node?.());
};

// El visor pinta líneas y cajas siempre encima de las curvas. Se respeta el orden del cuaderno:
// lo que ROOT dibujó antes de la primera curva pasa debajo de ella.
const ordena = panel => {
  if (!panel.getFramePainter?.()?.getG?.()?.node?.()) return;                          // la lámina ya se fue o se está rehaciendo
  const todos = objetos(panel), primera = todos.findIndex(p => CURVA.test(tipo(p)) && !soloEjes(p));
  const marco = panel.getFramePainter().getG().node(), capa = $(':scope > .main_layer', marco);
  const nodos = todos.slice(0, Math.max(primera, 0)).filter(p => SUELTO.test(tipo(p))).map(p => p.getG?.()?.node?.()).filter(Boolean);
  if (!nodos.length || !capa) return;
  let bajo = $(':scope > .bajo', marco);
  if (nodos.every(n => n.parentNode === bajo)) return;
  if (!bajo) { bajo = document.createElementNS('http://www.w3.org/2000/svg', 'g'); bajo.setAttribute('class', 'bajo'); }
  const m = marco.getCTM().inverse().multiply(marco.parentNode.getCTM());
  bajo.setAttribute('transform', `matrix(${m.a} ${m.b} ${m.c} ${m.d} ${m.e} ${m.f})`);
  bajo.replaceChildren(...nodos); marco.insertBefore(bajo, capa);
};

/* ---------------------------------------------------------------- lectura de valores */
const SIMBOLOS = { approx: '≈', pm: '±', leq: '≤', geq: '≥', neq: '≠', times: '×', infty: '∞', sqrt: '√', sum: 'Σ', circ: '∘', deg: '°', cdot: '·',
  alpha: 'α', beta: 'β', gamma: 'γ', delta: 'δ', epsilon: 'ε', varepsilon: 'ε', lambda: 'λ', mu: 'μ', nu: 'ν', pi: 'π', rho: 'ρ', sigma: 'σ', tau: 'τ', phi: 'φ', varphi: 'φ', chi: 'χ', psi: 'ψ', omega: 'ω', theta: 'θ', eta: 'η', kappa: 'κ', xi: 'ξ', zeta: 'ζ',
  Delta: 'Δ', Gamma: 'Γ', Lambda: 'Λ', Sigma: 'Σ', Phi: 'Φ', Psi: 'Ψ', Omega: 'Ω', Pi: 'Π', Theta: 'Θ' };
const enHtml = t => {                       // TLatex → HTML, lo justo para un nombre de eje o de leyenda
  let h = conAcentos(String(t ?? '')).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/#(?:it|bf|rm|font\[\d+\]|color\[\d+\])\{([^{}]*)\}/g, '$1');
  h = h.replace(/#frac\{([^{}]*)\}\{([^{}]*)\}/g, '$1/$2').replace(/#sqrt\{([^{}]*)\}/g, '√$1');
  h = h.replace(/_\{([^{}]*)\}/g, '<sub>$1</sub>').replace(/\^\{([^{}]*)\}/g, '<sup>$1</sup>');
  return h.replace(/#([A-Za-z]+)/g, (s, n) => SIMBOLOS[n] ?? n).replace(/[{}]/g, '').trim();
};
const cifras = (v, dec) => {
  if (!isFinite(v)) return '—';
  const a = Math.abs(v), o = dec === undefined ? { maximumSignificantDigits: 4 } : { minimumFractionDigits: dec, maximumFractionDigits: dec };
  if (a && (a >= 1e7 || a < 1e-4)) return v.toExponential(2).replace('-', '−').replace(/e\+?(.+)/, (s, e) => ` × 10<sup>${e.replace('-', '−')}</sup>`);
  return v.toLocaleString('es-MX', { useGrouping: a >= 1e4, ...o }).replace('-', '−');
};
// «exp(-x*x/200)» es una fórmula para la máquina, no el nombre de la curva
const esFormula = t => /\w\(.*[*/]|\[\d\]|^[\d\s.*/+x()-]+$/.test(t);
const decimales = (...vs) => { for (let d = 0; d < 6; d++) if (vs.every(v => Math.abs(v * 10 ** d - Math.round(v * 10 ** d)) < 1e-6)) return d; };
const opciones = p => p.options ?? p.getOptions?.() ?? {};
const pinta = p => {
  const o = opciones(p), linea = p.lineatt?.color, marca = p.markeratt?.color, relleno = p.fillatt?.color;
  return [o.Mark && !o.Line ? marca : linea, linea, marca, relleno].find(c => c && c !== 'none') ?? 'currentColor';
};

/** Valor de un TGraph en x: interpola si va con línea; si son puntos, el más cercano. */
const enGrafo = (p, fp, x, px) => {
  const g = p.getObject(), n = g.fNpoints, X = g.fX, Y = g.fY, o = opciones(p);
  if (!n) return null;
  let k = 0, d = Infinity, sube = true;
  for (let i = 0; i < n; i++) { const e = Math.abs(fp.grx(X[i]) - px); if (e < d) { d = e; k = i; } if (i && X[i] < X[i - 1]) sube = false; }
  if (!(o.Line || o.Curve) || !sube) return d < 18 ? { x: X[k], y: Y[k], error: g.fEY?.[k], exacto: true } : null;
  if (x < X[0] || x > X[n - 1]) return null;
  let a = 0, b = n - 1; while (b - a > 1) { const c = (a + b) >> 1; if (X[c] <= x) a = c; else b = c; }
  return { x, y: X[b] === X[a] ? Y[b] : Y[a] + (Y[b] - Y[a]) * (x - X[a]) / (X[b] - X[a]) };
};
const enHistograma = (p, x) => {
  const h = p.getObject(), e = h.fXaxis, n = e.fNbins, B = e.fXbins?.length > n ? e.fXbins : null;
  const i = B ? B.findIndex(b => b > x) : 1 + Math.floor((x - e.fXmin) / (e.fXmax - e.fXmin) * n);
  if (i < 1 || i > n) return null;
  const borde = k => B ? B[k] : e.fXmin + (e.fXmax - e.fXmin) * k / n, a = borde(i - 1), b = borde(i), v = h.getBinContent(i);
  return h.fName === 'Func' || opciones(p).Line ? { x, y: v } : { x: (a + b) / 2, y: v, tramo: [a, b] };
};

/** Prepara lo que se puede leer en un panel: series con nombre y color, o velas. */
const fuentes = panel => {
  const todos = objetos(panel), ley = todos.find(p => tipo(p) === 'TLegend'), entradas = ley?.getObject().fPrimitives?.arr ?? [];
  const vistas = new Set(), series = [];
  for (const p of todos) {
    const ob = p.getObject?.(), t = tipo(p);
    if (!/^(TH1|TProfile$|TGraph(?!2D))/.test(t) || soloEjes(p)) continue;
    const clave = t + ob.fName + (ob.fName === 'Func' ? ob.fTitle : '') + (/TGraph/.test(t) ? series.length : '');
    if (vistas.has(clave)) continue;
    vistas.add(clave);
    const e = entradas.find(e => e.fObject === ob) ?? (ob.fName === 'Func' ? entradas.find(e => /^TF1/.test(e.fObject?._typename)) : null);
    series.push({ p, nombre: e ? enHtml(e.fLabel) : /^(Graph\d*|Func|hframe|)$/.test(ob.fTitle || '') || esFormula(ob.fTitle) ? '' : enHtml(ob.fTitle), leyenda: !!e });
  }
  const ejes = todos.map(p => p.getObject?.()).map(o => o?.fHistogram ?? o).filter(o => o?.fXaxis);
  const titulo = e => enHtml(ejes.map(o => o[e]?.fTitle).find(Boolean) ?? '');
  // velas: cajas con su mecha (TBox + TLine vertical)
  const cajas = todos.filter(p => tipo(p) === 'TBox').map(p => p.getObject()).map(b => ({ a: Math.min(b.fX1, b.fX2), b: Math.max(b.fX1, b.fX2), lo: Math.min(b.fY1, b.fY2), hi: Math.max(b.fY1, b.fY2) }));
  let velas = [];
  if (cajas.length >= 8) {
    const mechas = todos.filter(p => tipo(p) === 'TLine').map(p => p.getObject()).filter(l => l.fX1 === l.fX2);
    velas = cajas.map(c => { const m = mechas.find(l => l.fX1 >= c.a && l.fX1 <= c.b); return m && { ...c, x: m.fX1, min: Math.min(m.fY1, m.fY2), max: Math.max(m.fY1, m.fY2) }; }).filter(Boolean);
  }
  return { series: velas.length > 7 ? series.filter(s => s.leyenda) : series, velas: velas.length > 7 ? velas : [], ejeX: titulo('fXaxis'), ejeY: titulo('fYaxis') };
};

const lectura = (lienzo, caja) => {
  const zona = document.createElement('div'); zona.className = 'lectura'; zona.hidden = true; zona.setAttribute('aria-hidden', 'true');
  caja.after(zona);
  const ps = paneles(lienzo).map(panel => ({ panel, fp: panel.getFramePainter(), de: null }));
  // si la leyenda está en otro panel de la misma figura, el color dice cómo se llama cada curva
  const porColor = new Map();
  const prepara = c => {
    if (!ps.some(x => x.de)) for (const x of ps) { x.de = fuentes(x.panel); for (const s of x.de.series) if (s.leyenda) porColor.set(pinta(s.p), s.nombre); }
    return c.de;
  };
  let ultimo = null, pendiente = false;
  const quita = () => { zona.hidden = true; };
  const muestra = () => {
    pendiente = false; const e = ultimo; if (!e) return quita();
    for (const c of ps) {
      const m = c.fp.getG()?.node()?.getScreenCTM(); if (!m) continue;
      const W = c.fp.getFrameWidth(), H = c.fp.getFrameHeight(), px = (e.clientX - m.e) / m.a, py = (e.clientY - m.f) / m.d;
      if (px < 0 || py < 0 || px > W || py > H) continue;
      const { series, velas, ejeX, ejeY } = prepara(c), { fp } = c;
      let x = fp.revertAxis('x', px); const y = fp.revertAxis('y', py);
      const dec = v => Math.min(6, Math.max(0, Math.ceil(-Math.log10(Math.abs(v) || 1) - .3)));
      const decX = dec(fp.revertAxis('x', px + 1) - x), decY = dec(fp.revertAxis('y', py + 1) - y);
      let filas = [], puntos = [], enX = cifras(x, decX);
      const vela = velas.length ? velas.reduce((a, b) => Math.abs(b.x - x) < Math.abs(a.x - x) ? b : a) : null;
      if (vela && Math.abs(fp.grx(vela.x) - px) < 16) {
        x = vela.x; enX = cifras(x, Number.isInteger(x) ? 0 : decX);
        filas = [['', 'máximo', cifras(vela.max, decY)], ['', 'cuerpo', `${cifras(vela.lo, decY)} a ${cifras(vela.hi, decY)}`], ['', 'mínimo', cifras(vela.min, decY)]];
      }
      for (const s of series) {
        const v = /^TGraph/.test(tipo(s.p)) ? enGrafo(s.p, fp, x, px) : enHistograma(s.p, x);
        if (!v || !isFinite(v.y)) continue;
        if (v.tramo) { const d = decimales(...v.tramo) ?? decX; enX = `${cifras(v.tramo[0], d)} a ${cifras(v.tramo[1], d)}`; } else if (v.exacto) { enX = cifras(v.x); x = v.x; }
        filas.push([pinta(s.p), s.nombre || porColor.get(pinta(s.p)) || (series.length === 1 ? ejeY || 'valor' : ''), cifras(v.y) + (v.error ? ` ± ${cifras(v.error)}` : '')]);
        const gy = fp.gry(v.y); if (gy >= -1 && gy <= H + 1) puntos.push([fp.grx(v.exacto ? v.x : x), gy, pinta(s.p)]);
      }
      if (!filas.length) filas.push(['', ejeY || 'y', cifras(y, decY)]);
      const z = zona.parentElement.getBoundingClientRect(), x0 = m.e - z.left, y0 = m.f - z.top, hx = x0 + fp.grx(x) * m.a;
      zona.hidden = false;
      zona.innerHTML = `<i class="hilo" style="left:${hx}px;top:${y0}px;height:${H * m.d}px"></i>`
        + puntos.map(([a, b, col]) => `<i class="cuenta" style="left:${x0 + a * m.a}px;top:${y0 + b * m.d}px;color:${col}"></i>`).join('')
        + `<div class="cifras"><p>${ejeX || 'x'} <b>${enX}</b></p><dl>${filas.map(([col, n, v]) => `<dt>${col ? `<i class="muestra" style="color:${col}"></i>` : ''}${n}</dt><dd>${v}</dd>`).join('')}</dl></div>`;
      const d = zona.lastElementChild, an = d.offsetWidth, al = d.offsetHeight, cy = e.clientY - z.top;
      d.style.left = `${hx + 18 + an > Math.max(z.width, x0 + W * m.a) ? hx - an - 14 : hx + 14}px`;
      d.style.top = `${Math.max(Math.min(y0, 0), Math.min(cy - al / 2, y0 + H * m.d - al))}px`;
      return;
    }
    quita();
  };
  caja.addEventListener('pointermove', e => {
    if (e.buttons || e.pointerType === 'touch') { ultimo = null; return quita(); }
    ultimo = e; if (!pendiente) { pendiente = true; requestAnimationFrame(muestra); }
  });
  caja.addEventListener('pointerleave', () => { ultimo = null; quita(); });
  caja.addEventListener('pointerdown', () => { ultimo = null; quita(); });
};

/* ---------------------------------------------------------------- poner y quitar */
/** Dibuja el lienzo `url` dentro de `caja`; `ancho` es el de la imagen original. */
export const dibuja = async (url, caja, ancho) => {
  const [m, t] = await Promise.all([cargaVisor(), trae(url)]);
  const o = m.parse(t); ajusta(o, Math.min(1, caja.clientWidth / ancho)); enteros(o);
  const lienzo = await m.draw(caja, o, '');
  for (const p of paneles(lienzo)) {
    const rehaz = () => { try { ordena(p); } catch (e) { console.warn('orden de capas:', e); } };
    rehaz(); new MutationObserver(rehaz).observe(p.getFramePainter().getG().node().parentNode, { childList: true });
  }
  lectura(lienzo, caja);
  return m;
};

export function graficas(figuras, grande) {
  const conRaton = matchMedia('(hover: hover) and (pointer: fine)').matches;
  const activa = async f => {
    if (f.dataset.estado) return; f.dataset.estado = 'cargando';
    const im = $('.lamina img', f), caja = document.createElement('div'); caja.className = 'lienzo'; $('.lamina', f).append(caja);
    try {
      await dibuja(f.dataset.lienzo, caja, im.naturalWidth || +im.getAttribute('width'));
      f.classList.add('viva'); f.dataset.estado = 'lista';
    } catch (e) { caja.remove(); f.dataset.estado = 'fija'; console.warn('gráfica sin versión interactiva:', e); }
  };
  for (const f of figuras) {
    const m = document.createElement('p'), b = document.createElement('button'); m.className = 'mandos';
    b.type = 'button'; b.textContent = 'Ver en grande'; b.addEventListener('click', () => grande(f)); m.append(b);
    if (conRaton) { const s = document.createElement('span'); s.textContent = 'Arrastra para acercar; doble clic para volver'; m.append(s); }
    ($('.pie-fig', f) || f).append(m);
  }
  if (!figuras.length || !conRaton) return;
  const ojo = new IntersectionObserver(es => { for (const e of es) if (e.isIntersecting) { ojo.unobserve(e.target); activa(e.target); } }, { rootMargin: '300px' });
  figuras.forEach(f => ojo.observe(f));
  // al cambiar de tamaño se vuelven a dibujar; en una presentación también cambia la altura de la ventana
  let reloj = 0, ancho = innerWidth;
  const rehaz = siempre => { clearTimeout(reloj); reloj = setTimeout(async () => {
    if (!siempre && innerWidth === ancho && !document.documentElement.classList.contains('pase')) return;
    ancho = innerWidth; const vivas = figuras.filter(f => f.dataset.estado === 'lista'); if (!vivas.length) return;
    const m = await cargaVisor();
    for (const f of vivas) { m.cleanup($('.lienzo', f)); $$('.lienzo, .lectura', f).forEach(x => x.remove()); f.classList.remove('viva'); delete f.dataset.estado; ojo.observe(f); }
  }, 400); };
  addEventListener('resize', () => rehaz(false)); document.addEventListener('medidas', () => rehaz(true));
}
