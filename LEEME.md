# Control de Inventarios · Solmei

Aplicación web para el control del almacén: catálogo, entradas, salidas, solicitudes con doble autorización, compras, inventario físico, valorización e intercambio con CONTPAQi Comercial.

## Cómo abrirla (Windows)

1. Instala Python 3.11 o más reciente desde python.org. En el instalador marca **Add python.exe to PATH**.
2. Copia esta carpeta a la PC o servidor que quedará encendido en la oficina.
3. Da doble clic en `iniciar.bat`. La primera vez tarda uno o dos minutos en instalar lo necesario.
4. En la ventana aparece la contraseña inicial de los usuarios de ejemplo. También queda en `data\credenciales_iniciales.txt`. Bórralo después de leerlo.
5. Abre `http://localhost:8080` en esa computadora. Desde otro equipo o celular de la misma red, abre `http://IP-de-la-PC:8080`.

Usuarios de ejemplo: `admin`, `almacen1`, `compras1`, `conta1`, `gerencia1`, `colab1` (jefe de Mantenimiento) y `colab5` (técnico de Mantenimiento). Cada uno debe cambiar su contraseña en el primer ingreso.

## Antes de usar datos reales

- Los datos actuales son inventados. Para empezar limpio: cierra la app, borra la carpeta `data` y ábrela con `iniciar_limpio.bat`. Se crea solo el usuario `admin` con una contraseña nueva en `data\credenciales_iniciales.txt`. Después da de alta proyectos, categorías y usuarios desde Administración.
- Carga el catálogo real desde **CONTPAQi → Productos** con la plantilla en Excel. Las existencias iniciales se capturan con un **Inventario físico** completo autorizado por Gerencia.
- Respalda a diario el archivo `data\inventario.db` y la carpeta `data\fotos`.

## Actualizaciones de la base de datos

Al abrir `iniciar.bat` la app revisa si la base necesita cambios de estructura. Si los necesita, primero guarda una copia en `data\respaldos\` y después aplica los cambios sin borrar información. También guarda un respaldo diario (se conservan 30). Solo una PC puede ser el servidor; las demás entran por la IP que muestra la ventana.

## Configuración opcional (variables de entorno)

| Variable | Para qué |
|---|---|
| `PORT` | Puerto web. Por omisión 8080 |
| `SOLMEI_SECRET_KEY` | Llave de sesiones. Si no se define, se genera en `data\.secret_key` |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Activa los avisos por correo además de los avisos dentro de la app |
| `SOLMEI_DATA_DIR` | Carpeta donde se guardan la base de datos y las fotos |

## Logo

El logo ya está incluido con fondo transparente: `static\logo.png` (completo, con el lema; aparece en la pantalla de ingreso) y `static\logo-marca.png` (solo la marca; aparece en el encabezado). Para cambiarlo, reemplaza esos dos archivos conservando los nombres.

## Pruebas

```
.venv\Scripts\activate
pip install pytest
python -m pytest -q tests
```
