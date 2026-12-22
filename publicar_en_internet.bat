@echo off
title Control de Inventarios Solmei - acceso desde internet
rem Publica en internet la aplicacion que ya corre en esta computadora (puerto 8080),
rem con un tunel gratuito de Cloudflare. No sube datos a ningun lado: la base sigue aqui.
rem Antes de usarlo, la aplicacion debe estar abierta con iniciar.bat.

set "CF=%LOCALAPPDATA%\SolmeiInventarios\cloudflared.exe"
if not exist "%LOCALAPPDATA%\SolmeiInventarios" mkdir "%LOCALAPPDATA%\SolmeiInventarios"

if not exist "%CF%" (
  echo Descargando el programa de Cloudflare por unica vez, unos 55 MB...
  curl -L -o "%CF%" https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe
  if errorlevel 1 (
    echo No se pudo descargar. Revisa la conexion a internet e intentalo de nuevo.
    pause
    exit /b 1
  )
)

echo.
echo ================================================================
echo  Busca abajo una linea con una direccion que termina en
echo  .trycloudflare.com   Esa es la liga para entrar desde internet.
echo.
echo  La liga funciona mientras esta ventana siga abierta.
echo  Cambia cada vez que se vuelve a abrir este archivo.
echo  Para dejar de compartir, cierra esta ventana.
echo ================================================================
echo.
"%CF%" tunnel --url http://localhost:8080
pause
