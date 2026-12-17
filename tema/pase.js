// Presenta las láminas: una a la vez y paso por paso, con el caminante del mapa como avance.
// Sin JavaScript (o en un teléfono de pie) la presentación se lee de corrido, como una nota.
import { $, $$, pasosDe } from './comun.js';

const raiz = document.documentElement, lams = $$('section.lam'), N = lams.length;
const quieto = matchMedia('(prefers-reduced-motion: reduce)').matches;
const entre = (a, x, b) => Math.max(a, Math.min(x, b));

/* ---------------------------------------------------------------- pasos: «2-4,6», «3-» */
const leidos = new Map();
const tramos = t => leidos.get(t) ?? leidos.set(t, t.split(',').map(x => { const [a, b] = x.split('-'); return [+a || 1, b === undefined ? +a : +b || Infinity]; })).get(t);
const ve = (t, s) => tramos(t).some(([a, b]) => a <= s && s <= b);
const pasos = lams.map(l => tramos(l.dataset.pasos).flatMap(([a, b]) => Array.from({ length: b - a + 1 }, (_, i) => a + i)));

const pinta = (l, s, avisa = false) => {
  for (const t of $$('[data-p], [data-s], [data-a]', l)) {
    const { p, s: existe, a } = t.dataset, c = t.classList, antes = c.contains('tapada') || c.contains('fuera');
    if (p) c.toggle('tapada', !ve(p, s));
    if (existe) c.toggle('fuera', !ve(existe, s));
    if (a) c.toggle('ahora', ve(a, s));
    c.toggle('nuevo', avisa && antes && !c.contains('tapada') && !c.contains('fuera'));
  }
};

/* ---------------------------------------------------------------- que todo quepa */
// Primero se achican las figuras y después la letra, igual en todos los pasos: al avanzar nada brinca.
const acomodadas = new WeakMap();
const portada = l => {                                                  // el título, tan grande como quepa sobre el mapa
  const p = $('.plano', l), oculta = !l.classList.contains('esta'); if (oculta) l.classList.add('midiendo');
  for (let t = 1; t >= .4; t -= .04) { l.style.setProperty('--t', t); if (p.scrollHeight <= p.clientHeight + 1 && p.scrollWidth <= p.clientWidth + 1) break; }
  if (oculta) l.classList.remove('midiendo');
};
const acomoda = l => {
  if (l.matches('.es-portada') && modo === 'pase') portada(l);
  const c = $('.cosas', l), sello = `${innerWidth}×${innerHeight}`;
  if (!c || acomodadas.get(l) === sello || (modo !== 'pase' && acomodadas.has(l))) return;
  acomodadas.set(l, sello); l.classList.add('midiendo', 'todo');
  c.removeAttribute('style'); l.style.setProperty('--f', 1); c.classList.remove('desborda');
  for (const t of $$('pre, .rueda, .ec-caja', c)) {                    // lo que es demasiado ancho
    t.style.fontSize = ''; const cabe = t.parentElement.closest('.columna, .recuadro, .cosas').clientWidth, pide = Math.max(t.scrollWidth, t.firstElementChild?.scrollWidth ?? 0);
    if (pide > cabe + 1) t.style.fontSize = `${Math.max(.45, .99 * cabe / pide) * parseFloat(getComputedStyle(t).fontSize) / parseFloat(getComputedStyle(t.parentElement).fontSize)}em`;
  }
  l.classList.remove('todo');
  const mios = pasos[lams.indexOf(l)], vistos = new Set(), cambian = $$('[data-s]', c);
  const claves = mios.filter(s => { const f = cambian.map(t => +ve(t.dataset.s, s)).join(''); return !vistos.has(f) && vistos.add(f); });
  const conFiguras = !!$('.lamina, img', c);
  const aplica = t => {
    l.style.setProperty('--f', conFiguras ? 1 - .6 * Math.min(1, t / .6) : 1);
    c.style.setProperty('--k', conFiguras ? (t < .25 ? 1 : 1 - .5 * (t - .25) / .75) : 1 - .5 * t);
  };
  const sobra = () => Math.max(...claves.map(s => { pinta(l, s); return c.scrollHeight - c.clientHeight; })), cabe = () => sobra() <= 2;
  const exceso = sobra();
  if (exceso > 2) {
    let a = 0, b = 1;
    for (let i = 0; i < 7; i++) { const m = (a + b) / 2; aplica(m); if (cabe()) b = m; else a = m; }
    aplica(b); if (b === 1 && !cabe()) { if (exceso < .03 * c.clientHeight) aplica(0); else c.classList.add('desborda'); }
  }
  if (claves.length > 1 && !$(':scope > .aire', c) && !l.matches('.a-t, .a-b')) {
    const altos = claves.map(s => { pinta(l, s); const h = [...c.children].filter(x => x.getClientRects().length); return h.length ? h.at(-1).getBoundingClientRect().bottom - h[0].getBoundingClientRect().top : 0; });
    c.style.setProperty('--alto', `${Math.max(0, (c.getBoundingClientRect().height - Math.max(...altos)) / 3) / parseFloat(getComputedStyle(raiz).fontSize)}rem`);
  }
  const i = lams.indexOf(l); pinta(l, i === k ? mios[j] : mios[0]); l.classList.remove('midiendo');
};

/* ---------------------------------------------------------------- el caminante */
const ps = pasosDe(document.body.dataset.pasos), X = [0]; for (const p of ps) X.push(X[X.length - 1] + p);
const marco = $('.mapa .marco'), aqui = $('.aqui'), visto = $('#visto rect'), caja = $('.vuelo svg').viewBox.baseVal;
const enY = f => { const x = f * ps.length, i = Math.min(ps.length - 1, Math.floor(x)); return X[i] + (X[i + 1] - X[i]) * (x - i); };
const pon = f => { aqui.style.left = `${100 * f}%`; aqui.style.top = `${100 * (-enY(f) - caja.y) / caja.height}%`; visto.setAttribute('width', f * ps.length + 9); };
let f0 = 0, cuadro = 0;
const camina = (f, salta) => {                                          // por el camino, no en línea recta
  cancelAnimationFrame(cuadro);
  if (quieto || salta || f === f0) { f0 = f; return pon(f); }
  const de = f0, t0 = performance.now(), dura = Math.min(900, 300 + 2400 * Math.abs(f - de));
  const anda = t => { const u = entre(0, (t - t0) / dura, 1); f0 = de + (f - de) * (1 - (1 - u) ** 3); pon(f0); if (u < 1) cuadro = requestAnimationFrame(anda); };
  cuadro = requestAnimationFrame(anda);
};

/* ---------------------------------------------------------------- moverse */
let k = 0, j = 0, modo = raiz.classList.contains('pase') ? 'pase' : 'leer';
const secciones = $$('main > section.n1:not(.lam)'), nombres = $$('.tramos a'), vas = $('.vas'), van = $('.van'), globo = $('.mapa .globo');
const titulo = i => { const t = $('.plano > .titulo:not(.fuera)', lams[i]) ?? $('.plano h1', lams[i]), c = t?.cloneNode(true); c?.querySelectorAll('.cual, .num, .leer').forEach(x => x.remove()); c?.querySelectorAll('[id]').forEach(x => x.removeAttribute('id')); return c?.innerHTML.trim() ?? ''; };
const direccion = () => (k || j ? `#l${k + 1}${j ? `.${j + 1}` : ''}` : location.pathname + location.search);

const ir = (a, b = 0, { avisa = false, salta = false, apunta = true } = {}) => {
  a = entre(0, a, N - 1); b = entre(0, b, pasos[a].length - 1);
  if (a !== k) lams[k].classList.remove('esta');
  k = a; j = b; const l = lams[k]; l.classList.add('esta');
  if (modo === 'leer') return;
  acomoda(l); pinta(l, pasos[k][j], avisa);
  raiz.classList.toggle('en-portada', modo === 'pase' && l.matches('.es-portada')); raiz.classList.toggle('en-seccion', modo === 'pase' && l.matches('.es-seccion:not(:has(.cosas))'));
  camina(Math.min(1, (k + j / pasos[k].length) / Math.max(1, N - 1)), salta);
  const s = secciones.findIndex(x => x.contains(l)); nombres.forEach((x, i) => x.classList.toggle('actual', i === s));
  vas.innerHTML = l.matches('.es-portada') ? (matchMedia('(hover: hover)').matches ? 'Avanza con las flechas o con un clic' : innerHeight > innerWidth ? 'Gira el teléfono; desliza para avanzar' : 'Desliza para avanzar') : s >= 0 && nombres[s] ? `<span class="num">${$('b', nombres[s])?.textContent ?? ''}</span>${$('.nombre', nombres[s]).innerHTML}` : '';
  van.textContent = `${k + 1} / ${N}`; $('[data-ve="-1"]').disabled = !k && !j; $('[data-ve="1"]').disabled = k === N - 1 && j === pasos[k].length - 1;
  if (apunta) history.replaceState(null, '', direccion());
  const otra = lams[k + 1]; if (otra && modo === 'pase') (window.requestIdleCallback ?? setTimeout)(() => modo === 'pase' && acomoda(otra));
};
const sigue = () => j < pasos[k].length - 1 ? ir(k, j + 1, { avisa: true }) : k < N - 1 && ir(k + 1);
const atras = () => j > 0 ? ir(k, j - 1) : k > 0 && ir(k - 1, Infinity);
// #l7, #l7.2, #s3 o cualquier cosa que esté dentro de una lámina
const busca = h => {
  const m = /^#l(\d+)(?:\.(\d+))?$/.exec(h); if (m) return +m[1] <= N ? [m[1] - 1, (m[2] || 1) - 1] : null;
  const e = h.length > 1 && document.getElementById(decodeURIComponent(h.slice(1))); if (!e || !e.closest('main')) return null;
  const i = lams.findIndex(l => l === e || l.contains(e) || e.contains(l)); return i < 0 ? null : [i, e.closest('.lam') && e !== lams[i] ? Infinity : 0];
};

/* ---------------------------------------------------------------- presentar, ver todas, leer */
// las miniaturas llenan el renglón: de unos 290 px, o dos por renglón en un teléfono
const reparte = () => {
  const m = $('main'), e = getComputedStyle(m), an = m.clientWidth - parseFloat(e.paddingLeft) - parseFloat(e.paddingRight), n = Math.max(2, Math.round((an + 20) / 310));
  raiz.style.setProperty('--z', ((an - 20 * (n - 1)) / n - .5) / (parseFloat(getComputedStyle(raiz).getPropertyValue('--W')) * parseFloat(getComputedStyle(raiz).fontSize)));
};
const avisaMedidas = () => document.dispatchEvent(new Event('medidas'));
const cambia = (m, donde) => {
  const antes = modo;
  if (antes === 'leer' && m !== 'leer' && !donde) {                     // desde la lámina que ibas leyendo
    const i = lams.findLastIndex(l => l.getClientRects().length && l.getBoundingClientRect().top < innerHeight * .4); donde = [scrollY < 200 || i < 0 ? 0 : i, 0];
  }
  modo = m; try { sessionStorage.setItem('todas', m === 'todas' ? location.pathname : ''); if (m !== 'todas') sessionStorage.setItem('modo', m); } catch { /* sin memoria de la pestaña */ }
  raiz.classList.add('sin-mover'); raiz.classList.remove('quieta'); raiz.classList.toggle('pase', m !== 'leer'); raiz.classList.toggle('todas', m === 'todas');
  $$('[data-modo]').forEach(b => b.setAttribute('aria-pressed', b.dataset.modo === m));
  for (const l of lams) if (m === 'todas') { l.tabIndex = 0; l.setAttribute('role', 'button'); l.setAttribute('aria-label', `Lámina ${l.dataset.n}`); } else { l.removeAttribute('tabindex'); l.removeAttribute('role'); l.removeAttribute('aria-label'); }
  if (m === 'leer') {
    lams.forEach((l, i) => pinta(l, pasos[i].at(-1))); history.replaceState(null, '', location.pathname + location.search); raiz.classList.remove('en-portada', 'en-seccion');
    const l = lams.slice(k).find(x => x.getClientRects().length); scrollTo({ top: k && l ? l.getBoundingClientRect().top + scrollY - 90 : 0, behavior: 'instant' });
  } else ir(...(donde ?? [k, j]), { salta: true });
  if (m === 'todas') { reparte(); lams.forEach((l, i) => { acomoda(l); pinta(l, pasos[i].at(-1)); }); lams[k].scrollIntoView({ block: 'center', behavior: 'instant' }); } else if (m === 'pase') scrollTo({ top: 0, behavior: 'instant' });
  avisaMedidas(); requestAnimationFrame(() => requestAnimationFrame(() => raiz.classList.remove('sin-mover')));
};
for (const b of $$('[data-modo]')) b.addEventListener('click', () => { cambia(b.dataset.modo); b.blur(); });
const completa = $('#completa');
const pantalla = async () => {
  if (document.fullscreenElement) return document.exitFullscreen();
  if (modo !== 'pase') cambia('pase');
  try { await raiz.requestFullscreen(); await screen.orientation?.lock?.('landscape'); } catch { /* no todos los aparatos dejan */ }
};
if (!document.fullscreenEnabled) completa.hidden = true;
completa.addEventListener('click', () => { pantalla(); completa.blur(); });
document.addEventListener('fullscreenchange', () => { completa.textContent = document.fullscreenElement ? 'Salir de pantalla completa' : 'Pantalla completa'; });

/* ---------------------------------------------------------------- teclas, clic, rueda y dedo */
let reloj = 0;
const despierta = () => { raiz.classList.remove('quieta'); clearTimeout(reloj); reloj = setTimeout(() => modo === 'pase' && raiz.classList.add('quieta'), 2200); };
const duerme = () => { clearTimeout(reloj); raiz.classList.add('quieta'); };
addEventListener('pointermove', e => { if (Math.abs(e.movementX) + Math.abs(e.movementY) > 2) despierta(); });
const ocupada = () => $('dialog[open]');

addEventListener('keydown', e => {
  if (e.ctrlKey || e.metaKey || e.altKey || ocupada() || e.target.matches('input, textarea, select')) return;
  const t = e.key;
  if (modo === 'leer') { if (/^p$/i.test(t)) { e.preventDefault(); cambia('pase'); } return; }
  if (/^f$/i.test(t)) { e.preventDefault(); return pantalla(); }
  if (modo === 'todas') {
    const porFila = Math.max(1, lams.filter(l => Math.abs(l.getBoundingClientRect().top - lams[k].getBoundingClientRect().top) < 4).length);
    const d = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: porFila, ArrowUp: -porFila, Home: -N, End: N }[t];
    if (d) { e.preventDefault(); ir(k + d, 0, { apunta: false }); pinta(lams[k], pasos[k].at(-1)); lams[k].scrollIntoView({ block: 'nearest' }); lams[k].focus({ preventScroll: true }); }
    else if (['Enter', ' ', 'Escape', 'o', 'O'].includes(t) && !e.target.closest('a, button')) { e.preventDefault(); const i = lams.indexOf(document.activeElement); cambia('pase', [i < 0 ? k : i, 0]); }
    return;
  }
  if ((t === ' ' || t === 'Enter') && e.target.closest('a, button, summary')) return;
  const hace = { ArrowRight: sigue, ArrowDown: sigue, PageDown: sigue, Enter: sigue, ' ': e.shiftKey ? atras : sigue, ArrowLeft: atras, ArrowUp: atras, PageUp: atras, Backspace: atras,
    Home: () => ir(0), End: () => ir(N - 1, Infinity), o: () => cambia('todas'), O: () => cambia('todas'), Escape: () => cambia('todas') }[t];
  if (!hace) return;
  e.preventDefault(); if (!['o', 'O', 'Escape'].includes(t)) duerme(); hace();
});

let deslizo = false, toque = null;
document.addEventListener('click', e => {
  if (deslizo) { deslizo = false; return; }
  const a = e.target.closest('a[href^="#"]');
  if (a) {
    const d = busca(a.hash); if (!d || a.matches('.saltar')) return;
    if (a.matches('.cual')) { e.preventDefault(); return cambia('pase', [d[0], 0]); }
    if (modo !== 'pase') return;
    e.preventDefault(); if (d[0] === k && !a.matches('.ref')) return;
    history.pushState(null, '', a.hash); return ir(...d);
  }
  if (modo === 'todas') { const l = e.target.closest('.lam'); if (l) cambia('pase', [lams.indexOf(l), 0]); return; }
  if (modo !== 'pase' || !e.target.closest('main, html') || e.target.closest('a, button, summary, dialog, .membrete, .mapa, .lienzo, #barrita') || String(getSelection())) return;
  e.clientX < innerWidth * .22 ? atras() : sigue();
});
addEventListener('popstate', () => { const d = busca(location.hash); if (modo === 'pase') ir(...(d ?? [0, 0]), { apunta: false }); });
for (const a of $$('main a[href^="http"]')) { a.target = '_blank'; a.rel = 'noopener'; }        // en plena plática, los enlaces de afuera van en otra pestaña

addEventListener('pointerdown', e => { deslizo = false; toque = modo === 'pase' && e.pointerType !== 'mouse' && e.isPrimary && !e.target.closest('.mapa, dialog') ? [e.clientX, e.clientY] : null; });
addEventListener('pointerup', e => {
  if (!toque) return;
  const x = e.clientX - toque[0], y = e.clientY - toque[1]; toque = null;
  if (Math.abs(x) > 45 && Math.abs(x) > 1.4 * Math.abs(y)) { deslizo = true; setTimeout(() => { deslizo = false; }, 60); x < 0 ? sigue() : atras(); }
});
let ultima = 0, suma = 0, libre = true;                                  // la rueda avanza una por gesto, no veinte
addEventListener('wheel', e => {
  if (modo !== 'pase' || e.ctrlKey || ocupada() || e.target.closest?.('.desborda')) return;
  const t = performance.now(), d = (Math.abs(e.deltaY) > Math.abs(e.deltaX) ? e.deltaY : e.deltaX) * (e.deltaMode ? 30 : 1);
  if (t - ultima > 160 || suma * d < 0) { suma = 0; libre = true; }
  ultima = t; suma += d;
  if (Math.abs(suma) > (libre ? 40 : 650)) { libre = false; suma = 0; duerme(); d > 0 ? sigue() : atras(); }
}, { passive: true });

for (const b of $$('[data-ve]')) b.addEventListener('click', () => { b.dataset.ve > 0 ? sigue() : atras(); b.blur(); });
const enMarco = e => { const r = marco.getBoundingClientRect(); return entre(0, Math.round((e.clientX - r.left) / r.width * (N - 1)), N - 1); };
marco.addEventListener('pointermove', e => {
  if (modo !== 'pase') return;
  const i = enMarco(e), r = marco.getBoundingClientRect(), x = i / Math.max(1, N - 1) * r.width;
  globo.innerHTML = `${i + 1} · ${titulo(i) || 'sin título'}`; globo.classList.toggle('hay', !e.target.closest('.tramos a'));
  globo.style.left = `${entre(globo.offsetWidth / 2, x, r.width - globo.offsetWidth / 2)}px`;
  if (e.buttons && i !== k && !e.target.closest('.tramos a')) ir(i);
});
marco.addEventListener('pointerdown', e => { if (modo === 'pase' && !e.target.closest('.tramos a')) ir(enMarco(e)); });

/* ---------------------------------------------------------------- al leer: volver a un paso que ya no está en la lámina */
lams.forEach((l, i) => {
  if (!('cambia' in l.dataset) || pasos[i].length < 2) return;
  const d = document.createElement('p'); d.className = 'repaso'; let s = pasos[i].length - 1;
  d.innerHTML = '<button type="button">Paso anterior</button><span></span><button type="button">Siguiente</button>'; const [a, n, b] = d.children;
  const di = () => { pinta(l, pasos[i][s]); n.textContent = `${s + 1} de ${pasos[i].length}`; a.disabled = !s; b.disabled = s === pasos[i].length - 1; };
  a.addEventListener('click', () => { s--; di(); }); b.addEventListener('click', () => { s++; di(); }); n.textContent = `${s + 1} de ${s + 1}`; b.disabled = true; l.append(d);
});

/* ---------------------------------------------------------------- empezar */
let espera = 0;
addEventListener('resize', () => { clearTimeout(espera); espera = setTimeout(() => { if (modo === 'pase') ir(k, j, { salta: true, apunta: false }); else if (modo === 'todas') reparte(); }, 90); });
addEventListener('beforeprint', () => { const m = modo; if (m !== 'pase') { raiz.classList.add('pase'); modo = 'pase'; } lams.forEach((l, i) => { if (!acomodadas.has(l)) acomoda(l); pinta(l, pasos[i].at(-1)); }); modo = m; raiz.classList.toggle('pase', m !== 'leer'); });
addEventListener('afterprint', () => { if (modo === 'pase') pinta(lams[k], pasos[k][j]); avisaMedidas(); });
raiz.classList.add('sin-mover');
const inicio = busca(location.hash);
$$('[data-modo]').forEach(b => b.setAttribute('aria-pressed', b.dataset.modo === modo));
let veia = false; try { veia = performance.getEntriesByType('navigation')[0]?.type === 'reload' && sessionStorage.getItem('todas') === location.pathname; } catch { /* sin memoria de la pestaña */ }
if (veia) cambia('todas', inicio ?? [0, 0]);                             // al recargar, se queda viendo todas
else if (modo === 'pase') {
  ir(...(inicio ?? [0, 0]), { salta: true, apunta: false }); despierta();
  document.fonts.ready.then(() => { acomodadas.delete(lams[k]); ir(k, j, { salta: true, apunta: false }); requestAnimationFrame(() => raiz.classList.remove('sin-mover')); });
} else { raiz.classList.remove('sin-mover'); if (inicio && /\.\d+$/.test(location.hash)) lams[inicio[0]].scrollIntoView(); }
