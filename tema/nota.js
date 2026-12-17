// Lectura de una nota: el caminante avanza contigo, las referencias se asoman y las
// gráficas de ROOT se pueden explorar. Sin JavaScript la nota se lee igual.
import { $, $$, luz, pasosDe, guarda, recuerda } from './comun.js';
import { dibuja, graficas } from './graficas.js';

luz();
const datos = JSON.parse($('#datos').textContent);
const quieto = matchMedia('(prefers-reduced-motion: reduce)').matches;

/* ---------------------------------------------------------------- el caminante y el avance */
const barra = $('.barra');
if (barra) {
  const ps = pasosDe(document.body.dataset.pasos), N = ps.length;
  const X = [0]; for (const p of ps) X.push(X[X.length - 1] + p);
  const total = datos.secciones.reduce((s, x) => s + x.min, 0);
  const secs = datos.secciones.map(s => ({ ...s, el: document.getElementById(s.id) })).filter(s => s.el);
  let ini = 0; for (const s of secs) { s.ini = ini; ini += s.min; }
  const riel = $('.riel'), punto = $('.riel .punto'), globo = $('.globo'), leido = $('#leido rect');
  const svg = $('.riel svg'), caja = svg.viewBox.baseVal;
  for (const s of secs) if (s.ini) riel.insertAdjacentHTML('beforeend', `<i class="marca" style="left:${100 * s.ini / total}%"></i>`);
  const rotulo = $('.donde .seccion'), boton = $('.donde'), panel = $('#contenido'), mapa = $('.mapa');
  const cierra = () => { if (panel) { panel.hidden = true; boton.setAttribute('aria-expanded', 'false'); } };
  const enlaces = new Map();
  for (const a of $$('.indice a, #contenido a')) {
    const id = decodeURIComponent(a.hash.slice(1));
    (enlaces.get(id) || enlaces.set(id, []).get(id)).push(a);
  }
  const titulos = [...enlaces.keys()].map(id => document.getElementById(id)).filter(Boolean);
  let topes = [], fin = 0;
  const mide = () => {
    topes = secs.map(s => s.el.getBoundingClientRect().top + scrollY);
    fin = $('#texto').getBoundingClientRect().bottom + scrollY;
  };
  const enY = f => { const k = f * N, i = Math.min(N - 1, Math.floor(k)); return X[i] + (X[i + 1] - X[i]) * (k - i); };
  const pon = (el, f) => { el.style.left = `${100 * f}%`; el.style.top = `calc(.42rem + (100% - .84rem) * ${(-enY(f) - caja.y) / caja.height})`; };
  // de la posición en la página al minuto de lectura, sección por sección
  const avance = y => {
    if (y <= topes[0]) return 0;
    for (let i = secs.length - 1; i >= 0; i--) if (y >= topes[i]) {
      const hasta = i + 1 < topes.length ? topes[i + 1] : fin;
      return Math.min(1, (secs[i].ini + secs[i].min * Math.min(1, (y - topes[i]) / (hasta - topes[i]))) / total);
    }
    return 0;
  };
  const alRevés = f => {
    const m = f * total; let i = secs.length - 1;
    while (i > 0 && secs[i].ini > m) i--;
    const hasta = i + 1 < topes.length ? topes[i + 1] : fin;
    return topes[i] + (hasta - topes[i]) * (m - secs[i].ini) / secs[i].min;
  };
  const lugar = recuerda(`lugar:${datos.slug}`);              // se lee antes de empezar a apuntar el avance de hoy
  let actual = null, pendiente = false, ultimo = 0, movido = false;
  const pinta = () => {
    pendiente = false;
    const visible = mapa.getBoundingClientRect().bottom < 40;
    if (barra.classList.contains('visible') !== visible) {
      barra.classList.toggle('visible', visible); barra.inert = !visible;
      if (!visible) cierra();
    }
    const lejos = scrollY + innerHeight >= document.documentElement.scrollHeight - 4;
    const y = scrollY + Math.min(innerHeight * .3, 260), f = lejos ? 1 : avance(y);
    leido.setAttribute('width', f * N); pon(punto, f);
    let cual = null;
    for (const t of titulos) { if (t.getBoundingClientRect().top < innerHeight * .34) cual = t; else if (cual) break; }
    if (cual !== actual) {
      for (const id of [actual?.id]) (enlaces.get(id) || []).forEach(a => a.removeAttribute('aria-current'));
      (enlaces.get(cual?.id) || []).forEach(a => a.setAttribute('aria-current', 'true'));
      $$('.indice li.abierta').forEach(l => l.classList.remove('abierta'));
      const a = (enlaces.get(cual?.id) || []).find(a => a.closest('.indice'));
      if (a) a.closest('.indice > ol > li').classList.add('abierta');
      const h = cual?.querySelector('h2,h3,h4');
      rotulo.innerHTML = h ? h.innerHTML.replace(/ id="[^"]*"/g, '') : panel ? 'Contenido' : '';
      actual = cual;
    }
    if (movido && f > .02 && Date.now() - ultimo > 800) { ultimo = Date.now(); guarda(`lugar:${datos.slug}`, f < .98 ? { f, id: cual?.id } : null); }
  };
  const pide = () => { if (!pendiente) { pendiente = true; requestAnimationFrame(pinta); } };
  addEventListener('scroll', () => { movido = true; pide(); }, { passive: true });
  new ResizeObserver(() => { mide(); pide(); }).observe(document.body);
  mide(); pinta();

  riel.addEventListener('pointermove', e => {
    const r = riel.getBoundingClientRect(), f = Math.min(1, Math.max(0, (e.clientX - r.left) / r.width));
    let i = secs.length - 1; while (i > 0 && secs[i].ini > f * total) i--;
    globo.textContent = panel ? secs[i].el.querySelector('h2,h3').innerText.trim() : `minuto ${Math.floor(f * total)}`;
    globo.style.left = `${Math.min(r.width - globo.offsetWidth / 2, Math.max(globo.offsetWidth / 2, f * r.width))}px`;
    if (e.buttons) scrollTo({ top: alRevés(f) - innerHeight * .28, behavior: 'instant' });
  });
  riel.addEventListener('pointerdown', e => {
    const r = riel.getBoundingClientRect(); riel.setPointerCapture(e.pointerId);
    scrollTo({ top: alRevés((e.clientX - r.left) / r.width) - innerHeight * .28, behavior: quieto ? 'instant' : 'smooth' });
  });

  if (panel) boton.addEventListener('click', () => { const abre = panel.hidden; panel.hidden = !abre; boton.setAttribute('aria-expanded', abre); if (abre) panel.querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest' }); });
  if (panel) {
    panel.addEventListener('click', e => { if (e.target.closest('a')) cierra(); });
    addEventListener('keydown', e => { if (e.key === 'Escape' && !panel.hidden) { cierra(); boton.focus(); } });
    document.addEventListener('pointerdown', e => { if (!panel.hidden && !e.target.closest('.panel, .donde')) cierra(); });
  }

  // «te quedaste aquí»: el punto del mapa vuelve a donde ibas
  const marco = $('.marco');
  if (lugar && lugar.f && (!panel || document.getElementById(lugar.id))) {
    const p = $('.marco .punto'), s = $('.marco svg'), v = s.viewBox.baseVal;
    const a = document.createElement('a');
    a.className = 'punto vuelve'; a.href = `#${panel ? lugar.id : 'texto'}`; a.innerHTML = '<span>sigue aquí</span>';
    if (!panel) a.addEventListener('click', e => { e.preventDefault(); scrollTo({ top: alRevés(lugar.f) - innerHeight * .28, behavior: quieto ? 'instant' : 'smooth' }); });
    a.style.left = `${100 * lugar.f}%`; a.style.top = `${100 * (-enY(lugar.f) - v.y) / v.height}%`;
    if (lugar.f > .8) a.classList.add('izquierda');
    p.remove(); marco.append(a);
  }
}

/* ---------------------------------------------------------------- referencias que se asoman */
if (matchMedia('(hover: hover)').matches) {
  let tarjeta = null, reloj = 0;
  const quita = () => { clearTimeout(reloj); tarjeta?.remove(); tarjeta = null; };
  const muestra = a => {
    const id = decodeURIComponent(a.hash.slice(1)), d = document.getElementById(id);
    if (!d || d.matches('section.n1, section.n2, section.n3')) return;
    const r = d.getBoundingClientRect();
    if (r.top > 60 && r.bottom < innerHeight) return;          // ya está a la vista
    quita();
    tarjeta = document.createElement('aside'); tarjeta.className = 'tarjeta'; tarjeta.setAttribute('role', 'tooltip');
    const c = d.cloneNode(true); c.removeAttribute('id'); c.querySelectorAll('[id]').forEach(x => x.removeAttribute('id'));
    c.classList.remove('viva'); c.querySelectorAll('.lienzo, .lectura').forEach(x => x.remove());
    tarjeta.append(c); document.body.append(tarjeta);
    const p = a.getClientRects()[0], an = tarjeta.offsetWidth, al = tarjeta.offsetHeight;
    tarjeta.style.left = `${Math.max(16, Math.min(innerWidth - an - 16, p.left - 24)) + scrollX}px`;
    tarjeta.style.top = `${(p.top > al + 30 ? p.top - al - 10 : p.bottom + 10) + scrollY}px`;
    tarjeta.addEventListener('pointerleave', quita);
  };
  for (const a of $$('a.ref, a.llamada')) {
    a.addEventListener('pointerenter', () => { clearTimeout(reloj); reloj = setTimeout(() => muestra(a), 140); });
    a.addEventListener('pointerleave', () => { clearTimeout(reloj); reloj = setTimeout(() => { if (!tarjeta?.matches(':hover')) quita(); }, 180); });
    a.addEventListener('click', quita);
  }
  addEventListener('keydown', e => { if (e.key === 'Escape') quita(); });
}

/* ---------------------------------------------------------------- copiar: código y fórmulas */
const aviso = document.createElement('div'); aviso.className = 'aviso-copia'; aviso.setAttribute('role', 'status'); document.body.append(aviso);
let apaga = 0;
const copia = async (texto, dicho) => {
  try { await navigator.clipboard.writeText(texto); aviso.textContent = dicho; } catch { aviso.textContent = 'El navegador no dejó copiar'; }
  aviso.classList.add('ver'); clearTimeout(apaga); apaga = setTimeout(() => aviso.classList.remove('ver'), 1500);
};
for (const e of $$('.ec-caja')) {
  e.title = 'Copiar LaTeX';
  e.addEventListener('click', () => { if (!String(getSelection()) && !document.documentElement.classList.contains('pase')) copia(e.parentElement.dataset.tex, 'LaTeX copiado'); });
}
for (const p of $$('pre.fuente')) {
  const c = document.createElement('div'); c.className = 'caja-fuente' + (p.classList.contains('larga') ? ' larga' : ''); p.replaceWith(c); p.classList.remove('larga'); c.append(p);
  const b = document.createElement('button'); b.type = 'button'; b.className = 'copia'; b.textContent = 'Copiar';
  b.addEventListener('click', () => copia($$('.l', p).length ? $$('.l', p).map(l => l.textContent).join('\n') : p.textContent, 'Código copiado'));
  c.append(b);
}

/* ---------------------------------------------------------------- vista grande */
const ventana = document.createElement('dialog'); ventana.className = 'grande';
ventana.innerHTML = '<div class="tela"></div><p class="pie"></p><button class="cierra" type="button">Cerrar</button>';
document.body.append(ventana);
$('.cierra', ventana).addEventListener('click', () => ventana.close());
ventana.addEventListener('click', e => { if (e.target === ventana || e.target.matches('.tela')) ventana.close(); });
ventana.addEventListener('close', () => { $('.tela', ventana).replaceChildren(); });
async function grande(f) {
  const im = $('.lamina img', f), tela = $('.tela', ventana);
  $('.pie', ventana).innerHTML = $('figcaption', f)?.innerHTML ?? '';
  const c = im.cloneNode(); c.removeAttribute('style'); c.removeAttribute('loading');
  // en un teléfono de pie, una gráfica ancha se ve más grande si se recorre de lado
  const w = +im.getAttribute('width') || im.naturalWidth, h = +im.getAttribute('height') || im.naturalHeight;
  const hoja = document.createElement('div'); hoja.className = 'ampliada'; hoja.append(c); tela.replaceChildren(hoja); ventana.showModal();
  const r = tela.getBoundingClientRect(); let k = Math.min(r.width / w, r.height / h);
  if (r.width < 700 && w > h) k = Math.max(k, Math.min(r.height * .62 / h, 2.1 * r.width / w));
  hoja.style.width = `${w * k}px`; hoja.style.height = `${h * k}px`;
  if (!f.dataset.lienzo || !matchMedia('(hover: hover)').matches) return;
  const caja = document.createElement('div'); caja.className = 'lienzo'; hoja.append(caja);
  try { await dibuja(f.dataset.lienzo, caja, w); hoja.classList.add('viva'); } catch { caja.remove(); }
}
for (const b of $$('.abre')) b.addEventListener('click', () => grande(b.closest('figure')));
graficas($$('figure[data-lienzo]'), grande);
