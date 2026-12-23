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
set "PY=%VENV%\Scripts\python.exe"
if not exist "%PY%" (
  echo Preparando la aplicacion por primera vez en esta computadora...
  echo Esto tarda uno o dos minutos. No cierres esta ventana.
  python -m venv "%VENV%"
  "%PY%" -m pip install --upgrade pip
)
rem Si la aplicacion pide componentes nuevos, se instalan una sola vez
fc /b requirements.txt "%VENV%\requisitos_instalados.txt" >nul 2>nul
if errorlevel 1 call :instalar
echo.
"%PY%" app.py
pause
exit /b

:instalar
echo Instalando componentes de la aplicacion. Necesita internet y tarda unos minutos...
"%PY%" -m pip install -r requirements.txt
if not errorlevel 1 goto :instalado
echo.
echo No se pudieron instalar todos juntos. Se instalan uno por uno...
"%PY%" -m pip install flask openpyxl segno waitress
"%PY%" -m pip install pypdfium2
"%PY%" -m pip install pdfplumber
"%PY%" -m pip install rapidocr-onnxruntime
"%PY%" -c "import pypdfium2" >nul 2>nul
if errorlevel 1 (
  echo.
  echo AVISO: el lector de cotizaciones no quedo instalado. La aplicacion funciona igual;
  echo vuelve a abrir iniciar.bat cuando haya internet para intentarlo de nuevo.
  exit /b
)
:instalado
copy /y requirements.txt "%VENV%\requisitos_instalados.txt" >nul
exit /b
