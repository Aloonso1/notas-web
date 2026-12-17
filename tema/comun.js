// Lo que comparten la portada y las notas.
export const $ = (q, d = document) => d.querySelector(q), $$ = (q, d = document) => [...d.querySelectorAll(q)];
export const recuerda = k => { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } };
export const guarda = (k, v) => { try { v === null ? localStorage.removeItem(k) : localStorage.setItem(k, JSON.stringify(v)); } catch { /* sin memoria */ } };

/** Interruptor Papel / Pizarrón. */
export function luz(alCambiar = () => {}) {
  const raiz = document.documentElement, botones = [...document.querySelectorAll('[data-luz]')];
  const pinta = () => {
    const t = raiz.dataset.tema;
    botones.forEach(b => b.setAttribute('aria-pressed', b.dataset.luz === t));
    document.querySelector('meta[name=theme-color]')?.setAttribute('content', t === 'pizarron' ? '#17231f' : '#fbfcfd');
  };
  for (const b of botones) b.addEventListener('click', () => {
    raiz.dataset.tema = b.dataset.luz;
    try { localStorage.setItem('luz', b.dataset.luz); } catch { /* sin memoria */ }
    pinta(); alCambiar(b.dataset.luz);
  });
  pinta();
}

/** Pasos ±1 guardados en hexadecimal. */
export const pasosDe = hex => [...(hex || '')].flatMap(c => [8, 4, 2, 1].map(b => parseInt(c, 16) & b ? 1 : -1));

/** El mismo generador que usa el motor en Python. */
export function mulberry32(a) {
  return () => {
    a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), a | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
