// corre dentro de VS Code: la pestaña solo toma el título de la página si la página de verdad se abrió
const vscode = require('vscode'), path = require('path');
const pestañas = () => vscode.window.tabGroups.all.flatMap(g => g.tabs.map(t => t.label));
async function espera(texto, segundos) {
  for (let i = 0; i < segundos * 4; i++) { if (pestañas().some(t => t.startsWith(texto))) return; await new Promise(r => setTimeout(r, 250)); }
  throw Error(`no apareció «${texto}»; hay: ${JSON.stringify(pestañas())}`);
}
exports.run = async () => {
  const uri = vscode.Uri.file(path.join(vscode.workspace.workspaceFolders[0].uri.fsPath, 'platica.tex')), doc = await vscode.workspace.openTextDocument(uri);
  await vscode.window.showTextDocument(doc); await vscode.commands.executeCommand('notas-web.abre', uri);
  await espera('Del caminante', 120);
  const i = doc.getText().indexOf('Del caminante'), cambio = new vscode.WorkspaceEdit();
  cambio.insert(uri, doc.positionAt(i), 'Otra vez: '); await vscode.workspace.applyEdit(cambio); await doc.save();
  await espera('Otra vez: ', 60);
  await vscode.commands.executeCommand('workbench.action.closeAllEditors');
};
