// El botón «Web» de VS Code: corre la orden web con la nota que tienes abierta y muestra su página a un lado.
// La página va en un panel propio, no en el navegador de VS Code: ese se queda con el cursor cada vez que se actualiza.
const vscode = require('vscode'), fs = require('fs'), os = require('os'), path = require('path'), { spawn } = require('child_process'), { randomUUID } = require('crypto');

let vista, panel;                                           // vista: lo que corre (proceso, archivo, url); panel: donde se ve

const cual = x => x instanceof vscode.Uri ? x : x?.notebookEditor?.notebookUri ?? vscode.window.activeNotebookEditor?.notebook.uri ?? vscode.window.activeTextEditor?.document.uri;

const WIN = process.platform === 'win32';
// la orden web: un enlace a la carpeta del programa; en Windows, un .cmd que la llama
const orden = () => [path.join(os.homedir(), '.local/bin'), ...(process.env.PATH ?? '').split(path.delimiter)].map(d => path.join(d, WIN ? 'web.cmd' : 'web'))
  .find(f => { try { return WIN ? fs.readFileSync(f, 'utf8').includes('notas-web') : fs.existsSync(path.join(path.dirname(fs.realpathSync(f)), 'web.py')); } catch { return false; } });

const esc = t => t.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);

async function guarda(uri) {
  const es = d => d.uri.toString() === uri.toString(), d = vscode.workspace.notebookDocuments.find(es) ?? vscode.workspace.textDocuments.find(es);
  if (d?.isDirty) await d.save();
}

function pon(nombre, cuerpo) {
  if (!panel) {
    panel = vscode.window.createWebviewPanel('notas-web', nombre, { viewColumn: vscode.ViewColumn.Beside, preserveFocus: true }, { enableScripts: true, retainContextWhenHidden: true });
    panel.iconPath = new vscode.ThemeIcon('globe');
    panel.onDidDispose(() => { panel = undefined; });       // web se apaga sola cuando ya nadie ve la página
    panel.webview.onDidReceiveMessage(m => {
      if (m.abre) vscode.env.openExternal(vscode.Uri.parse(m.abre));
      if (m.url && vista) { vista.ahora = m.url; panel.title = m.titulo; }
    });
  } else if (!panel.visible) panel.reveal(undefined, true);
  const clave = randomUUID();
  panel.title = nombre;
  panel.webview.html = `<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; frame-src http://localhost:*; style-src 'unsafe-inline'; script-src 'nonce-${clave}'">
<style>html, body { height: 100%; margin: 0; padding: 0; } iframe { display: block; width: 100%; height: 100%; border: 0; }
main { padding: 2rem; } pre { white-space: pre-wrap; font-family: var(--vscode-editor-font-family); }</style></head>
<body>${cuerpo}<script nonce="${clave}">const casa = acquireVsCodeApi(); addEventListener('message', e => { if (e.origin.startsWith('http://localhost:')) casa.postMessage(e.data); });</script></body></html>`;
}

const muestra = v => pon(v.nombre, `<iframe src="${esc(v.ahora ?? v.url)}" allow="clipboard-write; fullscreen"></iframe>`);

async function abre(x) {
  const uri = cual(x);
  if (!uri) return;
  const web = orden(), archivo = uri.fsPath, nombre = path.basename(archivo);
  if (!web) return vscode.window.showErrorMessage('No encuentro la orden web. En la carpeta de notas-web, corre: ./instalar (en Windows, instalar.cmd)');
  await guarda(uri);
  if (vista?.archivo === archivo) {                         // ya está corriendo: solo se enseña
    if (panel) return panel.reveal(undefined, true);
    return vista.url ? muestra(vista) : pon(nombre, `<main>Preparando la página de ${esc(nombre)}…</main>`);
  }
  termina();                                                // una sola a la vez: la anterior era de otra nota
  pon(nombre, `<main>Preparando la página de ${esc(nombre)}…</main>`);
  const env = Object.fromEntries(Object.entries(process.env).filter(([k]) => !/^(ELECTRON|VSCODE)_/.test(k)));
  const como = { cwd: path.dirname(archivo), env: { ...env, PYTHONIOENCODING: 'utf-8' } };
  const p = WIN ? spawn('cmd.exe', ['/d', '/s', '/c', `""${web}" "${nombre}" --sin-navegador --apaga-sola"`], { ...como, windowsVerbatimArguments: true, windowsHide: true })
    : spawn(web, [nombre, '--sin-navegador', '--apaga-sola'], { ...como, detached: true });
  const esta = vista = { archivo, nombre, p }; let dijo = '';
  const oye = t => {
    dijo = (dijo + t).slice(-6000);
    esta.url ??= /^ *(http:\/\/localhost:\d+\/\S*)\r?\n/m.exec(dijo)?.[1];
    if (esta.url && !esta.puesta && esta === vista) { esta.puesta = true; if (panel) muestra(esta); }
  };
  for (const s of [p.stdout, p.stderr]) s.setEncoding('utf8').on('data', oye);
  p.on('error', e => oye(`${e.message}\n`));
  p.on('close', () => {
    if (esta !== vista) return;
    vista = undefined;
    if (!esta.url) pon(nombre, `<main><p>No se pudo hacer la página de ${esc(nombre)}:</p><pre>${esc(dijo.trim())}</pre><p>Cuando lo corrijas, vuelve a presionar <b>Web</b>.</p></main>`);
  });
}

function termina() {
  const v = vista; vista = undefined;
  try { if (v) WIN ? spawn('taskkill', ['/pid', String(v.p.pid), '/T', '/F'], { windowsHide: true }) : process.kill(-v.p.pid); } catch { /* ya había terminado */ }
}

exports.activate = contexto => contexto.subscriptions.push(
  ...['notas-web.abre', 'notas-web.abreCuaderno'].map(c => vscode.commands.registerCommand(c, abre)),
  vscode.commands.registerCommand('notas-web.afuera', () => vista?.url && vscode.env.openExternal(vscode.Uri.parse(vista.ahora ?? vista.url))));
exports.deactivate = termina;
