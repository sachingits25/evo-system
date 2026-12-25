@echo off
title Evo System - keep this window open
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py) || (set PY=python)
%PY% -c "import openpyxl" 2>nul || %PY% -m pip install --quiet openpyxl
start "" http://localhost:8765
%PY% server.py
pause
