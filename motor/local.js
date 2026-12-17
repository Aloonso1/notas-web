// Barrita de la vista local: recarga sola y publica. No forma parte del sitio publicado.
const { ficha, pagina, fijas } = JSON.parse(document.getElementById('local').textContent);
const casa = Object.assign(document.createElement('div'), { id: 'barrita' }), dentro = casa.attachShadow({ mode: 'open' });
dentro.innerHTML = `<style>
  :host { position: fixed; z-index: 35; right: 1.2rem; bottom: 1.2rem; font: 400 14px/1.3 var(--eje); color: var(--tinta); }
  @media print { :host { display: none; } }
  div { display: flex; align-items: stretch; border: 1px solid var(--tinta); background: var(--papel); max-width: min(34rem, 100vw - 2.4rem); }
  p { margin: 0; padding: .62rem .9rem; color: var(--tinta-2); overflow-wrap: anywhere; }
  p.mal { color: var(--aqui); } a { color: var(--enlace); }
  button { all: unset; cursor: pointer; padding: .62rem .95rem; white-space: nowrap; border-left: 1px solid var(--tinta); color: var(--enlace); display: flex; align-items: center; }
  button.si { background: var(--tinta); color: var(--papel); }
  button:hover { background: var(--enlace); color: var(--papel); } button:focus-visible { outline: 2px solid var(--aqui); outline-offset: 2px; }
  button[disabled] { opacity: .45; pointer-events: none; } button[hidden] { display: none; }
</style><div><p role="status">Vista local</p><button id="vivas" hidden>${fijas === 1 ? 'Hacer interactiva 1 gráfica' : `Hacer interactivas ${fijas} gráficas`}</button><button id="late" class="si">Me late, publícala</button></div>`;
document.body.append(casa);
const p = dentro.querySelector('p'), late = dentro.querySelector('#late'), vivas = dentro.querySelector('#vivas');
const di = (t, mal = false) => { p.className = mal ? 'mal' : ''; p.replaceChildren(...[].concat(t)); };
const ocupa = si => { late.disabled = vivas.disabled = si; };
vivas.hidden = !fijas;
const pide = async (que, datos) => {
  ocupa(true);
  const r = await fetch(`/_local/${que}`, { method: 'POST', headers: { 'X-Ficha': ficha }, body: JSON.stringify(datos ?? {}) }).catch(() => null);
  if (!r?.ok) { di(r ? await r.text() || 'No se pudo' : 'La vista local está cerrada: vuelve a correr «web»', true); ocupa(false); }
};
late.addEventListener('click', () => { di('Publicando…'); pide('publicar'); });
vivas.addEventListener('click', () => { di('Ejecutando una copia del cuaderno…'); pide('vivas', { nota: pagina }); });

// al guardar, la página vuelve al mismo párrafo (o a la misma lámina), aunque arriba haya cambiado algo
const CLAVE = 'vista-local', secciones = () => [...document.querySelectorAll('main section[id]')];
const laminas = [...document.querySelectorAll('section.lam')], rotulo = l => { const t = l?.querySelector('.titulo')?.cloneNode(true); t?.querySelectorAll('.cual').forEach(x => x.remove()); return t?.textContent.trim(); };
const recarga = () => {
  const s = secciones().filter(x => x.getBoundingClientRect().top < 140).pop();
  sessionStorage.setItem(CLAVE, JSON.stringify({ pagina, y: scrollY, id: s?.id, resto: s ? -s.getBoundingClientRect().top : 0, lam: laminas.findIndex(l => l.matches('.pase .esta')), rotulo: rotulo(document.querySelector('.pase .lam.esta')) }));
  location.reload();
};
try {
  const v = JSON.parse(sessionStorage.getItem(CLAVE)); sessionStorage.removeItem(CLAVE);
  if (v?.pagina === pagina && v.rotulo && rotulo(laminas[v.lam]) !== v.rotulo) {       // agregaste o quitaste láminas antes de esta
    const i = laminas.map((l, i) => i).filter(i => rotulo(laminas[i]) === v.rotulo).sort((a, b) => Math.abs(a - v.lam) - Math.abs(b - v.lam))[0];
    if (i >= 0) location.replace(`#l${i + 1}${/\.\d+$/.exec(location.hash)?.[0] ?? ''}`);
  }
  if (v?.pagina === pagina && v.y > 0) {
    history.scrollRestoration = 'manual'; let intentos = 0, mio = null;
    const vuelve = () => {
      if (mio !== null && Math.abs(scrollY - mio) > 2) return;          // ya te moviste tú
      const s = v.id && document.getElementById(v.id);
      scrollTo({ top: s ? s.getBoundingClientRect().top + scrollY + v.resto : v.y, behavior: 'instant' }); mio = scrollY;
      if (++intentos < 4) setTimeout(vuelve, 120);                      // las letras y las imágenes terminan de acomodarse
    };
    vuelve();
  }
} catch { /* sin memoria de la pestaña */ }

const ojo = new EventSource('/_local/eventos');
const oye = (e, f) => ojo.addEventListener(e, m => f(JSON.parse(m.data)));
oye('cambio', d => {
  if (d.errores.length) return di(d.errores[0].split('\n')[0], true);
  if (d.paginas.includes(pagina)) recarga(); else if (!late.disabled) di('Vista local');
});
oye('trabajo', d => { di(d.dice); if (d.fin) ocupa(false); });
oye('falta', d => { di(d.dice, true); ocupa(false); });
oye('publicada', d => { const a = document.createElement('a'); a.href = d.url; a.target = '_blank'; a.textContent = d.url.replace('https://', ''); di(['Publicada: ', a]); ocupa(false); });
ojo.addEventListener('error', () => { if (ojo.readyState !== 1) di('La vista local se cerró'); });
ojo.addEventListener('open', () => { if (p.textContent === 'La vista local se cerró') location.reload(); });
