@echo off
rem Abre el puerto 8080 en el firewall de Windows para que celulares y otras PCs entren a la app.
rem Ejecutar UNA sola vez con clic derecho > "Ejecutar como administrador" en la PC que funciona como servidor.
netsh advfirewall firewall delete rule name="Solmei Inventarios" >nul 2>nul
netsh advfirewall firewall add rule name="Solmei Inventarios" dir=in action=allow protocol=TCP localport=8080 profile=private,domain
if errorlevel 1 (
  echo No se pudo abrir el puerto. Ejecuta este archivo como administrador.
) else (
  echo Listo. Ya pueden entrar desde celulares y otras computadoras de la red.
)
pause
