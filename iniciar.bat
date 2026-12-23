@echo off
title Control de Inventarios Solmei
cd /d "%~dp0"
python --version >nul 2>nul
if errorlevel 1 (
  echo No se encontro Python en esta computadora.
  echo Instalalo desde https://www.python.org/downloads/ y marca "Add python.exe to PATH".
  pause
  exit /b 1
)
rem Los componentes se instalan en el disco de cada computadora, no en la red
set "VENV=%LOCALAPPDATA%\SolmeiInventarios\venv"
if not exist "%VENV%\Scripts\python.exe" (
  echo Preparando la aplicacion por primera vez en esta computadora...
  echo Esto tarda uno o dos minutos. No cierres esta ventana.
  python -m venv "%VENV%"
  "%VENV%\Scripts\python.exe" -m pip install --upgrade pip
  "%VENV%\Scripts\python.exe" -m pip install -r requirements.txt
  copy /y requirements.txt "%VENV%\requisitos_instalados.txt" >nul
)
rem Si la aplicacion pide componentes nuevos, se instalan una sola vez
fc /b requirements.txt "%VENV%\requisitos_instalados.txt" >nul 2>nul
if errorlevel 1 (
  echo Instalando componentes nuevos de la aplicacion. Esto tarda unos minutos y necesita internet...
  "%VENV%\Scripts\python.exe" -m pip install -r requirements.txt
  if not errorlevel 1 copy /y requirements.txt "%VENV%\requisitos_instalados.txt" >nul
)
echo.
"%VENV%\Scripts\python.exe" app.py
pause
