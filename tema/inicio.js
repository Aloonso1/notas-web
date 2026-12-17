// Portada: dos mil caminantes de verdad. Las notas son algunos de ellos (cada una con su semilla)
// y la campana de la derecha es el histograma de la nube en el paso que señales.
import { $, $$, luz, mulberry32 } from './comun.js';

const { tope: Y, pasos: N, notas } = JSON.parse($('#datos').textContent);
const M = 2000, ANCHO = 6;                                   // caminantes y ancho de cada barra
const quieto = matchMedia('(prefers-reduced-motion: reduce)').matches;
const plano = $('.plano'), lienzo = $('canvas', plano), hilo = $('.hilo', plano), campana = $('.campana');
const pos = new Int16Array(M * (N + 1));                     // pos[c * (N + 1) + n]
const sube = new Uint16Array(N * (2 * N + 1)), baja = new Uint16Array(N * (2 * N + 1));
let ctx, w = 0, h = 0, dpr = 1, dibujados = 0, visto = N, semilla = 400, cuadro = 0;

function simula() {
  sube.fill(0); baja.fill(0);
  const azar = mulberry32(semilla);
  for (let c = 0; c < M; c++) {
    const r = c < notas.length ? mulberry32(notas[c].semilla) : azar, base = c * (N + 1);
    let x = 0; pos[base] = 0;
    for (let n = 0; n < N; n++) {
      const k = n * (2 * N + 1) + x + N;
      if (r() < .5) { sube[k]++; x++; } else { baja[k]++; x--; }
      pos[base + n + 1] = x;
    }
  }
}

/* La nube: cada tramo de la red se pinta una vez, más oscuro cuantos más caminantes pasan por él. */
const NIVELES = 11;
function pintaNube(desde, hasta) {
  const px = w / N, py = h / (2 * Y), cubos = Array.from({ length: NIVELES }, () => new Path2D());
  for (let n = desde; n < hasta; n++) for (let x = -Math.min(n, Y); x <= Math.min(n, Y); x++) {
    const k = n * (2 * N + 1) + x + N, s = sube[k], b = baja[k];
    for (const [c, d] of [[s, 1], [b, -1]]) if (c) {
      const p = cubos[Math.min(NIVELES - 1, Math.floor(Math.log2(c)))];
      p.moveTo(n * px, (Y - x) * py); p.lineTo((n + 1) * px, (Y - x - d) * py);
    }
  }
  cubos.forEach((p, i) => { ctx.globalAlpha = Math.min(1, .1 + .98 * (i / (NIVELES - 1)) ** .95); ctx.stroke(p); });
}
function mide() {
  const r = plano.getBoundingClientRect(); w = r.width - 2; h = r.height - 2; dpr = Math.min(devicePixelRatio || 1, 2);
  lienzo.width = w * dpr; lienzo.height = h * dpr; ctx = lienzo.getContext('2d'); ctx.scale(dpr, dpr);
  ctx.strokeStyle = getComputedStyle(document.documentElement).getPropertyValue('--nube'); ctx.lineWidth = Math.max(.6, Math.min(1, w / 1100)); ctx.lineCap = 'round';
}

/* La campana */
const erf = z => { const t = 1 / (1 + .3275911 * Math.abs(z)), v = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - .284496736) * t + .254829592) * t * Math.exp(-z * z); return z < 0 ? -v : v; };
const bonito = v => { const e = 10 ** Math.floor(Math.log10(v)); return [1, 2, 5, 10].find(m => m * e >= v) * e; };
const menos = s => String(s).replace('-', '−');
let marcas = [];
function cuenta(n) {
  n = Math.max(2, 2 * Math.round(n / 2));                    // en los pasos pares todos están en un número par
  const K = Math.floor((Y + ANCHO / 2) / ANCHO), barras = new Uint16Array(2 * K + 1), s = Math.sqrt(n);
  let suma = 0, cuad = 0;
  for (let c = 0; c < M; c++) { const x = pos[c * (N + 1) + n]; suma += x; cuad += x * x; const k = Math.round(x / ANCHO) + K; if (k >= 0 && k <= 2 * K) barras[k]++; }
  let chi = 0, usadas = 0;
  const pico = M * (erf(ANCHO / 2 / s / Math.SQRT2)), escala = Math.max(pico, ...barras) * 1.22, X = v => (100 * v / escala).toFixed(2);
  barras.forEach((o, i) => { const a = (i - K) * ANCHO, e = M / 2 * (erf((a + ANCHO / 2) / s / Math.SQRT2) - erf((a - ANCHO / 2) / s / Math.SQRT2)); if (e >= 5) { chi += (o - e) ** 2 / e; usadas++; } });
  // de abajo arriba: la posición crece hacia arriba y la «y» del SVG hacia abajo
  $('.barras', campana).setAttribute('d', escalera(barras, K, X));
  let g = ''; for (let y = -Y; y <= Y; y += 1) { const v = M * ANCHO * Math.exp(-y * y / (2 * n)) / (s * Math.sqrt(2 * Math.PI)); g += `${g ? 'L' : 'M'}${X(Math.min(v, escala * 1.2))} ${y}`; }
  $('.normal', campana).setAttribute('d', g);
  const media = suma / M, sigma = Math.sqrt(cuad / M - media * media), paso = bonito(escala / 3.2);
  $('#e-media').textContent = menos(media.toFixed(2)); $('#e-sigma').textContent = sigma.toFixed(2);
  $('#e-chi').textContent = usadas > 1 ? `${chi.toFixed(1)} / ${usadas - 1}` : '–'; $('#paso').textContent = n;
  marcas.forEach(m => m.remove()); marcas = [];
  for (let v = 0; v < escala; v += paso / 5) {
    const mayor = Math.abs(v / paso - Math.round(v / paso)) < 1e-6, p = `${X(v)}%`;
    if (v) for (const c of ['x', 'x2']) { const i = document.createElement('i'); i.className = `marca ${c}${mayor ? ' mayor' : ''}`; i.style.left = p; marcas.push(i); }
    if (mayor && v && v < escala * .93) { const t = document.createElement('span'); t.className = 'cifra x'; t.style.left = p; t.textContent = Math.round(v); marcas.push(t); }
  }
  campana.append(...marcas);
}
const escalera = (b, K, X) => {
  let d = `M0 ${(K + .5) * ANCHO}`;
  for (let i = 0; i <= 2 * K; i++) { const y = -((i - K) * ANCHO); d += `H${X(b[i])}V${(y - ANCHO / 2).toFixed(1)}`; }
  return d + 'H0Z';
};

/* Animación: la nube avanza y la campana se ensancha con ella. */
const caminos = $$('.camino', plano), finales = $('.finales');
const hasta = n => { caminos.forEach(c => { c.style.clipPath = n >= N ? '' : `inset(-5% ${100 - 100 * n / N}% -5% 0)`; }); finales.classList.toggle('llegaron', n >= N); };
function lanza() {
  cancelAnimationFrame(cuadro); simula(); mide(); dibujados = 0;
  if (quieto) { pintaNube(0, N); dibujados = N; hasta(N); return cuenta(N); }
  const t0 = performance.now(), dura = 2600;
  const anda = t => {
    const f = Math.min(1, Math.max(0, (t - t0) / dura)), n = Math.round(N * (1 - (1 - f) ** 2.2));
    if (n > dibujados) { pintaNube(dibujados, n); dibujados = n; hasta(n); if (visto === N) cuenta(n); }
    if (n < N) cuadro = requestAnimationFrame(anda);
  };
  cuadro = requestAnimationFrame(anda);
}
const repinta = () => { mide(); pintaNube(0, dibujados); };

luz(repinta);
lanza();
$('#lanza').addEventListener('click', () => { semilla = Math.floor(Math.random() * 1e9); visto = N; lanza(); });
let reloj = 0, previo = innerWidth;
addEventListener('resize', () => { if (innerWidth === previo) return; previo = innerWidth; clearTimeout(reloj); reloj = setTimeout(repinta, 150); });

/* Señalar un paso: la campana de ese momento */
const senala = e => {
  const r = plano.getBoundingClientRect(); visto = Math.min(dibujados, Math.max(2, Math.round((e.clientX - r.left) / r.width * N)));
  hilo.hidden = false; hilo.style.left = `${100 * visto / N}%`; cuenta(visto);
};
plano.addEventListener('pointermove', senala); plano.addEventListener('pointerdown', senala);
plano.addEventListener('pointerleave', () => { visto = N; hilo.hidden = true; cuenta(dibujados); });

/* La nota y su caminante se señalan mutuamente */
for (const x of $$('[data-nota]')) {
  const igual = $$(`[data-nota="${CSS.escape(x.dataset.nota)}"]`);
  const marca = si => { document.body.classList.toggle('senalando', si); igual.forEach(o => o.classList.toggle('esta', si)); };
  x.addEventListener('pointerenter', () => marca(true)); x.addEventListener('pointerleave', () => marca(false));
  x.addEventListener('focusin', () => marca(true)); x.addEventListener('focusout', () => marca(false));
}
