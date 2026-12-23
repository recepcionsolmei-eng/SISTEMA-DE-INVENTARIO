"""Base de datos SQLite: esquema, conexión y datos de ejemplo inventados."""
import glob
import json
import os
import random
import secrets
import socket
import sqlite3
import threading
import time
from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("SOLMEI_DATA_DIR", os.path.join(BASE_DIR, "data"))

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS departments (
  id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, active INTEGER DEFAULT 1);

CREATE TABLE IF NOT EXISTS projects (
  id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL, name TEXT NOT NULL, active INTEGER DEFAULT 1);

CREATE TABLE IF NOT EXISTS categories (
  id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL);

CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY,
  username TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL,
  email TEXT,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('admin','almacen','colaborador','compras','contabilidad','gerencia')),
  department_id INTEGER REFERENCES departments(id),
  is_head INTEGER DEFAULT 0,
  must_change INTEGER DEFAULT 1,
  active INTEGER DEFAULT 1,
  created_at TEXT DEFAULT (datetime('now','localtime')));

CREATE TABLE IF NOT EXISTS materials (
  id INTEGER PRIMARY KEY,
  code TEXT UNIQUE NOT NULL,
  description TEXT NOT NULL,
  unit TEXT NOT NULL DEFAULT 'PZA',
  category_id INTEGER REFERENCES categories(id),
  location TEXT,
  min_stock REAL DEFAULT 0,
  max_stock REAL DEFAULT 0,
  stock REAL DEFAULT 0,
  avg_cost REAL DEFAULT 0,
  last_cost REAL DEFAULT 0,
  reusable INTEGER DEFAULT 0,
  photo TEXT,
  active INTEGER DEFAULT 1,
  min_alerted INTEGER DEFAULT 0,
  updated_at TEXT DEFAULT (datetime('now','localtime')));

CREATE TABLE IF NOT EXISTS suppliers (
  id INTEGER PRIMARY KEY, code TEXT UNIQUE, name TEXT NOT NULL, rfc TEXT,
  contact TEXT, phone TEXT, email TEXT, active INTEGER DEFAULT 1);

CREATE TABLE IF NOT EXISTS purchase_orders (
  id INTEGER PRIMARY KEY,
  folio TEXT UNIQUE NOT NULL,
  supplier_id INTEGER REFERENCES suppliers(id),
  project_id INTEGER REFERENCES projects(id),
  status TEXT NOT NULL DEFAULT 'abierta'
    CHECK (status IN ('abierta','llegada','parcial','recibida','cancelada')),
  urgent INTEGER DEFAULT 0,
  expected_date TEXT,
  arrived_at TEXT,
  received_at TEXT,
  unloaded_notified INTEGER DEFAULT 0,
  contpaqi_ref TEXT,
  notes TEXT,
  created_by INTEGER REFERENCES users(id),
  created_at TEXT DEFAULT (datetime('now','localtime')));

CREATE TABLE IF NOT EXISTS po_lines (
  id INTEGER PRIMARY KEY,
  po_id INTEGER NOT NULL REFERENCES purchase_orders(id) ON DELETE CASCADE,
  material_id INTEGER NOT NULL REFERENCES materials(id),
  qty REAL NOT NULL CHECK (qty > 0),
  unit_price REAL NOT NULL CHECK (unit_price >= 0),
  qty_received REAL DEFAULT 0);

CREATE TABLE IF NOT EXISTS quotes (
  id INTEGER PRIMARY KEY,
  material_id INTEGER NOT NULL REFERENCES materials(id),
  supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
  unit_price REAL NOT NULL,
  delivery_days INTEGER,
  quote_date TEXT DEFAULT (date('now','localtime')),
  notes TEXT,
  created_by INTEGER REFERENCES users(id));

CREATE TABLE IF NOT EXISTS requests (
  id INTEGER PRIMARY KEY,
  folio TEXT UNIQUE NOT NULL,
  requester_id INTEGER NOT NULL REFERENCES users(id),
  department_id INTEGER REFERENCES departments(id),
  project_id INTEGER NOT NULL REFERENCES projects(id),
  reason TEXT NOT NULL,
  photo TEXT,
  status TEXT NOT NULL CHECK (status IN
    ('pendiente_jefe','pendiente_almacen','autorizada','en_preparacion','entregada','recibida','rechazada')),
  head_id INTEGER REFERENCES users(id), head_at TEXT,
  auth_id INTEGER REFERENCES users(id), auth_at TEXT,
  prepared_by INTEGER REFERENCES users(id), prepared_at TEXT,
  delivered_by INTEGER REFERENCES users(id), delivered_at TEXT,
  received_at TEXT,
  rejected_by INTEGER REFERENCES users(id), rejected_at TEXT, reject_reason TEXT,
  signature TEXT,
  created_at TEXT DEFAULT (datetime('now','localtime')));

CREATE TABLE IF NOT EXISTS request_lines (
  id INTEGER PRIMARY KEY,
  request_id INTEGER NOT NULL REFERENCES requests(id) ON DELETE CASCADE,
  material_id INTEGER NOT NULL REFERENCES materials(id),
  qty REAL NOT NULL CHECK (qty > 0),
  delivered_qty REAL DEFAULT 0,
  returned_qty REAL DEFAULT 0,
  notes TEXT);

CREATE TABLE IF NOT EXISTS returns (
  id INTEGER PRIMARY KEY,
  request_line_id INTEGER NOT NULL REFERENCES request_lines(id),
  qty REAL NOT NULL CHECK (qty > 0),
  status TEXT NOT NULL DEFAULT 'pendiente' CHECK (status IN ('pendiente','recibida','cancelada')),
  condition TEXT,
  requested_by INTEGER REFERENCES users(id),
  requested_at TEXT DEFAULT (datetime('now','localtime')),
  received_by INTEGER REFERENCES users(id),
  received_at TEXT);

CREATE TABLE IF NOT EXISTS movements (
  id INTEGER PRIMARY KEY,
  folio TEXT UNIQUE NOT NULL,
  type TEXT NOT NULL CHECK (type IN ('entrada','salida','devolucion','ajuste_pos','ajuste_neg','carga_inicial')),
  material_id INTEGER NOT NULL REFERENCES materials(id),
  qty REAL NOT NULL CHECK (qty > 0),
  unit_cost REAL NOT NULL DEFAULT 0,
  total_cost REAL NOT NULL DEFAULT 0,
  stock_after REAL NOT NULL,
  avg_after REAL,
  user_id INTEGER REFERENCES users(id),
  project_id INTEGER REFERENCES projects(id),
  department_id INTEGER REFERENCES departments(id),
  employee_id INTEGER REFERENCES users(id),
  request_id INTEGER REFERENCES requests(id),
  po_line_id INTEGER REFERENCES po_lines(id),
  count_id INTEGER,
  notes TEXT,
  synced INTEGER DEFAULT 0,
  synced_at TEXT,
  created_at TEXT DEFAULT (datetime('now','localtime')));

CREATE TABLE IF NOT EXISTS counts (
  id INTEGER PRIMARY KEY,
  folio TEXT UNIQUE NOT NULL,
  status TEXT NOT NULL DEFAULT 'abierto' CHECK (status IN ('abierto','capturado','aplicado','cancelado')),
  category_id INTEGER REFERENCES categories(id),
  notes TEXT,
  created_by INTEGER REFERENCES users(id),
  created_at TEXT DEFAULT (datetime('now','localtime')),
  submitted_at TEXT,
  approved_by INTEGER REFERENCES users(id),
  applied_at TEXT,
  diff_pct REAL);

CREATE TABLE IF NOT EXISTS count_lines (
  id INTEGER PRIMARY KEY,
  count_id INTEGER NOT NULL REFERENCES counts(id) ON DELETE CASCADE,
  material_id INTEGER NOT NULL REFERENCES materials(id),
  system_qty REAL NOT NULL,
  counted_qty REAL,
  unit_cost REAL NOT NULL DEFAULT 0);

CREATE TABLE IF NOT EXISTS closings (
  id INTEGER PRIMARY KEY,
  period TEXT UNIQUE NOT NULL,
  total_value REAL NOT NULL,
  items INTEGER NOT NULL,
  closed_by INTEGER REFERENCES users(id),
  closed_at TEXT DEFAULT (datetime('now','localtime')),
  days_to_close INTEGER);

CREATE TABLE IF NOT EXISTS closing_lines (
  id INTEGER PRIMARY KEY,
  closing_id INTEGER NOT NULL REFERENCES closings(id) ON DELETE CASCADE,
  material_id INTEGER NOT NULL REFERENCES materials(id),
  stock REAL, unit_cost REAL, value REAL);

CREATE TABLE IF NOT EXISTS notifications (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id),
  title TEXT NOT NULL, body TEXT, link TEXT,
  kind TEXT DEFAULT 'info',
  read INTEGER DEFAULT 0,
  created_at TEXT DEFAULT (datetime('now','localtime')));

CREATE TABLE IF NOT EXISTS activity (
  id INTEGER PRIMARY KEY,
  user_id INTEGER REFERENCES users(id),
  action TEXT NOT NULL, entity TEXT, entity_id INTEGER, detail TEXT,
  created_at TEXT DEFAULT (datetime('now','localtime')));

CREATE TABLE IF NOT EXISTS sync_log (
  id INTEGER PRIMARY KEY,
  direction TEXT NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL,
  records INTEGER DEFAULT 0, detail TEXT,
  user_id INTEGER REFERENCES users(id),
  created_at TEXT DEFAULT (datetime('now','localtime')));

CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE IF NOT EXISTS counters (prefix TEXT PRIMARY KEY, value INTEGER NOT NULL);

CREATE INDEX IF NOT EXISTS ix_mov_material ON movements(material_id, created_at);
CREATE INDEX IF NOT EXISTS ix_mov_type ON movements(type, created_at);
CREATE INDEX IF NOT EXISTS ix_req_status ON requests(status);
CREATE INDEX IF NOT EXISTS ix_notif_user ON notifications(user_id, read);
"""

DEFAULT_SETTINGS = {
    "empresa": "Solmei",
    "horas_alerta_sin_cargar": "24",
    "dias_sin_movimiento": "90",
    "meta_dif_conteo": "2",
    "base_dif_conteo": "",
    "meta_compras_urgentes": "2",
    "base_compras_urgentes": "",
    "meta_horas_entrega": "24",
    "base_horas_entrega": "",
    "meta_dias_cierre": "3",
    "base_dias_cierre": "",
    "meta_salidas_registradas": "100",
    "meta_compras_cargadas": "100",
    "url_base": "",
    "reservar_al_autorizar": "1",
    "semaforo_amarillo": "70",
    "semaforo_naranja": "90",
    "semaforo_rojo": "100",
    "smtp_host": "",
    "smtp_port": "587",
    "smtp_user": "",
    "smtp_password": "",
    "smtp_from": "",
}


def db_path():
    os.makedirs(DATA_DIR, exist_ok=True)
    return os.environ.get("SOLMEI_DB", os.path.join(DATA_DIR, "inventario.db"))


def is_network_path(path):
    """True si el archivo está en una unidad de red de Windows (Z:, \\\\servidor\\...)."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        root = os.path.splitdrive(os.path.abspath(path))[0]
        if root.startswith("\\\\"):
            return True
        return ctypes.windll.kernel32.GetDriveTypeW(root + "\\") == 4  # DRIVE_REMOTE
    except Exception:
        return False


def journal_mode(path):
    """WAL no es seguro en carpetas de red; ahí se usa el diario clásico (DELETE)."""
    forced = os.environ.get("SOLMEI_JOURNAL")
    if forced:
        return forced.upper()
    return "DELETE" if is_network_path(path) else "WAL"


def connect(path=None):
    path = path or db_path()
    conn = sqlite3.connect(path, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute(f"PRAGMA journal_mode = {journal_mode(path)}")
    return conn


# ---------------------------------------------------------------- respaldos

def backup_dir(path=None):
    d = os.path.join(os.path.dirname(os.path.abspath(path or db_path())), "respaldos")
    os.makedirs(d, exist_ok=True)
    return d


def backup_db(path=None, reason="manual", keep_daily=30):
    """Copia consistente de la base (API de respaldo de SQLite) y verifica su integridad.
    Devuelve la ruta del respaldo o None si la base todavía no existe."""
    src = path or db_path()
    if not os.path.exists(src) or os.path.getsize(src) == 0:
        return None
    dest = os.path.join(backup_dir(src), f"inventario_{datetime.now():%Y%m%d_%H%M%S}_{reason}.db")
    s = sqlite3.connect(src, timeout=60)
    t = sqlite3.connect(dest)
    try:
        s.backup(t)
    finally:
        t.close()
        s.close()
    v = sqlite3.connect(dest)
    ok = v.execute("PRAGMA integrity_check").fetchone()[0]
    v.close()
    if ok != "ok":
        raise RuntimeError(f"El respaldo {dest} no pasó la revisión de integridad: {ok}")
    if reason == "diario":
        old = sorted(glob.glob(os.path.join(backup_dir(src), "inventario_*_diario.db")))
        for f in old[:-keep_daily]:
            try:
                os.remove(f)
            except OSError:
                pass
    return dest


def daily_backup_if_needed(path=None):
    """Un respaldo por día. Los respaldos previos a migraciones nunca se borran."""
    today = datetime.now().strftime("%Y%m%d")
    if glob.glob(os.path.join(backup_dir(path), f"inventario_{today}_*_diario.db")):
        return None
    return backup_db(path, "diario")


# ---------------------------------------------------------------- migraciones

MIGRATIONS = []  # (versión, descripción, función(conn))


def migration(version, description):
    def deco(fn):
        MIGRATIONS.append((version, description, fn))
        return fn
    return deco


def column_names(conn, table):
    return [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]


def add_column(conn, table, name, definition):
    """ALTER TABLE ... ADD COLUMN solo si la columna no existe (seguro de repetir)."""
    if name not in column_names(conn, table):
        conn.execute(f'ALTER TABLE "{table}" ADD COLUMN {name} {definition}')


def rebuild_table(conn, table, create_sql):
    """Reconstruye una tabla con nuevas reglas (CHECK, NOT NULL) sin perder registros.
    create_sql usa {name} como nombre de la tabla. Copia las columnas en común, verifica que
    el número de filas sea idéntico y recrea los índices. Debe llamarse dentro de una migración."""
    tmp = f"{table}__nueva"
    before = conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
    indexes = [r[0] for r in conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='index' AND tbl_name=? AND sql IS NOT NULL", (table,))]
    conn.execute(f'DROP TABLE IF EXISTS "{tmp}"')
    conn.execute(create_sql.format(name=f'"{tmp}"'))
    common = [c for c in column_names(conn, table) if c in column_names(conn, tmp)]
    cols = ", ".join(f'"{c}"' for c in common)
    conn.execute(f'INSERT INTO "{tmp}" ({cols}) SELECT {cols} FROM "{table}"')
    after = conn.execute(f'SELECT COUNT(*) FROM "{tmp}"').fetchone()[0]
    if after != before:
        raise RuntimeError(f"La tabla {table} tenía {before} registros y la nueva {after}. Se cancela.")
    conn.execute(f'DROP TABLE "{table}"')
    conn.execute(f'ALTER TABLE "{tmp}" RENAME TO "{table}"')
    for sql in indexes:
        conn.execute(sql)
    return after


def current_version(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY, "
                 "description TEXT NOT NULL, backup TEXT, "
                 "applied_at TEXT DEFAULT (datetime('now','localtime')))")
    conn.commit()
    return conn.execute("SELECT COALESCE(MAX(version),0) FROM schema_version").fetchone()[0]


def run_migrations(conn, path=None, backup_first=True):
    """Aplica en orden las migraciones pendientes. Antes respalda la base si ya tenía datos.
    Cada migración va en su propia transacción: si falla, se deshace completa y la app no arranca."""
    version = current_version(conn)
    pending = sorted((m for m in MIGRATIONS if m[0] > version), key=lambda m: m[0])
    if not pending:
        return []
    has_data = backup_first and conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] > 0
    backup = backup_db(path, f"antes_de_v{pending[-1][0]}") if has_data else None
    applied = []
    for v, desc, fn in pending:
        conn.execute("PRAGMA foreign_keys = OFF")
        try:
            conn.execute("BEGIN IMMEDIATE")
            fn(conn)
            bad = conn.execute("PRAGMA foreign_key_check").fetchall()
            if bad:
                raise RuntimeError(f"La migración {v} dejó referencias rotas: {[tuple(b) for b in bad[:5]]}")
            conn.execute("INSERT INTO schema_version(version, description, backup) VALUES (?,?,?)",
                         (v, desc, os.path.basename(backup) if backup else None))
            conn.commit()
            applied.append(v)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.execute("PRAGMA foreign_keys = ON")
    return applied


@migration(1, "Control de versiones de la base y respaldos automáticos")
def _m1(conn):
    pass  # la tabla schema_version ya existe; esta versión marca el punto de partida


OFFICIAL_DEPARTMENTS = ["Administración", "Proyectos", "Controles", "Taller", "Aplicaciones"]

# Catálogos configurables. Solo se precargan las opciones que Solmei ya definió;
# "sistemas", "clasificaciones de proyecto", "marcas" y "tipos de producto" quedan vacíos para capturarlos.
CATALOG_KINDS = {
    "marcas": "Marcas",
    "unidades": "Unidades de medida",
    "estados_fisicos": "Estados físicos",
    "tipos_producto": "Tipos de producto",
    "tipos_entrada": "Tipos de entrada",
    "prioridades": "Prioridades de compra",
    "sistemas": "Sistemas",
    "clasificaciones_proyecto": "Clasificaciones de proyecto",
    "categorias_presupuestales": "Categorías presupuestales",
}
CATALOG_SEED = {
    "estados_fisicos": ["Nuevo", "Buen estado", "Usado", "Dañado", "No reutilizable", "Pendiente de revisión"],
    "tipos_entrada": ["Entrada por compra", "Entrada por devolución", "Entrada por ajuste autorizado",
                      "Entrada por inventario inicial", "Otros movimientos autorizados"],
    "prioridades": ["Baja", "Media", "Alta", "Urgente"],
    # extra = naturaleza del concepto: costo operativo o margen/contingencia (ver control presupuestal)
    "categorias_presupuestales": [("Eléctrico", "costo"), ("Mecánico", "costo"), ("Viáticos", "costo"),
                                  ("Transporte", "costo"), ("Mano de obra", "costo"), ("Marketing", "costo"),
                                  ("Ganancia", "margen"), ("Factor de riesgo", "contingencia")],
}

LOCATION_SEED = {"racks": [1, 2, 3, 4], "sections": ["A", "B", "C", "D"], "boxes": [1, 2, 3]}


def location_code(rack, section, box):
    return f"R{rack}-{section}{box}"


@migration(2, "Departamentos oficiales, empleados, ubicaciones físicas, catálogos y permisos por rol")
def _m2(conn):
    # Departamentos: se activan los oficiales y se ocultan los de ejemplo sin borrar su historial
    for d in OFFICIAL_DEPARTMENTS:
        conn.execute("INSERT OR IGNORE INTO departments(name) VALUES (?)", (d,))
    marks = ",".join("?" * len(OFFICIAL_DEPARTMENTS))
    conn.execute(f"UPDATE departments SET active=1 WHERE name IN ({marks})", OFFICIAL_DEPARTMENTS)
    conn.execute(f"UPDATE departments SET active=0 WHERE name NOT IN ({marks})", OFFICIAL_DEPARTMENTS)

    conn.execute("""CREATE TABLE IF NOT EXISTS employees (
      id INTEGER PRIMARY KEY,
      code TEXT UNIQUE NOT NULL,
      name TEXT NOT NULL,
      department_id INTEGER REFERENCES departments(id),
      position TEXT,
      user_id INTEGER UNIQUE REFERENCES users(id),
      active INTEGER NOT NULL DEFAULT 1,
      notes TEXT,
      created_at TEXT DEFAULT (datetime('now','localtime')),
      updated_at TEXT DEFAULT (datetime('now','localtime')))""")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_emp_name ON employees(name)")

    conn.execute("""CREATE TABLE IF NOT EXISTS locations (
      id INTEGER PRIMARY KEY,
      rack INTEGER NOT NULL CHECK (rack > 0),
      section TEXT NOT NULL,
      box INTEGER NOT NULL CHECK (box > 0),
      code TEXT UNIQUE NOT NULL,
      active INTEGER NOT NULL DEFAULT 1,
      notes TEXT,
      created_at TEXT DEFAULT (datetime('now','localtime')),
      UNIQUE (rack, section, box))""")
    for r in LOCATION_SEED["racks"]:
        for sct in LOCATION_SEED["sections"]:
            for b in LOCATION_SEED["boxes"]:
                conn.execute("INSERT OR IGNORE INTO locations(rack, section, box, code) VALUES (?,?,?,?)",
                             (r, sct, b, location_code(r, sct, b)))

    conn.execute("""CREATE TABLE IF NOT EXISTS catalog_items (
      id INTEGER PRIMARY KEY,
      kind TEXT NOT NULL,
      name TEXT NOT NULL,
      extra TEXT,
      sort INTEGER DEFAULT 0,
      active INTEGER NOT NULL DEFAULT 1,
      UNIQUE (kind, name))""")
    for kind, items in CATALOG_SEED.items():
        for i, it in enumerate(items):
            name, extra = (it if isinstance(it, tuple) else (it, None))
            conn.execute("INSERT OR IGNORE INTO catalog_items(kind, name, extra, sort) VALUES (?,?,?,?)",
                         (kind, name, extra, i))
    # Unidades: las que ya usan los materiales registrados (vienen de CONTPAQi y de la captura)
    for i, (u,) in enumerate(conn.execute(
            "SELECT DISTINCT UPPER(TRIM(unit)) FROM materials WHERE TRIM(COALESCE(unit,''))<>'' ORDER BY 1").fetchall()):
        conn.execute("INSERT OR IGNORE INTO catalog_items(kind, name, sort) VALUES ('unidades',?,?)", (u, i))

    conn.execute("""CREATE TABLE IF NOT EXISTS role_permissions (
      role TEXT NOT NULL, perm TEXT NOT NULL, allowed INTEGER NOT NULL DEFAULT 0,
      PRIMARY KEY (role, perm))""")
    for role, perms in DEFAULT_ROLE_PERMS.items():
        for p in PERMISSIONS:
            conn.execute("INSERT OR IGNORE INTO role_permissions(role, perm, allowed) VALUES (?,?,?)",
                         (role, p, 1 if (perms == "*" or p in perms) else 0))


MOVEMENT_TYPES = ("entrada", "salida", "devolucion", "ajuste_pos", "ajuste_neg", "carga_inicial",
                  "transferencia_sal", "transferencia_ent")

MOVEMENTS_SQL = """CREATE TABLE {name} (
  id INTEGER PRIMARY KEY,
  folio TEXT UNIQUE NOT NULL,
  type TEXT NOT NULL CHECK (type IN (%s)),
  material_id INTEGER NOT NULL REFERENCES materials(id),
  qty REAL NOT NULL CHECK (qty > 0),
  unit_cost REAL NOT NULL DEFAULT 0,
  total_cost REAL NOT NULL DEFAULT 0,
  stock_after REAL NOT NULL,
  avg_after REAL,
  user_id INTEGER REFERENCES users(id),
  project_id INTEGER REFERENCES projects(id),
  department_id INTEGER REFERENCES departments(id),
  employee_id INTEGER REFERENCES users(id),
  request_id INTEGER REFERENCES requests(id),
  po_line_id INTEGER REFERENCES po_lines(id),
  count_id INTEGER,
  notes TEXT,
  synced INTEGER DEFAULT 0,
  synced_at TEXT,
  created_at TEXT DEFAULT (datetime('now','localtime')),
  stock_before REAL,
  location_id INTEGER REFERENCES locations(id),
  loc_before REAL,
  loc_after REAL,
  staff_id INTEGER REFERENCES employees(id),
  group_folio TEXT,
  entry_type TEXT,
  item_condition TEXT,
  photo TEXT,
  reference TEXT,
  supplier_id INTEGER REFERENCES suppliers(id),
  status TEXT NOT NULL DEFAULT 'confirmado',
  reverses_id INTEGER REFERENCES movements(id))""" % ",".join(f"'{t}'" for t in MOVEMENT_TYPES)


@migration(3, "Fichas de materiales, fotografías, existencias por ubicación y movimientos con ubicación")
def _m3(conn):
    for name, definition in (("part_number", "TEXT"), ("brand", "TEXT"), ("specs", "TEXT"), ("condition", "TEXT"),
                             ("product_type", "TEXT"), ("notes", "TEXT"), ("reserved", "REAL NOT NULL DEFAULT 0")):
        add_column(conn, "materials", name, definition)
    conn.execute("""CREATE TABLE IF NOT EXISTS material_photos (
      id INTEGER PRIMARY KEY,
      material_id INTEGER NOT NULL REFERENCES materials(id),
      file TEXT NOT NULL,
      kind TEXT NOT NULL DEFAULT 'adicional' CHECK (kind IN ('principal','adicional','etiqueta')),
      active INTEGER NOT NULL DEFAULT 1,
      created_by INTEGER REFERENCES users(id),
      created_at TEXT DEFAULT (datetime('now','localtime')))""")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_photo_mat ON material_photos(material_id, active)")
    # la foto que ya tenía cada material pasa a ser su foto principal (el archivo no se mueve)
    conn.execute("INSERT INTO material_photos(material_id, file, kind) SELECT id, photo, 'principal' FROM materials "
                 "WHERE COALESCE(photo,'')<>'' AND NOT EXISTS (SELECT 1 FROM material_photos p WHERE p.material_id=materials.id)")
    conn.execute("""CREATE TABLE IF NOT EXISTS material_stock (
      material_id INTEGER NOT NULL REFERENCES materials(id),
      location_id INTEGER NOT NULL REFERENCES locations(id),
      qty REAL NOT NULL DEFAULT 0 CHECK (qty >= 0),
      updated_at TEXT DEFAULT (datetime('now','localtime')),
      PRIMARY KEY (material_id, location_id))""")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_stock_loc ON material_stock(location_id)")
    conn.execute("""CREATE TABLE IF NOT EXISTS op_tokens (
      token TEXT PRIMARY KEY, created_at TEXT DEFAULT (datetime('now','localtime')))""")
    if "location_id" not in column_names(conn, "movements"):
        rebuild_table(conn, "movements", MOVEMENTS_SQL)
        # stock_before de los movimientos anteriores, deducido de la existencia posterior
        conn.execute("UPDATE movements SET stock_before = CASE WHEN type IN ('salida','ajuste_neg') THEN stock_after + qty "
                     "ELSE stock_after - qty END WHERE stock_before IS NULL")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_mov_loc ON movements(location_id, created_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_mov_staff ON movements(staff_id, created_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_mov_group ON movements(group_folio)")


DECIMAL_UNITS = ("M", "MTR", "KG", "L", "LT", "ROL", "ROLLO")
USABLE_CONDITIONS = ("Nuevo", "Buen estado", "Usado")  # se reintegran a la existencia disponible


@migration(4, "Entradas, salidas y devoluciones con ubicación, material separado, cierre diario y conteos por ubicación")
def _m4(conn):
    add_column(conn, "materials", "inventoriable", "INTEGER NOT NULL DEFAULT 1")
    marks = ",".join("?" * len(DECIMAL_UNITS))
    conn.execute(f"UPDATE catalog_items SET extra='decimal' WHERE kind='unidades' AND name IN ({marks}) "
                 "AND extra IS NULL", DECIMAL_UNITS)
    conn.execute("""CREATE TABLE IF NOT EXISTS damaged_stock (
      id INTEGER PRIMARY KEY,
      folio TEXT UNIQUE NOT NULL,
      material_id INTEGER NOT NULL REFERENCES materials(id),
      qty REAL NOT NULL CHECK (qty > 0),
      condition TEXT NOT NULL,
      status TEXT NOT NULL DEFAULT 'pendiente' CHECK (status IN ('pendiente','reintegrado','baja')),
      staff_id INTEGER REFERENCES employees(id),
      department_id INTEGER REFERENCES departments(id),
      origin_movement_id INTEGER REFERENCES movements(id),
      notes TEXT, photo TEXT,
      created_by INTEGER REFERENCES users(id),
      created_at TEXT DEFAULT (datetime('now','localtime')),
      resolved_by INTEGER REFERENCES users(id), resolved_at TEXT, resolution TEXT,
      movement_id INTEGER REFERENCES movements(id))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS daily_closings (
      id INTEGER PRIMARY KEY,
      day TEXT UNIQUE NOT NULL,
      summary TEXT,
      pending INTEGER DEFAULT 0,
      incidents TEXT, notes TEXT,
      status TEXT NOT NULL DEFAULT 'cerrado' CHECK (status IN ('cerrado','reabierto')),
      closed_by INTEGER REFERENCES users(id),
      closed_at TEXT DEFAULT (datetime('now','localtime')),
      reopened_by INTEGER REFERENCES users(id), reopened_at TEXT, reopen_reason TEXT)""")
    for name, definition in (("location_id", "INTEGER REFERENCES locations(id)"), ("condition", "TEXT"),
                             ("notes", "TEXT"), ("photo", "TEXT")):
        add_column(conn, "count_lines", name, definition)
    for name, definition in (("scope", "TEXT"), ("rack", "INTEGER"), ("section", "TEXT"), ("box", "INTEGER"),
                             ("material_id", "INTEGER REFERENCES materials(id)"),
                             ("responsible_id", "INTEGER REFERENCES employees(id)")):
        add_column(conn, "counts", name, definition)


@migration(5, "Importación del Inventario Actual Global de CONTPAQi con conciliación")
def _m5(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS inventory_imports (
      id INTEGER PRIMARY KEY,
      folio TEXT UNIQUE NOT NULL,
      file_name TEXT, file_hash TEXT NOT NULL,
      cutoff_date TEXT, period_text TEXT,
      kind TEXT NOT NULL DEFAULT 'inventario_actual_global',
      status TEXT NOT NULL DEFAULT 'vista_previa' CHECK (status IN ('vista_previa','aplicada','cancelada')),
      column_map TEXT,
      processed INTEGER DEFAULT 0, updated INTEGER DEFAULT 0, unchanged INTEGER DEFAULT 0,
      errors INTEGER DEFAULT 0, differences INTEGER DEFAULT 0, review INTEGER DEFAULT 0,
      user_id INTEGER REFERENCES users(id),
      created_at TEXT DEFAULT (datetime('now','localtime')),
      applied_by INTEGER REFERENCES users(id), applied_at TEXT, notes TEXT)""")
    # el mismo archivo no puede aplicarse dos veces
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_import_hash_applied ON inventory_imports(file_hash) WHERE status='aplicada'")
    conn.execute("""CREATE TABLE IF NOT EXISTS inventory_import_lines (
      id INTEGER PRIMARY KEY,
      import_id INTEGER NOT NULL REFERENCES inventory_imports(id) ON DELETE CASCADE,
      row_no INTEGER, code TEXT, description TEXT, unit TEXT,
      qty_contpaqi REAL, value_contpaqi REAL, unit_cost REAL, contpaqi_error TEXT,
      material_id INTEGER REFERENCES materials(id), qty_app REAL, diff REAL,
      status TEXT NOT NULL, reason TEXT, action TEXT,
      needs_decision INTEGER DEFAULT 0,
      applied INTEGER DEFAULT 0, movement_id INTEGER REFERENCES movements(id))""")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_impl_import ON inventory_import_lines(import_id, status)")


REQUESTS_SQL = """CREATE TABLE {name} (
  id INTEGER PRIMARY KEY,
  folio TEXT UNIQUE NOT NULL,
  requester_id INTEGER NOT NULL REFERENCES users(id),
  department_id INTEGER REFERENCES departments(id),
  project_id INTEGER REFERENCES projects(id),
  reason TEXT NOT NULL,
  photo TEXT,
  status TEXT NOT NULL CHECK (status IN
    ('pendiente_jefe','pendiente_almacen','autorizada','en_preparacion','entregada_parcial','entregada','recibida',
     'rechazada','cancelada')),
  head_id INTEGER REFERENCES users(id), head_at TEXT,
  auth_id INTEGER REFERENCES users(id), auth_at TEXT,
  prepared_by INTEGER REFERENCES users(id), prepared_at TEXT,
  delivered_by INTEGER REFERENCES users(id), delivered_at TEXT,
  received_at TEXT,
  rejected_by INTEGER REFERENCES users(id), rejected_at TEXT, reject_reason TEXT,
  signature TEXT,
  created_at TEXT DEFAULT (datetime('now','localtime')),
  staff_id INTEGER REFERENCES employees(id),
  cancelled_by INTEGER REFERENCES users(id), cancelled_at TEXT, cancel_reason TEXT)"""


@migration(6, "Solicitudes: proyecto opcional, empleado, entregas parciales, cancelación y reserva de material")
def _m6(conn):
    if "staff_id" not in column_names(conn, "requests"):
        rebuild_table(conn, "requests", REQUESTS_SQL)
    add_column(conn, "request_lines", "reserved_qty", "REAL NOT NULL DEFAULT 0")
    conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES ('reservar_al_autorizar', '1')")
    # Reservas coherentes: se recalculan desde las solicitudes abiertas (al migrar no hay ninguna reservada)
    conn.execute("UPDATE materials SET reserved = COALESCE((SELECT SUM(l.reserved_qty) FROM request_lines l "
                 "JOIN requests r ON r.id=l.request_id WHERE l.material_id=materials.id "
                 "AND r.status IN ('autorizada','en_preparacion','entregada_parcial')), 0)")


TOOL_STATUS = {"disponible": "Disponible", "prestada": "Prestada", "bajo_resguardo": "Bajo resguardo",
               "devolucion_vencida": "Devolución vencida", "pendiente_revision": "Pendiente de revisión",
               "en_mantenimiento": "En mantenimiento", "danada": "Dañada", "extraviada": "Extraviada",
               "baja_autorizada": "Baja autorizada"}


@migration(7, "Herramientas: catálogo individual, préstamos, resguardos, devoluciones e historial")
def _m7(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS tools (
      id INTEGER PRIMARY KEY,
      code TEXT UNIQUE NOT NULL,
      name TEXT NOT NULL,
      brand TEXT, model TEXT, serial TEXT,
      description TEXT, specs TEXT, accessories TEXT,
      photo TEXT,
      condition TEXT,
      status TEXT NOT NULL DEFAULT 'disponible' CHECK (status IN
        ('disponible','prestada','bajo_resguardo','pendiente_revision','en_mantenimiento','danada','extraviada','baja_autorizada')),
      location_id INTEGER REFERENCES locations(id),
      material_id INTEGER REFERENCES materials(id),
      notes TEXT,
      active INTEGER NOT NULL DEFAULT 1,
      created_by INTEGER REFERENCES users(id),
      created_at TEXT DEFAULT (datetime('now','localtime')))""")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_tool_serial ON tools(serial) WHERE serial IS NOT NULL AND serial<>''")
    conn.execute("""CREATE TABLE IF NOT EXISTS tool_loans (
      id INTEGER PRIMARY KEY,
      folio TEXT UNIQUE NOT NULL,
      tool_id INTEGER NOT NULL REFERENCES tools(id),
      staff_id INTEGER NOT NULL REFERENCES employees(id),
      department_id INTEGER REFERENCES departments(id),
      loan_type TEXT NOT NULL DEFAULT 'prestamo' CHECK (loan_type IN ('prestamo','resguardo')),
      loaned_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
      due_date TEXT,
      location_id INTEGER REFERENCES locations(id),
      condition_out TEXT, accessories_out TEXT, notes TEXT, photo TEXT,
      project_id INTEGER REFERENCES projects(id),
      user_id INTEGER REFERENCES users(id),
      status TEXT NOT NULL DEFAULT 'abierto' CHECK (status IN ('abierto','devuelto','extraviado')),
      returned_at TEXT, return_staff_id INTEGER REFERENCES employees(id),
      condition_in TEXT, accessories_in TEXT, location_in_id INTEGER REFERENCES locations(id),
      return_notes TEXT, return_photo TEXT, received_by INTEGER REFERENCES users(id))""")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_loan_tool ON tool_loans(tool_id, status)")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_loan_staff ON tool_loans(staff_id, status)")
    # un préstamo abierto por herramienta
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_loan_open ON tool_loans(tool_id) WHERE status='abierto'")
    conn.execute("""CREATE TABLE IF NOT EXISTS tool_events (
      id INTEGER PRIMARY KEY,
      tool_id INTEGER NOT NULL REFERENCES tools(id),
      kind TEXT NOT NULL, detail TEXT, loan_id INTEGER REFERENCES tool_loans(id),
      staff_id INTEGER REFERENCES employees(id),
      user_id INTEGER REFERENCES users(id),
      created_at TEXT DEFAULT (datetime('now','localtime')))""")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_tev_tool ON tool_events(tool_id, created_at)")


EXPENSE_STATUS = {"pendiente_autorizacion": "Pendiente de autorización", "autorizado": "Autorizado", "rechazado": "Rechazado",
                  "en_proceso_compra": "En proceso de compra", "compra_realizada": "Compra realizada",
                  "pendiente_pago": "Pendiente de pago", "pagado": "Pagado", "cancelado": "Cancelado",
                  "historico": "Histórico (COP)"}
PROJECT_STATUS = {"pendiente": "Pendiente", "activo": "Activo", "en_proceso": "En proceso", "suspendido": "Suspendido",
                  "finalizado": "Finalizado", "cancelado": "Cancelado"}


@migration(8, "Control de gastos, proyectos con presupuesto por categoría, control presupuestal y proveedores ampliados")
def _m8(conn):
    for name, definition in (("legal_name", "TEXT"), ("address", "TEXT"), ("terms", "TEXT"), ("lead_time_days", "INTEGER"),
                             ("notes", "TEXT")):
        add_column(conn, "suppliers", name, definition)
    for name, definition in (("client", "TEXT"), ("client_po", "TEXT"), ("identification", "TEXT"), ("classification", "TEXT"),
                             ("responsible_id", "INTEGER REFERENCES employees(id)"), ("total_amount", "REAL"),
                             ("start_date", "TEXT"), ("end_date", "TEXT"), ("status", "TEXT NOT NULL DEFAULT 'activo'"),
                             ("notes", "TEXT"), ("created_at", "TEXT")):
        add_column(conn, "projects", name, definition)
    conn.execute("UPDATE projects SET status = CASE WHEN active=1 THEN 'activo' ELSE 'finalizado' END WHERE status IS NULL")
    conn.execute("""CREATE TABLE IF NOT EXISTS project_budgets (
      project_id INTEGER NOT NULL REFERENCES projects(id),
      category_id INTEGER NOT NULL REFERENCES catalog_items(id),
      amount REAL NOT NULL DEFAULT 0,
      mode TEXT NOT NULL DEFAULT 'monto' CHECK (mode IN ('monto','porcentaje')),
      PRIMARY KEY (project_id, category_id))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS expenses (
      id INTEGER PRIMARY KEY,
      folio TEXT UNIQUE NOT NULL,
      expense_date TEXT NOT NULL,
      staff_id INTEGER REFERENCES employees(id),
      department_id INTEGER REFERENCES departments(id),
      project_id INTEGER REFERENCES projects(id),
      system TEXT,
      supplier_id INTEGER REFERENCES suppliers(id),
      description TEXT NOT NULL,
      delivery_time TEXT,
      amount REAL NOT NULL CHECK (amount >= 0),
      currency TEXT NOT NULL DEFAULT 'MXN',
      exchange_rate REAL NOT NULL DEFAULT 1,
      priority TEXT,
      budget_category_id INTEGER REFERENCES catalog_items(id),
      status TEXT NOT NULL DEFAULT 'pendiente_autorizacion' CHECK (status IN
        ('pendiente_autorizacion','autorizado','rechazado','en_proceso_compra','compra_realizada','pendiente_pago','pagado','cancelado')),
      notes TEXT,
      source TEXT,
      created_by INTEGER REFERENCES users(id),
      created_at TEXT DEFAULT (datetime('now','localtime')))""")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_exp_project ON expenses(project_id, status)")
    conn.execute("""CREATE TABLE IF NOT EXISTS expense_events (
      id INTEGER PRIMARY KEY,
      expense_id INTEGER NOT NULL REFERENCES expenses(id),
      from_status TEXT, to_status TEXT NOT NULL, notes TEXT,
      user_id INTEGER REFERENCES users(id),
      created_at TEXT DEFAULT (datetime('now','localtime')))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS attachments (
      id INTEGER PRIMARY KEY,
      entity TEXT NOT NULL, entity_id INTEGER NOT NULL,
      file TEXT NOT NULL, name TEXT,
      user_id INTEGER REFERENCES users(id),
      created_at TEXT DEFAULT (datetime('now','localtime')))""")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_att ON attachments(entity, entity_id)")
    add_column(conn, "purchase_orders", "expense_id", "INTEGER REFERENCES expenses(id)")
    for k, v in (("semaforo_amarillo", "70"), ("semaforo_naranja", "90"), ("semaforo_rojo", "100")):
        conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?,?)", (k, v))


@migration(9, "Gerencia autoriza solicitudes de material de cualquier departamento")
def _m9(conn):
    conn.execute("INSERT INTO role_permissions(role, perm, allowed) VALUES ('gerencia','autorizar_solicitudes',1) "
                 "ON CONFLICT(role, perm) DO UPDATE SET allowed=1")


@migration(10, "Accesos por usuario: módulos visibles y permisos personalizados encima de los del perfil")
def _m10(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS user_permissions (
      user_id INTEGER NOT NULL REFERENCES users(id),
      perm TEXT NOT NULL,
      allowed INTEGER NOT NULL,
      updated_at TEXT DEFAULT (datetime('now','localtime')),
      PRIMARY KEY (user_id, perm))""")
    roles = [r[0] for r in conn.execute("SELECT DISTINCT role FROM role_permissions")]
    for role in roles:
        for p in MODULE_PERMS:  # al agregarse, todos los perfiles conservan los módulos que ya veían
            conn.execute("INSERT OR IGNORE INTO role_permissions(role, perm, allowed) VALUES (?,?,1)", (role, p))


DOC_TYPES = ("Cotización", "Factura", "Orden de compra", "Comprobante de pago", "Complemento de pago", "Evidencia o foto", "Otro")


@migration(11, "Documentos con tipo (cotización, factura, comprobante…) y folios de cotización, factura y pago en gastos")
def _m11(conn):
    add_column(conn, "attachments", "doc_type", "TEXT")
    add_column(conn, "attachments", "active", "INTEGER NOT NULL DEFAULT 1")
    add_column(conn, "attachments", "removed_by", "INTEGER REFERENCES users(id)")
    add_column(conn, "attachments", "removed_at", "TEXT")
    for col in ("quote_ref", "invoice_ref", "payment_ref"):
        add_column(conn, "expenses", col, "TEXT")


@migration(12, "Sistemas y clasificaciones de proyecto que usa Solmei en su Control de Gastos")
def _m12(conn):
    # Solo listas para los formularios (editables en Catálogos); no se copia ningún registro histórico.
    for i, n in enumerate(("Eléctrico", "Mecánico", "Viáticos", "Transporte", "Mano de obra", "Marketing", "Gastos de representación")):
        conn.execute("INSERT OR IGNORE INTO catalog_items(kind, name, sort) VALUES ('sistemas',?,?)", (n, i))
    for i, n in enumerate(("Job", "Servicio", "Refacción", "Póliza")):
        conn.execute("INSERT OR IGNORE INTO catalog_items(kind, name, sort) VALUES ('clasificaciones_proyecto',?,?)", (n, i))
    conn.execute("INSERT OR IGNORE INTO catalog_items(kind, name, extra, sort) VALUES ('categorias_presupuestales',"
                 "'Gastos de representación','costo',6)")


# Datos provisionales: lista separada por comas de lo que falta validar («existencia», «costo», «ubicacion»).
PENDING_FIELDS = {"existencia": "Existencia", "costo": "Costo", "ubicacion": "Ubicación", "codigo": "Código CONTPAQi"}


@migration(13, "Datos provisionales marcados como pendientes de validación, gastos históricos y avisos de Compras por usuario")
def _m13(conn):
    for table in ("materials", "tools", "locations"):
        add_column(conn, table, "pending_validation", "TEXT")
    # «historico»: gastos traídos de COP sin aprobación marcada; no son pendientes de autorizar
    rebuild_table(conn, "expenses", """CREATE TABLE {name} (
      id INTEGER PRIMARY KEY,
      folio TEXT UNIQUE NOT NULL,
      expense_date TEXT NOT NULL,
      staff_id INTEGER REFERENCES employees(id),
      department_id INTEGER REFERENCES departments(id),
      project_id INTEGER REFERENCES projects(id),
      system TEXT,
      supplier_id INTEGER REFERENCES suppliers(id),
      description TEXT NOT NULL,
      delivery_time TEXT,
      amount REAL NOT NULL CHECK (amount >= 0),
      currency TEXT NOT NULL DEFAULT 'MXN',
      exchange_rate REAL NOT NULL DEFAULT 1,
      priority TEXT,
      budget_category_id INTEGER REFERENCES catalog_items(id),
      status TEXT NOT NULL DEFAULT 'pendiente_autorizacion' CHECK (status IN
        ('pendiente_autorizacion','autorizado','rechazado','en_proceso_compra','compra_realizada','pendiente_pago','pagado',
         'cancelado','historico')),
      notes TEXT,
      source TEXT,
      created_by INTEGER REFERENCES users(id),
      created_at TEXT DEFAULT (datetime('now','localtime')),
      quote_ref TEXT, invoice_ref TEXT, payment_ref TEXT)""")
    conn.execute("INSERT INTO role_permissions(role, perm, allowed) VALUES ('compras','avisos_compras',1) "
                 "ON CONFLICT(role, perm) DO UPDATE SET allowed=1")


@migration(14, "Cotizaciones leídas de PDF o foto: archivo original y folio del proveedor")
def _m14(conn):
    add_column(conn, "quotes", "file", "TEXT")
    add_column(conn, "quotes", "ref", "TEXT")


# Permisos configurables. El administrador siempre los tiene todos (no puede quedarse sin acceso).
# Los «mod_*» deciden qué módulos ve cada quien; además cada módulo sigue pidiendo su perfil o permiso de trabajo.

MODULES = {
    "mod_tablero": "Módulo · Tablero", "mod_materiales": "Módulo · Materiales", "mod_solicitudes": "Módulo · Solicitudes",
    "mod_almacen": "Módulo · Almacén", "mod_herramientas": "Módulo · Herramientas", "mod_compras": "Módulo · Compras",
    "mod_proveedores": "Módulo · Proveedores", "mod_gastos": "Módulo · Control de gastos", "mod_proyectos": "Módulo · Proyectos",
    "mod_presupuesto": "Módulo · Control presupuestal", "mod_inventario_fisico": "Módulo · Inventario físico",
    "mod_costos": "Módulo · Costos y valorización", "mod_reportes": "Módulo · Indicadores y reportes",
    "mod_contpaqi": "Módulo · CONTPAQi", "mod_admin": "Módulo · Usuarios y administración",
}
MODULE_PERMS = set(MODULES)

PERMISSIONS = {
    "ver_materiales": "Consultar materiales",
    "ver_existencias": "Consultar existencias",
    "ver_ubicaciones": "Consultar ubicaciones",
    "registrar_solicitudes": "Registrar solicitudes",
    "autorizar_solicitudes": "Autorizar solicitudes",
    "registrar_entradas": "Registrar entradas",
    "registrar_salidas": "Registrar salidas",
    "registrar_devoluciones": "Registrar devoluciones",
    "registrar_prestamos": "Registrar préstamos de herramienta",
    "registrar_transferencias": "Registrar transferencias",
    "autorizar_ajustes": "Autorizar ajustes",
    "admin_materiales": "Administrar materiales",
    "admin_herramientas": "Administrar herramientas",
    "admin_empleados": "Administrar empleados",
    "ver_costos": "Consultar costos",
    "registrar_gastos": "Registrar gastos",
    "autorizar_gastos": "Autorizar gastos",
    "ver_proyectos": "Consultar proyectos",
    "admin_presupuestos": "Administrar presupuestos",
    "importar": "Importar información",
    "exportar": "Exportar información",
    "cierres_diarios": "Realizar cierres diarios",
    "avisos_compras": "Recibir avisos de Compras",
    **MODULES,
}
_BASE = {"ver_materiales", "ver_existencias", "ver_ubicaciones", "registrar_solicitudes"} | MODULE_PERMS
DEFAULT_ROLE_PERMS = {
    "admin": "*",
    "almacen": _BASE | {"registrar_entradas", "registrar_salidas", "registrar_devoluciones", "registrar_prestamos",
                        "registrar_transferencias", "admin_materiales", "admin_herramientas", "exportar",
                        "cierres_diarios"},
    "compras": _BASE | {"ver_costos", "registrar_gastos", "ver_proyectos", "importar", "exportar", "avisos_compras"},
    "contabilidad": _BASE | {"ver_costos", "ver_proyectos", "importar", "exportar"},
    "gerencia": _BASE | {"autorizar_solicitudes", "autorizar_ajustes", "admin_empleados", "ver_costos",
                         "registrar_gastos", "autorizar_gastos", "ver_proyectos", "admin_presupuestos", "exportar"},
    "colaborador": set(_BASE),
}


# ---------------------------------------------------------------- un solo servidor por base

LOCK_STALE_SECONDS = 90


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))  # no envía datos; solo elige la interfaz de la red local
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"


def _port_busy(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def lock_path():
    return os.path.join(os.path.dirname(os.path.abspath(db_path())), "servidor.lock")


def read_lock():
    try:
        with open(lock_path(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def acquire_server_lock(port):
    """Evita que dos computadoras abran servidores sobre la misma base.
    Devuelve (True, info_propia) o (False, info_del_servidor_activo)."""
    me = {"host": socket.gethostname(), "ip": lan_ip(), "port": port, "pid": os.getpid(),
          "started": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    other = read_lock()
    if other and time.time() - other.get("heartbeat", 0) < LOCK_STALE_SECONDS:
        if other.get("host") != me["host"] or _port_busy(other.get("port", port)):
            return False, other

    def write():
        me["heartbeat"] = time.time()
        tmp = lock_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(me, f)
        os.replace(tmp, lock_path())

    write()

    def beat():
        while True:
            time.sleep(30)
            try:
                current = read_lock()
                if current and current.get("host") != me["host"] and \
                        time.time() - current.get("heartbeat", 0) < LOCK_STALE_SECONDS:
                    continue  # otro equipo tomó el control tras una caída larga; no se le pisa
                write()
            except OSError:
                pass

    threading.Thread(target=beat, daemon=True).start()
    return True, me


def release_server_lock():
    info = read_lock()
    if info and info.get("host") == socket.gethostname() and info.get("pid") == os.getpid():
        info["heartbeat"] = 0
        try:
            with open(lock_path(), "w", encoding="utf-8") as f:
                json.dump(info, f)
        except OSError:
            pass


def init_db(path=None, seed=True):
    conn = connect(path)
    conn.executescript(SCHEMA)
    for k, v in DEFAULT_SETTINGS.items():
        conn.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?,?)", (k, v))
    conn.commit()
    empty = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
    password = None
    if empty and seed:
        password = seed_minimal(conn) if os.environ.get("SOLMEI_SIN_DEMO") else seed_demo(conn)
    run_migrations(conn, path, backup_first=not empty)
    conn.close()
    return password


def next_folio(conn, prefix):
    year = datetime.now().year
    key = f"{prefix}-{year}"
    row = conn.execute("SELECT value FROM counters WHERE prefix=?", (key,)).fetchone()
    value = (row[0] if row else 0) + 1
    conn.execute("INSERT INTO counters(prefix, value) VALUES (?,?) "
                 "ON CONFLICT(prefix) DO UPDATE SET value=excluded.value", (key, value))
    return f"{prefix}-{year}-{value:04d}"


# ---------------------------------------------------------------- arranque sin datos demo

def seed_minimal(conn):
    """Base limpia para operar con datos reales: solo el usuario admin."""
    password = secrets.token_urlsafe(9)
    for d in OFFICIAL_DEPARTMENTS:
        conn.execute("INSERT INTO departments(name) VALUES (?)", (d,))
    dept = conn.execute("SELECT id FROM departments WHERE name='Administración'").fetchone()[0]
    conn.execute("INSERT INTO users(username, name, password_hash, role, department_id, must_change) VALUES (?,?,?,?,?,1)",
                 ("admin", "Administrador", generate_password_hash(password), "admin", dept))
    conn.commit()
    with open(os.path.join(DATA_DIR, "credenciales_iniciales.txt"), "w", encoding="utf-8") as f:
        f.write(f"Usuario: admin\nContraseña inicial: {password}\nCámbiala en el primer ingreso y borra este archivo.\n")
    return password


# ---------------------------------------------------------------- datos demo

def seed_demo(conn):
    """Carga datos inventados para recorrer todo el flujo. Devuelve la contraseña inicial."""
    rnd = random.Random(7)
    password = os.environ.get("SOLMEI_DEMO_PASSWORD") or secrets.token_urlsafe(6)
    pw_hash = generate_password_hash(password)
    now = datetime.now()

    depts = ["Mantenimiento", "Automatización", "Instalaciones eléctricas", "Embalaje",
             "Administración", "Almacén"]
    for d in depts:
        conn.execute("INSERT INTO departments(name) VALUES (?)", (d,))
    dept = {r["name"]: r["id"] for r in conn.execute("SELECT * FROM departments")}

    projects = [("PRY-001", "Cliente A · Mantenimiento de línea 3"),
                ("PRY-002", "Cliente B · Automatización de transportador"),
                ("PRY-003", "Cliente C · Instalación eléctrica nave 2"),
                ("PRY-004", "Cliente D · Embalaje y traslado de prensa"),
                ("CC-INT", "Centro de costos interno · Taller y oficina")]
    for c, n in projects:
        conn.execute("INSERT INTO projects(code, name) VALUES (?,?)", (c, n))
    proj = [r["id"] for r in conn.execute("SELECT id FROM projects ORDER BY id")]

    cats = ["Eléctrico", "Neumático", "Herramienta", "Consumibles", "Refacciones mecánicas",
            "Equipo de protección"]
    for c in cats:
        conn.execute("INSERT INTO categories(name) VALUES (?)", (c,))
    cat = {r["name"]: r["id"] for r in conn.execute("SELECT * FROM categories")}

    # Usuarios inventados (nombres ficticios)
    users = [
        ("admin", "Administrador General", "admin", "Administración", 0),
        ("admin2", "Administrador Sistemas", "admin", "Administración", 0),
        ("almacen1", "Encargado de Almacén", "almacen", "Almacén", 0),
        ("almacen2", "Auxiliar de Almacén", "almacen", "Almacén", 0),
        ("compras1", "Comprador 1", "compras", "Administración", 0),
        ("compras2", "Comprador 2", "compras", "Administración", 0),
        ("compras3", "Comprador 3", "compras", "Administración", 0),
        ("conta1", "Contabilidad 1", "contabilidad", "Administración", 0),
        ("conta2", "Contabilidad 2", "contabilidad", "Administración", 0),
        ("conta3", "Contabilidad 3", "contabilidad", "Administración", 0),
        ("gerencia1", "Gerencia 1", "gerencia", "Administración", 1),
        ("gerencia2", "Gerencia 2", "gerencia", "Administración", 0),
        ("gerencia3", "Gerencia 3", "gerencia", "Administración", 0),
    ]
    tech_depts = ["Mantenimiento", "Automatización", "Instalaciones eléctricas", "Embalaje"]
    for i in range(1, 16):
        d = tech_depts[(i - 1) % 4]
        head = 1 if i <= 4 else 0
        users.append((f"colab{i}", f"{'Jefe' if head else 'Técnico'} {d} {i}", "colaborador", d, head))
    for u, n, r, d, h in users:
        conn.execute("INSERT INTO users(username, name, email, password_hash, role, department_id, is_head, must_change) "
                     "VALUES (?,?,?,?,?,?,?,1)", (u, n, f"{u}@ejemplo.com", pw_hash, r, dept[d], h))
    uid = {r["username"]: r["id"] for r in conn.execute("SELECT id, username FROM users")}

    suppliers = [("PRV-001", "Distribuidora Eléctrica del Centro", "DEC010101AAA"),
                 ("PRV-002", "Neumática Industrial Potosina", "NIP020202BBB"),
                 ("PRV-003", "Ferretera Industrial El Tornillo", "FIT030303CCC"),
                 ("PRV-004", "Seguridad Industrial Bajío", "SIB040404DDD"),
                 ("PRV-005", "Rodamientos y Transmisiones MX", "RTM050505EEE")]
    for c, n, rfc in suppliers:
        conn.execute("INSERT INTO suppliers(code, name, rfc, contact, phone, email) VALUES (?,?,?,?,?,?)",
                     (c, n, rfc, "Ventas", "444 000 0000", f"ventas@{c.lower()}.ejemplo.com"))
    sup = [r["id"] for r in conn.execute("SELECT id FROM suppliers ORDER BY id")]

    mats = [
        ("ELE-0001", "Cable THW calibre 12 rojo", "M", "Eléctrico", 1.8, 200, 1000, 0, 1),
        ("ELE-0002", "Cable THW calibre 10 negro", "M", "Eléctrico", 2.9, 150, 800, 0, 1),
        ("ELE-0003", "Interruptor termomagnético 3P 30A", "PZA", "Eléctrico", 685, 4, 12, 0, 1),
        ("ELE-0004", "Contactor 3P 25A bobina 220V", "PZA", "Eléctrico", 540, 3, 10, 0, 1),
        ("ELE-0005", "Relevador 24VDC con base", "PZA", "Eléctrico", 145, 10, 40, 0, 1),
        ("ELE-0006", "Clema de paso riel DIN 4mm", "PZA", "Eléctrico", 18, 100, 400, 0, 1),
        ("ELE-0007", "Tubo conduit pared delgada 3/4", "TRAMO", "Eléctrico", 92, 20, 80, 0, 1),
        ("ELE-0008", "Sensor inductivo M18 PNP", "PZA", "Eléctrico", 420, 4, 15, 0, 1),
        ("ELE-0009", "Fuente de poder 24VDC 5A", "PZA", "Eléctrico", 1150, 2, 6, 0, 1),
        ("ELE-0010", "Cinta de aislar negra", "PZA", "Eléctrico", 22, 30, 120, 0, 1),
        ("NEU-0001", "Manguera poliuretano 8mm azul", "M", "Neumático", 14, 50, 300, 0, 2),
        ("NEU-0002", "Conector rápido recto 8mm 1/4", "PZA", "Neumático", 38, 30, 120, 0, 2),
        ("NEU-0003", "Electroválvula 5/2 24VDC", "PZA", "Neumático", 980, 2, 6, 0, 2),
        ("NEU-0004", "Cilindro neumático 32x100", "PZA", "Neumático", 1450, 1, 4, 0, 2),
        ("NEU-0005", "Unidad de mantenimiento FRL 1/4", "PZA", "Neumático", 860, 1, 4, 0, 2),
        ("HER-0001", "Taladro inalámbrico 20V", "PZA", "Herramienta", 3200, 2, 5, 1, 3),
        ("HER-0002", "Multímetro digital true RMS", "PZA", "Herramienta", 1850, 2, 6, 1, 3),
        ("HER-0003", "Juego de llaves combinadas 14 pzas", "JGO", "Herramienta", 1250, 2, 5, 1, 3),
        ("HER-0004", "Pinza ponchadora para terminales", "PZA", "Herramienta", 640, 2, 6, 1, 3),
        ("HER-0005", "Esmeriladora angular 4 1/2", "PZA", "Herramienta", 1690, 1, 4, 1, 3),
        ("HER-0006", "Escalera de tijera 6 peldaños", "PZA", "Herramienta", 2100, 1, 3, 1, 3),
        ("CON-0001", "Disco de corte 4 1/2 metal", "PZA", "Consumibles", 28, 40, 150, 0, 3),
        ("CON-0002", "Broca HSS 1/4", "PZA", "Consumibles", 35, 20, 80, 0, 3),
        ("CON-0003", "Cincho plástico 30 cm (bolsa 100)", "BOLSA", "Consumibles", 85, 10, 40, 0, 3),
        ("CON-0004", "Tornillo hexagonal 3/8 x 1 grado 5", "PZA", "Consumibles", 4.5, 200, 800, 0, 3),
        ("CON-0005", "Taquete expansivo 3/8", "PZA", "Consumibles", 6, 150, 600, 0, 3),
        ("CON-0006", "Grasa multipropósito 1 kg", "PZA", "Consumibles", 165, 5, 20, 0, 5),
        ("CON-0007", "Playo para embalaje 18 in", "ROLLO", "Consumibles", 310, 10, 40, 0, 3),
        ("CON-0008", "Fleje de polipropileno", "ROLLO", "Consumibles", 520, 4, 15, 0, 3),
        ("REF-0001", "Rodamiento 6205 2RS", "PZA", "Refacciones mecánicas", 95, 10, 40, 0, 5),
        ("REF-0002", "Rodamiento 6305 ZZ", "PZA", "Refacciones mecánicas", 140, 6, 24, 0, 5),
        ("REF-0003", "Banda en V A-42", "PZA", "Refacciones mecánicas", 180, 4, 16, 0, 5),
        ("REF-0004", "Chumacera de piso 1 in", "PZA", "Refacciones mecánicas", 260, 4, 12, 0, 5),
        ("REF-0005", "Cadena de rodillos 40 (tramo 3 m)", "PZA", "Refacciones mecánicas", 420, 2, 8, 0, 5),
        ("EPP-0001", "Guante de carnaza", "PAR", "Equipo de protección", 48, 30, 120, 0, 4),
        ("EPP-0002", "Lentes de seguridad claros", "PZA", "Equipo de protección", 35, 30, 100, 0, 4),
        ("EPP-0003", "Casco de seguridad tipo I", "PZA", "Equipo de protección", 160, 6, 25, 0, 4),
        ("EPP-0004", "Arnés de cuerpo completo", "PZA", "Equipo de protección", 1350, 2, 6, 1, 4),
        ("EPP-0005", "Tapones auditivos (caja 100)", "CAJA", "Equipo de protección", 420, 2, 8, 0, 4),
        ("EPP-0006", "Chaleco reflejante", "PZA", "Equipo de protección", 75, 10, 40, 0, 4),
    ]
    racks = ["A", "B", "C", "D"]
    for code, desc, unit, c, cost, mn, mx, reusable, _s in mats:
        loc = f"Rack {rnd.choice(racks)}-{rnd.randint(1, 4)} · Nivel {rnd.randint(1, 3)}"
        conn.execute("INSERT INTO materials(code, description, unit, category_id, location, min_stock, max_stock, "
                     "reusable, last_cost) VALUES (?,?,?,?,?,?,?,?,?)",
                     (code, desc, unit, cat[c], loc, mn, mx, reusable, cost))
    mat_rows = conn.execute("SELECT * FROM materials ORDER BY id").fetchall()
    mat_sup = {m[0]: sup[m[8] - 1] for m in mats}

    def ts(dt):
        return dt.strftime("%Y-%m-%d %H:%M:%S")

    def move(mtype, m_id, qty, cost, user, when, **kw):
        m = conn.execute("SELECT stock, avg_cost FROM materials WHERE id=?", (m_id,)).fetchone()
        stock, avg = m["stock"], m["avg_cost"]
        if mtype in ("entrada", "carga_inicial", "devolucion", "ajuste_pos"):
            if mtype in ("entrada", "carga_inicial"):
                avg = (stock * avg + qty * cost) / (stock + qty) if stock + qty else cost
            else:
                cost = avg
            stock += qty
        else:
            cost = avg
            stock -= qty
        conn.execute("UPDATE materials SET stock=?, avg_cost=? WHERE id=?", (stock, round(avg, 4), m_id))
        folio = next_folio(conn, "MOV")
        conn.execute("INSERT INTO movements(folio, type, material_id, qty, unit_cost, total_cost, stock_after, avg_after, user_id, "
                     "project_id, department_id, employee_id, request_id, po_line_id, notes, synced, created_at) "
                     "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (folio, mtype, m_id, qty, round(cost, 4), round(qty * cost, 2), stock, round(avg, 4), user,
                      kw.get("project"), kw.get("dept"), kw.get("employee"), kw.get("request"),
                      kw.get("po_line"), kw.get("notes"), kw.get("synced", 1), ts(when)))

    start = now - timedelta(days=150)
    # Carga inicial de existencias
    for m in mat_rows:
        qty = round(m["max_stock"] * rnd.uniform(0.5, 0.9))
        move("carga_inicial", m["id"], qty, m["last_cost"], uid["admin"], start, notes="Carga inicial de existencias")

    # Órdenes de compra históricas recibidas
    buyers = [uid["compras1"], uid["compras2"], uid["compras3"]]
    for k in range(10):
        when = start + timedelta(days=10 + k * 13)
        chosen = rnd.sample(list(mat_rows), 3)
        s = mat_sup[chosen[0]["code"]]
        urgent = 1 if k in (2, 5, 6, 9) else 0
        folio = next_folio(conn, "OC")
        conn.execute("INSERT INTO purchase_orders(folio, supplier_id, project_id, status, urgent, expected_date, arrived_at, "
                     "received_at, created_by, created_at, contpaqi_ref) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                     (folio, s, rnd.choice(proj), "recibida", urgent, (when + timedelta(days=5)).date().isoformat(),
                      ts(when + timedelta(days=5)), ts(when + timedelta(days=5, hours=2)), rnd.choice(buyers), ts(when),
                      f"COMPRA-{1000 + k}"))
        po_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        for m in chosen:
            qty = max(1, round(m["max_stock"] * rnd.uniform(0.2, 0.4)))
            price = round(m["last_cost"] * rnd.uniform(0.95, 1.12), 2)
            conn.execute("INSERT INTO po_lines(po_id, material_id, qty, unit_price, qty_received) VALUES (?,?,?,?,?)",
                         (po_id, m["id"], qty, price, qty))
            line_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            move("entrada", m["id"], qty, price, uid["almacen1"], when + timedelta(days=5, hours=2),
                 po_line=line_id, notes=f"Entrada {folio}")
            conn.execute("UPDATE materials SET last_cost=? WHERE id=?", (price, m["id"]))

    # Solicitudes históricas entregadas
    colabs = [r for r in conn.execute("SELECT * FROM users WHERE role='colaborador'")]
    heads = {r["department_id"]: r["id"] for r in colabs if r["is_head"]}
    consumable = [m for m in mat_rows if not m["reusable"]]
    for k in range(45):
        when = start + timedelta(days=5 + k * 3, hours=rnd.randint(8, 12))
        req = rnd.choice(colabs)
        p = rnd.choice(proj)
        folio = next_folio(conn, "SOL")
        head_at = when + timedelta(hours=rnd.randint(1, 4))
        auth_at = head_at + timedelta(hours=1)
        prep_at = auth_at + timedelta(hours=1)
        deliv_at = prep_at + timedelta(hours=rnd.randint(1, 20))
        conn.execute("INSERT INTO requests(folio, requester_id, department_id, project_id, reason, status, head_id, head_at, "
                     "auth_id, auth_at, prepared_by, prepared_at, delivered_by, delivered_at, received_at, created_at) "
                     "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (folio, req["id"], req["department_id"], p, "Trabajo programado en proyecto", "recibida",
                      heads.get(req["department_id"]), ts(head_at), uid["almacen1"], ts(auth_at), uid["almacen2"],
                      ts(prep_at), uid["almacen1"], ts(deliv_at), ts(deliv_at + timedelta(minutes=20)), ts(when)))
        rid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        for m in rnd.sample(consumable, rnd.randint(1, 3)):
            cur = conn.execute("SELECT stock FROM materials WHERE id=?", (m["id"],)).fetchone()["stock"]
            qty = max(1, round(m["max_stock"] * rnd.uniform(0.03, 0.12)))
            qty = min(qty, cur)
            if qty <= 0:
                continue
            conn.execute("INSERT INTO request_lines(request_id, material_id, qty, delivered_qty) VALUES (?,?,?,?)",
                         (rid, m["id"], qty, qty))
            move("salida", m["id"], qty, 0, uid["almacen1"], deliv_at, project=p, dept=req["department_id"],
                 employee=req["id"], request=rid, notes=f"Salida {folio}")

    # Forzar un material agotado y dos en mínimo para mostrar alertas
    for code, target in (("ELE-0009", 0), ("NEU-0003", 1), ("REF-0003", 3)):
        m = conn.execute("SELECT * FROM materials WHERE code=?", (code,)).fetchone()
        diff = m["stock"] - target
        if diff > 0:
            move("salida", m["id"], diff, 0, uid["almacen1"], now - timedelta(days=4), project=proj[0],
                 dept=dept["Mantenimiento"], employee=uid["colab1"], notes="Consumo en proyecto")
        conn.execute("UPDATE materials SET min_alerted=1 WHERE id=?", (m["id"],))

    # Conteo físico aplicado con diferencias
    cfolio = next_folio(conn, "INV")
    cdate = now - timedelta(days=20)
    conn.execute("INSERT INTO counts(folio, status, category_id, notes, created_by, created_at, submitted_at, approved_by, applied_at) "
                 "VALUES (?,?,?,?,?,?,?,?,?)", (cfolio, "aplicado", cat["Consumibles"], "Conteo cíclico de consumibles", uid["almacen1"],
                                            ts(cdate), ts(cdate + timedelta(hours=3)), uid["gerencia1"],
                                            ts(cdate + timedelta(hours=5))))
    cid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    sys_val = diff_val = 0
    for m in conn.execute("SELECT * FROM materials WHERE category_id=?", (cat["Consumibles"],)).fetchall():
        counted = m["stock"] + rnd.choice([0, 0, 0, -1, -2, 1])
        counted = max(0, counted)
        conn.execute("INSERT INTO count_lines(count_id, material_id, system_qty, counted_qty, unit_cost) VALUES (?,?,?,?,?)",
                     (cid, m["id"], m["stock"], counted, m["avg_cost"]))
        sys_val += m["stock"] * m["avg_cost"]
        diff_val += abs(counted - m["stock"]) * m["avg_cost"]
        d = counted - m["stock"]
        if d:
            move("ajuste_pos" if d > 0 else "ajuste_neg", m["id"], abs(d), 0, uid["almacen1"], cdate + timedelta(hours=5),
                 notes=f"Ajuste por conteo {cfolio}")
    conn.execute("UPDATE counts SET diff_pct=? WHERE id=?", (round(diff_val / sys_val * 100, 2) if sys_val else 0, cid))

    # Cierres mensuales anteriores
    first_this = now.replace(day=1)
    for back in (3, 2, 1):
        y, mth = first_this.year, first_this.month - back
        while mth <= 0:
            mth += 12
            y -= 1
        period = f"{y}-{mth:02d}"
        nm = datetime(y + (mth // 12), mth % 12 + 1, 1)
        closed = nm + timedelta(days=[6, 5, 3][3 - back])
        end = (nm - timedelta(days=1)).strftime("%Y-%m-%d")
        total = 0
        for m in mat_rows:
            last = conn.execute("SELECT stock_after, avg_after FROM movements WHERE material_id=? AND date(created_at)<=? "
                                "ORDER BY created_at DESC, id DESC LIMIT 1", (m["id"], end)).fetchone()
            if last:
                total += last["stock_after"] * (last["avg_after"] or 0)
        conn.execute("INSERT INTO closings(period, total_value, items, closed_by, closed_at, days_to_close) "
                     "VALUES (?,?,?,?,?,?)", (period, round(total, 2), len(mat_rows),
                                              uid["conta1"], ts(closed), [6, 5, 3][3 - back]))

    # Cotizaciones
    for m in rnd.sample(list(mat_rows), 12):
        for s in rnd.sample(sup, 3):
            conn.execute("INSERT INTO quotes(material_id, supplier_id, unit_price, delivery_days, quote_date, created_by) "
                         "VALUES (?,?,?,?,?,?)", (m["id"], s, round(m["last_cost"] * rnd.uniform(0.9, 1.2), 2),
                                                  rnd.randint(1, 10), (now - timedelta(days=rnd.randint(1, 30))).date().isoformat(),
                                                  uid["compras1"]))

    # ---- Casos abiertos para recorrer el flujo hoy
    # OC llegada sin cargar (dispara la bandeja de pendientes)
    m1 = conn.execute("SELECT * FROM materials WHERE code='ELE-0009'").fetchone()
    m2 = conn.execute("SELECT * FROM materials WHERE code='NEU-0003'").fetchone()
    folio = next_folio(conn, "OC")
    conn.execute("INSERT INTO purchase_orders(folio, supplier_id, project_id, status, urgent, expected_date, arrived_at, "
                 "created_by, created_at, contpaqi_ref) VALUES (?,?,?,?,?,?,?,?,?,?)",
                 (folio, sup[0], proj[0], "llegada", 1, (now - timedelta(days=2)).date().isoformat(),
                  ts(now - timedelta(hours=30)), uid["compras1"], ts(now - timedelta(days=4)), "COMPRA-2001"))
    po_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.execute("INSERT INTO po_lines(po_id, material_id, qty, unit_price) VALUES (?,?,?,?)", (po_id, m1["id"], 4, 1180))
    conn.execute("INSERT INTO po_lines(po_id, material_id, qty, unit_price) VALUES (?,?,?,?)", (po_id, m2["id"], 3, 1010))
    # OC abierta en tránsito
    m3 = conn.execute("SELECT * FROM materials WHERE code='REF-0003'").fetchone()
    folio = next_folio(conn, "OC")
    conn.execute("INSERT INTO purchase_orders(folio, supplier_id, project_id, status, expected_date, created_by, created_at) "
                 "VALUES (?,?,?,?,?,?,?)", (folio, sup[4], proj[1], "abierta", (now + timedelta(days=3)).date().isoformat(),
                                           uid["compras2"], ts(now - timedelta(days=1))))
    po_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.execute("INSERT INTO po_lines(po_id, material_id, qty, unit_price) VALUES (?,?,?,?)", (po_id, m3["id"], 12, 185))

    # Solicitudes en distintos estatus
    def open_request(user, status, lines, hours_ago, **kw):
        u = conn.execute("SELECT * FROM users WHERE username=?", (user,)).fetchone()
        folio = next_folio(conn, "SOL")
        created = now - timedelta(hours=hours_ago)
        conn.execute("INSERT INTO requests(folio, requester_id, department_id, project_id, reason, status, head_id, head_at, "
                     "auth_id, auth_at, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                     (folio, u["id"], u["department_id"], kw.get("project", proj[1]), kw.get("reason", "Avance de proyecto"),
                      status, kw.get("head"), kw.get("head_at"), kw.get("auth"), kw.get("auth_at"), ts(created)))
        rid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        for code, q in lines:
            mid = conn.execute("SELECT id FROM materials WHERE code=?", (code,)).fetchone()[0]
            conn.execute("INSERT INTO request_lines(request_id, material_id, qty) VALUES (?,?,?)", (rid, mid, q))
        return rid

    open_request("colab5", "pendiente_jefe", [("ELE-0001", 50), ("ELE-0006", 20)], 3,
                 reason="Cableado de tablero de control")
    open_request("colab6", "pendiente_almacen", [("NEU-0001", 30), ("NEU-0002", 12)], 6,
                 head=uid["colab2"], head_at=ts(now - timedelta(hours=5)), reason="Cambio de mangueras en celda")
    open_request("colab7", "autorizada", [("CON-0001", 10), ("EPP-0001", 4)], 8, project=proj[2],
                 head=uid["colab3"], head_at=ts(now - timedelta(hours=7)), auth=uid["almacen1"],
                 auth_at=ts(now - timedelta(hours=6)), reason="Corte de soportería")

    # Herramienta entregada pendiente de devolución
    u = conn.execute("SELECT * FROM users WHERE username='colab8'").fetchone()
    taladro = conn.execute("SELECT * FROM materials WHERE code='HER-0001'").fetchone()
    folio = next_folio(conn, "SOL")
    d_at = now - timedelta(days=2)
    conn.execute("INSERT INTO requests(folio, requester_id, department_id, project_id, reason, status, head_id, head_at, auth_id, "
                 "auth_at, prepared_by, prepared_at, delivered_by, delivered_at, received_at, created_at) "
                 "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                 (folio, u["id"], u["department_id"], proj[3], "Perforación para anclajes", "recibida", uid["colab4"],
                  ts(d_at - timedelta(hours=3)), uid["almacen1"], ts(d_at - timedelta(hours=2)), uid["almacen2"],
                  ts(d_at - timedelta(hours=1)), uid["almacen1"], ts(d_at), ts(d_at + timedelta(minutes=10)),
                  ts(d_at - timedelta(hours=4))))
    rid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    conn.execute("INSERT INTO request_lines(request_id, material_id, qty, delivered_qty) VALUES (?,?,?,?)",
                 (rid, taladro["id"], 1, 1))
    move("salida", taladro["id"], 1, 0, uid["almacen1"], d_at, project=proj[3], dept=u["department_id"],
         employee=u["id"], request=rid, notes=f"Salida {folio}", synced=0)

    conn.execute("INSERT INTO notifications(user_id, title, body, link, kind) VALUES (?,?,?,?,?)",
                 (uid["admin"], "Bienvenido", "La aplicación arrancó con datos de ejemplo inventados.", "#/inicio", "info"))
    conn.execute("INSERT INTO activity(user_id, action, entity, detail) VALUES (?,?,?,?)",
                 (uid["admin"], "carga_demo", "sistema", "Datos de ejemplo cargados"))
    conn.commit()

    cred = os.path.join(DATA_DIR, "credenciales_iniciales.txt")
    with open(cred, "w", encoding="utf-8") as f:
        f.write("Contraseña inicial de todos los usuarios de ejemplo: " + password + "\n")
        f.write("Cada usuario debe cambiarla en su primer ingreso. Borre este archivo después de leerlo.\n")
        f.write("Usuarios: admin, almacen1, compras1, conta1, gerencia1, colab1 (jefe), colab5 (técnico) y más.\n")
    return password
