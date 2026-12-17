@echo off
rem web nota.ipynb: la abre como pagina web.  publicar: la pone en internet.  (Los detalles: web ayuda)
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
if /i "%CONDA_DEFAULT_ENV%"=="apuntes" if defined QUARTO_DENO goto corre
for %%c in ("%CONDA_EXE%" "%USERPROFILE%\miniforge3\Scripts\conda.exe" "%USERPROFILE%\miniconda3\Scripts\conda.exe" "%USERPROFILE%\anaconda3\Scripts\conda.exe" "%LOCALAPPDATA%\miniforge3\Scripts\conda.exe" "%LOCALAPPDATA%\miniconda3\Scripts\conda.exe" "%ProgramData%\miniforge3\Scripts\conda.exe" "%ProgramData%\miniconda3\Scripts\conda.exe" "%ProgramData%\anaconda3\Scripts\conda.exe") do if exist "%%~c" if exist "%%~dpc..\condabin\conda.bat" (
  call "%%~dpc..\condabin\conda.bat" activate apuntes 2>nul && goto corre
)
echo   No encontre el entorno "apuntes" de conda. Para crearlo: "%~dp0instalar.cmd"
exit /b 1
:corre
python "%~dp0web.py" %*
