@echo off
title PUBLICAR ACTUALIZACION — ESTUDIO 3D A RENDER ($0)
cd /d "%~dp0"
set "GIT_EXE=C:\Program Files\Git\cmd\git.exe"
if not exist "%GIT_EXE%" set "GIT_EXE=git"

echo ============================================================
echo   PUBLICANDO CAMBIOS DE ESTUDIO 3D A GITHUB / RENDER...
echo ============================================================
"%GIT_EXE%" status -s
echo.
set /p MSG="Describe brevemente el cambio (o pulsa Enter para 'Actualizacion taller'): "
if "%MSG%"=="" set "MSG=Actualizacion taller"

"%GIT_EXE%" add -A
"%GIT_EXE%" commit -m "%MSG%"
"%GIT_EXE%" push origin main
echo.
echo ============================================================
echo   ¡LISTO! Render detectara el cambio y actualizara la web
echo   automaticamente en ~2-3 minutos.
echo ============================================================
pause
