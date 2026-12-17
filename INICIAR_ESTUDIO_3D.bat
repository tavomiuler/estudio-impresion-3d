@echo off
title ESTUDIO 3D - FABRICA DE PRODUCCION (v2)
cd /d "%~dp0"
echo ============================================================
echo   ESTUDIO 3D v2 - GENERADOR MULTICOLOR (MAX 4 COLORES AMS)
echo   Motor 2.5D limpio + PWA Movil + Seguridad PIN
echo   Abriendo en http://127.0.0.1:8765 ...
echo   (Deja esta ventana abierta mientras trabajas)
echo ============================================================
start "" "http://127.0.0.1:8765"
"C:\Users\botel\.gemini\antigravity\plugin_data\cad\venv\Scripts\python.exe" "backend\app.py" 8765
pause
