@echo off
title Evo System - PUBLIC LINK (keep this window open)
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py) || (set PY=python)
set CF=tools\cloudflared.exe
if not exist "%CF%" (
  where cloudflared >nul 2>nul && (set CF=cloudflared) || (
    echo.
    echo  cloudflared is needed for the public link. Install it once with:
    echo      winget install --id Cloudflare.cloudflared
    echo  or download cloudflared-windows-amd64.exe from
    echo      https://github.com/cloudflare/cloudflared/releases/latest
    echo  rename it to cloudflared.exe and put it in the "tools" folder.
    echo.
    pause
    exit /b 1
  )
)
start "Evo System SERVER - keep open" %PY% server.py
timeout /t 3 >nul
echo.
echo  Starting the public link...
echo  Look below for a line like:  https://something-random.trycloudflare.com
echo  Send that link to your team. They need the PIN shown in the other window.
echo  The link changes every time you restart this file.
echo.
"%CF%" tunnel --no-autoupdate --protocol http2 --url http://127.0.0.1:8765
pause
