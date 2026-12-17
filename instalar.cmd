@echo off
rem Deja listas las ordenes web y publicar en Windows. Se puede correr las veces que quieras.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalar.ps1" %*
