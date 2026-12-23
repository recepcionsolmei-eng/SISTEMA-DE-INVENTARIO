# CLAUDE.md

Guía para Claude Code en esta carpeta. Responde y escribe la interfaz en **español de México**; la usuaria no es programadora, así que explica los cambios en lenguaje sencillo.

## Proyecto

`Control de Inventarios Solmei/` — aplicación web de almacén para Solmei: catálogo de materiales, solicitudes con doble autorización (jefe de área → Almacén), entradas contra orden de compra, salidas con firma, devoluciones de herramienta, compras y reabasto por mínimos, inventario físico, valorización con costo promedio ponderado, cierres mensuales, indicadores e intercambio con CONTPAQi Comercial por Excel. El archivo `Control de Inventarios Solmei.zip` es el original; no lo modifiques.

Detalles de uso y despliegue para la oficina: `Control de Inventarios Solmei/LEEME.md`.

## Tecnología

- Backend: Python 3.11+, Flask, SQLite (`sqlite3` sin ORM), `openpyxl` (Excel), `segno` (QR), `waitress` (servidor de producción). Ver `requirements.txt`.
- Frontend: SPA en JavaScript puro, sin build ni framework. `static/index.html` solo monta `#root`; todo se dibuja desde `static/app.js` con plantillas de texto y ruteo por `location.hash` (`#/inicio`, `#/catalogo`, `#/solicitudes`, `#/almacen/...`, `#/compras/...`, `#/conteos`, `#/contabilidad`, `#/reportes`, `#/admin/...`, `#/perfil`).
- Estilos en `static/styles.css`; color corporativo vino `#6B1E35`.
- Diseño tipo "app de escritorio": encabezado con título centrado y botón rojo de salir, barra de estado abajo (usuario, rol, `APP_VERSION`), sin menú lateral. `#/inicio` es el menú de botones grandes (`menuTiles()` en `app.js`, filtrado por rol, con descripción corta y contadores de pendientes). Sus ilustraciones a color son SVG propios en el objeto `ART` de `app.js`; las animaciones al pasar el mouse están en `styles.css` (clases `needle`, `hop`, `wheel`, `gear`…, y se apagan con `prefers-reduced-motion`). Logos: `static/logo.png` (ingreso) y `static/logo-marca.png` (encabezado); el tablero de indicadores está en `#/tablero`. Las pantallas internas regresan con el botón "Menú principal".

## Comandos (desde `Control de Inventarios Solmei/`)

```powershell
.\iniciar.bat            # crea .venv la primera vez, instala dependencias y abre http://localhost:8080
.\iniciar_limpio.bat     # arranca sin datos demo (solo usuario admin); borrar data\ antes
.venv\Scripts\activate; python -m pytest -q tests                       # todas las pruebas
.venv\Scripts\activate; python -m pytest -q tests -k ca05               # una sola prueba
```

Python **no está instalado** en esta PC (solo el alias de Microsoft Store). Hay que instalar Python 3.11+ desde python.org marcando "Add python.exe to PATH" antes de correr la app o las pruebas.

## Arquitectura

- `app.py` — todo el servidor en `create_app(db_file=None)`. Las rutas `/api/...` están definidas como funciones internas; los ayudantes compartidos (`conn`, `current_user`, `login_required`, `notify`, `apply_movement`, `log`, `setting`, `num`) también son internos a `create_app`.
- `db.py` — esquema SQL completo (`SCHEMA`), `DEFAULT_SETTINGS`, `init_db`, `next_folio` (folios `PREFIJO-AÑO-0001`), `seed_minimal` y `seed_demo` (datos inventados).
- `data/` — `inventario.db`, `fotos/`, `.secret_key`, `credenciales_iniciales.txt`. Son datos, no código: no los edites ni los subas.
- `tests/test_criterios.py` — pruebas pytest que corresponden a los criterios de aceptación del PRD (CA-01 a CA-18) más permisos y automatizaciones. La fixture `env` crea una base temporal con datos demo y contraseña `prueba-1234`; `env["client"]("almacen1")` devuelve un cliente con sesión iniciada.

## Reglas del negocio que hay que respetar

- **Existencias solo cambian por `apply_movement()`** (app.py). Calcula costo promedio ponderado, registra el movimiento con folio `MOV`, y dispara la alerta de mínimo a Compras. Nunca hagas `UPDATE materials SET stock=...` directo.
- Operaciones con varias líneas (entregas, recepciones, ajustes) van dentro de `try/except` con `c.rollback()` para no dejar cambios parciales; cada ruta termina con `c.commit()`.
- Flujo de solicitud: `pendiente_jefe → pendiente_almacen → autorizada → en_preparacion → entregada → recibida` (o `rechazada`). Etiquetas en `STATUS_LABEL`.
- Permisos por rol con los conjuntos `*_ROLES` al inicio de `app.py` y `@login_required(ROLES)`. El objeto `can` en `app.js` los replica para la interfaz: si cambias uno, cambia el otro.
- El rol `colaborador` no ve costos (`material_out(..., see_cost=False)` quita `avg_cost`/`last_cost`).
- Errores al usuario: `raise ApiError("mensaje en español", status)`; se devuelven como `{"error": ...}`.
- Cada cambio de estatus notifica dentro de la app (`notify`) y, si hay `SMTP_HOST`, por correo.
- En el frontend, todo texto que venga del servidor pasa por `esc()` antes de insertarse en HTML.

## Al hacer cambios

- Agrega o ajusta una prueba en `tests/test_criterios.py` por cada comportamiento nuevo y corre toda la suite.
- Los cambios de esquema van como migración nueva en `db.py` (`@migration(version, "descripción")`). `run_migrations` respalda la base en `data/respaldos/` antes de aplicar, corre cada migración en su propia transacción y registra la versión en `schema_version`. Usa `add_column` (idempotente) o `rebuild_table` (conserva filas e índices). Nunca borres datos en una migración.
- Versión actual del esquema: 14 (v13 datos pendientes de validación, gastos históricos y avisos de Compras; v14 archivo y folio en cotizaciones).

## Módulos agregados (ampliación integral, diciembre 2026)

- Menú de 16 tarjetas en orden fijo (`menuTiles()`), filtrado por rol y por permisos de `role_permissions` (`can.perm()` en el frontend, `perm_required()` en el servidor; admin siempre tiene todos).
- Catálogo de empleados (`employees`, separado de `users`); los retiros, préstamos, solicitudes y gastos se ligan a `staff_id`. Historial por empleado en `#/empleados/<id>/historial`.
- Ubicaciones `R{rack}-{sección}{caja}` con existencia por ubicación en `material_stock`. QR: `/m/<id>` material, `/h/<id>` herramienta, `/l/<id>` caja. El escaneo solo abre la ficha; nada se registra sin confirmar.
- Herramientas (`tools`, `tool_loans`, `tool_events`), un préstamo abierto por herramienta.
- Control de gastos (`expenses`, `expense_events`): 8 estatus, autorizar/rechazar requiere `autorizar_gastos`. Una OC con `expense_id` pasa el gasto a «En proceso de compra» y, recibida completa, a «Compra realizada».
- Proyectos (`projects`, `project_budgets` por categoría, monto o porcentaje). Control presupuestal en `budget_control()`: cada gasto cuenta una sola vez por su estatus (comprometido = autorizado/en proceso de compra; ejercido = compra realizada/pendiente de pago/pagado). Margen y contingencia no se suman a los costos. Semáforo en settings `semaforo_*`.
- Importación del Inventario Actual Global de CONTPAQi con vista previa y conciliación (`inventory_imports`); los ajustes no regresan a CONTPAQi.
- Solicitudes de material: `request_approvers()` avisa al jefe del área y a todos los que tienen «Autorizar solicitudes» (Gerencia). Si nadie puede autorizar, pasa directo a Almacén. Un gasto autorizado avisa a Compras.
- Correo: `_send_mail` toma el SMTP de Administración › Metas y parámetros (settings `smtp_*`; la contraseña nunca se devuelve al navegador) o de las variables `SMTP_*`.
- Accesos: permisos por perfil (`role_permissions`) más ajustes por usuario (`user_permissions`, solo lo que difiere del perfil). Los `mod_*` ocultan módulos del menú (`menuTiles`, `ROUTE_MOD` en app.js) y `_module_guard` bloquea sus APIs (`MODULE_API` en app.py). El administrador siempre tiene todo.
- Conciliación CONTPAQi: unidad «(N)» se propone como no inventariable (editable en la ficha y filtro «Control de existencias»); existencia negativa en CONTPAQi queda en 0 (`negativo_a_cero`) hasta el conteo físico.
- Documentos de gastos y proyectos (`attachments`): tipo (`DOC_TYPES`), varios por gasto y en cualquier momento; «Quitar» solo los oculta (`active=0`). Gastos guardan folio de cotización, factura y pago (`quote_ref`, `invoice_ref`, `payment_ref`).
- Los importadores de gastos y proyectos (`read_table_flex`) aceptan el Excel «COP Control de Gastos» de Solmei guardado como .xlsx: encabezados propios, Aprobado/Pagado y fechas «Febrero 2025». No se ha importado ningún historial: la usuaria pidió no copiarlo por ahora.
- Lector de cotizaciones (`cotizador.py`): `POST /api/quotes/read` lee PDF con texto (pdfplumber), PDF escaneado (pypdfium2 + OCR) o foto (RapidOCR, sin internet) y propone proveedor, folio, materiales (difflib contra el catálogo), cantidades y precios; no guarda nada. La usuaria revisa y corrige en la ventana «Leer cotización» (Compras › Cotizaciones y Nueva orden de compra) y `POST /api/quotes/batch` guarda las partidas; opcionalmente crea la OC. El archivo original queda en `data/cotizaciones/`. Las librerías se importan solo al leer, así que la app arranca aunque falten. `iniciar.bat` reinstala componentes cuando cambia `requirements.txt`.
