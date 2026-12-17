# Lo mismo que ./instalar, para Windows. Se corre con instalar.cmd; -Si contesta que sí a todo.
param([switch]$Si)
$aqui = $PSScriptRoot
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$env:PYTHONUTF8 = '1'
$paquetes = 'python=3.12 quarto=1.10 poppler gh beautifulsoup4 pillow pyyaml nbformat nbclient ipykernel jupyterlab numpy scipy pandas matplotlib'.Split(' ')
function Termina($t) { Write-Host "`n  $t"; exit 1 }
function Acepta($t) {
  if ($Si) { return $true }
  if ([Console]::IsInputRedirected) { return $false }
  return (Read-Host "  $t [S/n]") -match '^\s*(s|si|sí|y)?\s*$'
}

# 1. conda, que instala todo lo demás
$lugares = @($env:CONDA_EXE) + @($env:USERPROFILE, $env:LOCALAPPDATA, $env:ProgramData | ForEach-Object { foreach ($n in 'miniforge3', 'miniconda3', 'anaconda3') { "$_\$n\Scripts\conda.exe" } })
$conda = $lugares | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $conda) { Termina 'Falta conda. Descarga Miniforge de https://conda-forge.org/download/, instálalo, abre otra terminal y vuelve a correr instalar.cmd' }

# 2. el entorno «apuntes»: se crea, o se completa si ya lo tienes
$hay = (& $conda env list --json | Out-String | ConvertFrom-Json).envs | Where-Object { (Split-Path $_ -Leaf) -eq 'apuntes' } | Select-Object -First 1
if ($hay) {
  Write-Host "`n  Reviso que a tu entorno «apuntes» no le falte nada."
  & $conda install -y -n apuntes --override-channels -c conda-forge $paquetes
} else {
  Write-Host "`n  Creo el entorno «apuntes» con Python, Quarto y Jupyter. La primera vez descarga bastante."
  & $conda create -y -n apuntes --override-channels -c conda-forge $paquetes
}
if ($LASTEXITCODE) { Termina 'conda no pudo instalarlo; arriba dice por qué.' }

# 3. las órdenes, para usarlas desde cualquier carpeta
$bin = Join-Path $env:USERPROFILE '.local\bin'
New-Item -ItemType Directory -Force $bin | Out-Null
foreach ($n in 'web', 'publicar') {
  $d = Join-Path $bin "$n.cmd"; $mas = if ($n -eq 'publicar') { 'publicar ' } else { '' }
  if ((Test-Path $d) -and -not ((Get-Content $d -Raw) -match 'notas-web')) { Write-Host "`n  Ya tienes otro programa llamado $n en $bin y no lo toco."; continue }
  # la página de códigos va primero, por si la carpeta lleva acentos
  [IO.File]::WriteAllText($d, "@echo off`r`nrem notas-web`r`nchcp 65001 >nul`r`n`"$aqui\web.cmd`" $mas%*`r`n", (New-Object Text.UTF8Encoding $false))
}
$ruta = [Environment]::GetEnvironmentVariable('Path', 'User')
if (($ruta -split ';') -notcontains $bin) {
  Write-Host "`n  Para que tu terminal encuentre las órdenes web y publicar, hay que agregar $bin a tu Path."
  if (Acepta '¿La agrego?') { [Environment]::SetEnvironmentVariable('Path', (@($ruta, $bin) | Where-Object { $_ }) -join ';', 'User') }
}

# 4. el botón «Web», si usas VS Code
$code = @((Get-Command code.cmd -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty Source), "$env:LOCALAPPDATA\Programs\Microsoft VS Code\bin\code.cmd", "$env:ProgramFiles\Microsoft VS Code\bin\code.cmd") | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if ($code -and (((& $code --list-extensions) -contains 'notas-web.notas-web') -or (Acepta '¿Pongo un botón «Web» en VS Code, para ver tu nota a un lado?'))) {
  & $conda run -n apuntes python "$aqui\vscode\instala.py" $code
}

Write-Host "`n  Listo. Abre otra terminal y prueba con un ejemplo:`n    web `"$aqui\ejemplos\platica.tex`"`n"
