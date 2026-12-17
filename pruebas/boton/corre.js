// node pruebas/boton/corre.js carpeta-con-@vscode/test-electron: abre un VS Code aparte y prueba en él el botón «Web»
const path = require('path'), fs = require('fs'), os = require('os');
const { runTests } = require(require.resolve('@vscode/test-electron', { paths: [path.resolve(process.argv[2] ?? '.')] }));
const ejemplos = path.resolve(__dirname, '../../ejemplos'), carpeta = fs.mkdtempSync(path.join(os.tmpdir(), 'mis apuntes ñ '));
for (const f of ['platica.tex', 'campanas.pdf', 'campanas.json']) fs.copyFileSync(path.join(ejemplos, f), path.join(carpeta, f));
runTests({ extensionDevelopmentPath: path.resolve(__dirname, '../../vscode'), extensionTestsPath: path.join(__dirname, 'prueba.js'), launchArgs: [carpeta, '--disable-workspace-trust', '--disable-extensions', '--user-data-dir', fs.mkdtempSync(path.join(os.tmpdir(), 'vsc'))] })
  .then(() => console.log('✓ el botón abre la página y la actualiza al guardar'), e => { console.error('✗ el botón:', e.message); process.exit(1); });
