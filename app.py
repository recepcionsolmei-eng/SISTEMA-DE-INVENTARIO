"""Sistema Integral de Control de Inventarios · Solmei
Servidor web (Flask + SQLite). Ejecutar: python app.py
"""
import base64
import csv
import io
import os
import re
import smtplib
import threading
import uuid
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from functools import wraps

import segno
from flask import Flask, g, jsonify, request, send_file, send_from_directory, session
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from werkzeug.security import check_password_hash, generate_password_hash

import db

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(db.DATA_DIR, "fotos")

ROLES = ["admin", "almacen", "colaborador", "compras", "contabilidad", "gerencia"]
ROLE_LABEL = {"admin": "Administrador", "almacen": "Almacén", "colaborador": "Colaborador",
              "compras": "Compras", "contabilidad": "Contabilidad", "gerencia": "Gerencia administrativa"}
COST_ROLES = {"admin", "compras", "contabilidad", "gerencia"}
STOCK_ROLES = {"admin", "almacen"}
PURCHASE_ROLES = {"admin", "compras"}
PO_VIEW_ROLES = {"admin", "compras", "almacen", "contabilidad", "gerencia"}
REPORT_ROLES = {"admin", "gerencia", "contabilidad", "compras", "almacen"}
COUNT_APPROVERS = {"admin", "gerencia"}
CLOSING_ROLES = {"admin", "contabilidad"}
SYNC_ROLES = {"admin", "contabilidad", "compras"}

STATUS_LABEL = {"pendiente_jefe": "Pendiente de autorización",
                "pendiente_almacen": "Pendiente de autorización (Almacén)",
                "autorizada": "Autorizada", "en_preparacion": "En preparación",
                "entregada_parcial": "Entregada parcialmente", "entregada": "Entregada",
                "recibida": "Recibida (cerrada)", "rechazada": "Rechazada", "cancelada": "Cancelada"}


MOV_LABEL = {"entrada": "Entrada", "salida": "Salida", "devolucion": "Devolución", "ajuste_pos": "Ajuste +",
             "ajuste_neg": "Ajuste −", "carga_inicial": "Carga inicial", "transferencia_sal": "Transferencia (sale)",
             "transferencia_ent": "Transferencia (entra)"}


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message, self.status = message, status


def now_ts():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def create_app(db_file=None):
    app = Flask(__name__, static_folder="static", static_url_path="/static")
    app.config["SECRET_KEY"] = os.environ.get("SOLMEI_SECRET_KEY") or _secret_from_file()
    app.config["DB_FILE"] = db_file or db.db_path()
    app.config["MAX_CONTENT_LENGTH"] = 12 * 1024 * 1024
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=12)
    os.makedirs(UPLOAD_DIR, exist_ok=True)

    # ------------------------------------------------------------ infraestructura
    def conn():
        if "conn" not in g:
            g.conn = db.connect(app.config["DB_FILE"])
        return g.conn

    @app.before_request
    def _write_lock():
        """Toda petición que modifica datos toma el candado de escritura al inicio. Así dos personas que
        retiran el mismo material al mismo tiempo se atienden una tras otra y la segunda ve la existencia real."""
        if request.method in ("POST", "PUT", "DELETE") and request.path.startswith("/api/"):
            c = conn()
            if not c.in_transaction:
                c.execute("BEGIN IMMEDIATE")

    # Módulos que el administrador puede quitar a un perfil o a un usuario. El servidor bloquea sus datos,
    # no solo oculta la tarjeta del menú. (prefijo, métodos o None = todos, permiso de módulo)
    MODULE_API = [("/api/expenses", None, "mod_gastos"), ("/api/budget", None, "mod_presupuesto"),
                  ("/api/projects", None, "mod_proyectos"), ("/api/counts", None, "mod_inventario_fisico"),
                  ("/api/costs", None, "mod_costos"), ("/api/valuation", None, "mod_costos"), ("/api/closings", None, "mod_costos"),
                  ("/api/project-costs", None, "mod_costos"), ("/api/reports", None, "mod_reportes"),
                  ("/api/contpaqi", None, "mod_contpaqi"), ("/api/tools", None, "mod_herramientas"),
                  ("/api/tool-loans", None, "mod_herramientas"), ("/api/warehouse", None, "mod_almacen"),
                  ("/api/transfers", None, "mod_almacen"), (r"/api/purchase-orders(/\d+/cancel)?$", ("POST",), "mod_compras"),
                  ("/api/quotes", None, "mod_compras"), ("/api/reorder", None, "mod_compras"),
                  ("/api/suppliers", ("POST", "PUT"), "mod_proveedores"), (r"/api/requests$", ("POST",), "mod_solicitudes"),
                  ("/api/users", None, "mod_admin"), ("/api/permissions", None, "mod_admin"), ("/api/settings", ("PUT", "POST"), "mod_admin")]

    @app.before_request
    def _module_guard():
        if not request.path.startswith("/api/"):
            return
        u = current_user()
        if not u or u["role"] == "admin":
            return
        for prefix, methods, perm in MODULE_API:
            if re.match(prefix, request.path) and (methods is None or request.method in methods):
                if perm not in perms_of(u):
                    raise ApiError(f"No tienes acceso al módulo «{db.MODULES[perm].split('· ')[1]}». Pídelo al administrador.", 403)
                break

    @app.teardown_appcontext
    def _close(_exc):
        c = g.pop("conn", None)
        if c is not None:
            c.close()

    @app.errorhandler(ApiError)
    def _api_error(e):
        return jsonify({"error": e.message}), e.status

    @app.errorhandler(413)
    def _too_big(_e):
        return jsonify({"error": "El archivo es demasiado grande (máximo 12 MB)."}), 413

    def current_user():
        uid = session.get("uid")
        if not uid:
            return None
        if "user" not in g:
            g.user = conn().execute("SELECT * FROM users WHERE id=? AND active=1", (uid,)).fetchone()
        return g.user

    def login_required(roles=None):
        def deco(fn):
            @wraps(fn)
            def wrapper(*a, **kw):
                u = current_user()
                if not u:
                    raise ApiError("Tu sesión terminó. Vuelve a ingresar.", 401)
                if u["must_change"] and request.path not in ("/api/me", "/api/me/password", "/api/meta", "/api/notifications"):
                    raise ApiError("Cambia tu contraseña inicial antes de continuar.", 403)
                if roles and u["role"] not in roles:
                    raise ApiError("Tu perfil no tiene permiso para esta acción.", 403)
                return fn(*a, **kw)
            return wrapper
        return deco

    def body():
        return request.get_json(silent=True) or {}

    def rows(cur):
        return [dict(r) for r in cur]

    def log(action, entity=None, entity_id=None, detail=None):
        u = current_user()
        conn().execute("INSERT INTO activity(user_id, action, entity, entity_id, detail) VALUES (?,?,?,?,?)",
                       (u["id"] if u else None, action, entity, entity_id, detail))

    def setting(key, default=None):
        r = conn().execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return r["value"] if r and r["value"] not in (None, "") else default

    def num(v, field, positive=True, allow_zero=False):
        try:
            x = float(v)
        except (TypeError, ValueError):
            raise ApiError(f"{field}: escribe un número válido.")
        if positive and (x < 0 or (x == 0 and not allow_zero)):
            raise ApiError(f"{field}: debe ser mayor que cero.")
        return x

    # ------------------------------------------------------------ permisos configurables
    def perms_of(u):
        """Permisos efectivos del usuario. El administrador siempre tiene todos."""
        if not u:
            return set()
        if u["role"] == "admin":
            return set(db.PERMISSIONS)
        key = f"perms_u{u['id']}"
        if key not in g:
            perms = {r["perm"] for r in conn().execute(
                "SELECT perm FROM role_permissions WHERE role=? AND allowed=1", (u["role"],))}
            for r in conn().execute("SELECT perm, allowed FROM user_permissions WHERE user_id=?", (u["id"],)):
                (perms.add if r["allowed"] else perms.discard)(r["perm"])  # ajustes de este usuario encima de su perfil
            g.setdefault(key, perms)
        return g.get(key)

    def has_perm(u, perm):
        return perm in perms_of(u)

    def perm_required(*perms):
        """Verifica en el servidor (no solo en pantalla) que el usuario tenga alguno de los permisos."""
        def deco(fn):
            @wraps(fn)
            @login_required()
            def wrapper(*a, **kw):
                if not any(has_perm(current_user(), p) for p in perms):
                    raise ApiError("Tu perfil no tiene permiso para esta acción.", 403)
                return fn(*a, **kw)
            return wrapper
        return deco

    def active_employee(emp_id, field="Empleado"):
        """Empleado existente y activo; si no, error claro. Devuelve la fila con su departamento."""
        if not emp_id:
            raise ApiError(f"{field}: selecciona un empleado.")
        e = conn().execute("SELECT e.*, d.name AS department FROM employees e LEFT JOIN departments d "
                           "ON d.id=e.department_id WHERE e.id=?", (emp_id,)).fetchone()
        if not e:
            raise ApiError(f"{field}: el empleado no existe.")
        if not e["active"]:
            raise ApiError(f"{field}: {e['name']} está inactivo y no puede usarse en movimientos nuevos.")
        return e

    def active_location(loc_id=None, code=None, field="Ubicación"):
        c = conn()
        if loc_id:
            loc = c.execute("SELECT * FROM locations WHERE id=?", (loc_id,)).fetchone()
        elif code:
            loc = c.execute("SELECT * FROM locations WHERE code=?", (str(code).strip().upper(),)).fetchone()
        else:
            raise ApiError(f"{field}: selecciona rack, sección y caja.")
        if not loc:
            raise ApiError(f"{field}: la ubicación no existe en el catálogo.")
        if not loc["active"]:
            raise ApiError(f"{field}: la ubicación {loc['code']} está deshabilitada.")
        return loc

    # ------------------------------------------------------------ notificaciones
    def notify(user_ids, title, body_txt, link="", kind="info"):
        c = conn()
        for uid in set(i for i in user_ids if i):
            c.execute("INSERT INTO notifications(user_id, title, body, link, kind) VALUES (?,?,?,?,?)",
                      (uid, title, body_txt, link, kind))
        try:
            url = f"{base_url()}/{link}" if link else base_url()
        except Exception:
            url = ""
        _send_mail(c, list(set(i for i in user_ids if i)), title, body_txt + (f"\n\nÁbrelo aquí: {url}" if url else ""))

    def request_approvers(dept_id):
        """Quien recibe el aviso para autorizar: el jefe del área (si hay) y todos los que tienen el permiso
        «Autorizar solicitudes» (Gerencia). El administrador puede autorizar pero no se le avisa de cada una."""
        ids = set(heads_of(dept_id)) if dept_id else set()
        for r in conn().execute("SELECT * FROM users WHERE active=1 AND role<>'admin'").fetchall():
            if has_perm(r, "autorizar_solicitudes"):
                ids.add(r["id"])
        return sorted(ids)

    def users_by_role(*roles_):
        q = "SELECT id FROM users WHERE active=1 AND role IN (%s)" % ",".join("?" * len(roles_))
        return [r["id"] for r in conn().execute(q, roles_)]

    def buyers(*also):
        """Quién recibe los avisos de Compras: el perfil Compras y los usuarios a los que el administrador
        les dio el permiso «Recibir avisos de Compras» (por ejemplo, un administrador que también compra)."""
        c = conn()
        ids = set(users_by_role("compras", *also))
        ids |= {r[0] for r in c.execute("SELECT up.user_id FROM user_permissions up JOIN users u ON u.id=up.user_id "
                                        "WHERE up.perm='avisos_compras' AND up.allowed=1 AND u.active=1")}
        return sorted(ids)

    def pending_list(v):
        return [x for x in (v or "").split(",") if x]

    def clear_pending(table, row_id, *fields):
        """Quita de «pendiente de validación» los datos que ya se capturaron con información real."""
        c = conn()
        r = c.execute(f"SELECT pending_validation FROM {table} WHERE id=?", (row_id,)).fetchone()
        if not r or not r[0]:
            return
        left = [x for x in pending_list(r[0]) if x not in fields]
        c.execute(f"UPDATE {table} SET pending_validation=? WHERE id=?", (",".join(left) or None, row_id))

    def heads_of(dept_id):
        return [r["id"] for r in conn().execute(
            "SELECT id FROM users WHERE active=1 AND is_head=1 AND department_id=?", (dept_id,))]

    # ------------------------------------------------------------ inventario
    INBOUND = ("entrada", "carga_inicial", "devolucion", "ajuste_pos", "transferencia_ent")

    def stock_split(material_id):
        """Existencia total, ubicada (suma de racks) y pendiente de ubicar."""
        c = conn()
        m = c.execute("SELECT stock, reserved FROM materials WHERE id=?", (material_id,)).fetchone()
        located = c.execute("SELECT COALESCE(SUM(qty),0) FROM material_stock WHERE material_id=?", (material_id,)).fetchone()[0]
        return m["stock"], located, max(0.0, m["stock"] - located)

    def apply_movement(mtype, material_id, qty, unit_cost=None, **kw):
        """Única puerta para cambiar existencias. Calcula costo promedio ponderado y, si se indica
        location_id, afecta solo esa ubicación. Sin ubicación, el movimiento usa la existencia
        pendiente de ubicar (nunca reparte cantidades entre racks por su cuenta)."""
        c = conn()
        m = c.execute("SELECT * FROM materials WHERE id=?", (material_id,)).fetchone()
        if not m:
            raise ApiError("El material no existe.", 404)
        qty = float(qty)
        if qty <= 0:
            raise ApiError("La cantidad debe ser mayor que cero.")
        stock, avg = m["stock"], m["avg_cost"]
        stock_before = stock
        loc_id = kw.get("location_id")
        inbound = mtype in INBOUND
        if mtype in ("entrada", "carga_inicial"):
            cost = float(unit_cost or 0)
            avg = (stock * avg + qty * cost) / (stock + qty) if (stock + qty) else cost
            stock += qty
        elif mtype in ("devolucion", "ajuste_pos"):
            cost = avg
            stock += qty
        elif mtype in ("transferencia_sal", "transferencia_ent"):
            cost = avg  # la existencia total no cambia
        else:  # salida, ajuste_neg
            if qty > stock + 1e-9:
                raise ApiError(f"No hay existencia suficiente de {m['code']} (hay {fmt(stock)} {m['unit']}).", 409)
            cost = avg
            stock -= qty
        loc_before = loc_after = None
        if loc_id:
            loc = c.execute("SELECT * FROM locations WHERE id=?", (loc_id,)).fetchone()
            if not loc:
                raise ApiError("La ubicación no existe.")
            r = c.execute("SELECT qty FROM material_stock WHERE material_id=? AND location_id=?", (material_id, loc_id)).fetchone()
            loc_before = r["qty"] if r else 0.0
            if inbound:
                if not loc["active"]:
                    raise ApiError(f"La ubicación {loc['code']} está deshabilitada.")
                loc_after = loc_before + qty
            else:
                if qty > loc_before + 1e-9:
                    raise ApiError(f"En {loc['code']} solo hay {fmt(loc_before)} {m['unit']} de {m['code']}. "
                                   f"No se puede sacar {fmt(qty)}.", 409)
                loc_after = loc_before - qty
            c.execute("INSERT INTO material_stock(material_id, location_id, qty, updated_at) VALUES (?,?,?,?) "
                      "ON CONFLICT(material_id, location_id) DO UPDATE SET qty=excluded.qty, updated_at=excluded.updated_at",
                      (material_id, loc_id, round(loc_after, 6), now_ts()))
        elif not inbound:
            _, located, pending = stock_split(material_id)
            if qty > pending + 1e-9:
                raise ApiError(f"{m['code']}: hay {fmt(pending)} {m['unit']} sin ubicación asignada. "
                               "Indica de qué rack, sección y caja sale el material.", 409)
        elif mtype == "transferencia_ent":
            raise ApiError("Indica la ubicación de destino.")
        upd = {"stock": stock, "avg_cost": round(avg, 4)}
        if mtype == "entrada":
            upd["last_cost"] = cost
            if cost > 0:
                clear_pending("materials", material_id, "costo")  # la factura trae el costo real
        if mtype == "transferencia_ent":
            clear_pending("materials", material_id, "ubicacion")  # alguien lo acomodó en su lugar real
        if kw.get("count_id"):
            clear_pending("materials", material_id, "existencia")  # el conteo físico da la existencia real
        sets = ", ".join(f"{k}=?" for k in upd)
        c.execute(f"UPDATE materials SET {sets}, updated_at=? WHERE id=?", (*upd.values(), now_ts(), material_id))
        located_now = c.execute("SELECT COALESCE(SUM(qty),0) FROM material_stock WHERE material_id=?", (material_id,)).fetchone()[0]
        if located_now > stock + 1e-6:
            raise ApiError(f"{m['code']}: la suma por ubicación ({fmt(located_now)}) superaría la existencia total "
                           f"({fmt(stock)}). Revisa la ubicación elegida.", 409)
        folio = db.next_folio(c, "MOV")
        u = current_user()
        internal = mtype in ("transferencia_sal", "transferencia_ent") or kw.get("no_export")
        total = 0 if mtype in ("transferencia_sal", "transferencia_ent") else round(qty * cost, 2)
        c.execute("INSERT INTO movements(folio, type, material_id, qty, unit_cost, total_cost, stock_after, avg_after, user_id, "
                  "project_id, department_id, employee_id, request_id, po_line_id, count_id, notes, synced, stock_before, "
                  "location_id, loc_before, loc_after, staff_id, group_folio, entry_type, item_condition, photo, reference, "
                  "supplier_id, reverses_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (folio, mtype, material_id, qty, round(cost, 4), total, stock, round(avg, 4),
                   u["id"] if u else None,
                   kw.get("project_id"), kw.get("department_id"), kw.get("employee_id"), kw.get("request_id"),
                   kw.get("po_line_id"), kw.get("count_id"), kw.get("notes"), 2 if internal else 0, stock_before,
                   loc_id, loc_before, loc_after, kw.get("staff_id"), kw.get("group_folio"), kw.get("entry_type"),
                   kw.get("item_condition"), kw.get("photo"), kw.get("reference"), kw.get("supplier_id"),
                   kw.get("reverses_id")))
        check_min_alert(material_id)
        return folio

    def claim_token(token):
        """Evita registrar dos veces el mismo formulario (doble clic o reenvío)."""
        if not token:
            return
        try:
            conn().execute("INSERT INTO op_tokens(token) VALUES (?)", (str(token)[:80],))
        except Exception:
            raise ApiError("Este registro ya se había guardado. No se duplicó.", 409)

    def check_min_alert(material_id):
        """Automatización: existencia en o bajo el mínimo -> aviso a Compras (una vez por cruce)."""
        c = conn()
        m = c.execute("SELECT * FROM materials WHERE id=?", (material_id,)).fetchone()
        if m["min_stock"] <= 0:
            return
        if m["stock"] <= m["min_stock"]:
            if not m["min_alerted"]:
                on_order = on_order_qty(material_id)
                suggested = max(0, m["max_stock"] - m["stock"] - on_order)
                state = "agotado" if m["stock"] <= 0 else "en mínimo"
                notify(buyers(),
                       f"{m['code']} {state}",
                       f"{m['description']}: existencia {fmt(m['stock'])} {m['unit']}, mínimo {fmt(m['min_stock'])}. "
                       f"En tránsito {fmt(on_order)}. Cantidad sugerida hasta el máximo: {fmt(suggested)} {m['unit']}.",
                       "#/compras/reabasto", "alerta")
                c.execute("UPDATE materials SET min_alerted=1 WHERE id=?", (material_id,))
        elif m["min_alerted"]:
            c.execute("UPDATE materials SET min_alerted=0 WHERE id=?", (material_id,))

    def on_order_qty(material_id):
        r = conn().execute(
            "SELECT COALESCE(SUM(l.qty - l.qty_received),0) FROM po_lines l JOIN purchase_orders p ON p.id=l.po_id "
            "WHERE l.material_id=? AND p.status IN ('abierta','llegada','parcial')", (material_id,)).fetchone()
        return r[0]

    def availability(d):
        stock, res, mn = d["stock"] or 0, d.get("reserved") or 0, d["min_stock"] or 0
        avail = stock - res
        if stock <= 0:
            return "agotado"
        if avail <= 0:
            return "no_disponible"
        if mn > 0 and stock < mn:
            return "por_debajo"
        if mn > 0 and stock == mn:
            return "en_minimo"
        if res > 0:
            return "reservado_parcial"
        return "disponible"

    def material_out(m, see_cost):
        d = dict(m)
        d["status"] = "agotado" if d["stock"] <= 0 else ("minimo" if d["min_stock"] and d["stock"] <= d["min_stock"] else "ok")
        d["reserved"] = d.get("reserved") or 0
        d["available"] = max(0, (d["stock"] or 0) - d["reserved"])
        d["availability"] = availability(d)
        d["pending"] = pending_list(d.get("pending_validation"))
        if "located" in d:
            d["pending_location"] = max(0, round((d["stock"] or 0) - (d["located"] or 0), 6))
        if not see_cost:
            for k in ("avg_cost", "last_cost"):
                d.pop(k, None)
        else:
            d["value"] = round(d["stock"] * d["avg_cost"], 2)
        return d

    def check_unloaded_alerts():
        """Automatización: compra marcada como llegada y sin cargar por más de N horas -> aviso."""
        c = conn()
        hours = float(setting("horas_alerta_sin_cargar", "24"))
        limit = (datetime.now() - timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")
        late = c.execute("SELECT * FROM purchase_orders WHERE status IN ('llegada','parcial') AND arrived_at<=? "
                         "AND unloaded_notified=0", (limit,)).fetchall()
        for p in late:
            notify(sorted(set(users_by_role("almacen", "admin")) | set(buyers())), f"{p['folio']} sin cargar al inventario",
                   f"La compra llegó el {p['arrived_at'][:16]} y lleva más de {int(hours)} h sin registrar la entrada.",
                   "#/almacen/pendientes", "alerta")
            c.execute("UPDATE purchase_orders SET unloaded_notified=1 WHERE id=?", (p["id"],))
        if late:
            c.commit()

    # ------------------------------------------------------------ páginas
    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    @app.get("/fotos/<path:name>")
    @login_required()
    def fotos(name):
        return send_from_directory(UPLOAD_DIR, name)

    # ------------------------------------------------------------ autenticación
    @app.post("/api/login")
    def login():
        d = body()
        u = conn().execute("SELECT * FROM users WHERE username=? AND active=1",
                           ((d.get("username") or "").strip().lower(),)).fetchone()
        if not u or not check_password_hash(u["password_hash"], d.get("password") or ""):
            raise ApiError("Usuario o contraseña incorrectos.", 401)
        session.clear()
        session.permanent = True
        session["uid"] = u["id"]
        g.user = u
        log("ingreso", "usuario", u["id"])
        conn().commit()
        return jsonify(me_payload(u))

    @app.post("/api/logout")
    def logout():
        session.clear()
        return jsonify({"ok": True})

    def me_payload(u):
        dept = conn().execute("SELECT name FROM departments WHERE id=?", (u["department_id"],)).fetchone()
        return {"id": u["id"], "username": u["username"], "name": u["name"], "role": u["role"],
                "role_label": ROLE_LABEL[u["role"]], "is_head": bool(u["is_head"]), "department_id": u["department_id"],
                "department": dept["name"] if dept else "", "must_change": bool(u["must_change"]),
                "see_cost": has_perm(u, "ver_costos"), "email": u["email"], "perms": sorted(perms_of(u)),
                "employee": dict(emp) if (emp := conn().execute(
                    "SELECT e.id, e.code, e.name, e.position, e.department_id, d.name AS department FROM employees e "
                    "LEFT JOIN departments d ON d.id=e.department_id WHERE e.user_id=?", (u["id"],)).fetchone()) else None}

    @app.get("/api/me")
    @login_required()
    def me():
        return jsonify(me_payload(current_user()))

    @app.post("/api/me/password")
    @login_required()
    def change_password():
        d = body()
        u = current_user()
        if not check_password_hash(u["password_hash"], d.get("current") or ""):
            raise ApiError("La contraseña actual no es correcta.")
        new = d.get("new") or ""
        if len(new) < 8:
            raise ApiError("La nueva contraseña debe tener al menos 8 caracteres.")
        conn().execute("UPDATE users SET password_hash=?, must_change=0 WHERE id=?", (generate_password_hash(new), u["id"]))
        log("cambio_contraseña", "usuario", u["id"])
        conn().commit()
        return jsonify({"ok": True})

    # ------------------------------------------------------------ catálogos base
    @app.get("/api/meta")
    @login_required()
    def meta():
        c = conn()
        u = current_user()
        out = {
            "departments": rows(c.execute("SELECT * FROM departments WHERE active=1 ORDER BY name")),
            "projects": rows(c.execute("SELECT * FROM projects WHERE active=1 ORDER BY code")),
            "categories": rows(c.execute("SELECT * FROM categories ORDER BY name")),
            "roles": [{"id": r, "label": ROLE_LABEL[r]} for r in ROLES],
            "status_labels": STATUS_LABEL,
            "catalog_kinds": db.CATALOG_KINDS,
            "catalog": {k: rows(c.execute("SELECT id, name, extra FROM catalog_items WHERE kind=? AND active=1 "
                                          "ORDER BY sort, name", (k,))) for k in db.CATALOG_KINDS},
            "locations": rows(c.execute("SELECT id, rack, section, box, code FROM locations WHERE active=1 "
                                        "ORDER BY rack, section, box")),
            "employees": rows(c.execute("SELECT e.id, e.code, e.name, e.position, e.department_id, d.name AS department "
                                        "FROM employees e LEFT JOIN departments d ON d.id=e.department_id "
                                        "WHERE e.active=1 ORDER BY e.name")),
            "permissions": db.PERMISSIONS,
            "expense_status": db.EXPENSE_STATUS, "project_status": db.PROJECT_STATUS, "tool_status": db.TOOL_STATUS,
            "doc_types": list(db.DOC_TYPES),
        }
        if any(has_perm(u, p_) for p_ in ("ver_proyectos", "admin_presupuestos", "registrar_gastos")):
            out["all_projects"] = rows(c.execute("SELECT id, code, name, client, status FROM projects ORDER BY code DESC"))
        if any(has_perm(u, p_) for p_ in ("registrar_gastos", "autorizar_gastos")) and "suppliers" not in out:
            out["suppliers"] = rows(c.execute("SELECT id, code, name, legal_name, rfc FROM suppliers WHERE active=1 ORDER BY name"))
        if u["role"] in PO_VIEW_ROLES:
            out["suppliers"] = rows(c.execute("SELECT id, code, name, legal_name, rfc FROM suppliers WHERE active=1 ORDER BY name"))
        if u["role"] in ("admin", "almacen", "gerencia", "contabilidad", "compras") or u["is_head"]:
            out["users"] = rows(c.execute("SELECT id, name, username, role, department_id FROM users WHERE active=1 ORDER BY name"))
        return jsonify(out)

    # ------------------------------------------------------------ materiales
    MAT_SELECT = ("SELECT m.*, c.name AS category, "
                  "(SELECT COALESCE(SUM(ms.qty),0) FROM material_stock ms WHERE ms.material_id=m.id) AS located, "
                  "(SELECT GROUP_CONCAT(l.code || ': ' || printf('%g', ms.qty), ' · ') FROM material_stock ms "
                  " JOIN locations l ON l.id=ms.location_id WHERE ms.material_id=m.id AND ms.qty>0) AS locations_txt, "
                  "(SELECT p.file FROM material_photos p WHERE p.material_id=m.id AND p.active=1 AND p.kind='principal' "
                  " ORDER BY p.id DESC LIMIT 1) AS main_photo "
                  "FROM materials m LEFT JOIN categories c ON c.id=m.category_id")

    AVAIL_SQL = {
        "agotado": "m.stock<=0",
        "no_disponible": "m.stock>0 AND m.stock-m.reserved<=0",
        "por_debajo": "m.stock>0 AND m.stock-m.reserved>0 AND m.min_stock>0 AND m.stock<m.min_stock",
        "en_minimo": "m.stock>0 AND m.stock-m.reserved>0 AND m.min_stock>0 AND m.stock=m.min_stock",
        "reservado_parcial": "m.stock>0 AND m.reserved>0 AND m.stock-m.reserved>0 AND NOT (m.min_stock>0 AND m.stock<=m.min_stock)",
        "disponible": "m.stock>0 AND m.reserved<=0 AND NOT (m.min_stock>0 AND m.stock<=m.min_stock)",
        "minimo": "m.min_stock>0 AND m.stock<=m.min_stock",  # compatibilidad: en mínimo o por debajo
        "sin_ubicar": "m.stock > (SELECT COALESCE(SUM(ms.qty),0) FROM material_stock ms WHERE ms.material_id=m.id)",
    }

    def material_filters(a):
        """Filtros combinables del catálogo. Todos se aplican a la vez."""
        where, args = ["m.active=1"], []
        q = (a.get("q") or "").strip()
        if q:
            where.append("(m.code LIKE ? OR m.description LIKE ? OR m.location LIKE ? OR m.part_number LIKE ? OR m.brand LIKE ?)")
            args += [f"%{q}%"] * 5
        for key, col in (("code", "m.code"), ("part_number", "m.part_number"), ("description", "m.description"),
                         ("brand", "m.brand")):
            if a.get(key):
                where.append(f"{col} LIKE ?"); args.append(f"%{a[key].strip()}%")
        for key, col in (("category", "m.category_id"), ("unit", "m.unit"), ("condition", "m.condition"),
                         ("product_type", "m.product_type")):
            if a.get(key):
                where.append(f"{col}=?"); args.append(a[key])
        loc = []
        for key, col in (("rack", "l.rack"), ("section", "l.section"), ("box", "l.box")):
            if a.get(key):
                loc.append(f"{col}=?"); args.append(a[key].upper() if key == "section" else int(a[key]))
        if a.get("location"):
            loc.append("l.code=?"); args.append(a["location"].strip().upper())
        if loc:
            where.append("EXISTS (SELECT 1 FROM material_stock ms JOIN locations l ON l.id=ms.location_id "
                         f"WHERE ms.material_id=m.id AND ms.qty>0 AND {' AND '.join(loc)})")
        st = a.get("status")
        if st in AVAIL_SQL:
            where.append(AVAIL_SQL[st])
        if a.get("inventoriable") in ("0", "1"):
            where.append("COALESCE(m.inventoriable,1)=?"); args.append(int(a["inventoriable"]))
        pv = a.get("pending")
        if pv == "1":
            where.append("COALESCE(m.pending_validation,'')<>''")
        elif pv in db.PENDING_FIELDS:
            where.append("(',' || COALESCE(m.pending_validation,'') || ',') LIKE ?"); args.append(f"%,{pv},%")
        return " AND ".join(where), args

    @app.get("/api/materials")
    @login_required()
    def materials():
        u = current_user()
        where, args = material_filters(request.args)
        sql = f"{MAT_SELECT} WHERE {where} ORDER BY m.code LIMIT ?"
        args.append(int(request.args.get("limit", 3000)))
        see = has_perm(u, "ver_costos")
        return jsonify([material_out(r, see) for r in conn().execute(sql, args)])

    @app.get("/api/materials/<int:mid>")
    @login_required()
    def material_detail(mid):
        u = current_user()
        c = conn()
        m = c.execute(f"{MAT_SELECT} WHERE m.id=?", (mid,)).fetchone()
        if not m:
            raise ApiError("El material no existe.", 404)
        d = material_out(m, has_perm(u, "ver_costos"))
        d["on_order"] = on_order_qty(mid)
        d["photos"] = rows(c.execute("SELECT id, file, kind, created_at FROM material_photos WHERE material_id=? AND active=1 "
                                     "ORDER BY CASE kind WHEN 'principal' THEN 0 WHEN 'adicional' THEN 1 ELSE 2 END, id", (mid,)))
        d["stock_by_location"] = rows(c.execute(
            "SELECT l.id AS location_id, l.code, l.rack, l.section, l.box, l.active, ms.qty, ms.updated_at "
            "FROM material_stock ms JOIN locations l ON l.id=ms.location_id WHERE ms.material_id=? AND ms.qty>0 "
            "ORDER BY l.rack, l.section, l.box", (mid,)))
        d["qr_url"] = f"{base_url()}/m/{mid}"
        return jsonify(d)

    @app.post("/api/materials/<int:mid>/validate")
    @perm_required("admin_materiales")
    def material_validate(mid):
        """Marca como validados (datos reales) la existencia, el costo o la ubicación provisionales."""
        c = conn()
        if not c.execute("SELECT 1 FROM materials WHERE id=?", (mid,)).fetchone():
            raise ApiError("El material no existe.", 404)
        fields = [f for f in (body().get("fields") or list(db.PENDING_FIELDS)) if f in db.PENDING_FIELDS]
        clear_pending("materials", mid, *fields)
        log("validar_datos", "material", mid, ", ".join(db.PENDING_FIELDS[f] for f in fields))
        c.commit()
        return material_detail(mid)

    @app.get("/api/materials/by-code/<code>")
    @login_required()
    def material_by_code(code):
        m = conn().execute("SELECT id FROM materials WHERE code=? AND active=1", (code.strip(),)).fetchone()
        if not m:
            raise ApiError("No hay un material con ese código.", 404)
        return material_detail(m["id"])

    MAT_FIELDS = ["code", "description", "unit", "category_id", "location", "min_stock", "max_stock", "reusable",
                  "part_number", "brand", "specs", "condition", "product_type", "notes", "inventoriable"]

    def validate_material(d, partial=False):
        out = {}
        for f in MAT_FIELDS:
            if f in d:
                out[f] = d[f]
        if not partial or "code" in out:
            if not (out.get("code") or "").strip():
                raise ApiError("El código es obligatorio.")
            out["code"] = out["code"].strip().upper()
        if not partial or "description" in out:
            if not (out.get("description") or "").strip():
                raise ApiError("La descripción es obligatoria.")
        for f in ("min_stock", "max_stock"):
            if f in out:
                out[f] = num(out[f] or 0, "Mínimo" if f == "min_stock" else "Máximo", allow_zero=True)
        mn, mx = out.get("min_stock"), out.get("max_stock")
        if mn is not None and mx is not None and mx and mn > mx:
            raise ApiError("El mínimo no puede ser mayor que el máximo.")
        if "reusable" in out:
            out["reusable"] = 1 if out["reusable"] else 0
        if "inventoriable" in out:
            out["inventoriable"] = 0 if out["inventoriable"] in (False, 0, "0") else 1
        if "unit" in out:
            out["unit"] = (out["unit"] or "").strip().upper()
            if not out["unit"]:
                raise ApiError("La unidad de medida es obligatoria.")
        for f in ("part_number", "brand", "specs", "condition", "product_type", "notes", "location"):
            if f in out:
                out[f] = (out[f] or "").strip() or None
        return out

    @app.post("/api/materials")
    @perm_required("admin_materiales")
    def material_create():
        d = validate_material(body())
        c = conn()
        if c.execute("SELECT 1 FROM materials WHERE code=?", (d["code"],)).fetchone():
            raise ApiError("Ya existe un material con ese código.", 409)
        cols = ", ".join(d)
        c.execute(f"INSERT INTO materials({cols}) VALUES ({','.join('?' * len(d))})", list(d.values()))
        mid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        log("alta_material", "material", mid, d["code"])
        c.commit()
        return material_detail(mid)

    @app.put("/api/materials/<int:mid>")
    @perm_required("admin_materiales")
    def material_update(mid):
        d = validate_material(body(), partial=True)
        d.pop("stock", None)
        c = conn()
        if "code" in d and c.execute("SELECT 1 FROM materials WHERE code=? AND id<>?", (d["code"], mid)).fetchone():
            raise ApiError("Ya existe otro material con ese código.", 409)
        if not d:
            raise ApiError("No hay cambios que guardar.")
        if d.get("inventoriable") == 0:
            cur = c.execute("SELECT stock FROM materials WHERE id=?", (mid,)).fetchone()
            if cur and cur["stock"] > 0:
                raise ApiError("Solo se marca como no inventariable un material sin existencia.")
        sets = ", ".join(f"{k}=?" for k in d)
        c.execute(f"UPDATE materials SET {sets}, updated_at=? WHERE id=?", (*d.values(), now_ts(), mid))
        if "code" in d and not d["code"].startswith("COT-"):
            clear_pending("materials", mid, "codigo")  # ya tiene el código real de CONTPAQi
        log("edicion_material", "material", mid, ", ".join(f"{k}={v}" for k, v in d.items()))
        check_min_alert(mid)
        c.commit()
        return material_detail(mid)

    def save_image(data_url_or_file):
        if not data_url_or_file:
            return None
        if hasattr(data_url_or_file, "read"):
            raw = data_url_or_file.read()
            ext = os.path.splitext(data_url_or_file.filename or "")[1].lower() or ".jpg"
        else:
            if not str(data_url_or_file).startswith("data:image/"):
                raise ApiError("La imagen no tiene un formato válido.")
            header, b64 = data_url_or_file.split(",", 1)
            ext = "." + header.split("/")[1].split(";")[0].replace("jpeg", "jpg")
            raw = base64.b64decode(b64)
        if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
            raise ApiError("Formato de imagen no permitido. Usa JPG o PNG.")
        name = f"{uuid.uuid4().hex}{ext}"
        with open(os.path.join(UPLOAD_DIR, name), "wb") as f:
            f.write(raw)
        return name

    def add_material_photo(mid, name, kind):
        c = conn()
        if kind not in ("principal", "adicional", "etiqueta"):
            raise ApiError("Tipo de fotografía no válido.")
        if kind in ("principal", "etiqueta"):
            # solo una principal y una de etiqueta vigentes; la anterior pasa a adicional (no se borra)
            c.execute("UPDATE material_photos SET kind='adicional' WHERE material_id=? AND kind=? AND active=1", (mid, kind))
        c.execute("INSERT INTO material_photos(material_id, file, kind, created_by) VALUES (?,?,?,?)",
                  (mid, name, kind, current_user()["id"]))
        if kind == "principal":
            c.execute("UPDATE materials SET photo=? WHERE id=?", (name, mid))

    @app.post("/api/materials/<int:mid>/photo")
    @perm_required("admin_materiales")
    def material_photo(mid):
        if not conn().execute("SELECT 1 FROM materials WHERE id=?", (mid,)).fetchone():
            raise ApiError("El material no existe.", 404)
        name = save_image(request.files.get("photo") or body().get("photo"))
        if not name:
            raise ApiError("Selecciona una fotografía.")
        add_material_photo(mid, name, "principal")
        log("foto_material", "material", mid)
        conn().commit()
        return jsonify({"photo": name})

    @app.post("/api/materials/<int:mid>/photos")
    @perm_required("admin_materiales")
    def material_photos_add(mid):
        if not conn().execute("SELECT 1 FROM materials WHERE id=?", (mid,)).fetchone():
            raise ApiError("El material no existe.", 404)
        files = request.files.getlist("photos")
        if not files:
            raise ApiError("Selecciona al menos una fotografía.")
        kind = request.form.get("kind", "adicional")
        names = []
        for i, f in enumerate(files):
            name = save_image(f)
            add_material_photo(mid, name, kind if i == 0 else "adicional")
            names.append(name)
        log("fotos_material", "material", mid, f"{len(names)} · {kind}")
        conn().commit()
        return jsonify({"photos": names})

    @app.put("/api/material-photos/<int:pid>")
    @perm_required("admin_materiales")
    def material_photo_update(pid):
        c = conn()
        ph = c.execute("SELECT * FROM material_photos WHERE id=? AND active=1", (pid,)).fetchone()
        if not ph:
            raise ApiError("La fotografía no existe.", 404)
        d = body()
        if d.get("active") is False:
            c.execute("UPDATE material_photos SET active=0 WHERE id=?", (pid,))
            if ph["kind"] == "principal":
                nxt = c.execute("SELECT file FROM material_photos WHERE material_id=? AND active=1 ORDER BY id DESC LIMIT 1",
                                (ph["material_id"],)).fetchone()
                c.execute("UPDATE materials SET photo=? WHERE id=?", (nxt["file"] if nxt else None, ph["material_id"]))
                if nxt:
                    c.execute("UPDATE material_photos SET kind='principal' WHERE material_id=? AND file=?",
                              (ph["material_id"], nxt["file"]))
            log("quitar_foto_material", "material", ph["material_id"], ph["file"])
        elif d.get("kind") in ("principal", "adicional", "etiqueta"):
            if d["kind"] != "adicional":
                c.execute("UPDATE material_photos SET kind='adicional' WHERE material_id=? AND kind=? AND active=1",
                          (ph["material_id"], d["kind"]))
            c.execute("UPDATE material_photos SET kind=? WHERE id=?", (d["kind"], pid))
            if d["kind"] == "principal":
                c.execute("UPDATE materials SET photo=? WHERE id=?", (ph["file"], ph["material_id"]))
            log("tipo_foto_material", "material", ph["material_id"], d["kind"])
        c.commit()
        return jsonify({"ok": True})

    def base_url():
        """Dirección que se imprime en los QR. Debe ser la de la PC servidor en la red, no 'localhost'."""
        url = setting("url_base")
        if url:
            return url.rstrip("/")
        info = db.read_lock()
        if info and info.get("ip"):
            return f"http://{info['ip']}:{info.get('port', 8080)}"
        return request.host_url.rstrip("/")

    def qr_svg(text, scale=6):
        buf = io.BytesIO()
        segno.make(text, error="m").save(buf, kind="svg", scale=scale, border=2, dark="#5B1A2E")
        return buf.getvalue()

    @app.get("/api/materials/<int:mid>/qr.svg")
    @login_required()
    def material_qr(mid):
        if not conn().execute("SELECT 1 FROM materials WHERE id=?", (mid,)).fetchone():
            raise ApiError("El material no existe.", 404)
        return app.response_class(qr_svg(f"{base_url()}/m/{mid}"), mimetype="image/svg+xml")

    @app.get("/m/<int:mid>")
    def qr_material(mid):
        """Destino del QR: abre la ficha del material (pide ingresar si no hay sesión)."""
        from flask import redirect
        return redirect(f"/#/catalogo/{mid}")

    @app.get("/api/labels/materials")
    @login_required()
    def labels_materials():
        """Hoja imprimible con etiquetas: logo, código, nombre, número de parte, QR y ubicación."""
        from html import escape
        ids = [int(x) for x in (request.args.get("ids") or "").split(",") if x.strip().isdigit()][:300]
        if not ids:
            raise ApiError("Selecciona al menos un material.")
        c = conn()
        ms = c.execute(f"{MAT_SELECT} WHERE m.id IN ({','.join('?' * len(ids))}) ORDER BY m.code", ids).fetchall()
        base = base_url()
        cards = []
        for m in ms:
            svg = qr_svg(f"{base}/m/{m['id']}", 4).decode("utf-8")
            svg = svg[svg.index("<svg"):]
            locs = m["locations_txt"] or ""
            locs = " · ".join(x.split(":")[0] for x in locs.split(" · ")) if locs else ""
            cards.append(f'<div class="lb"><img src="/static/logo-marca.png" alt="Solmei" class="lg">'
                         f'<div class="qr">{svg}</div><div class="tx"><b>{escape(m["code"])}</b>'
                         f'<div class="nm">{escape(m["description"])}</div>'
                         f'{"<div>No. parte: " + escape(m["part_number"]) + "</div>" if m["part_number"] else ""}'
                         f'{"<div>Ubicación: " + escape(locs) + "</div>" if locs else ""}</div></div>')
        return app.response_class(label_page("Etiquetas de materiales", cards, base), mimetype="text/html")

    def label_page(title, cards, base):
        from html import escape
        return (f"<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'><title>{escape(title)}</title><style>"
                "body{font-family:Arial,sans-serif;margin:8mm}.wrap{display:flex;flex-wrap:wrap;gap:4mm}"
                ".lb{width:62mm;height:38mm;border:1px solid #999;border-radius:2mm;padding:2mm;box-sizing:border-box;"
                "display:grid;grid-template-columns:22mm 1fr;grid-template-rows:7mm 1fr;gap:1mm 2mm;page-break-inside:avoid;"
                "font-size:7.5pt;overflow:hidden}.lg{grid-column:1/3;height:6mm}.qr svg{width:22mm;height:22mm}"
                ".tx b{font-size:10pt;display:block}.nm{font-weight:600;margin:1mm 0;max-height:9mm;overflow:hidden}"
                "@media print{.np{display:none}body{margin:5mm}}</style></head><body>"
                "<p class='np'><button onclick='window.print()'>Imprimir</button> "
                f"{len(cards)} etiqueta(s). Cada QR abre su ficha en {escape(base)}</p>"
                f"<div class='wrap'>{''.join(cards)}</div></body></html>")


    # ------------------------------------------------------------ almacén: entradas, salidas y devoluciones
    def check_unit_qty(m, qty, field="Cantidad"):
        """Decimales solo en unidades marcadas como fraccionables (metros, kilos, rollos…)."""
        if abs(qty - round(qty)) > 1e-9 and not conn().execute(
                "SELECT 1 FROM catalog_items WHERE kind='unidades' AND UPPER(name)=UPPER(?) AND extra='decimal'",
                (m["unit"],)).fetchone():
            raise ApiError(f"{field}: la unidad {m['unit']} no admite decimales.")

    def stock_material(mid, field="Material"):
        m = conn().execute("SELECT * FROM materials WHERE id=? AND active=1", (mid or 0,)).fetchone()
        if not m:
            raise ApiError(f"{field}: selecciona uno del catálogo.")
        if "inventoriable" in m.keys() and not m["inventoriable"]:
            raise ApiError(f"{m['code']} está marcado como no inventariable: no lleva existencias en almacén.")
        return m

    def evidence(d):
        return save_image(d.get("photo")) if d.get("photo") else None

    ENTRY_KINDS = {"Entrada por devolución": ("devolucion", "registrar_devoluciones"),
                   "Entrada por ajuste autorizado": ("ajuste_pos", "autorizar_ajustes"),
                   "Entrada por inventario inicial": ("carga_inicial", "autorizar_ajustes"),
                   "Otros movimientos autorizados": ("ajuste_pos", "autorizar_ajustes")}

    @app.post("/api/warehouse/entries")
    @perm_required("registrar_entradas")
    def warehouse_entry():
        """Entradas que no vienen de una orden de compra. Las compras se reciben desde su orden
        (así una misma recepción no sube la existencia dos veces)."""
        d = body()
        c = conn()
        u = current_user()
        etype = (d.get("entry_type") or "").strip()
        if etype == "Entrada por compra":
            raise ApiError("Las entradas por compra se registran desde «Órdenes por recibir» para ligarlas a su orden.")
        if not c.execute("SELECT 1 FROM catalog_items WHERE kind='tipos_entrada' AND name=? AND active=1", (etype,)).fetchone():
            raise ApiError("Tipo de entrada: selecciona uno de la lista.")
        mtype, need = ENTRY_KINDS.get(etype, ("ajuste_pos", "autorizar_ajustes"))
        if not has_perm(u, need):
            raise ApiError(f"«{etype}» requiere el permiso «{db.PERMISSIONS[need]}».", 403)
        claim_token(d.get("token"))
        m = stock_material(d.get("material_id"))
        qty = num(d.get("qty"), "Cantidad recibida")
        check_unit_qty(m, qty, "Cantidad recibida")
        loc = active_location(d.get("location_id"), field="Ubicación de destino")
        staff = active_employee(d.get("staff_id"), "Empleado que recibe")
        cond = (d.get("condition") or "").strip() or None
        cost = None
        if mtype == "carga_inicial":
            cost = num(d.get("unit_cost") or 0, "Costo unitario", allow_zero=True)
        try:
            folio = apply_movement(mtype, m["id"], qty, cost, location_id=loc["id"], staff_id=staff["id"],
                                   department_id=staff["department_id"], entry_type=etype, item_condition=cond,
                                   supplier_id=d.get("supplier_id") or None, reference=(d.get("reference") or "").strip() or None,
                                   notes=(d.get("notes") or "").strip() or None, photo=evidence(d))
            log("entrada_almacen", "material", m["id"], f"{folio} {etype} {fmt(qty)} {m['unit']} → {loc['code']}")
            c.commit()
        except Exception:
            c.rollback()
            raise
        return jsonify(movement_row(folio))

    @app.post("/api/warehouse/exits")
    @perm_required("registrar_salidas")
    def warehouse_exit():
        """Retiro físico directo: quién retira, qué, cuánto y de qué ubicación. No pide proyecto."""
        d = body()
        c = conn()
        claim_token(d.get("token"))
        m = stock_material(d.get("material_id"))
        staff = active_employee(d.get("staff_id"), "Empleado que retira")
        qty = num(d.get("qty"), "Cantidad retirada")
        check_unit_qty(m, qty, "Cantidad retirada")
        loc_id = d.get("location_id") or None
        if loc_id:
            loc = c.execute("SELECT * FROM locations WHERE id=?", (loc_id,)).fetchone()
            if not loc:
                raise ApiError("Ubicación: no existe en el catálogo.")
            if not c.execute("SELECT 1 FROM material_stock WHERE material_id=? AND location_id=? AND qty>0",
                             (m["id"], loc_id)).fetchone():
                raise ApiError(f"{m['code']} no está registrado en {loc['code']}. Elige una de sus ubicaciones.", 409)
        available = m["stock"] - (m["reserved"] or 0)
        if qty > available + 1e-9:
            raise ApiError(f"Solo hay {fmt(available)} {m['unit']} disponibles de {m['code']} "
                           f"({fmt(m['reserved'] or 0)} reservadas para solicitudes).", 409)
        project = d.get("project_id") or None
        try:
            folio = apply_movement("salida", m["id"], qty, location_id=loc_id, staff_id=staff["id"],
                                   department_id=staff["department_id"], project_id=project,
                                   employee_id=staff["user_id"], reference=(d.get("reference") or "").strip() or None,
                                   notes=(d.get("notes") or "").strip() or None, photo=evidence(d))
            log("salida_directa", "material", m["id"], f"{folio} {fmt(qty)} {m['unit']} · {staff['name']}")
            c.commit()
        except Exception:
            c.rollback()
            raise
        return jsonify(movement_row(folio))

    def returned_against(mov_id):
        c = conn()
        a = c.execute("SELECT COALESCE(SUM(qty),0) FROM movements WHERE reverses_id=? AND type='devolucion'", (mov_id,)).fetchone()[0]
        b = c.execute("SELECT COALESCE(SUM(qty),0) FROM damaged_stock WHERE origin_movement_id=?", (mov_id,)).fetchone()[0]
        return a + b

    @app.post("/api/warehouse/returns")
    @perm_required("registrar_devoluciones")
    def warehouse_return():
        """Devolución de material retirado. En buen estado regresa a la ubicación elegida;
        dañado o pendiente de revisión queda separado y no cuenta como existencia utilizable."""
        d = body()
        c = conn()
        claim_token(d.get("token"))
        m = stock_material(d.get("material_id"))
        staff = active_employee(d.get("staff_id"), "Empleado que devuelve")
        qty = num(d.get("qty"), "Cantidad devuelta")
        check_unit_qty(m, qty, "Cantidad devuelta")
        cond = (d.get("condition") or "").strip()
        if not c.execute("SELECT 1 FROM catalog_items WHERE kind='estados_fisicos' AND name=?", (cond,)).fetchone():
            raise ApiError("Estado físico: selecciona uno de la lista.")
        origin = None
        if d.get("origin_movement_id"):
            origin = c.execute("SELECT * FROM movements WHERE id=? AND type='salida'", (d["origin_movement_id"],)).fetchone()
            if not origin or origin["material_id"] != m["id"]:
                raise ApiError("Movimiento original: no corresponde a una salida de este material.")
            left = origin["qty"] - returned_against(origin["id"])
            if qty > left + 1e-9:
                raise ApiError(f"De la salida {origin['folio']} solo quedan {fmt(left)} {m['unit']} por devolver.", 409)
        notes = (d.get("notes") or "").strip() or None
        photo = evidence(d)
        try:
            if cond in db.USABLE_CONDITIONS:
                loc = active_location(d.get("location_id"), field="Ubicación de destino")
                folio = apply_movement("devolucion", m["id"], qty, location_id=loc["id"], staff_id=staff["id"],
                                       department_id=staff["department_id"], item_condition=cond,
                                       reverses_id=origin["id"] if origin else None,
                                       reference=origin["folio"] if origin else None, notes=notes, photo=photo,
                                       employee_id=staff["user_id"])
                out = {"folio": folio, "reintegrated": True}
                log("devolucion", "material", m["id"], f"{folio} {fmt(qty)} {cond} → {loc['code']}")
            else:
                folio = db.next_folio(c, "SEP")
                c.execute("INSERT INTO damaged_stock(folio, material_id, qty, condition, staff_id, department_id, "
                          "origin_movement_id, notes, photo, created_by) VALUES (?,?,?,?,?,?,?,?,?,?)",
                          (folio, m["id"], qty, cond, staff["id"], staff["department_id"], origin["id"] if origin else None,
                           notes, photo, current_user()["id"]))
                out = {"folio": folio, "reintegrated": False}
                log("devolucion_separada", "material", m["id"], f"{folio} {fmt(qty)} {cond}")
            c.commit()
        except Exception:
            c.rollback()
            raise
        return jsonify(out)

    @app.get("/api/warehouse/damaged")
    @perm_required("registrar_devoluciones", "autorizar_ajustes")
    def damaged_list():
        st = request.args.get("status") or "pendiente"
        return jsonify(rows(conn().execute(
            "SELECT ds.*, m.code, m.description, m.unit, e.name AS staff_name, d.name AS department, mv.folio AS origin_folio, "
            "u.name AS created_name FROM damaged_stock ds JOIN materials m ON m.id=ds.material_id "
            "LEFT JOIN employees e ON e.id=ds.staff_id LEFT JOIN departments d ON d.id=ds.department_id "
            "LEFT JOIN movements mv ON mv.id=ds.origin_movement_id LEFT JOIN users u ON u.id=ds.created_by "
            "WHERE (?='todos' OR ds.status=?) ORDER BY ds.created_at DESC", (st, st))))

    @app.post("/api/warehouse/damaged/<int:did>/resolve")
    @perm_required("autorizar_ajustes", "registrar_devoluciones")
    def damaged_resolve(did):
        """Reintegrar a existencia (tras revisión) o dar de baja. La baja no mueve existencias:
        el material nunca se sumó al inventario utilizable."""
        d = body()
        c = conn()
        ds = c.execute("SELECT * FROM damaged_stock WHERE id=?", (did,)).fetchone()
        if not ds or ds["status"] != "pendiente":
            raise ApiError("Este material ya fue resuelto.", 409)
        action = d.get("action")
        reason = (d.get("reason") or "").strip()
        if not reason:
            raise ApiError("Escribe el resultado de la revisión.")
        try:
            if action == "reintegrar":
                loc = active_location(d.get("location_id"), field="Ubicación de destino")
                folio = apply_movement("devolucion", ds["material_id"], ds["qty"], location_id=loc["id"],
                                       staff_id=ds["staff_id"], department_id=ds["department_id"],
                                       item_condition="Revisado", reverses_id=ds["origin_movement_id"],
                                       reference=ds["folio"], notes=f"Reintegro tras revisión: {reason}")
                mv = c.execute("SELECT id FROM movements WHERE folio=?", (folio,)).fetchone()["id"]
                c.execute("UPDATE damaged_stock SET status='reintegrado', resolved_by=?, resolved_at=?, resolution=?, "
                          "movement_id=? WHERE id=?", (current_user()["id"], now_ts(), reason, mv, did))
            elif action == "baja":
                if not has_perm(current_user(), "autorizar_ajustes"):
                    raise ApiError("Dar de baja requiere el permiso «Autorizar ajustes».", 403)
                c.execute("UPDATE damaged_stock SET status='baja', resolved_by=?, resolved_at=?, resolution=? WHERE id=?",
                          (current_user()["id"], now_ts(), reason, did))
            else:
                raise ApiError("Acción no válida.")
            log(f"separado_{action}", "material", ds["material_id"], f"{ds['folio']} · {reason}")
            c.commit()
        except Exception:
            c.rollback()
            raise
        return jsonify({"ok": True})

    @app.get("/api/materials/<int:mid>/exits")
    @perm_required("registrar_devoluciones")
    def material_exits(mid):
        """Salidas recientes del material con lo que aún falta por devolver (para ligar una devolución)."""
        out = []
        for r in conn().execute("SELECT mv.id, mv.folio, mv.qty, mv.created_at, mv.staff_id, COALESCE(e.name, u.name) AS who "
                                "FROM movements mv LEFT JOIN employees e ON e.id=mv.staff_id LEFT JOIN users u ON u.id=mv.employee_id "
                                "WHERE mv.material_id=? AND mv.type='salida' ORDER BY mv.created_at DESC LIMIT 60", (mid,)):
            left = r["qty"] - returned_against(r["id"])
            if left > 1e-9:
                out.append({**dict(r), "left": left})
        return jsonify(out)

    def movement_row(folio):
        r = query_movements({"folio": folio}, has_perm(current_user(), "ver_costos"), 1)
        return r[0] if r else {"folio": folio}

    # ------------------------------------------------------------ reversión controlada de movimientos
    REVERSE = {"salida": "ajuste_pos", "entrada": "ajuste_neg", "devolucion": "ajuste_neg", "carga_inicial": "ajuste_neg",
               "ajuste_pos": "ajuste_neg", "ajuste_neg": "ajuste_pos"}

    @app.post("/api/movements/<int:mov_id>/evidence")
    @perm_required("registrar_salidas")
    def movement_evidence(mov_id):
        """Foto de evidencia de una salida (comprobante del retiro). Es distinta de las fotos de
        identificación del material: se guarda en el movimiento, no en el catálogo."""
        c = conn()
        mv = c.execute("SELECT * FROM movements WHERE id=?", (mov_id,)).fetchone()
        if not mv or mv["type"] != "salida":
            raise ApiError("Solo se agrega evidencia a una salida de almacén.", 404)
        u = current_user()
        if mv["user_id"] != u["id"] and u["role"] != "admin":
            raise ApiError("Solo quien registró la salida puede agregar su evidencia.", 403)
        name = save_image(request.files.get("photo") or body().get("photo"))
        if not name:
            raise ApiError("Toma o selecciona la fotografía de evidencia.")
        c.execute("UPDATE movements SET photo=? WHERE id=?", (name, mov_id))
        log("evidencia_salida", "movimiento", mov_id, mv["folio"])
        c.commit()
        return jsonify({"photo": name, "folio": mv["folio"]})

    @app.post("/api/movements/<int:mov_id>/reverse")
    @perm_required("autorizar_ajustes")
    def movement_reverse(mov_id):
        """Los movimientos confirmados no se borran ni se editan: se corrigen con un movimiento contrario
        en la misma ubicación, ligado al original."""
        c = conn()
        mv = c.execute("SELECT * FROM movements WHERE id=?", (mov_id,)).fetchone()
        if not mv:
            raise ApiError("El movimiento no existe.", 404)
        if mv["status"] != "confirmado":
            raise ApiError(f"{mv['folio']} ya fue revertido.", 409)
        if mv["type"] not in REVERSE:
            raise ApiError("Las transferencias se corrigen con otra transferencia en sentido contrario.")
        if mv["po_line_id"] or mv["request_id"] or mv["count_id"]:
            raise ApiError("Este movimiento pertenece a una orden, solicitud o conteo: corrígelo desde ese documento.")
        reason = (body().get("reason") or "").strip()
        if not reason:
            raise ApiError("Escribe el motivo de la reversión.")
        try:
            folio = apply_movement(REVERSE[mv["type"]], mv["material_id"], mv["qty"], location_id=mv["location_id"],
                                   staff_id=mv["staff_id"], department_id=mv["department_id"], reverses_id=mv["id"],
                                   reference=mv["folio"], notes=f"Reversión de {mv['folio']}: {reason}")
            c.execute("UPDATE movements SET status='revertido' WHERE id=?", (mov_id,))
            c.execute("UPDATE movements SET status='reversion' WHERE folio=?", (folio,))
            log("revertir_movimiento", "movimiento", mov_id, f"{mv['folio']} → {folio}: {reason}")
            c.commit()
        except Exception:
            c.rollback()
            raise
        return jsonify(movement_row(folio))

    # ------------------------------------------------------------ control y cierre diario
    def daily_summary(day):
        c = conn()
        movs = query_movements({"from": day, "to": day}, has_perm(current_user(), "ver_costos"), 20000)
        by = {}
        for mv in movs:
            by[mv["type"]] = by.get(mv["type"], 0) + 1
        transfers = len({mv["group_folio"] for mv in movs if mv["type"].startswith("transferencia")})
        per_material = {}
        for mv in movs:
            if mv["type"].startswith("transferencia"):
                continue
            k = (mv["code"], mv["description"], mv["unit"])
            e = per_material.setdefault(k, {"code": k[0], "description": k[1], "unit": k[2], "entradas": 0, "salidas": 0,
                                            "devoluciones": 0, "ajustes": 0})
            if mv["type"] in ("entrada", "carga_inicial"):
                e["entradas"] += mv["qty"]
            elif mv["type"] == "salida":
                e["salidas"] += mv["qty"]
            elif mv["type"] == "devolucion":
                e["devoluciones"] += mv["qty"]
            else:
                e["ajustes"] += mv["qty"] if mv["type"] == "ajuste_pos" else -mv["qty"]
        has_tools = c.execute("SELECT 1 FROM sqlite_master WHERE name='tool_loans'").fetchone()
        loans = c.execute("SELECT COUNT(*) FROM tool_loans WHERE date(loaned_at)=?", (day,)).fetchone()[0] if has_tools else 0
        tool_returns = c.execute("SELECT COUNT(*) FROM tool_loans WHERE date(returned_at)=?", (day,)).fetchone()[0] if has_tools else 0
        pending = {"devoluciones_por_recibir": c.execute("SELECT COUNT(*) FROM returns WHERE status='pendiente'").fetchone()[0],
                   "material_separado": c.execute("SELECT COUNT(*) FROM damaged_stock WHERE status='pendiente'").fetchone()[0],
                   "compras_sin_cargar": c.execute("SELECT COUNT(*) FROM purchase_orders WHERE status IN ('llegada','parcial')").fetchone()[0],
                   "solicitudes_por_entregar": c.execute("SELECT COUNT(*) FROM requests WHERE status IN ('autorizada','en_preparacion','entregada_parcial')").fetchone()[0]}
        return {"day": day,
                "counts": {"entradas": by.get("entrada", 0) + by.get("carga_inicial", 0), "salidas": by.get("salida", 0),
                           "devoluciones": by.get("devolucion", 0), "transferencias": transfers,
                           "prestamos_herramienta": loans, "devoluciones_herramienta": tool_returns,
                           "ajustes": by.get("ajuste_pos", 0) + by.get("ajuste_neg", 0),
                           "pendientes": sum(pending.values())},
                "pending": pending, "per_material": sorted(per_material.values(), key=lambda x: x["code"]),
                "movements": movs}

    @app.get("/api/warehouse/daily")
    @perm_required("registrar_entradas", "registrar_salidas", "cierres_diarios")
    def warehouse_daily():
        day = request.args.get("date") or date.today().isoformat()
        try:
            datetime.strptime(day, "%Y-%m-%d")
        except ValueError:
            raise ApiError("Fecha no válida.")
        a = request.args
        out = daily_summary(day)
        mv = out["movements"]
        if a.get("staff_id"):
            mv = [x for x in mv if str(x["staff_id"]) == a["staff_id"]]
        if a.get("department_id"):
            mv = [x for x in mv if str(x["department_id"]) == a["department_id"]]
        if a.get("location_id"):
            mv = [x for x in mv if str(x["location_id"]) == a["location_id"]]
        out["movements"] = mv
        cl = conn().execute("SELECT dc.*, u.name AS closed_name, r.name AS reopened_name FROM daily_closings dc "
                            "LEFT JOIN users u ON u.id=dc.closed_by LEFT JOIN users r ON r.id=dc.reopened_by WHERE dc.day=?",
                            (day,)).fetchone()
        out["closing"] = dict(cl) if cl else None
        return jsonify(out)

    @app.post("/api/warehouse/daily-closing")
    @perm_required("cierres_diarios")
    def daily_close():
        """Deja constancia de la revisión del día. No bloquea operaciones posteriores."""
        import json
        d = body()
        c = conn()
        day = d.get("date") or date.today().isoformat()
        if day > date.today().isoformat():
            raise ApiError("No se puede cerrar un día que no ha terminado.")
        ex = c.execute("SELECT * FROM daily_closings WHERE day=?", (day,)).fetchone()
        if ex and ex["status"] == "cerrado":
            raise ApiError(f"El día {day} ya está cerrado.", 409)
        s_ = daily_summary(day)
        summary = json.dumps({"counts": s_["counts"], "pending": s_["pending"]}, ensure_ascii=False)
        vals = (summary, s_["counts"]["pendientes"], (d.get("incidents") or "").strip() or None,
                (d.get("notes") or "").strip() or None, current_user()["id"], now_ts())
        if ex:
            c.execute("UPDATE daily_closings SET summary=?, pending=?, incidents=?, notes=?, closed_by=?, closed_at=?, "
                      "status='cerrado' WHERE id=?", (*vals, ex["id"]))
        else:
            c.execute("INSERT INTO daily_closings(summary, pending, incidents, notes, closed_by, closed_at, day) "
                      "VALUES (?,?,?,?,?,?,?)", (*vals, day))
        log("cierre_diario", "almacen", None, day)
        c.commit()
        return jsonify({"ok": True, "day": day})

    @app.post("/api/warehouse/daily-closing/<day>/reopen")
    @perm_required("autorizar_ajustes")
    def daily_reopen(day):
        c = conn()
        ex = c.execute("SELECT * FROM daily_closings WHERE day=?", (day,)).fetchone()
        if not ex or ex["status"] != "cerrado":
            raise ApiError("Ese día no está cerrado.", 409)
        reason = (body().get("reason") or "").strip()
        if not reason:
            raise ApiError("Escribe el motivo de la reapertura.")
        c.execute("UPDATE daily_closings SET status='reabierto', reopened_by=?, reopened_at=?, reopen_reason=? WHERE id=?",
                  (current_user()["id"], now_ts(), reason, ex["id"]))
        log("reabrir_dia", "almacen", None, f"{day}: {reason}")
        c.commit()
        return jsonify({"ok": True})

    @app.get("/api/warehouse/closings")
    @perm_required("registrar_entradas", "registrar_salidas", "cierres_diarios")
    def daily_closings_list():
        return jsonify(rows(conn().execute(
            "SELECT dc.*, u.name AS closed_name, r.name AS reopened_name FROM daily_closings dc LEFT JOIN users u ON u.id=dc.closed_by "
            "LEFT JOIN users r ON r.id=dc.reopened_by ORDER BY dc.day DESC LIMIT 120")))

    @app.get("/api/export/diario")
    @perm_required("exportar")
    def export_daily():
        day = request.args.get("date") or date.today().isoformat()
        s_ = daily_summary(day)
        mv = [(x["created_at"][11:16], x["folio"], MOV_LABEL.get(x["type"], x["type"]), x["employee_name"], x["department"],
               x["code"], x["description"], x["qty"], x["unit"], x["location_code"] or "Sin ubicar", x["status"]) for x in s_["movements"]]
        res = [(k.replace("_", " ").capitalize(), v) for k, v in s_["counts"].items()]
        pm = [(x["code"], x["description"], x["unit"], x["entradas"], x["salidas"], x["devoluciones"], x["ajustes"]) for x in s_["per_material"]]
        return xlsx_response(f"control_diario_{day}.xlsx", [
            ("Resumen", ["Concepto", "Número"], res, None),
            ("Movimientos", ["Hora", "Folio", "Tipo", "Empleado", "Departamento", "Código", "Material", "Cantidad", "Unidad",
                             "Ubicación", "Estatus"], mv, None),
            ("Por material", ["Código", "Material", "Unidad", "Entradas", "Salidas", "Devoluciones", "Ajustes"], pm, None)])

    # ------------------------------------------------------------ herramientas
    TOOL_FIELDS = ["name", "brand", "model", "serial", "description", "specs", "accessories", "condition",
                   "location_id", "material_id", "notes"]

    def tool_event(tool_id, kind, detail=None, loan_id=None, staff_id=None):
        conn().execute("INSERT INTO tool_events(tool_id, kind, detail, loan_id, staff_id, user_id) VALUES (?,?,?,?,?,?)",
                       (tool_id, kind, detail, loan_id, staff_id, current_user()["id"]))

    TOOL_SELECT = ("SELECT t.*, l.code AS location_code, l.rack, l.section, l.box, m.code AS material_code, "
                   "ln.id AS loan_id, ln.folio AS loan_folio, ln.loaned_at, ln.due_date, ln.loan_type, "
                   "e.id AS holder_id, e.name AS holder, d.name AS holder_department, "
                   "CAST(julianday('now','localtime') - julianday(ln.loaned_at) AS INTEGER) AS days_out "
                   "FROM tools t LEFT JOIN locations l ON l.id=t.location_id LEFT JOIN materials m ON m.id=t.material_id "
                   "LEFT JOIN tool_loans ln ON ln.tool_id=t.id AND ln.status='abierto' "
                   "LEFT JOIN employees e ON e.id=ln.staff_id LEFT JOIN departments d ON d.id=ln.department_id")

    def tool_out(r):
        d = dict(r)
        overdue = bool(d.get("due_date") and d["status"] in ("prestada", "bajo_resguardo") and d["due_date"] < date.today().isoformat())
        d["overdue"] = overdue
        d["status_view"] = "devolucion_vencida" if overdue else d["status"]
        d["status_label"] = db.TOOL_STATUS[d["status_view"]]
        d["qr_url"] = f"{base_url()}/h/{d['id']}"
        d["pending"] = pending_list(d.get("pending_validation"))
        return d

    @app.get("/api/tools")
    @login_required()
    def tools_list():
        a = request.args
        where, args = ["t.active=1"], []
        st = a.get("status")
        if st == "devolucion_vencida":
            where.append("t.status IN ('prestada','bajo_resguardo') AND ln.due_date < date('now','localtime')")
        elif st == "fuera":
            where.append("t.status IN ('prestada','bajo_resguardo')")
        elif st:
            where.append("t.status=?"); args.append(st)
        if a.get("q"):
            where.append("(t.code LIKE ? OR t.name LIKE ? OR t.serial LIKE ? OR t.brand LIKE ? OR t.model LIKE ?)")
            args += [f"%{a['q']}%"] * 5
        if a.get("staff_id"):
            where.append("ln.staff_id=?"); args.append(a["staff_id"])
        if a.get("location_id"):
            where.append("t.location_id=?"); args.append(a["location_id"])
        return jsonify([tool_out(r) for r in conn().execute(f"{TOOL_SELECT} WHERE {' AND '.join(where)} ORDER BY t.code", args)])

    @app.get("/api/tools/<int:tid>")
    @login_required()
    def tool_get(tid):
        c = conn()
        r = c.execute(f"{TOOL_SELECT} WHERE t.id=?", (tid,)).fetchone()
        if not r:
            raise ApiError("La herramienta no existe.", 404)
        d = tool_out(r)
        d["loans"] = rows(c.execute(
            "SELECT ln.*, e.name AS staff_name, dp.name AS department, u.name AS user_name, rb.name AS received_name, "
            "rs.name AS return_staff_name, lo.code AS location_code, li.code AS location_in_code FROM tool_loans ln "
            "JOIN employees e ON e.id=ln.staff_id LEFT JOIN departments dp ON dp.id=ln.department_id "
            "LEFT JOIN users u ON u.id=ln.user_id LEFT JOIN users rb ON rb.id=ln.received_by "
            "LEFT JOIN employees rs ON rs.id=ln.return_staff_id LEFT JOIN locations lo ON lo.id=ln.location_id "
            "LEFT JOIN locations li ON li.id=ln.location_in_id WHERE ln.tool_id=? ORDER BY ln.loaned_at DESC", (tid,)))
        d["events"] = rows(c.execute("SELECT ev.*, u.name AS user_name, e.name AS staff_name FROM tool_events ev "
                                     "LEFT JOIN users u ON u.id=ev.user_id LEFT JOIN employees e ON e.id=ev.staff_id "
                                     "WHERE ev.tool_id=? ORDER BY ev.created_at DESC, ev.id DESC", (tid,)))
        return jsonify(d)

    def tool_values(d, tid=None):
        c = conn()
        out = {k: d[k] for k in TOOL_FIELDS if k in d}
        if tid is None or "name" in out:
            out["name"] = " ".join((out.get("name") or "").split())
            if not out["name"]:
                raise ApiError("Nombre: es obligatorio.")
        for k in ("brand", "model", "serial", "description", "specs", "accessories", "condition", "notes"):
            if k in out:
                out[k] = (out[k] or "").strip() or None
        if out.get("serial") and c.execute("SELECT 1 FROM tools WHERE serial=? AND id<>?", (out["serial"], tid or 0)).fetchone():
            raise ApiError(f"Ya hay una herramienta con el número de serie {out['serial']}.", 409)
        if out.get("location_id"):
            out["location_id"] = active_location(out["location_id"])["id"]
        elif "location_id" in out:
            out["location_id"] = None
        if out.get("material_id") and not c.execute("SELECT 1 FROM materials WHERE id=?", (out["material_id"],)).fetchone():
            raise ApiError("Material relacionado: no existe.")
        return out

    @app.post("/api/tools")
    @perm_required("admin_herramientas")
    def tool_create():
        """Alta de herramienta. Con «cantidad» > 1 se crean piezas iguales, cada una con su propio código de activo."""
        d = body()
        c = conn()
        claim_token(d.get("token"))
        vals = tool_values(d)
        n = int(d.get("quantity") or 1)
        if n < 1 or n > 100:
            raise ApiError("Cantidad: de 1 a 100 piezas.")
        if n > 1 and vals.get("serial"):
            raise ApiError("Con varias piezas no se captura número de serie; agrégalo después en cada una.")
        base = (d.get("code") or "").strip().upper()
        ids = []
        for i in range(n):
            if base:
                code = base if n == 1 else f"{base}-{i + 1:02d}"
            else:
                code = db.next_folio(c, "HER")
            if c.execute("SELECT 1 FROM tools WHERE code=?", (code,)).fetchone():
                raise ApiError(f"El código {code} ya existe.", 409)
            cols = ["code", "created_by", *vals.keys()]
            c.execute(f"INSERT INTO tools({', '.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                      (code, current_user()["id"], *vals.values()))
            tid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
            tool_event(tid, "alta", f"{code} · {vals['name']}")
            ids.append(tid)
        log("alta_herramienta", "herramienta", ids[0], f"{len(ids)} pieza(s)")
        c.commit()
        return jsonify({"ids": ids, "tool": tool_out(c.execute(f"{TOOL_SELECT} WHERE t.id=?", (ids[0],)).fetchone())})

    @app.put("/api/tools/<int:tid>")
    @perm_required("admin_herramientas")
    def tool_update(tid):
        c = conn()
        if not c.execute("SELECT 1 FROM tools WHERE id=?", (tid,)).fetchone():
            raise ApiError("La herramienta no existe.", 404)
        before = c.execute("SELECT location_id FROM tools WHERE id=?", (tid,)).fetchone()[0]
        vals = tool_values(body(), tid)
        if vals:
            c.execute(f"UPDATE tools SET {', '.join(k + '=?' for k in vals)} WHERE id=?", (*vals.values(), tid))
            tool_event(tid, "edicion", ", ".join(vals))
            if "location_id" in vals and vals["location_id"] != before:
                clear_pending("tools", tid, "ubicacion")
        c.commit()
        return tool_get(tid)

    @app.post("/api/tools/<int:tid>/validate")
    @perm_required("admin_herramientas")
    def tool_validate(tid):
        fields = body().get("fields") or list(db.PENDING_FIELDS)
        clear_pending("tools", tid, *fields)
        tool_event(tid, "edicion", "validó: " + ", ".join(fields))
        conn().commit()
        return tool_get(tid)

    @app.post("/api/tools/<int:tid>/photo")
    @perm_required("admin_herramientas")
    def tool_photo(tid):
        name = save_image(request.files.get("photo") or body().get("photo"))
        if not name:
            raise ApiError("Selecciona una fotografía.")
        conn().execute("UPDATE tools SET photo=? WHERE id=?", (name, tid))
        tool_event(tid, "foto")
        conn().commit()
        return jsonify({"photo": name})

    @app.post("/api/tool-loans")
    @perm_required("registrar_prestamos")
    def tool_loan_create():
        """Préstamo o resguardo: la herramienta sigue en el inventario patrimonial; solo deja de estar disponible."""
        d = body()
        c = conn()
        claim_token(d.get("token"))
        t = c.execute("SELECT * FROM tools WHERE id=? AND active=1", (d.get("tool_id") or 0,)).fetchone()
        if not t:
            raise ApiError("Herramienta: selecciona una del catálogo.")
        if t["status"] != "disponible":
            raise ApiError(f"{t['code']} no está disponible ({db.TOOL_STATUS[t['status']]}).", 409)
        staff = active_employee(d.get("staff_id"), "Empleado responsable")
        kind = d.get("loan_type") or "prestamo"
        if kind not in ("prestamo", "resguardo"):
            raise ApiError("Tipo: préstamo o resguardo.")
        due = (d.get("due_date") or "").strip() or None
        if due:
            try:
                datetime.strptime(due, "%Y-%m-%d")
            except ValueError:
                raise ApiError("Fecha prevista de devolución: no es válida.")
            if due < date.today().isoformat():
                raise ApiError("La fecha prevista de devolución no puede ser anterior a hoy.")
        elif kind == "prestamo":
            raise ApiError("Fecha prevista de devolución: es obligatoria en un préstamo.")
        folio = db.next_folio(c, "PRE")
        photo = save_image(d["photo"]) if d.get("photo") else None
        c.execute("INSERT INTO tool_loans(folio, tool_id, staff_id, department_id, loan_type, due_date, location_id, condition_out, "
                  "accessories_out, notes, photo, project_id, user_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (folio, t["id"], staff["id"], staff["department_id"], kind, due, t["location_id"],
                   (d.get("condition") or t["condition"] or "").strip() or None, (d.get("accessories") or "").strip() or None,
                   (d.get("notes") or "").strip() or None, photo, d.get("project_id") or None, current_user()["id"]))
        lid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        c.execute("UPDATE tools SET status=? WHERE id=?", ("prestada" if kind == "prestamo" else "bajo_resguardo", t["id"]))
        tool_event(t["id"], kind, f"{folio} a {staff['name']}" + (f" hasta {due}" if due else ""), lid, staff["id"])
        log("prestamo_herramienta", "herramienta", t["id"], f"{folio} · {staff['name']}")
        c.commit()
        return jsonify(tool_loan_row(lid))

    def tool_loan_row(lid):
        r = conn().execute("SELECT ln.*, t.code, t.name, t.serial, t.photo AS tool_photo, e.name AS staff_name, dp.name AS department, "
                           "lo.code AS location_code, u.name AS user_name, "
                           "CAST(julianday('now','localtime') - julianday(ln.loaned_at) AS INTEGER) AS days_out "
                           "FROM tool_loans ln JOIN tools t ON t.id=ln.tool_id JOIN employees e ON e.id=ln.staff_id "
                           "LEFT JOIN departments dp ON dp.id=ln.department_id LEFT JOIN locations lo ON lo.id=ln.location_id "
                           "LEFT JOIN users u ON u.id=ln.user_id WHERE ln.id=?", (lid,)).fetchone()
        d = dict(r)
        d["overdue"] = bool(d["status"] == "abierto" and d["due_date"] and d["due_date"] < date.today().isoformat())
        return d

    @app.get("/api/tool-loans")
    @login_required()
    def tool_loans_list():
        a = request.args
        u = current_user()
        where, args = ["1=1"], []
        if a.get("open") == "1":
            where.append("ln.status='abierto'")
        if a.get("staff_id"):
            where.append("ln.staff_id=?"); args.append(a["staff_id"])
        if not (has_perm(u, "registrar_prestamos") or has_perm(u, "admin_herramientas") or u["role"] in ("admin", "gerencia")):
            own = conn().execute("SELECT id FROM employees WHERE user_id=?", (u["id"],)).fetchone()
            where.append("ln.staff_id=?"); args.append(own["id"] if own else -1)
        if a.get("from"):
            where.append("date(ln.loaned_at)>=?"); args.append(a["from"])
        if a.get("to"):
            where.append("date(ln.loaned_at)<=?"); args.append(a["to"])
        ids = [r[0] for r in conn().execute(f"SELECT ln.id FROM tool_loans ln WHERE {' AND '.join(where)} "
                                            "ORDER BY ln.loaned_at DESC LIMIT 2000", args)]
        out = [tool_loan_row(i) for i in ids]
        if a.get("overdue") == "1":
            out = [x for x in out if x["overdue"]]
        return jsonify(out)

    @app.post("/api/tool-loans/<int:lid>/return")
    @perm_required("registrar_prestamos", "registrar_devoluciones")
    def tool_loan_return(lid):
        """Devolución: en buen estado regresa a Disponible; dañada o por revisar cambia de estatus."""
        d = body()
        c = conn()
        claim_token(d.get("token"))
        ln = c.execute("SELECT * FROM tool_loans WHERE id=?", (lid,)).fetchone()
        if not ln:
            raise ApiError("El préstamo no existe.", 404)
        if ln["status"] != "abierto":
            raise ApiError("Esta herramienta ya se había devuelto. No se registró dos veces.", 409)
        cond = (d.get("condition") or "").strip()
        if not c.execute("SELECT 1 FROM catalog_items WHERE kind='estados_fisicos' AND name=?", (cond,)).fetchone():
            raise ApiError("Estado físico: selecciona uno de la lista.")
        who = active_employee(d["staff_id"], "Empleado que devuelve")["id"] if d.get("staff_id") else ln["staff_id"]
        loc = active_location(d["location_id"], field="Ubicación de destino")["id"] if d.get("location_id") else None
        if cond in db.USABLE_CONDITIONS:
            new = "disponible"
        elif cond == "Pendiente de revisión":
            new = "pendiente_revision"
        else:
            new = "danada"
        if d.get("to_maintenance"):
            new = "en_mantenimiento"
        photo = save_image(d["photo"]) if d.get("photo") else None
        c.execute("UPDATE tool_loans SET status='devuelto', returned_at=?, return_staff_id=?, condition_in=?, accessories_in=?, "
                  "location_in_id=?, return_notes=?, return_photo=?, received_by=? WHERE id=?",
                  (now_ts(), who, cond, (d.get("accessories") or "").strip() or None, loc,
                   (d.get("notes") or "").strip() or None, photo, current_user()["id"], lid))
        c.execute("UPDATE tools SET status=?, condition=?, location_id=COALESCE(?, location_id) WHERE id=?",
                  (new, cond, loc, ln["tool_id"]))
        tool_event(ln["tool_id"], "devolucion", f"{ln['folio']} · {cond} → {db.TOOL_STATUS[new]}", lid, who)
        log("devolucion_herramienta", "herramienta", ln["tool_id"], f"{ln['folio']} · {cond}")
        c.commit()
        return jsonify(tool_loan_row(lid))

    TOOL_MANUAL = {"disponible", "en_mantenimiento", "danada", "extraviada", "pendiente_revision", "baja_autorizada"}

    @app.post("/api/tools/<int:tid>/status")
    @perm_required("admin_herramientas")
    def tool_status(tid):
        """Cambios de estatus fuera de préstamo: mantenimiento, dañada, extraviada, baja (con autorización)."""
        d = body()
        c = conn()
        t = c.execute("SELECT * FROM tools WHERE id=?", (tid,)).fetchone()
        if not t:
            raise ApiError("La herramienta no existe.", 404)
        new = d.get("status")
        if new not in TOOL_MANUAL:
            raise ApiError("Estatus no válido.")
        reason = (d.get("notes") or "").strip()
        if not reason:
            raise ApiError("Escribe el motivo del cambio.")
        if t["status"] == "baja_autorizada":
            raise ApiError("La herramienta ya está dada de baja.", 409)
        if new == "baja_autorizada" and not has_perm(current_user(), "autorizar_ajustes"):
            raise ApiError("La baja requiere el permiso «Autorizar ajustes».", 403)
        open_loan = c.execute("SELECT * FROM tool_loans WHERE tool_id=? AND status='abierto'", (tid,)).fetchone()
        if open_loan:
            if new != "extraviada":
                raise ApiError("Está prestada: registra primero la devolución.", 409)
            c.execute("UPDATE tool_loans SET status='extraviado', return_notes=?, received_by=? WHERE id=?",
                      (reason, current_user()["id"], open_loan["id"]))
        c.execute("UPDATE tools SET status=? WHERE id=?", (new, tid))
        tool_event(tid, "estatus", f"{db.TOOL_STATUS[t['status']]} → {db.TOOL_STATUS[new]}: {reason}",
                   open_loan["id"] if open_loan else None, open_loan["staff_id"] if open_loan else None)
        log("estatus_herramienta", "herramienta", tid, f"{new}: {reason}")
        c.commit()
        return tool_get(tid)

    @app.get("/h/<int:tid>")
    def qr_tool(tid):
        from flask import redirect
        return redirect(f"/#/herramientas/{tid}")

    @app.get("/api/tools/<int:tid>/qr.svg")
    @login_required()
    def tool_qr(tid):
        return app.response_class(qr_svg(f"{base_url()}/h/{tid}"), mimetype="image/svg+xml")

    @app.get("/api/labels/tools")
    @login_required()
    def labels_tools():
        from html import escape
        ids = [int(x) for x in (request.args.get("ids") or "").split(",") if x.strip().isdigit()][:300]
        if not ids:
            raise ApiError("Selecciona al menos una herramienta.")
        ts = conn().execute(f"SELECT * FROM tools WHERE id IN ({','.join('?' * len(ids))}) ORDER BY code", ids).fetchall()
        base = base_url()
        cards = []
        for t in ts:
            svg = qr_svg(f"{base}/h/{t['id']}", 4).decode("utf-8")
            svg = svg[svg.index("<svg"):]
            cards.append(f'<div class="lb"><img src="/static/logo-marca.png" alt="Solmei" class="lg"><div class="qr">{svg}</div>'
                         f'<div class="tx"><b>{escape(t["code"])}</b><div class="nm">{escape(t["name"])}</div>'
                         f'{"<div>Serie: " + escape(t["serial"]) + "</div>" if t["serial"] else ""}</div></div>')
        return app.response_class(label_page("Etiquetas de herramientas", cards, base), mimetype="text/html")

    # ------------------------------------------------------------ archivos adjuntos (gastos y proyectos)
    DOC_EXT = (".pdf", ".jpg", ".jpeg", ".png", ".webp", ".xlsx", ".xls", ".docx", ".doc", ".csv", ".xml")

    def save_doc(f):
        ext = os.path.splitext(f.filename or "")[1].lower()
        if ext not in DOC_EXT:
            raise ApiError("Tipo de archivo no permitido. Usa PDF, imagen, Excel, Word o XML.")
        name = f"{uuid.uuid4().hex}{ext}"
        f.save(os.path.join(UPLOAD_DIR, name))
        return name

    def attachments(entity, eid):
        return rows(conn().execute("SELECT a.*, u.name AS user_name FROM attachments a LEFT JOIN users u ON u.id=a.user_id "
                                   "WHERE a.entity=? AND a.entity_id=? AND COALESCE(a.active,1)=1 ORDER BY a.id", (entity, eid)))

    def add_attachments(entity, eid):
        """Se pueden subir varios archivos a la vez y más después (la cotización hoy, la factura cuando llegue)."""
        dtype = (request.form.get("doc_type") or "").strip() or "Otro"
        if dtype not in db.DOC_TYPES:
            raise ApiError("Tipo de documento no válido.")
        n = 0
        for f in request.files.getlist("files"):
            if f and f.filename:
                conn().execute("INSERT INTO attachments(entity, entity_id, file, name, user_id, doc_type) VALUES (?,?,?,?,?,?)",
                               (entity, eid, save_doc(f), f.filename[:150], current_user()["id"], dtype))
                n += 1
        if n:
            log("adjuntar_documento", entity, eid, f"{n} archivo(s) · {dtype}")
        return n

    @app.post("/api/attachments/<int:aid>/remove")
    @login_required()
    def attachment_remove(aid):
        """Quita un documento de la vista (se subió por error). El archivo no se borra y queda en el registro."""
        c = conn()
        a = c.execute("SELECT * FROM attachments WHERE id=?", (aid,)).fetchone()
        if not a or not a["active"]:
            raise ApiError("El documento no existe.", 404)
        u = current_user()
        if not (u["role"] == "admin" or a["user_id"] == u["id"]):
            raise ApiError("Solo quien lo subió o el administrador pueden quitarlo.", 403)
        c.execute("UPDATE attachments SET active=0, removed_by=?, removed_at=? WHERE id=?", (u["id"], now_ts(), aid))
        log("quitar_documento", a["entity"], a["entity_id"], f"{a['doc_type'] or ''} · {a['name']}")
        c.commit()
        return jsonify({"ok": True})

    # ------------------------------------------------------------ proyectos
    def budget_categories():
        return rows(conn().execute("SELECT id, name, extra AS nature FROM catalog_items WHERE kind='categorias_presupuestales' "
                                   "AND active=1 ORDER BY sort, name"))

    PROJ_SELECT = ("SELECT p.*, e.name AS responsible, "
                   "(SELECT COALESCE(SUM(b.amount),0) FROM project_budgets b JOIN catalog_items ci ON ci.id=b.category_id "
                   " WHERE b.project_id=p.id AND b.mode='monto' AND COALESCE(ci.extra,'costo')='costo') AS cost_budget "
                   "FROM projects p LEFT JOIN employees e ON e.id=p.responsible_id")

    def project_row(pid):
        r = conn().execute(f"{PROJ_SELECT} WHERE p.id=?", (pid,)).fetchone()
        if not r:
            raise ApiError("El proyecto no existe.", 404)
        d = dict(r)
        d["status_label"] = db.PROJECT_STATUS.get(d["status"], d["status"])
        d["budgets"] = rows(conn().execute(
            "SELECT b.category_id, b.amount, b.mode, ci.name, ci.extra AS nature FROM project_budgets b "
            "JOIN catalog_items ci ON ci.id=b.category_id WHERE b.project_id=? ORDER BY ci.sort", (pid,)))
        return d

    @app.get("/api/projects")
    @perm_required("ver_proyectos", "admin_presupuestos", "registrar_gastos")
    def projects_list():
        a = request.args
        where, args = ["1=1"], []
        if a.get("status"):
            where.append("p.status IN (%s)" % ",".join("?" * len(a["status"].split(","))))
            args += a["status"].split(",")
        if a.get("q"):
            where.append("(p.code LIKE ? OR p.name LIKE ? OR p.client LIKE ? OR p.client_po LIKE ?)"); args += [f"%{a['q']}%"] * 4
        out = rows(conn().execute(f"{PROJ_SELECT} WHERE {' AND '.join(where)} ORDER BY p.code DESC", args))
        for d in out:
            d["status_label"] = db.PROJECT_STATUS.get(d["status"], d["status"])
        return jsonify(out)

    @app.get("/api/projects/<int:pid>")
    @perm_required("ver_proyectos", "admin_presupuestos", "registrar_gastos")
    def project_get(pid):
        c = conn()
        d = project_row(pid)
        d["expenses"] = expense_rows("e.project_id=?", (pid,))
        d["purchase_orders"] = rows(c.execute(
            "SELECT p.id, p.folio, p.status, p.created_at, s.name AS supplier, ex.folio AS expense_folio, "
            "(SELECT SUM(qty*unit_price) FROM po_lines WHERE po_id=p.id) AS total FROM purchase_orders p "
            "LEFT JOIN suppliers s ON s.id=p.supplier_id LEFT JOIN expenses ex ON ex.id=p.expense_id WHERE p.project_id=? "
            "ORDER BY p.created_at DESC", (pid,)))
        d["materials"] = rows(c.execute(
            "SELECT m.code, m.description, m.unit, SUM(CASE WHEN mv.type='salida' THEN mv.qty WHEN mv.type='devolucion' THEN -mv.qty "
            "ELSE 0 END) AS qty, SUM(CASE WHEN mv.type='salida' THEN mv.total_cost WHEN mv.type='devolucion' THEN -mv.total_cost "
            "ELSE 0 END) AS cost FROM movements mv JOIN materials m ON m.id=mv.material_id WHERE mv.project_id=? "
            "AND mv.type IN ('salida','devolucion') GROUP BY m.id ORDER BY cost DESC", (pid,)))
        d["movements"] = query_movements({"project_id": pid}, has_perm(current_user(), "ver_costos"), 200)
        d["attachments"] = attachments("proyecto", pid)
        d["control"] = budget_control(pid)[0] if budget_control(pid) else None
        if not has_perm(current_user(), "ver_costos"):
            for k in ("total_amount", "cost_budget"):
                d.pop(k, None)
            d.pop("budgets", None)
            for m in d["materials"]:
                m.pop("cost", None)
            for p_ in d["purchase_orders"]:
                p_.pop("total", None)
            d.pop("control", None)
        return jsonify(d)

    def project_values(d, pid=None):
        c = conn()
        name = " ".join((d.get("name") or "").split())
        if not name:
            raise ApiError("Nombre del proyecto: es obligatorio.")
        status = d.get("status") or "pendiente"
        if status not in db.PROJECT_STATUS:
            raise ApiError("Estatus no válido.")
        client = (d.get("client") or "").strip() or None
        dup = c.execute("SELECT code FROM projects WHERE LOWER(name)=LOWER(?) AND COALESCE(LOWER(client),'')=COALESCE(LOWER(?),'') "
                        "AND id<>?", (name, client, pid or 0)).fetchone()
        if dup:
            raise ApiError(f"Ya existe el proyecto {dup['code']} con ese nombre y cliente.", 409)
        po = (d.get("client_po") or "").strip() or None
        if po and client and c.execute("SELECT code FROM projects WHERE client_po=? AND LOWER(client)=LOWER(?) AND id<>?",
                                       (po, client, pid or 0)).fetchone():
            raise ApiError("Ya hay un proyecto con esa orden de compra del cliente.", 409)
        resp = active_employee(d["responsible_id"], "Responsable")["id"] if d.get("responsible_id") else None
        for f, label in (("start_date", "Fecha de inicio"), ("end_date", "Fecha estimada de finalización")):
            if d.get(f):
                try:
                    datetime.strptime(d[f], "%Y-%m-%d")
                except ValueError:
                    raise ApiError(f"{label}: no es válida.")
        if d.get("start_date") and d.get("end_date") and d["end_date"] < d["start_date"]:
            raise ApiError("La fecha de finalización no puede ser anterior al inicio.")
        total = d.get("total_amount")
        total = num(total, "Monto total", allow_zero=True) if total not in (None, "") else None
        ident = (d.get("identification") or "").strip() or " ".join(x for x in (client, po, name) if x)  # como en el Excel: cliente + OC + proyecto
        return {"name": name, "client": client, "client_po": po, "identification": ident,
                "classification": (d.get("classification") or "").strip() or None, "responsible_id": resp,
                "total_amount": total, "start_date": d.get("start_date") or None, "end_date": d.get("end_date") or None,
                "status": status, "notes": (d.get("notes") or "").strip() or None,
                "active": 0 if status in ("finalizado", "cancelado") else 1}

    def save_budgets(pid, items):
        c = conn()
        cats = {x["id"] for x in budget_categories()}
        for it in items or []:
            cid = int(it.get("category_id") or 0)
            if cid not in cats:
                continue
            mode = it.get("mode") or "monto"
            if mode not in ("monto", "porcentaje"):
                raise ApiError("Cada concepto se captura como monto o como porcentaje.")
            amt = num(it.get("amount") or 0, "Presupuesto", allow_zero=True)
            if mode == "porcentaje" and amt > 1000:
                raise ApiError("Un porcentaje no puede pasar de 1000 %.")
            c.execute("INSERT INTO project_budgets(project_id, category_id, amount, mode) VALUES (?,?,?,?) "
                      "ON CONFLICT(project_id, category_id) DO UPDATE SET amount=excluded.amount, mode=excluded.mode",
                      (pid, cid, amt, mode))

    @app.post("/api/projects")
    @app.put("/api/projects/<int:pid>")
    @perm_required("admin_presupuestos")
    def project_save(pid=None):
        c = conn()
        d = request.form.to_dict() if (request.form or request.files) else body()
        if isinstance(d.get("budgets"), str):
            import json as _j
            d["budgets"] = _j.loads(d["budgets"] or "[]")
        claim_token(d.get("token"))
        vals = project_values(d, pid)
        if pid:
            if not c.execute("SELECT 1 FROM projects WHERE id=?", (pid,)).fetchone():
                raise ApiError("El proyecto no existe.", 404)
            c.execute(f"UPDATE projects SET {', '.join(k + '=?' for k in vals)} WHERE id=?", (*vals.values(), pid))
        else:
            code = (d.get("code") or "").strip().upper() or db.next_folio(c, "PRY")
            if c.execute("SELECT 1 FROM projects WHERE code=?", (code,)).fetchone():
                raise ApiError(f"El código {code} ya existe.", 409)
            cols = ["code", "created_at", *vals]
            c.execute(f"INSERT INTO projects({', '.join(cols)}) VALUES ({','.join('?' * len(cols))})", (code, now_ts(), *vals.values()))
            pid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        save_budgets(pid, d.get("budgets"))
        add_attachments("proyecto", pid)
        log("guardar_proyecto", "proyecto", pid, vals["name"])
        c.commit()
        return jsonify(project_row(pid))

    @app.post("/api/projects/<int:pid>/files")
    @perm_required("admin_presupuestos", "registrar_gastos")
    def project_files(pid):
        add_attachments("proyecto", pid)
        conn().commit()
        return jsonify(attachments("proyecto", pid))

    # ------------------------------------------------------------ control de gastos
    EXP_SELECT = ("SELECT e.*, st.name AS requester, d.name AS department, p.code AS project_code, p.name AS project_name, "
                  "s.name AS supplier, ci.name AS budget_category, u.name AS created_name, "
                  "ROUND(e.amount*e.exchange_rate, 2) AS amount_mxn, "
                  "(SELECT COUNT(*) FROM attachments a WHERE a.entity='gasto' AND a.entity_id=e.id AND COALESCE(a.active,1)=1) AS docs, "
                  "(SELECT GROUP_CONCAT(DISTINCT a.doc_type) FROM attachments a WHERE a.entity='gasto' AND a.entity_id=e.id "
                  " AND COALESCE(a.active,1)=1) AS doc_types "
                  "FROM expenses e LEFT JOIN employees st ON st.id=e.staff_id "
                  "LEFT JOIN departments d ON d.id=e.department_id LEFT JOIN projects p ON p.id=e.project_id "
                  "LEFT JOIN suppliers s ON s.id=e.supplier_id LEFT JOIN catalog_items ci ON ci.id=e.budget_category_id "
                  "LEFT JOIN users u ON u.id=e.created_by")

    def expense_rows(where="1=1", args=(), limit=5000):
        out = rows(conn().execute(f"{EXP_SELECT} WHERE {where} ORDER BY e.expense_date DESC, e.id DESC LIMIT {limit}", args))
        for x in out:
            x["status_label"] = db.EXPENSE_STATUS[x["status"]]
        return out

    def expense_filters(a):
        where, args = ["1=1"], []
        for k, col in (("staff_id", "e.staff_id"), ("department_id", "e.department_id"), ("project_id", "e.project_id"),
                       ("supplier_id", "e.supplier_id"), ("priority", "e.priority"), ("budget_category_id", "e.budget_category_id"),
                       ("system", "e.system")):
            if a.get(k):
                where.append(f"{col}=?"); args.append(a[k])
        if a.get("status"):
            sts = a["status"].split(",")
            where.append(f"e.status IN ({','.join('?' * len(sts))})"); args += sts
        if a.get("date"):
            where.append("e.expense_date=?"); args.append(a["date"])
        if a.get("from"):
            where.append("e.expense_date>=?"); args.append(a["from"])
        if a.get("to"):
            where.append("e.expense_date<=?"); args.append(a["to"])
        if a.get("folio"):
            where.append("e.folio LIKE ?"); args.append(f"%{a['folio']}%")
        if a.get("q"):
            where.append("(e.description LIKE ? OR e.folio LIKE ?)"); args += [f"%{a['q']}%"] * 2
        return " AND ".join(where), args

    def can_see_all_expenses(u):
        return any(has_perm(u, p) for p in ("autorizar_gastos", "admin_presupuestos", "ver_costos"))

    @app.get("/api/expenses")
    @perm_required("registrar_gastos", "autorizar_gastos", "admin_presupuestos")
    def expenses_list():
        u = current_user()
        where, args = expense_filters(request.args)
        if not can_see_all_expenses(u):
            where += " AND e.created_by=?"; args.append(u["id"])
        return jsonify(expense_rows(where, args))

    @app.get("/api/expenses/<int:eid>")
    @perm_required("registrar_gastos", "autorizar_gastos", "admin_presupuestos")
    def expense_get(eid):
        r = expense_rows("e.id=?", (eid,))
        if not r:
            raise ApiError("El gasto no existe.", 404)
        d = r[0]
        if not can_see_all_expenses(current_user()) and d["created_by"] != current_user()["id"]:
            raise ApiError("No tienes acceso a este gasto.", 403)
        d["events"] = rows(conn().execute("SELECT ev.*, u.name AS user_name FROM expense_events ev LEFT JOIN users u ON u.id=ev.user_id "
                                          "WHERE ev.expense_id=? ORDER BY ev.id", (eid,)))
        for ev in d["events"]:
            ev["to_label"] = db.EXPENSE_STATUS.get(ev["to_status"], ev["to_status"])
        d["attachments"] = attachments("gasto", eid)
        d["purchase_orders"] = rows(conn().execute("SELECT id, folio, status FROM purchase_orders WHERE expense_id=?", (eid,)))
        return jsonify(d)

    def category_for_system(system):
        """El presupuesto del que sale un gasto lo decide su sistema (Eléctrico, Mecánico, Viáticos…), como en el Excel de Solmei."""
        if not system:
            return None
        r = conn().execute("SELECT id FROM catalog_items WHERE kind='categorias_presupuestales' AND LOWER(name)=LOWER(?)", (system,)).fetchone()
        return r["id"] if r else None

    def expense_values(d):
        c = conn()
        desc = " ".join((d.get("description") or "").split())
        if not desc:
            raise ApiError("Descripción general: es obligatoria.")
        fecha = d.get("expense_date") or date.today().isoformat()
        try:
            datetime.strptime(fecha, "%Y-%m-%d")
        except ValueError:
            raise ApiError("Fecha: no es válida.")
        amount = num(d.get("amount"), "Monto", allow_zero=True)
        cur = (d.get("currency") or "MXN").upper()
        if cur not in ("MXN", "USD", "EUR"):
            raise ApiError("Moneda: MXN, USD o EUR.")
        rate = 1.0 if cur == "MXN" else num(d.get("exchange_rate"), "Tipo de cambio")
        staff = active_employee(d.get("staff_id"), "Solicitante")
        if d.get("project_id") and not c.execute("SELECT 1 FROM projects WHERE id=?", (d["project_id"],)).fetchone():
            raise ApiError("Proyecto: no existe.")
        if d.get("supplier_id") and not c.execute("SELECT 1 FROM suppliers WHERE id=?", (d["supplier_id"],)).fetchone():
            raise ApiError("Proveedor: selecciónalo del catálogo.")
        pr = (d.get("priority") or "").strip() or None
        if pr and not c.execute("SELECT 1 FROM catalog_items WHERE kind='prioridades' AND name=?", (pr,)).fetchone():
            raise ApiError("Prioridad: selecciona una de la lista.")
        sysv = (d.get("system") or "").strip() or None
        if sysv and not c.execute("SELECT 1 FROM catalog_items WHERE kind='sistemas' AND name=?", (sysv,)).fetchone():
            raise ApiError("Sistema: selecciona uno de la lista (se configuran en Catálogos).")
        return {"expense_date": fecha, "staff_id": staff["id"], "department_id": staff["department_id"],
                "project_id": d.get("project_id") or None, "system": sysv, "supplier_id": d.get("supplier_id") or None,
                "description": desc, "delivery_time": (d.get("delivery_time") or "").strip() or None, "amount": amount,
                "currency": cur, "exchange_rate": rate, "priority": pr, "budget_category_id": category_for_system(sysv),
                "notes": (d.get("notes") or "").strip() or None,
                "quote_ref": (d.get("quote_ref") or "").strip() or None, "invoice_ref": (d.get("invoice_ref") or "").strip() or None,
                "payment_ref": (d.get("payment_ref") or "").strip() or None}

    def expense_set_status(exp, new, notes=None):
        c = conn()
        c.execute("UPDATE expenses SET status=? WHERE id=?", (new, exp["id"]))
        c.execute("INSERT INTO expense_events(expense_id, from_status, to_status, notes, user_id) VALUES (?,?,?,?,?)",
                  (exp["id"], exp["status"], new, notes, current_user()["id"]))

    @app.post("/api/expenses")
    @perm_required("registrar_gastos")
    def expense_create():
        c = conn()
        d = request.form.to_dict() if (request.form or request.files) else body()
        claim_token(d.get("token"))
        vals = expense_values(d)
        folio = (d.get("folio") or "").strip().upper() or db.next_folio(c, "GAS")
        if c.execute("SELECT 1 FROM expenses WHERE folio=?", (folio,)).fetchone():
            raise ApiError(f"El folio {folio} ya existe.", 409)
        cols = ["folio", "created_by", "source", *vals]
        c.execute(f"INSERT INTO expenses({', '.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                  (folio, current_user()["id"], "captura", *vals.values()))
        eid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        c.execute("INSERT INTO expense_events(expense_id, from_status, to_status, notes, user_id) VALUES (?,?,?,?,?)",
                  (eid, None, "pendiente_autorizacion", "Registro", current_user()["id"]))
        add_attachments("gasto", eid)
        approvers = [r["id"] for r in c.execute("SELECT id, role FROM users WHERE active=1").fetchall()
                     if has_perm(c.execute("SELECT * FROM users WHERE id=?", (r["id"],)).fetchone(), "autorizar_gastos")
                     and r["role"] != "admin"]
        notify(approvers, f"Gasto {folio} por autorizar", vals["description"][:120], f"#/gastos/{eid}", "accion")
        log("registrar_gasto", "gasto", eid, folio)
        c.commit()
        return jsonify(expense_rows("e.id=?", (eid,))[0])

    @app.put("/api/expenses/<int:eid>")
    @perm_required("registrar_gastos")
    def expense_update(eid):
        c = conn()
        e = c.execute("SELECT * FROM expenses WHERE id=?", (eid,)).fetchone()
        if not e:
            raise ApiError("El gasto no existe.", 404)
        if e["status"] != "pendiente_autorizacion":
            raise ApiError("Solo se edita un gasto pendiente de autorización.", 409)
        vals = expense_values(body())
        c.execute(f"UPDATE expenses SET {', '.join(k + '=?' for k in vals)} WHERE id=?", (*vals.values(), eid))
        log("editar_gasto", "gasto", eid, e["folio"])
        c.commit()
        return expense_get(eid)

    @app.put("/api/expenses/<int:eid>/refs")
    @perm_required("registrar_gastos", "autorizar_gastos")
    def expense_refs(eid):
        """Folios de cotización, factura y pago: se capturan en cualquier estatus, conforme llegan."""
        c = conn()
        e = c.execute("SELECT * FROM expenses WHERE id=?", (eid,)).fetchone()
        if not e:
            raise ApiError("El gasto no existe.", 404)
        d = body()
        vals = {k: (d.get(k) or "").strip() or None for k in ("quote_ref", "invoice_ref", "payment_ref") if k in d}
        if vals:
            c.execute(f"UPDATE expenses SET {', '.join(k + '=?' for k in vals)} WHERE id=?", (*vals.values(), eid))
            log("folios_gasto", "gasto", eid, "; ".join(f"{k}={v or ''}" for k, v in vals.items()))
        c.commit()
        return expense_get(eid)

    EXP_FLOW = {"pendiente_autorizacion": ("autorizado", "rechazado", "cancelado"),
                "historico": ("autorizado", "rechazado", "cancelado", "pagado"),
                "autorizado": ("en_proceso_compra", "compra_realizada", "cancelado"),
                "en_proceso_compra": ("compra_realizada", "cancelado"),
                "compra_realizada": ("pendiente_pago", "pagado"),
                "pendiente_pago": ("pagado",)}

    @app.post("/api/expenses/<int:eid>/status")
    @perm_required("registrar_gastos", "autorizar_gastos")
    def expense_status(eid):
        """Cada cambio queda registrado con usuario, fecha y hora. Autorizar o rechazar requiere su permiso."""
        c = conn()
        e = c.execute("SELECT * FROM expenses WHERE id=?", (eid,)).fetchone()
        if not e:
            raise ApiError("El gasto no existe.", 404)
        d = body()
        new = d.get("status")
        if new not in EXP_FLOW.get(e["status"], ()):
            raise ApiError(f"No se puede pasar de «{db.EXPENSE_STATUS[e['status']]}» a «{db.EXPENSE_STATUS.get(new, new)}».", 409)
        u = current_user()
        if new in ("autorizado", "rechazado") and not has_perm(u, "autorizar_gastos"):
            raise ApiError("Autorizar o rechazar requiere el permiso «Autorizar gastos».", 403)
        notes = (d.get("notes") or "").strip() or None
        if new in ("rechazado", "cancelado") and not notes:
            raise ApiError("Escribe el motivo.")
        expense_set_status(e, new, notes)
        if e["created_by"] and e["created_by"] != u["id"]:
            notify([e["created_by"]], f"Gasto {e['folio']}: {db.EXPENSE_STATUS[new]}", notes or "", f"#/gastos/{eid}")
        if new == "autorizado":
            buyers_ = [i for i in buyers() if i not in (u["id"], e["created_by"])]
            notify(buyers_, f"Gasto {e['folio']} autorizado: realizar compra",
                   f"{u['name']} autorizó: {e['description'][:120]} · {e['amount']:,.2f} {e['currency']}. "
                   "Crea la orden de compra desde el gasto.", f"#/gastos/{eid}", "accion")
        log("estatus_gasto", "gasto", eid, f"{e['folio']} → {new}")
        c.commit()
        return expense_get(eid)

    @app.post("/api/expenses/<int:eid>/files")
    @perm_required("registrar_gastos", "autorizar_gastos")
    def expense_files(eid):
        add_attachments("gasto", eid)
        conn().commit()
        return jsonify(attachments("gasto", eid))

    @app.get("/api/expenses/summary")
    @perm_required("registrar_gastos", "autorizar_gastos", "admin_presupuestos")
    def expenses_summary():
        """Totales por departamento, proyecto, proveedor y mes (en pesos, sin gastos rechazados ni cancelados)."""
        where, args = expense_filters(request.args)
        where += " AND e.status NOT IN ('rechazado','cancelado')"
        if not can_see_all_expenses(current_user()):
            where += " AND e.created_by=?"; args.append(current_user()["id"])
        c = conn()
        def grp(expr, join=""):
            return rows(c.execute(f"SELECT {expr} AS label, ROUND(SUM(e.amount*e.exchange_rate),2) AS value, COUNT(*) AS n "
                                  f"FROM expenses e {join} WHERE {where} GROUP BY 1 ORDER BY value DESC", args))
        return jsonify({"by_department": grp("COALESCE(d.name,'Sin departamento')", "LEFT JOIN departments d ON d.id=e.department_id"),
                        "by_project": grp("COALESCE(p.code || ' · ' || p.name,'Sin proyecto')", "LEFT JOIN projects p ON p.id=e.project_id"),
                        "by_supplier": grp("COALESCE(s.name,'Sin proveedor')", "LEFT JOIN suppliers s ON s.id=e.supplier_id"),
                        "by_month": grp("substr(e.expense_date,1,7)"),
                        "by_status": grp("e.status")})

    EXP_COLS = ["FECHA", "SOLICITANTE", "DEPARTAMENTO", "PROYECTO", "SISTEMA", "PROVEEDOR", "DESCRIPCION", "TIEMPO DE ENTREGA",
                "MONTO", "MONEDA", "TIPO DE CAMBIO", "FOLIO", "PRIORIDAD", "ESTATUS", "OBSERVACIONES",
                "FOLIO COTIZACION", "FACTURA", "PAGO O COMPLEMENTO"]

    @app.get("/api/expenses/template")
    @perm_required("registrar_gastos", "importar")
    def expenses_template():
        return xlsx_response("plantilla_gastos.xlsx", [("Gastos", EXP_COLS, [], None),
            ("Instrucciones", ["CAMPO", "CÓMO LLENARLO"], [
                ("FECHA", "Obligatoria. AAAA-MM-DD o fecha de Excel."), ("SOLICITANTE", "Obligatorio. Nombre como está en Empleados."),
                ("PROYECTO", "Opcional. Código o nombre del proyecto."), ("PROVEEDOR", "Opcional. Clave o nombre del catálogo."),
                ("MONTO", "Obligatorio."), ("MONEDA", "MXN, USD o EUR. Si no es MXN, llena TIPO DE CAMBIO."),
                ("FOLIO", "Opcional. Si se repite con uno ya registrado, se marca como duplicado."),
                ("ESTATUS", "Opcional: " + ", ".join(db.EXPENSE_STATUS.values()) + ". Vacío = Pendiente de autorización."),
                ("SISTEMA, PRIORIDAD", "Opcionales; deben existir en Catálogos. El sistema decide de qué presupuesto del proyecto sale el gasto."),
                ("APROBADO / PAGADO", "También se acepta el formato del Excel de Solmei: Pagado OK = Pagado, Aprobado OK = Pendiente de pago, NOK = Rechazado."),
                ("FOLIO COTIZACION, FACTURA, PAGO", "Opcionales. Folio/Cot, Factura y COMPLEMENTO del Excel de Solmei.")], None)])

    def _cell_date(v):
        if isinstance(v, datetime):
            return v.date().isoformat()
        if isinstance(v, date):
            return v.isoformat()
        t = str(v or "").strip()
        for fmt_ in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y"):
            try:
                return datetime.strptime(t, fmt_).date().isoformat()
            except ValueError:
                pass
        return None

    @app.post("/api/expenses/import")
    @perm_required("importar")
    def expenses_import():
        """Importa gastos históricos desde Excel. Sin confirm=1 solo muestra la vista previa."""
        f = request.files.get("file")
        if not f:
            raise ApiError("Selecciona el archivo de Excel.")
        headers, data = read_table_flex(f, ("FECHA", "SOLICITANTE", "DESCRIPCION", "MONTO"))
        c = conn()
        emps = {r["name"].lower(): r for r in c.execute("SELECT * FROM employees")}
        import unicodedata
        def plain(t):
            return " ".join(unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower().split())
        emp_list = [(set(plain(r["name"]).split()), r) for r in c.execute("SELECT * FROM employees")]
        def find_emp(name):
            if name.lower() in emps:
                return emps[name.lower()]
            words = set(plain(name).split())  # «Juan Pérez» encuentra a «JUAN PÉREZ LÓPEZ»
            hits = [r for ws, r in emp_list if words and words <= ws]
            return hits[0] if len(hits) == 1 else None
        projs = {}
        for r in c.execute("SELECT id, code, name, identification FROM projects"):
            projs[r["code"].lower()] = r["id"]; projs[r["name"].lower()] = r["id"]
            if r["identification"]:
                projs[plain(r["identification"])] = r["id"]
        sups = {}
        for r in c.execute("SELECT id, code, name FROM suppliers"):
            sups[r["name"].lower()] = r["id"]
            if r["code"]:
                sups[r["code"].lower()] = r["id"]
        cats = {r["name"].lower(): r["id"] for r in c.execute("SELECT id, name FROM catalog_items WHERE kind='categorias_presupuestales'")}
        pris = {r["name"].lower(): r["name"] for r in c.execute("SELECT name FROM catalog_items WHERE kind='prioridades'")}
        syss = {r["name"].lower(): r["name"] for r in c.execute("SELECT name FROM catalog_items WHERE kind='sistemas'")}
        stat = {v.lower(): k for k, v in db.EXPENSE_STATUS.items()}
        folios = {r[0].upper() for r in c.execute("SELECT folio FROM expenses")}
        seen, out = set(), []
        for i, r in enumerate(data, start=2):
            g = lambda k: r.get(k)
            it = {"row": i, "errors": [], "pending": [], "status": "valido"}
            it["date"] = _cell_date(g("FECHA"))
            if not it["date"]:
                it["errors"].append("Fecha no válida")
            who = " ".join(str(g("SOLICITANTE") or "").split())
            e = find_emp(who) if who else None
            it["requester"] = who
            if not who:
                it["errors"].append("Falta el solicitante")
            elif not e:
                it["errors"].append(f"El solicitante «{who}» no está en Empleados")
            else:
                it["staff_id"], it["department_id"] = e["id"], e["department_id"]
            it["description"] = " ".join(str(g("DESCRIPCION") or "").split())
            if not it["description"]:
                it["errors"].append("Falta la descripción")
            try:
                it["amount"] = float(g("MONTO"))
                if it["amount"] < 0:
                    raise ValueError
            except (TypeError, ValueError):
                it["errors"].append("Monto no válido"); it["amount"] = None
            cur = str(g("MONEDA") or "MXN").strip().upper() or "MXN"
            it["currency"] = cur
            if cur not in ("MXN", "USD", "EUR"):
                it["errors"].append("Moneda no válida")
            rate = g("TIPO DE CAMBIO")
            try:
                it["rate"] = 1.0 if cur == "MXN" else float(rate)
            except (TypeError, ValueError):
                it["errors"].append("Falta el tipo de cambio"); it["rate"] = None
            for col, dic, key, label in (("PROYECTO", projs, "project_id", "proyecto"), ("PROVEEDOR", sups, "supplier_id", "proveedor")):
                v = " ".join(str(g(col) or "").split())
                if v:
                    hit = dic.get(v.lower()) or (dic.get(plain(v)) if key == "project_id" else None)
                    if hit:
                        it[key] = hit
                    else:
                        it["errors"].append(f"El {label} «{v}» no existe")
            for col, dic, key, label in (("PRIORIDAD", pris, "priority", "prioridad"), ("SISTEMA", syss, "system", "sistema")):
                v = str(g(col) or "").strip().strip("*")
                if v:
                    if v.lower() in dic:
                        it[key] = dic[v.lower()]
                    else:
                        it["errors"].append(f"La {label} «{v}» no está en Catálogos")
            it["budget_category_id"] = cats.get((it.get("system") or "").lower())   # el presupuesto lo decide el sistema
            stv = str(g("ESTATUS") or "").strip().lower()
            if not stv and ("APROBADO" in headers or "PAGADO" in headers):
                # Columnas del Excel de Solmei: Pagado OK → Pagado; Aprobado OK → Pendiente de pago; NOK → Rechazado
                ap, pg = str(g("APROBADO") or "").strip().upper(), str(g("PAGADO") or "").strip().upper()
                stv = ("rechazado" if "NOK" in (ap, pg) else "pagado" if pg == "OK" else "pendiente de pago" if ap == "OK" else "")
            it["state"] = stat.get(stv, "pendiente_autorizacion" if not stv else None)
            for col, k in (("FOLIO COTIZACION", "quote_ref"), ("FACTURA", "invoice_ref"), ("PAGO O COMPLEMENTO", "payment_ref")):
                v = g(col)
                v = "" if v is None else (str(int(v)) if isinstance(v, float) and v.is_integer() else str(v).strip())
                it[k] = None if v.upper() in ("", "N/A", "NA", "NONE") else v
            if it["state"] is None:
                it["errors"].append("Estatus no válido")
            it["folio"] = str(g("FOLIO") or "").strip().upper() or None
            it["delivery_time"] = str(g("TIEMPO DE ENTREGA") or "").strip() or None
            it["notes"] = str(g("OBSERVACIONES") or "").strip() or None
            if not str(g("PROYECTO") or "").strip():
                it["pending"].append("Proyecto")
            if not str(g("PROVEEDOR") or "").strip():
                it["pending"].append("Proveedor")
            sig = (it["folio"] or "") + "|" + str(it["date"]) + "|" + it["description"].lower() + "|" + str(it["amount"])
            if it["folio"] and (it["folio"] in folios or it["folio"] in seen) or (not it["folio"] and sig in seen):
                it["status"] = "duplicado"
            elif it["errors"]:
                it["status"] = "error"
            seen.add(it["folio"] or sig)
            out.append(it)
        summary = {"found": len(out), "valid": sum(x["status"] == "valido" for x in out),
                   "duplicates": sum(x["status"] == "duplicado" for x in out), "errors": sum(x["status"] == "error" for x in out),
                   "pending_fields": sum(bool(x["pending"]) for x in out)}
        if request.args.get("confirm") != "1":
            return jsonify({"summary": summary, "rows": out})
        n = 0
        try:
            for x in out:
                if x["status"] != "valido":
                    continue
                folio = x["folio"] or db.next_folio(c, "GAS")
                c.execute("INSERT INTO expenses(folio, expense_date, staff_id, department_id, project_id, system, supplier_id, description, "
                          "delivery_time, amount, currency, exchange_rate, priority, budget_category_id, status, notes, source, created_by, "
                          "quote_ref, invoice_ref, payment_ref) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (folio, x["date"], x["staff_id"], x["department_id"], x.get("project_id"), x.get("system"), x.get("supplier_id"),
                           x["description"], x["delivery_time"], x["amount"], x["currency"], x["rate"], x.get("priority"),
                           x.get("budget_category_id"), x["state"], x["notes"], "importacion", current_user()["id"],
                           x.get("quote_ref"), x.get("invoice_ref"), x.get("payment_ref")))
                eid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
                c.execute("INSERT INTO expense_events(expense_id, from_status, to_status, notes, user_id) VALUES (?,?,?,?,?)",
                          (eid, None, x["state"], "Importado de Excel", current_user()["id"]))
                n += 1
            log("importar_gastos", "gasto", None, f"{n} importados")
            c.commit()
        except Exception:
            c.rollback()
            raise
        return jsonify({"summary": summary, "created": n})

    @app.get("/api/expenses/export")
    @perm_required("exportar", "registrar_gastos")
    def expenses_export():
        where, args = expense_filters(request.args)
        if not can_see_all_expenses(current_user()):
            where += " AND e.created_by=?"; args.append(current_user()["id"])
        data = [(x["expense_date"], x["requester"], x["department"], x["project_code"], x["system"], x["supplier"], x["description"],
                 x["delivery_time"], x["amount"], x["currency"], x["exchange_rate"], x["folio"], x["priority"],
                 x["status_label"], x["notes"], x["quote_ref"], x["invoice_ref"], x["payment_ref"]) for x in expense_rows(where, args, 100000)]
        return xlsx_response(f"gastos_{datetime.now():%Y%m%d_%H%M}.xlsx", [("Gastos", EXP_COLS, data, {9: MONEY})])

    # ------------------------------------------------------------ control presupuestal
    COMMITTED = ("autorizado", "en_proceso_compra")
    EXERCISED = ("compra_realizada", "pendiente_pago", "pagado")

    def light(pct):
        if pct is None:
            return "na"
        y, o, r = (float(setting(k, dv)) for k, dv in (("semaforo_amarillo", "70"), ("semaforo_naranja", "90"), ("semaforo_rojo", "100")))
        if pct > r:
            return "rojo"
        if pct >= o:
            return "naranja"
        if pct >= y:
            return "amarillo"
        return "verde"

    def budget_control(project_id=None):
        """Por proyecto y categoría: asignado (del proyecto, sin recapturar), autorizado, comprometido, ejercido, pagado,
        disponible y % ejercido. Cada gasto cuenta una sola vez según su estatus actual; las órdenes de compra y los pagos
        no se suman aparte."""
        c = conn()
        cats = budget_categories()
        pw, pa = ("WHERE p.id=?", [project_id]) if project_id else ("WHERE p.status NOT IN ('cancelado')", [])
        projects = c.execute(f"{PROJ_SELECT} {pw} ORDER BY p.code", pa).fetchall()
        out = []
        for p_ in projects:
            budgets = {r["category_id"]: r for r in c.execute("SELECT * FROM project_budgets WHERE project_id=?", (p_["id"],))}
            exp = c.execute("SELECT budget_category_id AS cid, status, SUM(amount*exchange_rate) AS v FROM expenses WHERE project_id=? "
                            "AND status NOT IN ('rechazado','cancelado','pendiente_autorizacion') GROUP BY 1, 2", (p_["id"],)).fetchall()
            pend = c.execute("SELECT COALESCE(SUM(amount*exchange_rate),0) FROM expenses WHERE project_id=? AND status='pendiente_autorizacion'",
                             (p_["id"],)).fetchone()[0]
            lines = []
            keys = [x["id"] for x in cats] + ([None] if any(e["cid"] is None for e in exp) else [])
            for cid in keys:
                cat = next((x for x in cats if x["id"] == cid), None)
                b = budgets.get(cid)
                assigned = b["amount"] if b and b["mode"] == "monto" else 0.0
                pct_mode = b["amount"] if b and b["mode"] == "porcentaje" else None
                es = [e for e in exp if e["cid"] == cid]
                committed = sum(e["v"] for e in es if e["status"] in COMMITTED)
                exercised = sum(e["v"] for e in es if e["status"] in EXERCISED)
                paid = sum(e["v"] for e in es if e["status"] == "pagado")
                pct = round(exercised / assigned * 100, 2) if assigned > 0 else None
                if not b and not es:
                    continue
                lines.append({"category_id": cid, "category": cat["name"] if cat else "Sin sistema",
                              "nature": (cat["nature"] or "costo") if cat else "costo", "mode": b["mode"] if b else "monto",
                              "percentage": pct_mode, "assigned": round(assigned, 2),
                              "authorized": round(committed + exercised, 2), "committed": round(committed, 2),
                              "exercised": round(exercised, 2), "paid": round(paid, 2),
                              "available": round(assigned - exercised, 2),
                              "available_after_commitments": round(assigned - exercised - committed, 2),
                              "pct": pct, "light": light(pct)})
            op = [l for l in lines if l["nature"] == "costo"]
            tot = {k: round(sum(l[k] for l in op), 2) for k in ("assigned", "authorized", "committed", "exercised", "paid",
                                                                 "available", "available_after_commitments")}
            tot["pct"] = round(tot["exercised"] / tot["assigned"] * 100, 2) if tot["assigned"] > 0 else None
            tot["light"] = light(tot["pct"])
            out.append({"project_id": p_["id"], "code": p_["code"], "name": p_["name"], "client": p_["client"],
                        "responsible": p_["responsible"], "status": p_["status"], "total_amount": p_["total_amount"],
                        "pending_authorization": round(pend, 2), "lines": lines, "totals": tot})
        return out

    def can_budget(u):
        return has_perm(u, "admin_presupuestos") or (has_perm(u, "ver_proyectos") and has_perm(u, "ver_costos"))

    @app.get("/api/budget")
    @login_required()
    def budget():
        u = current_user()
        if not can_budget(u):
            raise ApiError("El control presupuestal es solo para personal autorizado.", 403)
        data = budget_control(int(request.args["project_id"]) if request.args.get("project_id") else None)
        if request.args.get("over") == "1":
            data = [p_ for p_ in data if p_["totals"]["light"] == "rojo" or any(l["light"] == "rojo" for l in p_["lines"])]
        return jsonify({"projects": data, "thresholds": {k: setting(k) for k in ("semaforo_amarillo", "semaforo_naranja", "semaforo_rojo")}})

    @app.get("/api/budget/export")
    @login_required()
    def budget_export():
        if not can_budget(current_user()):
            raise ApiError("Sin permiso.", 403)
        L = {"verde": "Verde", "amarillo": "Amarillo", "naranja": "Naranja", "rojo": "Rojo", "na": "No aplica"}
        data = []
        for p_ in budget_control():
            for l in p_["lines"]:
                data.append((p_["code"], p_["name"], p_["client"], p_["responsible"], l["category"], l["nature"], l["assigned"],
                             l["authorized"], l["committed"], l["exercised"], l["paid"], l["available"], l["pct"], L[l["light"]]))
        return xlsx_response(f"control_presupuestal_{datetime.now():%Y%m%d}.xlsx", [("Presupuesto", [
            "Proyecto", "Nombre", "Cliente", "Responsable", "Categoría", "Tipo", "Asignado", "Autorizado", "Comprometido", "Ejercido",
            "Pagado", "Disponible", "% ejercido", "Semáforo"], data, {7: MONEY, 8: MONEY, 9: MONEY, 10: MONEY, 11: MONEY, 12: MONEY})])

    PRJ_COLS = ["ID", "RESPONSABLE", "CLIENTE", "ORDEN DE COMPRA", "NOMBRE DEL PROYECTO", "IDENTIFICACION", "CLASIFICACION",
                "MONTO TOTAL", "FECHA DE INICIO", "FECHA ESTIMADA DE FINALIZACION", "ESTATUS", "OBSERVACIONES"]

    @app.get("/api/projects/export")
    @perm_required("exportar", "ver_proyectos")
    def projects_export():
        cats = budget_categories()
        see = has_perm(current_user(), "ver_costos")
        data = []
        for r in conn().execute(f"{PROJ_SELECT} ORDER BY p.code").fetchall():
            b = {x["category_id"]: x for x in rows(conn().execute("SELECT * FROM project_budgets WHERE project_id=?", (r["id"],)))}
            row = [r["code"], r["responsible"], r["client"], r["client_po"], r["name"], r["identification"], r["classification"],
                   r["total_amount"] if see else None, r["start_date"], r["end_date"], db.PROJECT_STATUS.get(r["status"], r["status"]), r["notes"]]
            if see:
                row += [(f"{b[c_['id']]['amount']} %" if b[c_["id"]]["mode"] == "porcentaje" else b[c_["id"]]["amount"]) if c_["id"] in b else None
                        for c_ in cats]
            data.append(tuple(row))
        headers = PRJ_COLS + ([f"PRESUPUESTO {c_['name'].upper()}" for c_ in cats] if see else [])
        return xlsx_response("proyectos.xlsx", [("Proyectos", headers, data, None)])

    @app.get("/api/projects/template")
    @perm_required("admin_presupuestos")
    def projects_template():
        cats = budget_categories()
        return xlsx_response("plantilla_proyectos.xlsx", [("Proyectos", PRJ_COLS + [f"PRESUPUESTO {c_['name'].upper()}" for c_ in cats], [], None)])

    @app.post("/api/projects/import")
    @perm_required("admin_presupuestos")
    def projects_import():
        f = request.files.get("file")
        if not f:
            raise ApiError("Selecciona el archivo de Excel.")
        headers, data = read_table_flex(f, ("NOMBRE DEL PROYECTO",), {"PROYECTO": "NOMBRE DEL PROYECTO", "USUARIO": "RESPONSABLE"})
        c = conn()
        cats = budget_categories()
        emps = {r["name"].lower(): r["id"] for r in c.execute("SELECT id, name FROM employees")}
        existing = {(r["name"].lower(), (r["client"] or "").lower()) for r in c.execute("SELECT name, client FROM projects")}
        codes = {r[0].upper() for r in c.execute("SELECT code FROM projects")}
        stat = {v.lower(): k for k, v in db.PROJECT_STATUS.items()}
        stat.update({"en progreso": "en_proceso", "concluido": "finalizado", "terminado": "finalizado"})   # nombres del Excel de Solmei
        import unicodedata
        def plain(t):
            return " ".join(unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().upper().split())
        MESES = {m: i + 1 for i, m in enumerate(("ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO", "SEPTIEMBRE",
                                                  "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"))}
        def month_date(v):
            p_ = plain(v).split()   # «Febrero 2025» → 2025-02-01
            if len(p_) == 2 and p_[0] in MESES and p_[1].isdigit():
                return f"{p_[1]}-{MESES[p_[0]]:02d}-01"
            return None
        cat_cols = {plain(f"PRESUPUESTO {c_['name']}"): c_ for c_ in cats}
        emp_words = [(set(plain(r["name"]).split()), r["id"]) for r in c.execute("SELECT id, name FROM employees")]
        out, seen = [], set()
        for i, r in enumerate(data, start=2):
            it = {"row": i, "errors": [], "pending": [], "status": "valido"}
            it["name"] = " ".join(str(r.get("NOMBRE DEL PROYECTO") or "").split())
            it["client"] = str(r.get("CLIENTE") or "").strip() or None
            it["code"] = str(r.get("ID") or "").strip().upper() or None
            if not it["name"]:
                it["errors"].append("Falta el nombre")
            who = str(r.get("RESPONSABLE") or "").strip()
            if who:
                words = set(plain(who).split())   # «Jorge Reyes» encuentra a «JORGE REYES …» si solo hay uno
                hits = [i for ws, i in emp_words if words and words <= ws]
                if who.lower() in emps:
                    it["responsible_id"] = emps[who.lower()]
                elif len(hits) == 1:
                    it["responsible_id"] = hits[0]
                else:
                    it["errors"].append(f"El responsable «{who}» no está en Empleados")
            else:
                it["pending"].append("Responsable")
            st = str(r.get("ESTATUS") or "").strip().lower()
            it["state"] = stat.get(st, "pendiente" if not st else None)
            if it["state"] is None:
                it["errors"].append("Estatus no válido")
            for col, k in (("FECHA DE INICIO", "start_date"), ("FECHA ESTIMADA DE FINALIZACION", "end_date")):
                v = r.get(col)
                it[k] = (_cell_date(v) or month_date(v)) if v not in (None, "") else None
                if v not in (None, "") and not it[k]:
                    it["errors"].append(f"{col.capitalize()} no válida")
            try:
                it["total"] = float(r["MONTO TOTAL"]) if r.get("MONTO TOTAL") not in (None, "") else None
            except (TypeError, ValueError):
                it["errors"].append("Monto total no válido")
            it["budgets"] = []
            for hk, c_ in cat_cols.items():
                v = r.get(hk)
                if v in (None, ""):
                    continue
                t = str(v).strip()
                try:
                    if t.endswith("%"):
                        it["budgets"].append({"category_id": c_["id"], "amount": float(t[:-1]), "mode": "porcentaje"})
                    else:
                        it["budgets"].append({"category_id": c_["id"], "amount": float(v), "mode": "monto"})
                except ValueError:
                    it["errors"].append(f"Presupuesto {c_['name']} no válido")
            it["budgets"] = [b for b in it["budgets"] if b["amount"]]   # los ceros del Excel no son presupuesto capturado
            for k, col in (("client_po", "ORDEN DE COMPRA"), ("identification", "IDENTIFICACION"), ("classification", "CLASIFICACION"),
                           ("notes", "OBSERVACIONES")):
                v = r.get(col)
                it[k] = (str(int(v)) if isinstance(v, float) and v.is_integer() else " ".join(str(v or "").split())) or None
            if it["classification"]:
                hit = c.execute("SELECT name FROM catalog_items WHERE kind='clasificaciones_proyecto' AND LOWER(name)=LOWER(?)",
                                (it["classification"],)).fetchone()
                if hit:
                    it["classification"] = hit["name"]
            it["client"] = " ".join((it["client"] or "").split()) or None
            if not it["identification"]:
                it["identification"] = " ".join(x for x in (it["client"], it["client_po"], it["name"]) if x) or None
            key = (it["name"].lower(), (it["client"] or "").lower())
            if key in existing or key in seen or (it["code"] and it["code"] in codes):
                it["status"] = "duplicado"
            elif it["errors"]:
                it["status"] = "error"
            seen.add(key)
            out.append(it)
        summary = {"found": len(out), "valid": sum(x["status"] == "valido" for x in out),
                   "duplicates": sum(x["status"] == "duplicado" for x in out), "errors": sum(x["status"] == "error" for x in out),
                   "pending_fields": sum(bool(x["pending"]) for x in out)}
        if request.args.get("confirm") != "1":
            return jsonify({"summary": summary, "rows": out})
        n = 0
        try:
            for x in out:
                if x["status"] != "valido":
                    continue
                code = x["code"] or db.next_folio(c, "PRY")
                c.execute("INSERT INTO projects(code, name, client, client_po, identification, classification, responsible_id, total_amount, "
                          "start_date, end_date, status, notes, active, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (code, x["name"], x["client"], x["client_po"], x["identification"], x["classification"], x.get("responsible_id"),
                           x.get("total"), x["start_date"], x["end_date"], x["state"], x["notes"],
                           0 if x["state"] in ("finalizado", "cancelado") else 1, now_ts()))
                save_budgets(c.execute("SELECT last_insert_rowid()").fetchone()[0], x["budgets"])
                n += 1
            log("importar_proyectos", "proyecto", None, f"{n}")
            c.commit()
        except Exception:
            c.rollback()
            raise
        return jsonify({"summary": summary, "created": n})

    # ------------------------------------------------------------ transferencias y ubicación de existencias
    @app.post("/api/transfers")
    @perm_required("registrar_transferencias")
    def transfer_create():
        """Mueve material entre ubicaciones (o asigna existencia pendiente de ubicar).
        Registra dos movimientos con el mismo folio de transferencia; la existencia total no cambia."""
        d = body()
        c = conn()
        claim_token(d.get("token"))
        m = c.execute("SELECT * FROM materials WHERE id=? AND active=1", (d.get("material_id") or 0,)).fetchone()
        if not m:
            raise ApiError("Material: selecciona uno del catálogo.")
        qty = num(d.get("qty"), "Cantidad")
        src = d.get("from_location_id") or None
        if src:
            loc_src = c.execute("SELECT * FROM locations WHERE id=?", (src,)).fetchone()
            if not loc_src:
                raise ApiError("Ubicación de origen: no existe en el catálogo.")
            src = loc_src["id"]
        dst = active_location(d.get("to_location_id"), field="Ubicación de destino")
        if src and int(src) == dst["id"]:
            raise ApiError("El origen y el destino son la misma ubicación.")
        staff = active_employee(d["staff_id"], "Empleado responsable") if d.get("staff_id") else None
        group = db.next_folio(c, "TRF")
        notes = (d.get("notes") or "").strip() or None
        kw = dict(group_folio=group, staff_id=staff["id"] if staff else None,
                  department_id=staff["department_id"] if staff else None, notes=notes)
        try:
            out_folio = apply_movement("transferencia_sal", m["id"], qty, location_id=src, **kw)
            in_folio = apply_movement("transferencia_ent", m["id"], qty, location_id=dst["id"], **kw)
            log("transferencia", "material", m["id"], f"{group}: {fmt(qty)} {m['unit']} "
                f"{'sin ubicar' if not src else c.execute('SELECT code FROM locations WHERE id=?', (src,)).fetchone()[0]}"
                f" → {dst['code']}")
            c.commit()
        except Exception:
            c.rollback()
            raise
        return jsonify({"folio": group, "movements": [out_folio, in_folio]})

    # ------------------------------------------------------------ movimientos / historial
    @app.get("/api/movements")
    @login_required({"admin", "almacen", "compras", "contabilidad", "gerencia"})
    def movements():
        return jsonify(query_movements(request.args, has_perm(current_user(), "ver_costos")))

    def query_movements(args, see_cost, limit=5000):
        sql = ("SELECT mv.*, m.code, m.description, m.unit, m.part_number, u.name AS user_name, p.code AS project_code, "
               "p.name AS project_name, COALESCE(st.name, e.name) AS employee_name, d.name AS department, "
               "r.folio AS request_folio, l.code AS location_code, l.rack, l.section, l.box "
               "FROM movements mv JOIN materials m ON m.id=mv.material_id LEFT JOIN users u ON u.id=mv.user_id "
               "LEFT JOIN projects p ON p.id=mv.project_id LEFT JOIN users e ON e.id=mv.employee_id "
               "LEFT JOIN employees st ON st.id=mv.staff_id LEFT JOIN locations l ON l.id=mv.location_id "
               "LEFT JOIN departments d ON d.id=mv.department_id LEFT JOIN requests r ON r.id=mv.request_id WHERE 1=1")
        a = []
        for key, col in (("material_id", "mv.material_id"), ("employee_id", "mv.employee_id"),
                         ("project_id", "mv.project_id"), ("type", "mv.type"), ("department_id", "mv.department_id"),
                         ("user_id", "mv.user_id"), ("staff_id", "mv.staff_id"), ("location_id", "mv.location_id"),
                         ("group_folio", "mv.group_folio"), ("folio", "mv.folio"), ("rack", "l.rack"),
                         ("section", "l.section"), ("box", "l.box"), ("status", "mv.status")):
            if args.get(key):
                sql += f" AND {col}=?"
                a.append(args[key])
        if args.get("from"):
            sql += " AND date(mv.created_at)>=?"
            a.append(args["from"])
        if args.get("to"):
            sql += " AND date(mv.created_at)<=?"
            a.append(args["to"])
        if args.get("q"):
            sql += " AND (m.code LIKE ? OR m.description LIKE ? OR mv.folio LIKE ?)"
            a += [f"%{args['q']}%"] * 3
        sql += " ORDER BY mv.created_at DESC, mv.id DESC LIMIT ?"
        a.append(limit)
        out = rows(conn().execute(sql, a))
        if not see_cost:
            for r in out:
                r.pop("unit_cost", None)
                r.pop("total_cost", None)
        return out

    @app.get("/api/materials/<int:mid>/movements")
    @login_required()
    def material_movements(mid):
        u = current_user()
        args = dict(request.args)
        args["material_id"] = mid
        if u["role"] == "colaborador":
            args["employee_id"] = u["id"]
        return jsonify(query_movements(args, has_perm(u, "ver_costos"), 1000))

    # ------------------------------------------------------------ solicitudes
    def request_full(rid):
        c = conn()
        r = c.execute("SELECT r.*, u.name AS requester, d.name AS department, p.code AS project_code, p.name AS project_name, "
                      "h.name AS head_name, a.name AS auth_name, pr.name AS prepared_name, dv.name AS delivered_name, "
                      "rj.name AS rejected_name, cx.name AS cancelled_name, st.name AS staff_name, st.code AS staff_code "
                      "FROM requests r JOIN users u ON u.id=r.requester_id LEFT JOIN users cx ON cx.id=r.cancelled_by "
                      "LEFT JOIN employees st ON st.id=r.staff_id "
                      "LEFT JOIN departments d ON d.id=r.department_id LEFT JOIN projects p ON p.id=r.project_id "
                      "LEFT JOIN users h ON h.id=r.head_id LEFT JOIN users a ON a.id=r.auth_id "
                      "LEFT JOIN users pr ON pr.id=r.prepared_by LEFT JOIN users dv ON dv.id=r.delivered_by "
                      "LEFT JOIN users rj ON rj.id=r.rejected_by WHERE r.id=?", (rid,)).fetchone()
        if not r:
            raise ApiError("La solicitud no existe.", 404)
        d = dict(r)
        d["status_label"] = STATUS_LABEL[d["status"]]
        d["lines"] = rows(c.execute(
            "SELECT l.*, m.code, m.description, m.unit, m.stock, m.location, m.reusable, m.reserved AS material_reserved, "
            "(SELECT p.file FROM material_photos p WHERE p.material_id=m.id AND p.active=1 AND p.kind='principal' "
            " ORDER BY p.id DESC LIMIT 1) AS main_photo, "
            "(SELECT COALESCE(SUM(qty),0) FROM returns WHERE request_line_id=l.id AND status='pendiente') AS return_pending "
            "FROM request_lines l JOIN materials m ON m.id=l.material_id WHERE l.request_id=?", (rid,)))
        for ln in d["lines"]:
            ln["stock_by_location"] = rows(c.execute(
                "SELECT l.id AS location_id, l.code, ms.qty FROM material_stock ms JOIN locations l ON l.id=ms.location_id "
                "WHERE ms.material_id=? AND ms.qty>0 ORDER BY l.rack, l.section, l.box", (ln["material_id"],)))
            ln["pending_location"] = max(0, ln["stock"] - sum(x["qty"] for x in ln["stock_by_location"]))
        return d

    def can_see_request(u, r):
        if u["role"] in ("admin", "almacen", "gerencia", "contabilidad", "compras"):
            return True
        if r["requester_id"] == u["id"]:
            return True
        return bool(u["is_head"] and u["department_id"] == r["department_id"])

    @app.get("/api/requests")
    @login_required()
    def requests_list():
        u = current_user()
        scope = request.args.get("scope", "mine")
        sql = ("SELECT r.*, u.name AS requester, d.name AS department, p.code AS project_code, "
               "(SELECT COUNT(*) FROM request_lines WHERE request_id=r.id) AS items "
               "FROM requests r JOIN users u ON u.id=r.requester_id LEFT JOIN departments d ON d.id=r.department_id "
               "LEFT JOIN projects p ON p.id=r.project_id WHERE 1=1")
        a = []
        if scope == "mine":
            sql += " AND r.requester_id=?"
            a.append(u["id"])
        elif scope == "jefe":
            allp = has_perm(u, "autorizar_solicitudes")
            if not u["is_head"] and not allp:
                raise ApiError("Solo Gerencia y los jefes de área ven esta bandeja.", 403)
            sql += " AND r.status='pendiente_jefe'"
            if not allp:
                sql += " AND r.department_id=?"
                a.append(u["department_id"])
        elif scope == "almacen":
            if u["role"] not in STOCK_ROLES:
                raise ApiError("Solo Almacén ve esta bandeja.", 403)
            sql += " AND r.status IN ('pendiente_almacen','autorizada','en_preparacion','entregada_parcial')"
        elif scope == "all":
            if u["role"] not in ("admin", "almacen", "gerencia", "contabilidad", "compras"):
                raise ApiError("Tu perfil no puede ver todas las solicitudes.", 403)
        if request.args.get("status"):
            sql += " AND r.status=?"
            a.append(request.args["status"])
        if request.args.get("q"):
            sql += " AND (r.folio LIKE ? OR u.name LIKE ? OR r.reason LIKE ?)"
            a += [f"%{request.args['q']}%"] * 3
        sql += " ORDER BY r.created_at DESC LIMIT 1000"
        out = rows(conn().execute(sql, a))
        for r in out:
            r["status_label"] = STATUS_LABEL[r["status"]]
        return jsonify(out)

    @app.get("/api/requests/<int:rid>")
    @login_required()
    def request_get(rid):
        r = request_full(rid)
        if not can_see_request(current_user(), r):
            raise ApiError("No tienes acceso a esta solicitud.", 403)
        return jsonify(r)

    @app.post("/api/requests")
    @login_required()
    def request_create():
        u = current_user()
        d = body()
        c = conn()
        if not (d.get("reason") or "").strip():
            raise ApiError("Escribe el motivo de uso.")
        project = d.get("project_id") or None  # opcional: el material de uso general no lleva proyecto
        if project and not c.execute("SELECT 1 FROM projects WHERE id=? AND active=1", (project,)).fetchone():
            raise ApiError("El proyecto no existe o está inactivo.")
        own = c.execute("SELECT * FROM employees WHERE user_id=? AND active=1", (u["id"],)).fetchone()
        staff = None
        if d.get("staff_id") and (not own or int(d["staff_id"]) != own["id"]):
            if u["role"] not in STOCK_ROLES and u["role"] not in ("admin", "gerencia") and not u["is_head"]:
                raise ApiError("Solo puedes registrar solicitudes a tu nombre.", 403)
            staff = active_employee(d["staff_id"], "Empleado solicitante")
        else:
            staff = own
        lines = d.get("lines") or []
        if not lines:
            raise ApiError("Agrega al menos un material.")
        seen = set()
        clean = []
        for ln in lines:
            m = c.execute("SELECT * FROM materials WHERE id=? AND active=1", (ln.get("material_id"),)).fetchone()
            if not m:
                raise ApiError("Uno de los materiales no existe.")
            if m["id"] in seen:
                raise ApiError(f"{m['code']} está repetido en la solicitud.")
            seen.add(m["id"])
            clean.append((m["id"], num(ln.get("qty"), f"Cantidad de {m['code']}"), (ln.get("notes") or "").strip()))
        key = d.get("client_key")
        if key:  # evita duplicados por doble clic o reintento
            dup = c.execute("SELECT r.id FROM requests r JOIN activity a ON a.entity_id=r.id AND a.entity='solicitud' "
                            "WHERE a.action='crear_solicitud' AND a.detail=? AND a.user_id=?", (key, u["id"])).fetchone()
            if dup:
                return jsonify(request_full(dup["id"]))
        dept = (staff["department_id"] if staff else None) or d.get("department_id") or u["department_id"]
        self_ok = (u["is_head"] and u["department_id"] == dept) or (u["role"] != "admin" and has_perm(u, "autorizar_solicitudes"))
        approvers = [i for i in request_approvers(dept) if i != u["id"]]
        status = "pendiente_almacen" if self_ok or not approvers else "pendiente_jefe"
        photo = save_image(d.get("photo")) if d.get("photo") else None
        folio = db.next_folio(c, "SOL")
        head_id = u["id"] if status == "pendiente_almacen" and self_ok else None
        c.execute("INSERT INTO requests(folio, requester_id, department_id, project_id, reason, photo, status, head_id, head_at, "
                  "staff_id) VALUES (?,?,?,?,?,?,?,?,?,?)", (folio, u["id"], dept, project, d["reason"].strip(), photo, status,
                                                             head_id, now_ts() if head_id else None,
                                                             staff["id"] if staff else None))
        rid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        for mid, q, notes in clean:
            c.execute("INSERT INTO request_lines(request_id, material_id, qty, notes) VALUES (?,?,?,?)", (rid, mid, q, notes))
        log("crear_solicitud", "solicitud", rid, key or folio)
        if status == "pendiente_jefe":
            who = staff["name"] if staff else u["name"]
            notify(approvers, f"{folio}: solicitud de material por autorizar",
                   f"{who} solicita {len(clean)} material(es): {d['reason'].strip()}", f"#/solicitudes/{rid}", "accion")
        else:
            notify(users_by_role("almacen"), f"{folio} por autorizar", f"{u['name']} solicita material.",
                   f"#/solicitudes/{rid}", "accion")
        notify([u["id"]], f"{folio} enviada", f"Estatus: {STATUS_LABEL[status]}.", f"#/solicitudes/{rid}")
        c.commit()
        return jsonify(request_full(rid)), 201

    def reserve_request(rid):
        """Al autorizar: aparta la cantidad (sin bajar la existencia física). Si no alcanza lo disponible,
        aparta lo que haya; la diferencia se ve al preparar."""
        c = conn()
        if setting("reservar_al_autorizar", "1") != "1":
            return
        for ln in c.execute("SELECT * FROM request_lines WHERE request_id=?", (rid,)).fetchall():
            m = c.execute("SELECT stock, reserved FROM materials WHERE id=?", (ln["material_id"],)).fetchone()
            want = max(0, ln["qty"] - ln["delivered_qty"] - ln["reserved_qty"])
            free = max(0, m["stock"] - (m["reserved"] or 0))
            take = min(want, free)
            if take > 0:
                c.execute("UPDATE request_lines SET reserved_qty=reserved_qty+? WHERE id=?", (take, ln["id"]))
                c.execute("UPDATE materials SET reserved=reserved+? WHERE id=?", (take, ln["material_id"]))

    def release_request(rid, line_id=None, qty=None):
        """Libera lo apartado (toda la solicitud, o una cantidad de una partida al entregarla)."""
        c = conn()
        sql, a = "SELECT * FROM request_lines WHERE request_id=? AND reserved_qty>0", [rid]
        if line_id:
            sql += " AND id=?"; a.append(line_id)
        for ln in c.execute(sql, a).fetchall():
            q = ln["reserved_qty"] if qty is None else min(qty, ln["reserved_qty"])
            c.execute("UPDATE request_lines SET reserved_qty=reserved_qty-? WHERE id=?", (q, ln["id"]))
            c.execute("UPDATE materials SET reserved=MAX(0, reserved-?) WHERE id=?", (q, ln["material_id"]))

    def load_request_for(rid, expected_status):
        r = conn().execute("SELECT * FROM requests WHERE id=?", (rid,)).fetchone()
        if not r:
            raise ApiError("La solicitud no existe.", 404)
        if isinstance(expected_status, str):
            expected_status = (expected_status,)
        if r["status"] not in expected_status:
            raise ApiError(f"La solicitud {r['folio']} está en estatus «{STATUS_LABEL[r['status']]}» y no permite esta acción.", 409)
        return r

    def status_change(r, new_status, msg=None):
        notify([r["requester_id"]], f"{r['folio']}: {STATUS_LABEL[new_status]}",
               msg or f"Tu solicitud cambió a «{STATUS_LABEL[new_status]}».", f"#/solicitudes/{r['id']}",
               "alerta" if new_status == "rechazada" else "info")

    @app.post("/api/requests/<int:rid>/head")
    @login_required()
    def request_head(rid):
        u = current_user()
        r = load_request_for(rid, "pendiente_jefe")
        if not (u["role"] == "admin" or (u["is_head"] and u["department_id"] == r["department_id"])
                or has_perm(u, "autorizar_solicitudes")):
            raise ApiError("Solo Gerencia o el jefe del área de la solicitud pueden autorizarla.", 403)
        d = body()
        c = conn()
        if d.get("approve"):
            c.execute("UPDATE requests SET status='pendiente_almacen', head_id=?, head_at=? WHERE id=?", (u["id"], now_ts(), rid))
            status_change(r, "pendiente_almacen", f"{u['name']} autorizó {r['folio']}. Ahora la revisa Almacén.")
            notify(users_by_role("almacen"), f"{r['folio']} autorizada por {u['name']}", "Lista para revisión de Almacén.",
                   f"#/solicitudes/{rid}", "accion")
            log("autoriza_jefe", "solicitud", rid)
        else:
            reason = (d.get("reason") or "").strip()
            if not reason:
                raise ApiError("Escribe el motivo del rechazo.")
            c.execute("UPDATE requests SET status='rechazada', rejected_by=?, rejected_at=?, reject_reason=? WHERE id=?",
                      (u["id"], now_ts(), reason, rid))
            status_change(r, "rechazada", f"{r['folio']} fue rechazada por el jefe de área: {reason}")
            log("rechaza_jefe", "solicitud", rid, reason)
        c.commit()
        return jsonify(request_full(rid))

    @app.post("/api/requests/<int:rid>/authorize")
    @login_required(STOCK_ROLES)
    def request_authorize(rid):
        u = current_user()
        c = conn()
        r = c.execute("SELECT * FROM requests WHERE id=?", (rid,)).fetchone()
        if r and r["status"] == "pendiente_jefe":
            raise ApiError("Esta solicitud todavía no está autorizada por Gerencia o el jefe de área.", 409)
        r = load_request_for(rid, "pendiente_almacen")
        d = body()
        if d.get("approve"):
            c.execute("UPDATE requests SET status='autorizada', auth_id=?, auth_at=? WHERE id=?", (u["id"], now_ts(), rid))
            reserve_request(rid)
            status_change(r, "autorizada")
            log("autoriza_almacen", "solicitud", rid)
        else:
            reason = (d.get("reason") or "").strip()
            if not reason:
                raise ApiError("Escribe el motivo del rechazo.")
            c.execute("UPDATE requests SET status='rechazada', rejected_by=?, rejected_at=?, reject_reason=? WHERE id=?",
                      (u["id"], now_ts(), reason, rid))
            status_change(r, "rechazada", f"{r['folio']} fue rechazada por Almacén: {reason}")
            log("rechaza_almacen", "solicitud", rid, reason)
        c.commit()
        return jsonify(request_full(rid))

    @app.post("/api/requests/<int:rid>/prepare")
    @login_required(STOCK_ROLES)
    def request_prepare(rid):
        c = conn()
        r = c.execute("SELECT * FROM requests WHERE id=?", (rid,)).fetchone()
        if r and r["status"] in ("pendiente_jefe", "pendiente_almacen"):
            raise ApiError("La solicitud todavía no tiene las dos autorizaciones.", 409)
        r = load_request_for(rid, "autorizada")
        c.execute("UPDATE requests SET status='en_preparacion', prepared_by=?, prepared_at=? WHERE id=?",
                  (current_user()["id"], now_ts(), rid))
        status_change(r, "en_preparacion")
        log("prepara", "solicitud", rid)
        c.commit()
        return jsonify(request_full(rid))

    @app.post("/api/requests/<int:rid>/deliver")
    @login_required(STOCK_ROLES)
    def request_deliver(rid):
        """Registra la salida física. Puede ser parcial: la solicitud queda «Entregada parcialmente» y lo
        pendiente sigue apartado. Con close=true se cierra con lo entregado y se libera el resto."""
        r = load_request_for(rid, ("en_preparacion", "entregada_parcial"))
        d = body()
        c = conn()
        claim_token(d.get("token"))
        qtys = {int(k): v for k, v in (d.get("quantities") or {}).items()}
        locs = {int(k): v for k, v in (d.get("locations") or {}).items() if v}
        lines = c.execute("SELECT * FROM request_lines WHERE request_id=?", (rid,)).fetchall()
        delivered_any = False
        try:
            for ln in lines:
                left = ln["qty"] - ln["delivered_qty"]
                q = num(qtys.get(ln["id"], left), "Cantidad entregada", allow_zero=True)
                if q > left + 1e-9:
                    raise ApiError("No puedes entregar más de lo solicitado.")
                if q <= 0:
                    continue
                release_request(rid, ln["id"], q)  # lo que se entrega deja de estar apartado
                staff = c.execute("SELECT id FROM employees WHERE id=?", (r["staff_id"],)).fetchone() if r["staff_id"] else \
                    c.execute("SELECT id FROM employees WHERE user_id=?", (r["requester_id"],)).fetchone()
                apply_movement("salida", ln["material_id"], q, project_id=r["project_id"], department_id=r["department_id"],
                               employee_id=r["requester_id"], request_id=rid, notes=f"Salida {r['folio']}",
                               location_id=locs.get(ln["id"]), staff_id=staff["id"] if staff else None,
                               reference=r["folio"])
                c.execute("UPDATE request_lines SET delivered_qty=delivered_qty+? WHERE id=?", (q, ln["id"]))
                delivered_any = True
            if not delivered_any and not d.get("close"):
                raise ApiError("Captura al menos una cantidad entregada.")
            left = c.execute("SELECT COALESCE(SUM(qty-delivered_qty),0) FROM request_lines WHERE request_id=?", (rid,)).fetchone()[0]
            if left > 1e-9 and not d.get("close"):
                new_status = "entregada_parcial"
            else:
                new_status = "entregada"
                release_request(rid)
            sig = d.get("signature") if str(d.get("signature") or "").startswith("data:image/") else None
            c.execute("UPDATE requests SET status=?, delivered_by=?, delivered_at=?, signature=COALESCE(?, signature) WHERE id=?",
                      (new_status, current_user()["id"], now_ts(), sig, rid))
            status_change(r, new_status, f"Almacén entregó {r['folio']}. Confirma que recibiste el material."
                          if new_status == "entregada" else f"Almacén entregó una parte de {r['folio']}; el resto sigue apartado.")
            log("entrega" if new_status == "entregada" else "entrega_parcial", "solicitud", rid)
            c.commit()
        except Exception:
            c.rollback()
            raise
        return jsonify(request_full(rid))

    @app.post("/api/requests/<int:rid>/cancel")
    @login_required()
    def request_cancel(rid):
        """Cancela una solicitud que aún no se entrega por completo y libera lo apartado."""
        u = current_user()
        r = load_request_for(rid, ("pendiente_jefe", "pendiente_almacen", "autorizada", "en_preparacion", "entregada_parcial"))
        if not (r["requester_id"] == u["id"] or u["role"] in STOCK_ROLES or u["role"] == "admin"):
            raise ApiError("Solo quien la pidió o Almacén puede cancelarla.", 403)
        reason = (body().get("reason") or "").strip()
        if not reason:
            raise ApiError("Escribe el motivo de la cancelación.")
        c = conn()
        release_request(rid)
        c.execute("UPDATE requests SET status='cancelada', cancelled_by=?, cancelled_at=?, cancel_reason=? WHERE id=?",
                  (u["id"], now_ts(), reason, rid))
        status_change(r, "cancelada", f"{r['folio']} fue cancelada: {reason}")
        log("cancelar_solicitud", "solicitud", rid, reason)
        c.commit()
        return jsonify(request_full(rid))

    @app.post("/api/requests/<int:rid>/confirm")
    @login_required()
    def request_confirm(rid):
        r = load_request_for(rid, "entregada")
        if r["requester_id"] != current_user()["id"]:
            raise ApiError("Solo quien hizo la solicitud puede confirmar la recepción.", 403)
        conn().execute("UPDATE requests SET status='recibida', received_at=? WHERE id=?", (now_ts(), rid))
        notify([r["delivered_by"]], f"{r['folio']} recibida", "El colaborador confirmó la recepción.", f"#/solicitudes/{rid}")
        log("confirma_recepcion", "solicitud", rid)
        conn().commit()
        return jsonify(request_full(rid))

    # ------------------------------------------------------------ devoluciones
    @app.post("/api/requests/<int:rid>/returns")
    @login_required()
    def return_create(rid):
        u = current_user()
        r = load_request_for(rid, ("entregada_parcial", "entregada", "recibida"))
        if r["requester_id"] != u["id"] and u["role"] not in STOCK_ROLES:
            raise ApiError("Solo quien recibió el material o Almacén puede registrar la devolución.", 403)
        c = conn()
        created = 0
        for item in body().get("lines") or []:
            ln = c.execute("SELECT l.*, m.code FROM request_lines l JOIN materials m ON m.id=l.material_id "
                           "WHERE l.id=? AND l.request_id=?", (item.get("line_id"), rid)).fetchone()
            if not ln:
                raise ApiError("La partida no pertenece a la solicitud.")
            q = num(item.get("qty"), f"Cantidad a devolver de {ln['code']}", allow_zero=True)
            if q <= 0:
                continue
            pend = c.execute("SELECT COALESCE(SUM(qty),0) FROM returns WHERE request_line_id=? AND status='pendiente'",
                             (ln["id"],)).fetchone()[0]
            if q + pend + ln["returned_qty"] > ln["delivered_qty"] + 1e-9:
                raise ApiError(f"No puedes devolver más de lo entregado de {ln['code']}.")
            c.execute("INSERT INTO returns(request_line_id, qty, condition, requested_by) VALUES (?,?,?,?)",
                      (ln["id"], q, item.get("condition") or "Buen estado", u["id"]))
            created += 1
        if not created:
            raise ApiError("Captura al menos una cantidad a devolver.")
        notify(users_by_role("almacen"), f"Devolución de {r['folio']}", "Hay material por recibir en almacén.",
               "#/almacen/devoluciones", "accion")
        log("solicita_devolucion", "solicitud", rid)
        c.commit()
        return jsonify(request_full(rid))

    @app.get("/api/returns")
    @login_required()
    def returns_list():
        u = current_user()
        sql = ("SELECT rt.*, m.code, m.description, m.unit, r.folio, r.id AS request_id, us.name AS requested_name, "
               "rv.name AS received_name FROM returns rt JOIN request_lines l ON l.id=rt.request_line_id "
               "JOIN requests r ON r.id=l.request_id JOIN materials m ON m.id=l.material_id "
               "LEFT JOIN users us ON us.id=rt.requested_by LEFT JOIN users rv ON rv.id=rt.received_by WHERE 1=1")
        a = []
        if u["role"] not in STOCK_ROLES | {"gerencia", "contabilidad"}:
            sql += " AND r.requester_id=?"
            a.append(u["id"])
        if request.args.get("status"):
            sql += " AND rt.status=?"
            a.append(request.args["status"])
        sql += " ORDER BY rt.requested_at DESC"
        return jsonify(rows(conn().execute(sql, a)))

    @app.get("/api/tools-out")
    @login_required(STOCK_ROLES | {"gerencia"})
    def tools_out():
        """Herramientas reutilizables entregadas y aún no devueltas."""
        return jsonify(rows(conn().execute(
            "SELECT l.id AS line_id, r.id AS request_id, r.folio, r.delivered_at, u.name AS holder, m.code, m.description, "
            "l.delivered_qty - l.returned_qty AS outstanding FROM request_lines l JOIN requests r ON r.id=l.request_id "
            "JOIN materials m ON m.id=l.material_id JOIN users u ON u.id=r.requester_id "
            "WHERE m.reusable=1 AND l.delivered_qty - l.returned_qty > 0 ORDER BY r.delivered_at")))

    @app.post("/api/returns/<int:rtid>/receive")
    @login_required(STOCK_ROLES)
    def return_receive(rtid):
        c = conn()
        rt = c.execute("SELECT rt.*, l.material_id, l.request_id, r.project_id, r.department_id, r.requester_id, r.folio "
                       "FROM returns rt JOIN request_lines l ON l.id=rt.request_line_id JOIN requests r ON r.id=l.request_id "
                       "WHERE rt.id=?", (rtid,)).fetchone()
        if not rt:
            raise ApiError("La devolución no existe.", 404)
        if rt["status"] != "pendiente":
            raise ApiError("Esta devolución ya fue procesada.", 409)
        try:
            apply_movement("devolucion", rt["material_id"], rt["qty"], project_id=rt["project_id"],
                           department_id=rt["department_id"], employee_id=rt["requester_id"], request_id=rt["request_id"],
                           notes=f"Devolución {rt['folio']} · {rt['condition'] or ''}")
            c.execute("UPDATE request_lines SET returned_qty=returned_qty+? WHERE id=?", (rt["qty"], rt["request_line_id"]))
            c.execute("UPDATE returns SET status='recibida', received_by=?, received_at=? WHERE id=?",
                      (current_user()["id"], now_ts(), rtid))
            notify([rt["requester_id"]], f"Devolución recibida · {rt['folio']}", "Almacén recibió el material devuelto.",
                   f"#/solicitudes/{rt['request_id']}")
            log("recibe_devolucion", "devolucion", rtid)
            c.commit()
        except Exception:
            c.rollback()
            raise
        return jsonify({"ok": True})

    # ------------------------------------------------------------ proveedores y cotizaciones
    @app.get("/api/suppliers")
    @login_required(PO_VIEW_ROLES)
    def suppliers():
        return jsonify(rows(conn().execute(
            "SELECT s.*, (SELECT COUNT(*) FROM purchase_orders WHERE supplier_id=s.id) AS orders FROM suppliers s "
            "ORDER BY s.name")))

    @app.get("/api/suppliers/<int:sid>")
    @login_required(PO_VIEW_ROLES)
    def supplier_get(sid):
        """Ficha del proveedor con su historial de compras y gastos."""
        c = conn()
        s_ = c.execute("SELECT * FROM suppliers WHERE id=?", (sid,)).fetchone()
        if not s_:
            raise ApiError("El proveedor no existe.", 404)
        d = dict(s_)
        see = has_perm(current_user(), "ver_costos")
        d["purchase_orders"] = rows(c.execute(
            "SELECT p.id, p.folio, p.status, p.created_at, p.received_at, pr.code AS project_code, "
            + ("(SELECT ROUND(SUM(qty*unit_price),2) FROM po_lines WHERE po_id=p.id) AS total " if see else "NULL AS total ")
            + "FROM purchase_orders p LEFT JOIN projects pr ON pr.id=p.project_id WHERE p.supplier_id=? ORDER BY p.created_at DESC", (sid,)))
        d["expenses"] = expense_rows("e.supplier_id=?", (sid,)) if see else []
        return jsonify(d)

    @app.post("/api/suppliers")
    @app.put("/api/suppliers/<int:sid>")
    @login_required(PURCHASE_ROLES)
    def supplier_save(sid=None):
        d = body()
        if not (d.get("name") or "").strip():
            raise ApiError("El nombre del proveedor es obligatorio.")
        fields = {k: (d.get(k) or "").strip() for k in ("code", "name", "rfc", "contact", "phone", "email", "legal_name",
                                                        "address", "terms", "notes")}
        fields["rfc"] = fields["rfc"].upper()
        fields["code"] = fields["code"] or None  # la clave es única: vacía se guarda como nula
        lt = d.get("lead_time_days")
        fields["lead_time_days"] = int(num(lt, "Tiempo de entrega (días)", allow_zero=True)) if lt not in (None, "") else None
        fields["active"] = 0 if d.get("active") is False else 1
        c = conn()
        if fields["code"] and c.execute("SELECT 1 FROM suppliers WHERE code=? AND id<>?", (fields["code"], sid or 0)).fetchone():
            raise ApiError("Ya existe un proveedor con esa clave.", 409)
        generic = ("XAXX010101000", "XEXX010101000")  # RFC genéricos del SAT: los comparten muchos proveedores
        if fields["rfc"] and fields["rfc"] not in generic and \
                c.execute("SELECT 1 FROM suppliers WHERE UPPER(rfc)=? AND id<>?", (fields["rfc"], sid or 0)).fetchone():
            raise ApiError("Ya existe un proveedor con ese RFC.", 409)
        if not fields["code"] and c.execute("SELECT 1 FROM suppliers WHERE LOWER(name)=LOWER(?) AND id<>?",
                                            (fields["name"], sid or 0)).fetchone():
            raise ApiError("Ya existe un proveedor con ese nombre.", 409)
        cols = list(fields)
        if sid:
            c.execute(f"UPDATE suppliers SET {', '.join(k + '=?' for k in cols)} WHERE id=?", (*fields.values(), sid))
        else:
            c.execute(f"INSERT INTO suppliers({', '.join(cols)}) VALUES ({','.join('?' * len(cols))})", tuple(fields.values()))
            sid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        log("guardar_proveedor", "proveedor", sid, fields["name"])
        c.commit()
        return jsonify(dict(c.execute("SELECT * FROM suppliers WHERE id=?", (sid,)).fetchone()))

    @app.get("/api/quotes")
    @login_required(COST_ROLES)
    def quotes():
        sql = ("SELECT q.*, s.name AS supplier, m.code, m.description, m.unit FROM quotes q JOIN suppliers s ON s.id=q.supplier_id "
               "JOIN materials m ON m.id=q.material_id WHERE 1=1")
        a = []
        if request.args.get("material_id"):
            sql += " AND q.material_id=?"
            a.append(request.args["material_id"])
        sql += " ORDER BY m.code, q.unit_price"
        return jsonify(rows(conn().execute(sql, a)))

    @app.post("/api/quotes")
    @login_required(PURCHASE_ROLES)
    def quote_create():
        d = body()
        c = conn()
        if not c.execute("SELECT 1 FROM materials WHERE id=?", (d.get("material_id"),)).fetchone():
            raise ApiError("Selecciona un material.")
        if not c.execute("SELECT 1 FROM suppliers WHERE id=?", (d.get("supplier_id"),)).fetchone():
            raise ApiError("Selecciona un proveedor.")
        price = num(d.get("unit_price"), "Precio unitario")
        c.execute("INSERT INTO quotes(material_id, supplier_id, unit_price, delivery_days, quote_date, notes, created_by) "
                  "VALUES (?,?,?,?,?,?,?)", (d["material_id"], d["supplier_id"], price, d.get("delivery_days") or None,
                                             d.get("quote_date") or date.today().isoformat(), d.get("notes"),
                                             current_user()["id"]))
        log("cotizacion", "material", d["material_id"])
        c.commit()
        return jsonify({"ok": True}), 201

    # ------------------------------------------------------------ lectura de cotizaciones (PDF o foto)
    QUOTE_DIR = os.path.join(db.DATA_DIR, "cotizaciones")

    @app.post("/api/quotes/read")
    @login_required(PURCHASE_ROLES)
    def quote_read():
        """Lee una cotización y propone proveedor, materiales, cantidades y precios. No guarda nada en la base."""
        import cotizador
        f = request.files.get("file")
        if not f or not f.filename:
            raise ApiError("Elige el archivo de la cotización (PDF o foto).")
        data = f.read()
        ext = os.path.splitext(f.filename)[1].lower()
        if ext not in (".pdf", ".jpg", ".jpeg", ".png", ".webp") and data[:4] != b"%PDF":
            raise ApiError("Formato no válido: usa PDF, JPG o PNG.")
        c = conn()
        mats = rows(c.execute("SELECT id, code, description, part_number, unit FROM materials WHERE active=1"))
        sups = rows(c.execute("SELECT id, name, legal_name, rfc FROM suppliers WHERE active=1"))
        try:
            res = cotizador.read_quote(data, f.filename, mats, sups)
        except cotizador.LecturaError as e:
            raise ApiError(str(e))
        except Exception as e:  # archivo dañado o protegido
            raise ApiError(f"No se pudo leer el archivo: {e}")
        os.makedirs(QUOTE_DIR, exist_ok=True)
        name = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6] + (ext if ext else ".pdf")
        with open(os.path.join(QUOTE_DIR, name), "wb") as out:
            out.write(data)
        res["file"] = name
        res["filename"] = f.filename
        log("leer_cotizacion", "cotizacion", None, f"{f.filename} · {len(res['lines'])} partidas · {res['method']}")
        c.commit()
        return jsonify(res)

    @app.get("/api/quotes/reader-status")
    @login_required(PURCHASE_ROLES)
    def quote_reader_status():
        import cotizador
        return jsonify(cotizador.status())

    @app.post("/api/quotes/new-material")
    @login_required(PURCHASE_ROLES)
    def quote_new_material():
        """Alta rápida de un material que viene en una cotización y no existe en el catálogo.
        Queda marcado «Código CONTPAQi pendiente de validación» hasta que se capture el código real."""
        d = body()
        c = conn()
        desc = " ".join(str(d.get("description") or "").split()).upper()
        unit = (d.get("unit") or "").strip().upper() or "PZA"
        if not desc:
            raise ApiError("La descripción es obligatoria.")
        code = (d.get("code") or "").strip().upper()
        if code:
            if c.execute("SELECT 1 FROM materials WHERE code=?", (code,)).fetchone():
                raise ApiError("Ya existe un material con ese código.", 409)
        else:
            n = 0
            for (cd,) in c.execute("SELECT code FROM materials WHERE code LIKE 'COT-%'"):
                m = re.fullmatch(r"COT-(\d+)", cd or "")
                if m:
                    n = max(n, int(m.group(1)))
            code = f"COT-{n + 1:04d}"
        cat = d.get("category_id") or None
        c.execute("INSERT INTO materials(code, description, unit, category_id, part_number, notes, pending_validation) "
                  "VALUES (?,?,?,?,?,?,?)", (code, desc, unit, cat, (d.get("part_number") or "").strip() or None,
                                              "Alta desde cotización: validar el código con CONTPAQi.", "codigo"))
        mid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        log("alta_material", "material", mid, f"{code} · desde cotización")
        c.commit()
        return jsonify({"id": mid, "code": code, "description": desc, "unit": unit, "label": f"{code} · {desc}"}), 201

    @app.get("/api/quotes/file/<name>")
    @login_required(COST_ROLES | PURCHASE_ROLES)
    def quote_file(name):
        if not re.fullmatch(r"[\w.-]+", name):
            raise ApiError("Archivo no válido.", 404)
        return send_from_directory(QUOTE_DIR, name)

    @app.post("/api/quotes/batch")
    @login_required(PURCHASE_ROLES)
    def quote_batch():
        """Guarda las partidas revisadas de una cotización leída: una cotización por material."""
        d = body()
        c = conn()
        if not c.execute("SELECT 1 FROM suppliers WHERE id=?", (d.get("supplier_id"),)).fetchone():
            raise ApiError("Selecciona el proveedor.")
        lines = d.get("lines") or []
        if not lines:
            raise ApiError("No hay partidas para guardar.")
        f = d.get("file")
        if f and not re.fullmatch(r"[\w.-]+", f):
            f = None
        try:
            for i, ln in enumerate(lines, 1):
                if not c.execute("SELECT 1 FROM materials WHERE id=?", (ln.get("material_id"),)).fetchone():
                    raise ApiError(f"Partida {i}: elige el material del catálogo.")
                price = num(ln.get("unit_price"), f"Precio de la partida {i}")
                c.execute("INSERT INTO quotes(material_id, supplier_id, unit_price, delivery_days, quote_date, notes, created_by, file, ref) "
                          "VALUES (?,?,?,?,?,?,?,?,?)", (ln["material_id"], d["supplier_id"], price, d.get("delivery_days") or None,
                                                         d.get("quote_date") or date.today().isoformat(),
                                                         (ln.get("text") or "")[:300] or None, current_user()["id"], f, (d.get("ref") or "")[:40] or None))
        except Exception:
            c.rollback()
            raise
        log("cotizacion_leida", "cotizacion", None, f"{len(lines)} partidas · {d.get('ref') or ''}")
        c.commit()
        return jsonify({"ok": True, "saved": len(lines)}), 201

    @app.get("/api/materials/<int:mid>/price-history")
    @login_required(COST_ROLES)
    def price_history(mid):
        return jsonify(rows(conn().execute(
            "SELECT p.folio, p.created_at, s.name AS supplier, l.unit_price, l.qty FROM po_lines l "
            "JOIN purchase_orders p ON p.id=l.po_id LEFT JOIN suppliers s ON s.id=p.supplier_id "
            "WHERE l.material_id=? AND p.status<>'cancelada' ORDER BY p.created_at DESC", (mid,))))

    # ------------------------------------------------------------ órdenes de compra
    def po_full(pid):
        c = conn()
        p = c.execute("SELECT p.*, s.name AS supplier, pr.code AS project_code, pr.name AS project_name, u.name AS created_name, "
                      "ex.folio AS expense_folio FROM purchase_orders p LEFT JOIN suppliers s ON s.id=p.supplier_id "
                      "LEFT JOIN projects pr ON pr.id=p.project_id LEFT JOIN expenses ex ON ex.id=p.expense_id "
                      "LEFT JOIN users u ON u.id=p.created_by WHERE p.id=?", (pid,)).fetchone()
        if not p:
            raise ApiError("La orden de compra no existe.", 404)
        d = dict(p)
        d["lines"] = rows(c.execute("SELECT l.*, m.code, m.description, m.unit, l.qty - l.qty_received AS pending "
                                    "FROM po_lines l JOIN materials m ON m.id=l.material_id WHERE l.po_id=?", (pid,)))
        d["total"] = round(sum(l["qty"] * l["unit_price"] for l in d["lines"]), 2)
        d["pending_qty"] = sum(l["pending"] for l in d["lines"])
        d["late"] = bool(d["expected_date"] and d["status"] in ("abierta", "parcial", "llegada")
                         and d["expected_date"] < date.today().isoformat())
        if not has_perm(current_user(), "ver_costos"):
            d.pop("total")
            for l in d["lines"]:
                l.pop("unit_price")
        return d

    @app.get("/api/purchase-orders")
    @login_required(PO_VIEW_ROLES)
    def po_list():
        check_unloaded_alerts()
        sql = "SELECT id FROM purchase_orders WHERE 1=1"
        a = []
        st = request.args.get("status")
        if st == "pendientes":
            sql += " AND status IN ('abierta','llegada','parcial')"
        elif st:
            sql += " AND status=?"
            a.append(st)
        if request.args.get("project_id"):
            sql += " AND project_id=?"
            a.append(request.args["project_id"])
        if request.args.get("from"):
            sql += " AND date(created_at)>=?"
            a.append(request.args["from"])
        if request.args.get("to"):
            sql += " AND date(created_at)<=?"
            a.append(request.args["to"])
        sql += " ORDER BY created_at DESC LIMIT 500"
        return jsonify([po_full(r["id"]) for r in conn().execute(sql, a)])

    @app.get("/api/purchase-orders/<int:pid>")
    @login_required(PO_VIEW_ROLES)
    def po_get(pid):
        return jsonify(po_full(pid))

    @app.post("/api/purchase-orders")
    @login_required(PURCHASE_ROLES)
    def po_create():
        d = body()
        c = conn()
        if not c.execute("SELECT 1 FROM suppliers WHERE id=?", (d.get("supplier_id"),)).fetchone():
            raise ApiError("Selecciona el proveedor.")
        lines = d.get("lines") or []
        if not lines:
            raise ApiError("Agrega al menos un material a la orden.")
        clean = []
        for ln in lines:
            m = c.execute("SELECT * FROM materials WHERE id=?", (ln.get("material_id"),)).fetchone()
            if not m:
                raise ApiError("Uno de los materiales no existe.")
            clean.append((m["id"], num(ln.get("qty"), f"Cantidad de {m['code']}"),
                          num(ln.get("unit_price"), f"Precio de {m['code']}", allow_zero=True)))
        exp = None
        if d.get("expense_id"):
            exp = c.execute("SELECT * FROM expenses WHERE id=?", (d["expense_id"],)).fetchone()
            if not exp or exp["status"] not in ("autorizado", "en_proceso_compra"):
                raise ApiError("Gasto relacionado: debe estar autorizado.")
        project = d.get("project_id") or (exp["project_id"] if exp else None)
        folio = db.next_folio(c, "OC")
        c.execute("INSERT INTO purchase_orders(folio, supplier_id, project_id, urgent, expected_date, notes, created_by, contpaqi_ref, "
                  "expense_id) VALUES (?,?,?,?,?,?,?,?,?)", (folio, d["supplier_id"], project, 1 if d.get("urgent") else 0,
                                                             d.get("expected_date") or None, d.get("notes"), current_user()["id"],
                                                             d.get("contpaqi_ref"), exp["id"] if exp else None))
        pid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        if exp and exp["status"] == "autorizado":
            expense_set_status(exp, "en_proceso_compra", f"Orden de compra {folio}")
        for mid, q, pr in clean:
            c.execute("INSERT INTO po_lines(po_id, material_id, qty, unit_price) VALUES (?,?,?,?)", (pid, mid, q, pr))
        log("crear_oc", "orden_compra", pid, folio)
        notify(users_by_role("almacen"), f"Nueva orden {folio}", "Material en camino. Regístralo al recibirlo.",
               f"#/compras/{pid}")
        c.commit()
        return jsonify(po_full(pid)), 201

    @app.post("/api/purchase-orders/<int:pid>/arrived")
    @login_required(PO_VIEW_ROLES - {"contabilidad", "gerencia"})
    def po_arrived(pid):
        c = conn()
        p = c.execute("SELECT * FROM purchase_orders WHERE id=?", (pid,)).fetchone()
        if not p:
            raise ApiError("La orden de compra no existe.", 404)
        if p["status"] != "abierta":
            raise ApiError("Solo una orden abierta se puede marcar como llegada.", 409)
        c.execute("UPDATE purchase_orders SET status='llegada', arrived_at=? WHERE id=?", (now_ts(), pid))
        notify(users_by_role("almacen"), f"{p['folio']} llegó", "Registra la entrada al inventario.",
               "#/almacen/pendientes", "accion")
        log("oc_llegada", "orden_compra", pid)
        c.commit()
        return jsonify(po_full(pid))

    @app.post("/api/purchase-orders/<int:pid>/cancel")
    @login_required(PURCHASE_ROLES)
    def po_cancel(pid):
        c = conn()
        p = c.execute("SELECT * FROM purchase_orders WHERE id=?", (pid,)).fetchone()
        if not p:
            raise ApiError("La orden de compra no existe.", 404)
        received = c.execute("SELECT COALESCE(SUM(qty_received),0) FROM po_lines WHERE po_id=?", (pid,)).fetchone()[0]
        if p["status"] in ("recibida", "cancelada") or received > 0:
            raise ApiError("No se puede cancelar una orden con material ya recibido.", 409)
        c.execute("UPDATE purchase_orders SET status='cancelada' WHERE id=?", (pid,))
        log("oc_cancelada", "orden_compra", pid)
        c.commit()
        return jsonify(po_full(pid))

    @app.post("/api/purchase-orders/<int:pid>/receive")
    @login_required(STOCK_ROLES)
    def po_receive(pid):
        """Entrada al almacén ligada a la orden de compra."""
        c = conn()
        p = c.execute("SELECT * FROM purchase_orders WHERE id=?", (pid,)).fetchone()
        if not p:
            raise ApiError("La orden de compra no existe.", 404)
        if p["status"] not in ("abierta", "llegada", "parcial"):
            raise ApiError(f"La orden {p['folio']} ya está {p['status']}.", 409)
        d = body()
        claim_token(d.get("token"))
        items = d.get("lines") or []
        staff = active_employee(d["staff_id"], "Empleado que recibe") if d.get("staff_id") else None
        done = 0
        try:
            # una misma partida puede repartirse en varias ubicaciones (varias filas con el mismo line_id)
            for it in items:
                ln = c.execute("SELECT * FROM po_lines WHERE id=? AND po_id=?", (it.get("line_id"), pid)).fetchone()
                if not ln:
                    raise ApiError("La partida no pertenece a la orden.")
                q = num(it.get("qty"), "Cantidad recibida", allow_zero=True)
                if q <= 0:
                    continue
                if q > ln["qty"] - ln["qty_received"] + 1e-9:
                    raise ApiError("No puedes recibir más de lo pendiente en la orden.")
                loc = active_location(it["location_id"], field="Ubicación de destino")["id"] if it.get("location_id") else None
                apply_movement("entrada", ln["material_id"], q, ln["unit_price"], project_id=p["project_id"],
                               po_line_id=ln["id"], notes=f"Entrada {p['folio']}", location_id=loc,
                               staff_id=staff["id"] if staff else None,
                               department_id=staff["department_id"] if staff else None,
                               entry_type="Entrada por compra", supplier_id=p["supplier_id"],
                               reference=d.get("reference") or p["folio"], item_condition=it.get("condition"))
                c.execute("UPDATE po_lines SET qty_received=qty_received+? WHERE id=?", (q, ln["id"]))
                done += 1
            if not done:
                raise ApiError("Captura al menos una cantidad recibida.")
            pending = c.execute("SELECT COALESCE(SUM(qty-qty_received),0) FROM po_lines WHERE po_id=?", (pid,)).fetchone()[0]
            status = "recibida" if pending <= 1e-9 else "parcial"
            c.execute("UPDATE purchase_orders SET status=?, arrived_at=COALESCE(arrived_at, ?), received_at=? WHERE id=?",
                      (status, now_ts(), now_ts() if status == "recibida" else None, pid))
            if status == "recibida" and p["expense_id"]:
                exp = c.execute("SELECT * FROM expenses WHERE id=?", (p["expense_id"],)).fetchone()
                if exp and exp["status"] in ("autorizado", "en_proceso_compra"):
                    expense_set_status(exp, "compra_realizada", f"Orden {p['folio']} recibida completa")
            notify(buyers(), f"{p['folio']} {'recibida' if status == 'recibida' else 'recibida parcial'}",
                   "Almacén registró la entrada al inventario.", f"#/compras/{pid}")
            log("entrada_oc", "orden_compra", pid, status)
            c.commit()
        except Exception:
            c.rollback()
            raise
        return jsonify(po_full(pid))

    @app.get("/api/pending-loads")
    @login_required(PO_VIEW_ROLES)
    def pending_loads():
        """Bandeja: compras que llegaron y no se han cargado completas al inventario."""
        check_unloaded_alerts()
        ids = [r["id"] for r in conn().execute(
            "SELECT id FROM purchase_orders WHERE status IN ('llegada','parcial') ORDER BY arrived_at")]
        out = []
        for i in ids:
            d = po_full(i)
            d["hours_waiting"] = round((datetime.now() - datetime.fromisoformat(d["arrived_at"])).total_seconds() / 3600, 1) \
                if d["arrived_at"] else None
            out.append(d)
        return jsonify(out)

    @app.get("/api/reorder")
    @login_required(PO_VIEW_ROLES)
    def reorder():
        out = []
        for m in conn().execute("SELECT m.*, c.name AS category FROM materials m LEFT JOIN categories c ON c.id=m.category_id "
                                "WHERE m.active=1 AND m.min_stock>0 AND m.stock<=m.min_stock ORDER BY m.stock/m.min_stock"):
            d = material_out(m, has_perm(current_user(), "ver_costos"))
            d["on_order"] = on_order_qty(m["id"])
            d["suggested"] = max(0, m["max_stock"] - m["stock"] - d["on_order"])
            best = conn().execute("SELECT q.unit_price, s.name, s.id AS supplier_id FROM quotes q JOIN suppliers s ON s.id=q.supplier_id "
                                  "WHERE q.material_id=? ORDER BY q.unit_price LIMIT 1", (m["id"],)).fetchone()
            if best and "avg_cost" in d:
                d["best_quote"] = dict(best)
            out.append(d)
        return jsonify(out)

    # ------------------------------------------------------------ inventario físico
    def count_full(cid):
        c = conn()
        ct = c.execute("SELECT ct.*, u.name AS created_name, a.name AS approved_name, cat.name AS category FROM counts ct "
                       "LEFT JOIN users u ON u.id=ct.created_by LEFT JOIN users a ON a.id=ct.approved_by "
                       "LEFT JOIN categories cat ON cat.id=ct.category_id WHERE ct.id=?", (cid,)).fetchone()
        if not ct:
            raise ApiError("El conteo no existe.", 404)
        d = dict(ct)
        lines = rows(c.execute("SELECT cl.*, m.code, m.description, m.unit, m.location, l.code AS location_code "
                               "FROM count_lines cl JOIN materials m ON m.id=cl.material_id "
                               "LEFT JOIN locations l ON l.id=cl.location_id WHERE cl.count_id=? "
                               "ORDER BY l.rack IS NULL, l.rack, l.section, l.box, m.code", (cid,)))
        see = has_perm(current_user(), "ver_costos")
        sys_val = diff_val = 0
        for l in lines:
            l["diff"] = None if l["counted_qty"] is None else round(l["counted_qty"] - l["system_qty"], 4)
            if l["diff"] is not None:
                sys_val += l["system_qty"] * l["unit_cost"]
                diff_val += abs(l["diff"]) * l["unit_cost"]
                l["diff_value"] = round(l["diff"] * l["unit_cost"], 2)
            if not see:
                l.pop("unit_cost")
                l.pop("diff_value", None)
        d["lines"] = lines
        d["captured"] = sum(1 for l in lines if l["counted_qty"] is not None)
        d["with_diff"] = sum(1 for l in lines if l["diff"])
        d["calc_diff_pct"] = round(diff_val / sys_val * 100, 2) if sys_val else 0
        return d

    @app.get("/api/counts")
    @login_required(STOCK_ROLES | COUNT_APPROVERS | {"contabilidad"})
    def counts_list():
        return jsonify(rows(conn().execute(
            "SELECT ct.*, u.name AS created_name, cat.name AS category, "
            "(SELECT COUNT(*) FROM count_lines WHERE count_id=ct.id) AS items FROM counts ct "
            "LEFT JOIN users u ON u.id=ct.created_by LEFT JOIN categories cat ON cat.id=ct.category_id ORDER BY ct.created_at DESC")))

    @app.get("/api/counts/<int:cid>")
    @login_required(STOCK_ROLES | COUNT_APPROVERS | {"contabilidad"})
    def count_get(cid):
        return jsonify(count_full(cid))

    @app.post("/api/counts")
    @login_required(STOCK_ROLES)
    def count_create():
        """Conteo físico por almacén completo, rack, sección, caja, categoría o material.
        Se cuenta cada ubicación por separado y, aparte, lo pendiente de ubicar."""
        d = body()
        c = conn()
        if c.execute("SELECT 1 FROM counts WHERE status IN ('abierto','capturado')").fetchone():
            raise ApiError("Ya hay un conteo en proceso. Termínalo o cancélalo antes de abrir otro.", 409)
        resp = active_employee(d["responsible_id"], "Responsable") if d.get("responsible_id") else None
        rack = int(d["rack"]) if d.get("rack") else None
        section = (d.get("section") or "").strip().upper() or None
        box = int(d["box"]) if d.get("box") else None
        mat_id = d.get("material_id") or None
        cat_id = d.get("category_id") or None
        by_loc = bool(rack or section or box)
        scope = []
        if rack: scope.append(f"Rack {rack}")
        if section: scope.append(f"Sección {section}")
        if box: scope.append(f"Caja {box}")
        if cat_id:
            cat = c.execute("SELECT name FROM categories WHERE id=?", (cat_id,)).fetchone()
            scope.append(f"Categoría {cat['name'] if cat else cat_id}")
        mats_sql = "SELECT id, code, stock, avg_cost FROM materials WHERE active=1 AND inventoriable=1"
        a = []
        if cat_id:
            mats_sql += " AND category_id=?"; a.append(cat_id)
        if mat_id:
            mats_sql += " AND id=?"; a.append(mat_id)
            mm = c.execute("SELECT code FROM materials WHERE id=?", (mat_id,)).fetchone()
            scope.append(f"Material {mm['code'] if mm else mat_id}")
        folio = db.next_folio(c, "INV")
        c.execute("INSERT INTO counts(folio, category_id, notes, created_by, scope, rack, section, box, material_id, responsible_id) "
                  "VALUES (?,?,?,?,?,?,?,?,?,?)", (folio, cat_id, d.get("notes"), current_user()["id"],
                                                   " · ".join(scope) or "Almacén completo", rack, section, box, mat_id,
                                                   resp["id"] if resp else None))
        cid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        lw, la = ["ms.qty>0"], []
        if rack: lw.append("l.rack=?"); la.append(rack)
        if section: lw.append("l.section=?"); la.append(section)
        if box: lw.append("l.box=?"); la.append(box)
        n = 0
        for m in c.execute(mats_sql, a).fetchall():
            located = 0
            for ls in c.execute("SELECT ms.location_id, ms.qty FROM material_stock ms JOIN locations l ON l.id=ms.location_id "
                                f"WHERE ms.material_id=? AND {' AND '.join(lw)}", (m["id"], *la)).fetchall():
                c.execute("INSERT INTO count_lines(count_id, material_id, location_id, system_qty, unit_cost) VALUES (?,?,?,?,?)",
                          (cid, m["id"], ls["location_id"], ls["qty"], m["avg_cost"]))
                n += 1
            if not by_loc:
                located = c.execute("SELECT COALESCE(SUM(qty),0) FROM material_stock WHERE material_id=?", (m["id"],)).fetchone()[0]
                pending = max(0, m["stock"] - located)
                if pending > 0 or located == 0:
                    c.execute("INSERT INTO count_lines(count_id, material_id, location_id, system_qty, unit_cost) VALUES (?,?,?,?,?)",
                              (cid, m["id"], None, pending, m["avg_cost"]))
                    n += 1
        if not n:
            c.rollback()
            raise ApiError("No hay materiales con existencia en ese alcance.")
        log("abrir_conteo", "conteo", cid, f"{folio} · {' · '.join(scope) or 'Almacén completo'}")
        c.commit()
        return jsonify(count_full(cid)), 201

    @app.put("/api/counts/<int:cid>/lines")
    @login_required(STOCK_ROLES)
    def count_capture(cid):
        c = conn()
        ct = c.execute("SELECT * FROM counts WHERE id=?", (cid,)).fetchone()
        if not ct or ct["status"] != "abierto":
            raise ApiError("Solo se captura en un conteo abierto.", 409)
        for item in body().get("lines") or []:
            v = item.get("counted_qty")
            v = None if v in ("", None) else num(v, "Cantidad contada", allow_zero=True)
            c.execute("UPDATE count_lines SET counted_qty=?, condition=COALESCE(?, condition), notes=COALESCE(?, notes), "
                      "photo=COALESCE(?, photo) WHERE id=? AND count_id=?",
                      (v, item.get("condition") or None, item.get("notes") or None,
                       save_image(item["photo"]) if item.get("photo") else None, item.get("id"), cid))
        c.commit()
        return jsonify(count_full(cid))

    @app.post("/api/counts/<int:cid>/submit")
    @login_required(STOCK_ROLES)
    def count_submit(cid):
        c = conn()
        ct = c.execute("SELECT * FROM counts WHERE id=?", (cid,)).fetchone()
        if not ct or ct["status"] != "abierto":
            raise ApiError("El conteo no está abierto.", 409)
        missing = c.execute("SELECT COUNT(*) FROM count_lines WHERE count_id=? AND counted_qty IS NULL", (cid,)).fetchone()[0]
        if missing:
            raise ApiError(f"Faltan {missing} materiales por contar.")
        c.execute("UPDATE counts SET status='capturado', submitted_at=? WHERE id=?", (now_ts(), cid))
        notify(users_by_role(*COUNT_APPROVERS), f"Conteo {ct['folio']} por autorizar",
               "Revisa las diferencias y autoriza el ajuste.", f"#/conteos/{cid}", "accion")
        log("enviar_conteo", "conteo", cid)
        c.commit()
        return jsonify(count_full(cid))

    @app.post("/api/counts/<int:cid>/apply")
    @login_required(COUNT_APPROVERS)
    def count_apply(cid):
        c = conn()
        ct = c.execute("SELECT * FROM counts WHERE id=?", (cid,)).fetchone()
        if not ct or ct["status"] != "capturado":
            raise ApiError("Solo se autoriza un conteo capturado y enviado.", 409)
        full = count_full(cid)
        try:
            for l in c.execute("SELECT cl.*, m.stock FROM count_lines cl JOIN materials m ON m.id=cl.material_id "
                               "WHERE count_id=?", (cid,)).fetchall():
                # diferencia contra el sistema al momento del conteo; respeta movimientos posteriores
                d = l["counted_qty"] - l["system_qty"]
                clear_pending("materials", l["material_id"], "existencia")
                if abs(d) < 1e-9:
                    continue
                apply_movement("ajuste_pos" if d > 0 else "ajuste_neg", l["material_id"], abs(d), count_id=cid,
                               notes=f"Ajuste por conteo {ct['folio']}", location_id=l["location_id"],
                               item_condition=l["condition"], reference=ct["folio"])
            c.execute("UPDATE counts SET status='aplicado', approved_by=?, applied_at=?, diff_pct=? WHERE id=?",
                      (current_user()["id"], now_ts(), full["calc_diff_pct"], cid))
            log("autorizar_ajuste", "conteo", cid, f"{full['calc_diff_pct']}%")
            c.commit()
        except Exception:
            c.rollback()
            raise
        return jsonify(count_full(cid))

    @app.post("/api/counts/<int:cid>/cancel")
    @login_required(STOCK_ROLES | COUNT_APPROVERS)
    def count_cancel(cid):
        c = conn()
        ct = c.execute("SELECT * FROM counts WHERE id=?", (cid,)).fetchone()
        if not ct or ct["status"] not in ("abierto", "capturado"):
            raise ApiError("Este conteo ya no se puede cancelar.", 409)
        c.execute("UPDATE counts SET status='cancelado' WHERE id=?", (cid,))
        log("cancelar_conteo", "conteo", cid)
        c.commit()
        return jsonify(count_full(cid))

    # ------------------------------------------------------------ contabilidad
    def valuation_rows(category=None):
        sql = ("SELECT m.id, m.code, m.description, m.unit, c.name AS category, m.stock, m.avg_cost, m.last_cost, "
               "ROUND(m.stock*m.avg_cost, 2) AS value FROM materials m LEFT JOIN categories c ON c.id=m.category_id "
               "WHERE m.active=1")
        a = []
        if category:
            sql += " AND m.category_id=?"
            a.append(category)
        return rows(conn().execute(sql + " ORDER BY c.name, m.code", a))

    @app.get("/api/valuation")
    @login_required(COST_ROLES)
    def valuation():
        items = valuation_rows(request.args.get("category"))
        by_cat = {}
        for i in items:
            by_cat.setdefault(i["category"] or "Sin categoría", 0)
            by_cat[i["category"] or "Sin categoría"] += i["value"]
        return jsonify({"items": items, "total": round(sum(i["value"] for i in items), 2),
                        "by_category": [{"category": k, "value": round(v, 2)} for k, v in sorted(by_cat.items())]})

    def period_bounds(period):
        y, m = map(int, period.split("-"))
        start = date(y, m, 1)
        end = date(y + (m // 12), m % 12 + 1, 1) - timedelta(days=1)
        return start, end

    def period_report(period):
        """Inventario valorizado del periodo: saldo inicial, entradas, salidas, ajustes y saldo final."""
        start, end = period_bounds(period)
        c = conn()
        items = []
        for m in c.execute("SELECT m.*, cat.name AS category FROM materials m LEFT JOIN categories cat ON cat.id=m.category_id "
                           "WHERE m.active=1 ORDER BY cat.name, m.code").fetchall():
            agg = c.execute(
                "SELECT "
                "COALESCE(SUM(CASE WHEN type IN ('entrada','carga_inicial') THEN qty END),0) AS in_qty, "
                "COALESCE(SUM(CASE WHEN type IN ('entrada','carga_inicial') THEN total_cost END),0) AS in_val, "
                "COALESCE(SUM(CASE WHEN type='salida' THEN qty END),0) AS out_qty, "
                "COALESCE(SUM(CASE WHEN type='salida' THEN total_cost END),0) AS out_val, "
                "COALESCE(SUM(CASE WHEN type IN ('devolucion','ajuste_pos') THEN qty WHEN type='ajuste_neg' THEN -qty END),0) AS adj_qty, "
                "COALESCE(SUM(CASE WHEN type IN ('devolucion','ajuste_pos') THEN total_cost WHEN type='ajuste_neg' THEN -total_cost END),0) AS adj_val "
                "FROM movements WHERE material_id=? AND date(created_at) BETWEEN ? AND ?",
                (m["id"], start.isoformat(), end.isoformat())).fetchone()
            last = c.execute("SELECT stock_after, avg_after FROM movements WHERE material_id=? AND date(created_at)<=? "
                             "ORDER BY created_at DESC, id DESC LIMIT 1", (m["id"], end.isoformat())).fetchone()
            final_qty = last["stock_after"] if last else 0
            # costo promedio vigente al cierre del periodo
            unit = m["avg_cost"] if end >= date.today() else (last["avg_after"] if last and last["avg_after"] is not None
                                                               else m["avg_cost"])
            initial_qty = final_qty - agg["in_qty"] + agg["out_qty"] - agg["adj_qty"]
            items.append({"code": m["code"], "description": m["description"], "unit": m["unit"], "category": m["category"],
                          "initial_qty": round(initial_qty, 4), "in_qty": agg["in_qty"], "in_value": round(agg["in_val"], 2),
                          "out_qty": agg["out_qty"], "out_value": round(agg["out_val"], 2), "adj_qty": agg["adj_qty"],
                          "adj_value": round(agg["adj_val"], 2), "final_qty": final_qty, "unit_cost": round(unit, 4),
                          "final_value": round(final_qty * unit, 2)})
        return {"period": period, "start": start.isoformat(), "end": end.isoformat(), "items": items,
                "total": round(sum(i["final_value"] for i in items), 2),
                "in_value": round(sum(i["in_value"] for i in items), 2),
                "out_value": round(sum(i["out_value"] for i in items), 2)}

    @app.get("/api/valuation/period")
    @login_required(COST_ROLES)
    def valuation_period():
        period = request.args.get("period") or date.today().strftime("%Y-%m")
        return jsonify(period_report(period))

    @app.get("/api/closings")
    @login_required(COST_ROLES)
    def closings():
        return jsonify(rows(conn().execute("SELECT cl.*, u.name AS closed_name FROM closings cl LEFT JOIN users u ON u.id=cl.closed_by "
                                           "ORDER BY period DESC")))

    @app.post("/api/closings")
    @login_required(CLOSING_ROLES)
    def closing_create():
        period = body().get("period")
        try:
            start, end = period_bounds(period)
        except Exception:
            raise ApiError("Indica el periodo con formato AAAA-MM.")
        if end >= date.today():
            raise ApiError("Solo se puede cerrar un mes que ya terminó.")
        c = conn()
        if c.execute("SELECT 1 FROM closings WHERE period=?", (period,)).fetchone():
            raise ApiError(f"El periodo {period} ya está cerrado.", 409)
        rep = period_report(period)
        days = (date.today() - end).days
        c.execute("INSERT INTO closings(period, total_value, items, closed_by, days_to_close) VALUES (?,?,?,?,?)",
                  (period, rep["total"], len(rep["items"]), current_user()["id"], days))
        clid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        for i in rep["items"]:
            mid = c.execute("SELECT id FROM materials WHERE code=?", (i["code"],)).fetchone()["id"]
            c.execute("INSERT INTO closing_lines(closing_id, material_id, stock, unit_cost, value) VALUES (?,?,?,?,?)",
                      (clid, mid, i["final_qty"], i["unit_cost"], i["final_value"]))
        log("cierre_mes", "cierre", clid, period)
        notify(users_by_role("gerencia", "admin"), f"Inventario de {period} cerrado",
               f"Valor final {money(rep['total'])}. Días para cerrar: {days}.", "#/contabilidad")
        c.commit()
        return jsonify({"ok": True, "days_to_close": days, "total": rep["total"]}), 201

    @app.get("/api/project-costs")
    @login_required(COST_ROLES)
    def project_costs():
        return jsonify(consumption("project", request.args.get("from"), request.args.get("to")))

    def consumption(by, frm=None, to=None):
        col = {"project": ("p.code || ' · ' || p.name", "LEFT JOIN projects p ON p.id=mv.project_id"),
               "department": ("d.name", "LEFT JOIN departments d ON d.id=mv.department_id"),
               "employee": ("e.name", "LEFT JOIN users e ON e.id=mv.employee_id"),
               "material": ("m.code || ' · ' || m.description", "")}[by]
        sql = (f"SELECT COALESCE({col[0]}, 'Sin asignar') AS label, SUM(mv.qty) AS qty, ROUND(SUM(mv.total_cost),2) AS value, "
               f"COUNT(*) AS movements FROM movements mv JOIN materials m ON m.id=mv.material_id {col[1]} "
               "WHERE mv.type='salida'")
        a = []
        if frm:
            sql += " AND date(mv.created_at)>=?"
            a.append(frm)
        if to:
            sql += " AND date(mv.created_at)<=?"
            a.append(to)
        sql += " GROUP BY label ORDER BY value DESC"
        return rows(conn().execute(sql, a))

    # ------------------------------------------------------------ indicadores
    def metrics():
        c = conn()
        today = date.today()
        last30 = (today - timedelta(days=30)).isoformat()
        month_start = today.replace(day=1).isoformat()

        last_count = c.execute("SELECT * FROM counts WHERE status='aplicado' ORDER BY applied_at DESC LIMIT 1").fetchone()
        urgent_month = c.execute("SELECT COUNT(*) FROM purchase_orders WHERE urgent=1 AND status<>'cancelada' "
                                 "AND date(created_at)>=?", (month_start,)).fetchone()[0]
        hrs = c.execute("SELECT AVG((julianday(delivered_at)-julianday(created_at))*24) FROM requests "
                        "WHERE delivered_at IS NOT NULL AND date(delivered_at)>=?", (last30,)).fetchone()[0]
        last_close = c.execute("SELECT * FROM closings ORDER BY period DESC LIMIT 1").fetchone()
        dl = c.execute("SELECT COUNT(*) AS lines, SUM(CASE WHEN EXISTS (SELECT 1 FROM movements mv WHERE mv.request_id=l.request_id "
                       "AND mv.material_id=l.material_id AND mv.type='salida') THEN 1 ELSE 0 END) AS with_mov "
                       "FROM request_lines l JOIN requests r ON r.id=l.request_id WHERE l.delivered_qty>0 "
                       "AND date(r.delivered_at)>=?", (last30,)).fetchone()
        arrived = c.execute("SELECT COUNT(*) AS total, SUM(CASE WHEN status='recibida' THEN 1 ELSE 0 END) AS loaded "
                            "FROM purchase_orders WHERE arrived_at IS NOT NULL AND date(arrived_at)>=?", (last30,)).fetchone()
        pend_loads = c.execute("SELECT COUNT(*) FROM purchase_orders WHERE status IN ('llegada','parcial')").fetchone()[0]

        def pct(a, b):
            return round(a / b * 100, 1) if b else None

        def target(key):
            v = setting(key)
            return float(v) if v not in (None, "") else None

        return [
            {"key": "dif_conteo", "label": "Diferencia conteo físico vs sistema", "unit": "%",
             "value": last_count["diff_pct"] if last_count else None, "lower_better": True,
             "target": target("meta_dif_conteo"), "baseline": target("base_dif_conteo"),
             "detail": f"Último conteo {last_count['folio']} ({last_count['applied_at'][:10]})" if last_count else "Sin conteos aplicados"},
            {"key": "compras_urgentes", "label": "Compras urgentes este mes", "unit": "",
             "value": urgent_month, "lower_better": True, "target": target("meta_compras_urgentes"),
             "baseline": target("base_compras_urgentes"), "detail": "Órdenes marcadas como urgentes desde el día 1"},
            {"key": "horas_entrega", "label": "Tiempo de solicitud a entrega", "unit": "h",
             "value": round(hrs, 1) if hrs is not None else None, "lower_better": True,
             "target": target("meta_horas_entrega"), "baseline": target("base_horas_entrega"), "detail": "Promedio últimos 30 días"},
            {"key": "dias_cierre", "label": "Días para cerrar el inventario del mes", "unit": "días",
             "value": last_close["days_to_close"] if last_close else None, "lower_better": True,
             "target": target("meta_dias_cierre"), "baseline": target("base_dias_cierre"),
             "detail": f"Cierre de {last_close['period']}" if last_close else "Sin cierres"},
            {"key": "salidas_registradas", "label": "Salidas registradas al entregar", "unit": "%",
             "value": pct(dl["with_mov"] or 0, dl["lines"]), "lower_better": False,
             "target": target("meta_salidas_registradas"), "baseline": None,
             "detail": f"{dl['with_mov'] or 0} de {dl['lines']} partidas entregadas (30 días)"},
            {"key": "compras_cargadas", "label": "Compras recibidas cargadas al inventario", "unit": "%",
             "value": pct(arrived["loaded"] or 0, arrived["total"]), "lower_better": False,
             "target": target("meta_compras_cargadas"), "baseline": None,
             "detail": f"Órdenes pendientes de cargar hoy: {pend_loads}"},
        ]

    @app.get("/api/dashboard")
    @login_required()
    def dashboard():
        check_unloaded_alerts()
        u = current_user()
        c = conn()
        out = {"role": u["role"]}
        out["stock_summary"] = dict(c.execute(
            "SELECT COUNT(*) AS materials, SUM(CASE WHEN stock<=0 THEN 1 ELSE 0 END) AS out_of_stock, "
            "SUM(CASE WHEN min_stock>0 AND stock<=min_stock AND stock>0 THEN 1 ELSE 0 END) AS at_min "
            "FROM materials WHERE active=1").fetchone())
        mine = c.execute("SELECT status, COUNT(*) AS n FROM requests WHERE requester_id=? GROUP BY status", (u["id"],)).fetchall()
        out["my_requests"] = {r["status"]: r["n"] for r in mine}
        if has_perm(u, "autorizar_solicitudes"):
            out["head_pending"] = c.execute("SELECT COUNT(*) FROM requests WHERE status='pendiente_jefe'").fetchone()[0]
        elif u["is_head"]:
            out["head_pending"] = c.execute("SELECT COUNT(*) FROM requests WHERE status='pendiente_jefe' AND department_id=?",
                                            (u["department_id"],)).fetchone()[0]
        if u["role"] in STOCK_ROLES:
            out["warehouse"] = {
                "to_authorize": c.execute("SELECT COUNT(*) FROM requests WHERE status='pendiente_almacen'").fetchone()[0],
                "to_prepare": c.execute("SELECT COUNT(*) FROM requests WHERE status='autorizada'").fetchone()[0],
                "to_deliver": c.execute("SELECT COUNT(*) FROM requests WHERE status IN ('en_preparacion','entregada_parcial')").fetchone()[0],
                "pending_loads": c.execute("SELECT COUNT(*) FROM purchase_orders WHERE status IN ('llegada','parcial')").fetchone()[0],
                "returns": c.execute("SELECT COUNT(*) FROM returns WHERE status='pendiente'").fetchone()[0],
            }
        if u["role"] in REPORT_ROLES:
            out["metrics"] = metrics()
        if has_perm(u, "ver_costos"):
            out["inventory_value"] = round(c.execute("SELECT COALESCE(SUM(stock*avg_cost),0) FROM materials WHERE active=1").fetchone()[0], 2)
            out["value_by_category"] = rows(c.execute(
                "SELECT COALESCE(cat.name,'Sin categoría') AS label, ROUND(SUM(m.stock*m.avg_cost),2) AS value FROM materials m "
                "LEFT JOIN categories cat ON cat.id=m.category_id WHERE m.active=1 GROUP BY label ORDER BY value DESC"))
            out["consumption_by_month"] = rows(c.execute(
                "SELECT substr(created_at,1,7) AS label, ROUND(SUM(total_cost),2) AS value FROM movements WHERE type='salida' "
                "AND date(created_at)>=date('now','localtime','-6 months') GROUP BY label ORDER BY label"))
        # ---- tablero ampliado (etapa 7): cada bloque solo para quien tiene el permiso
        see = has_perm(u, "ver_costos")
        wh = u["role"] in STOCK_ROLES or any(has_perm(u, p_) for p_ in ("registrar_entradas", "registrar_salidas", "registrar_prestamos",
                                                                        "admin_herramientas"))
        alerts = []
        if wh:
            out["pending_locate"] = c.execute(
                "SELECT COUNT(*) FROM materials m WHERE m.active=1 AND m.stock > (SELECT COALESCE(SUM(qty),0) FROM material_stock "
                "WHERE material_id=m.id) + 1e-9").fetchone()[0]
            ts = {r["status"]: r["n"] for r in c.execute("SELECT status, COUNT(*) AS n FROM tools WHERE active=1 GROUP BY status")}
            overdue = c.execute("SELECT COUNT(*) FROM tool_loans WHERE status='abierto' AND due_date IS NOT NULL AND due_date<?",
                                (date.today().isoformat(),)).fetchone()[0]
            out["tools"] = {"status": ts, "overdue": overdue}
            out["damaged_pending"] = c.execute("SELECT COUNT(*) FROM damaged_stock WHERE status='pendiente'").fetchone()[0]
            if out["pending_locate"]:
                alerts.append({"text": f"{out['pending_locate']} material(es) con existencia sin ubicar", "link": "#/almacen/ubicaciones", "kind": "warn"})
            if overdue:
                alerts.append({"text": f"{overdue} préstamo(s) de herramienta vencido(s)", "link": "#/herramientas/prestamo", "kind": "bad"})
        if out["stock_summary"]["out_of_stock"]:
            alerts.append({"text": f"{out['stock_summary']['out_of_stock']} material(es) agotado(s)", "link": "#/catalogo?status=agotado", "kind": "bad"})
        if has_perm(u, "autorizar_gastos"):
            out["expenses_pending"] = c.execute("SELECT COUNT(*) FROM expenses WHERE status='pendiente_autorizacion'").fetchone()[0]
            if out["expenses_pending"]:
                alerts.append({"text": f"{out['expenses_pending']} gasto(s) por autorizar", "link": "#/gastos?status=pendiente_autorizacion", "kind": "warn"})
        if can_budget(u):
            bc = budget_control()
            watch = [{"project_id": x["project_id"], "code": x["code"], "name": x["name"], "pct": x["totals"]["pct"], "light": x["totals"]["light"],
                      "over_lines": sum(l["light"] == "rojo" for l in x["lines"])}
                     for x in bc if x["totals"]["light"] in ("naranja", "rojo") or any(l["light"] == "rojo" for l in x["lines"])]
            out["budget_watch"] = watch
            out["budget_over"] = sum(1 for w_ in watch if w_["light"] == "rojo" or w_["over_lines"])
            if out["budget_over"]:
                alerts.append({"text": f"{out['budget_over']} proyecto(s) con presupuesto excedido", "link": "#/presupuesto?over=1", "kind": "bad"})
        if see:
            out["no_cost"] = c.execute("SELECT COUNT(*) FROM materials WHERE active=1 AND stock>0 AND COALESCE(avg_cost,0)<=0").fetchone()[0]
            if out["no_cost"]:
                alerts.append({"text": f"{out['no_cost']} material(es) con existencia y sin costo", "link": "#/contabilidad/sincosto", "kind": "warn"})
        if wh or u["role"] in REPORT_ROLES:
            out["recent_movements"] = query_movements({}, see, 10)
        out["alerts"] = alerts
        if u["role"] in PO_VIEW_ROLES:
            out["purchases"] = {
                "open": c.execute("SELECT COUNT(*) FROM purchase_orders WHERE status IN ('abierta','llegada','parcial')").fetchone()[0],
                "late": c.execute("SELECT COUNT(*) FROM purchase_orders WHERE status IN ('abierta','parcial') AND expected_date<?",
                                  (date.today().isoformat(),)).fetchone()[0],
                "reorder": out["stock_summary"]["out_of_stock"] + out["stock_summary"]["at_min"],
            }
        return jsonify(out)

    # ------------------------------------------------------------ inicio: tendencia de indicadores y búsqueda general
    @app.get("/api/dashboard/trend")
    @login_required()
    def dashboard_trend():
        """Serie diaria (30 días) de los 4 indicadores del inicio, reconstruida con stock_after/avg_after de los
        movimientos. Solo lectura. Los días anteriores al primer movimiento registrado quedan en None (sin historial)."""
        u = current_user()
        c = conn()
        days = 30
        today = date.today()
        start = today - timedelta(days=days - 1)
        cur = {r["id"]: (r["stock"] or 0, r["avg_cost"] or 0) for r in c.execute("SELECT id, stock, avg_cost FROM materials WHERE active=1")}
        mats = {r["id"]: r["min_stock"] or 0 for r in c.execute("SELECT id, min_stock FROM materials WHERE active=1")}
        last_mov = {r[0]: r[1] for r in c.execute("SELECT material_id, MAX(date(created_at)) FROM movements GROUP BY material_id")}
        first_any = c.execute("SELECT MIN(date(created_at)) FROM movements").fetchone()[0]
        # Primer movimiento de cada material: se toma como su fecha de alta (la tabla no guarda fecha de creación).
        first_mov = {r[0]: r[1] for r in c.execute("SELECT material_id, MIN(date(created_at)) FROM movements GROUP BY material_id")}
        never = sum(1 for m in mats if m not in first_mov)
        state = {r[0]: (r[1], r[2]) for r in c.execute(
            "SELECT m.material_id, m.stock_after, COALESCE(m.avg_after,0) FROM movements m JOIN "
            "(SELECT material_id, MAX(id) AS mid FROM movements WHERE date(created_at) < ? GROUP BY material_id) x ON x.mid=m.id",
            (start.isoformat(),))}
        by_day = {}
        for r in c.execute("SELECT material_id, stock_after, COALESCE(avg_after,0), date(created_at) FROM movements "
                           "WHERE date(created_at) >= ? ORDER BY id", (start.isoformat(),)):
            by_day.setdefault(r[3], []).append(r)
        see = has_perm(u, "ver_costos")
        out = {"days": [], "products": [], "value": [] if see else None, "low": [], "out": []}
        for i in range(days):
            d = (start + timedelta(days=i)).isoformat()
            for r in by_day.get(d, []):
                state[r[0]] = (r[1], r[2])
            out["days"].append(d)
            if not first_any or d < first_any:
                for k in ("products", "value", "low", "out"):
                    if out[k] is not None:
                        out[k].append(None)
                continue
            # Sin movimientos posteriores al día, el estado de ese día es el actual (así el último punto cuadra con el catálogo).
            st = {m: (cur[m] if (m not in last_mov or last_mov[m] <= d) else state.get(m, (0, 0))) for m in mats}
            existing = [m for m in mats if m not in first_mov or first_mov[m] <= d]
            out["products"].append(len(existing))
            if see:
                out["value"].append(round(sum(st[m][0] * st[m][1] for m in existing), 2))
            out["low"].append(sum(1 for m in existing if mats[m] > 0 and 0 < st[m][0] <= mats[m]))
            out["out"].append(sum(1 for m in existing if st[m][0] <= 0))
        out["since"] = first_any
        out["never_moved"] = never
        return jsonify(out)

    @app.get("/api/search")
    @login_required()
    def global_search():
        """Búsqueda general del encabezado. Solo lectura y solo en los módulos que el usuario puede abrir."""
        u = current_user()
        c = conn()
        q = (request.args.get("q") or "").strip()
        if len(q) < 2:
            return jsonify({"groups": []})
        like = f"%{q}%"
        lim = 6
        groups = []

        def add(key, label, items):
            if items:
                groups.append({"key": key, "label": label, "items": items})

        if has_perm(u, "mod_materiales"):
            add("materiales", "Materiales y productos", [
                {"title": f"{r['code']} · {r['description']}", "sub": f"Existencia {fmt(r['stock'] or 0)} {r['unit'] or ''}"
                 + (f" · {r['location']}" if r["location"] else ""), "link": f"#/catalogo/{r['id']}"}
                for r in c.execute("SELECT id, code, description, unit, stock, location FROM materials WHERE active=1 AND "
                                   "(code LIKE ? OR description LIKE ? OR part_number LIKE ? OR brand LIKE ?) "
                                   "ORDER BY CASE WHEN code LIKE ? THEN 0 WHEN description LIKE ? THEN 1 ELSE 2 END, description LIMIT ?",
                                   (like, like, like, like, q + "%", q + "%", lim))])
        if has_perm(u, "mod_herramientas"):
            add("herramientas", "Herramientas", [
                {"title": f"{r['code']} · {r['name']}", "sub": db.TOOL_STATUS.get(r["status"], r["status"]),
                 "link": f"#/herramientas/{r['id']}"}
                for r in c.execute("SELECT id, code, name, status FROM tools WHERE active=1 AND (code LIKE ? OR name LIKE ? OR brand LIKE ? "
                                   "OR serial LIKE ?) ORDER BY code LIMIT ?", (like, like, like, like, lim))])
        if u["role"] in PO_VIEW_ROLES and has_perm(u, "mod_compras"):
            add("compras", "Órdenes de compra", [
                {"title": r["folio"], "sub": f"{r['supplier'] or 'Sin proveedor'} · " + {"abierta": "Abierta", "llegada": "Llegó, por cargar", "parcial": "Recibida parcial",
                 "recibida": "Recibida", "cancelada": "Cancelada"}.get(r["status"], r["status"]), "link": f"#/compras/{r['id']}"}
                for r in c.execute("SELECT po.id, po.folio, po.status, s.name AS supplier FROM purchase_orders po "
                                   "LEFT JOIN suppliers s ON s.id=po.supplier_id WHERE po.folio LIKE ? OR po.contpaqi_ref LIKE ? "
                                   "OR s.name LIKE ? ORDER BY po.id DESC LIMIT ?", (like, like, like, lim))])
        if has_perm(u, "mod_solicitudes"):
            sql = ("SELECT r.id, r.folio, r.status, us.name AS requester FROM requests r JOIN users us ON us.id=r.requester_id "
                   "WHERE (r.folio LIKE ? OR r.reason LIKE ? OR us.name LIKE ?)")
            a = [like, like, like]
            if u["role"] not in ("admin", "almacen", "gerencia", "contabilidad", "compras"):  # mismo criterio que can_see_request
                if u["is_head"]:
                    sql += " AND (r.requester_id=? OR r.department_id=?)"
                    a += [u["id"], u["department_id"]]
                else:
                    sql += " AND r.requester_id=?"
                    a.append(u["id"])
            add("solicitudes", "Solicitudes", [
                {"title": r["folio"], "sub": f"{r['requester']} · {STATUS_LABEL.get(r['status'], r['status'])}", "link": f"#/solicitudes/{r['id']}"}
                for r in c.execute(sql + " ORDER BY r.id DESC LIMIT ?", (*a, lim))])
        if u["role"] in PO_VIEW_ROLES and has_perm(u, "mod_proveedores"):
            add("proveedores", "Proveedores", [
                {"title": r["name"], "sub": " · ".join(x for x in (r["legal_name"], r["rfc"] and "RFC " + r["rfc"]) if x) or (r["code"] or ""),
                 "link": f"#/compras/proveedores/{r['id']}"}
                for r in c.execute("SELECT id, code, name, legal_name, rfc FROM suppliers WHERE name LIKE ? OR legal_name LIKE ? OR rfc LIKE ? "
                                   "OR code LIKE ? ORDER BY CASE WHEN name LIKE ? THEN 0 ELSE 1 END, active DESC, name LIMIT ?",
                                   (like, like, like, like, q + "%", lim))])
        if has_perm(u, "mod_materiales") or has_perm(u, "mod_almacen"):
            add("ubicaciones", "Ubicaciones", [
                {"title": r["code"], "sub": f"Rack {r['rack']} · sección {r['section']} · caja {r['box']}", "link": f"#/ubicacion/{r['id']}"}
                for r in c.execute("SELECT id, code, rack, section, box FROM locations WHERE active=1 AND code LIKE ? "
                                   "ORDER BY rack, section, box LIMIT ?", (like, lim))])
        return jsonify({"groups": groups})

    # ------------------------------------------------------------ costos: por ubicación, historial y sin costo
    @app.get("/api/costs/by-location")
    @perm_required("ver_costos")
    def costs_by_location():
        c = conn()
        a = request.args
        where, args = ["l.active=1"], []
        for k in ("rack", "section", "box"):
            if a.get(k):
                where.append(f"l.{k}=?"); args.append(a[k])
        locs = rows(c.execute(
            "SELECT l.id, l.code, l.rack, l.section, l.box, COUNT(DISTINCT ms.material_id) AS materials, "
            "ROUND(COALESCE(SUM(ms.qty*m.avg_cost),0),2) AS value FROM locations l LEFT JOIN material_stock ms ON ms.location_id=l.id "
            "AND ms.qty>0 LEFT JOIN materials m ON m.id=ms.material_id WHERE " + " AND ".join(where) +
            " GROUP BY l.id ORDER BY l.rack, l.section, l.box", args))
        unloc = c.execute(
            "SELECT COUNT(*) AS materials, ROUND(COALESCE(SUM((m.stock - (SELECT COALESCE(SUM(qty),0) FROM material_stock WHERE material_id=m.id))"
            "*m.avg_cost),0),2) AS value FROM materials m WHERE m.active=1 AND m.stock > (SELECT COALESCE(SUM(qty),0) FROM material_stock "
            "WHERE material_id=m.id) + 1e-9").fetchone()
        racks = {}
        for l in locs:
            racks.setdefault(f"Rack {l['rack']}", 0)
            racks[f"Rack {l['rack']}"] += l["value"]
        return jsonify({"locations": locs, "by_rack": [{"label": k, "value": round(v, 2)} for k, v in racks.items()],
                        "unlocated": dict(unloc), "total": round(sum(l["value"] for l in locs) + (unloc["value"] or 0), 2)})

    @app.get("/api/costs/history")
    @perm_required("ver_costos")
    def costs_history():
        """Costo de cada entrada y el costo promedio que quedó después, por material."""
        a = request.args
        c = conn()
        if not a.get("material_id"):
            raise ApiError("Selecciona un material.")
        m = c.execute("SELECT id, code, description, unit, avg_cost, last_cost, stock FROM materials WHERE id=?", (a["material_id"],)).fetchone()
        if not m:
            raise ApiError("El material no existe.", 404)
        hist = rows(c.execute(
            "SELECT mv.created_at, mv.folio, mv.type, mv.qty, mv.unit_cost, mv.total_cost, mv.stock_before, mv.stock_after, mv.avg_after, "
            "s.name AS supplier, u.name AS user_name FROM movements mv LEFT JOIN suppliers s ON s.id=mv.supplier_id "
            "LEFT JOIN users u ON u.id=mv.user_id WHERE mv.material_id=? AND mv.type IN ('entrada','carga_inicial','ajuste_pos','devolucion') "
            "ORDER BY mv.created_at DESC, mv.id DESC LIMIT 500", (m["id"],)))
        return jsonify({"material": dict(m), "history": hist})

    @app.get("/api/costs/no-cost")
    @perm_required("ver_costos")
    def costs_no_cost():
        return jsonify(rows(conn().execute(
            "SELECT m.id, m.code, m.description, m.unit, m.stock, m.last_cost, c.name AS category FROM materials m "
            "LEFT JOIN categories c ON c.id=m.category_id WHERE m.active=1 AND COALESCE(m.avg_cost,0)<=0 "
            "AND (m.stock>0 OR ?='1') ORDER BY m.stock DESC, m.code", (request.args.get("all") or "0",))))

    # ------------------------------------------------------------ historial por empleado
    def employee_history(eid, a):
        c = conn()
        frm, to = a.get("from") or "0000-01-01", a.get("to") or "9999-12-31"
        see = has_perm(current_user(), "ver_costos")
        out = []
        types = set((a.get("type") or "").split(",")) - {""}
        def want(t):
            return not types or t in types
        if want("movimientos"):
            for r in query_movements({"staff_id": eid, "from": a.get("from"), "to": a.get("to")}, see, 5000):
                out.append({"date": r["created_at"], "kind": "movimiento", "type": r["type"], "folio": r["folio"],
                            "detail": f"{r['code']} · {r['description']}", "qty": r["qty"], "unit": r["unit"],
                            "project": r["project_code"], "location": r["location_code"], "value": r.get("total_cost"),
                            "link": f"#/catalogo/{r['material_id']}"})
        if want("solicitudes"):
            for r in c.execute("SELECT r.id, r.folio, r.created_at, r.status, p.code AS project, (SELECT COUNT(*) FROM request_lines WHERE "
                               "request_id=r.id) AS n FROM requests r LEFT JOIN projects p ON p.id=r.project_id WHERE r.staff_id=? "
                               "AND date(r.created_at) BETWEEN ? AND ?", (eid, frm, to)):
                out.append({"date": r["created_at"], "kind": "solicitud", "type": STATUS_LABEL.get(r["status"], r["status"]), "folio": r["folio"],
                            "detail": f"{r['n']} partida(s)", "project": r["project"], "link": f"#/solicitudes/{r['id']}"})
        if want("herramientas"):
            for r in c.execute("SELECT tl.*, t.code, t.name FROM tool_loans tl JOIN tools t ON t.id=tl.tool_id WHERE tl.staff_id=? "
                               "AND date(tl.loaned_at) BETWEEN ? AND ?", (eid, frm, to)):
                out.append({"date": r["loaned_at"], "kind": "herramienta", "type": "Resguardo" if r["loan_type"] == "resguardo" else "Préstamo",
                            "folio": r["folio"], "detail": f"{r['code']} · {r['name']}",
                            "status": {"abierto": "Sin devolver", "devuelto": "Devuelta " + (r["returned_at"] or "")[:10], "extraviado": "Extraviada"}[r["status"]],
                            "due": r["due_date"], "link": f"#/herramientas/{r['tool_id']}"})
        if want("gastos") and any(has_perm(current_user(), p_) for p_ in ("registrar_gastos", "autorizar_gastos", "admin_presupuestos")):
            for r in expense_rows("e.staff_id=? AND e.expense_date BETWEEN ? AND ?", (eid, frm[:10], to[:10])):
                out.append({"date": r["expense_date"], "kind": "gasto", "type": r["status_label"], "folio": r["folio"], "detail": r["description"],
                            "project": r["project_code"], "value": r["amount_mxn"] if see else None, "link": f"#/gastos/{r['id']}"})
        out.sort(key=lambda x: x["date"] or "", reverse=True)
        return out

    def can_see_employee(eid):
        u = current_user()
        if u["role"] in STOCK_ROLES or u["role"] in ("gerencia", "admin") or has_perm(u, "admin_empleados"):
            return True
        e = conn().execute("SELECT user_id, department_id FROM employees WHERE id=?", (eid,)).fetchone()
        return bool(e) and (e["user_id"] == u["id"] or (u["is_head"] and e["department_id"] == u["department_id"]))

    @app.get("/api/employees/<int:eid>/history")
    @login_required()
    def employee_history_get(eid):
        if not can_see_employee(eid):
            raise ApiError("No tienes acceso al historial de este empleado.", 403)
        e = conn().execute("SELECT e.*, d.name AS department FROM employees e LEFT JOIN departments d ON d.id=e.department_id WHERE e.id=?",
                           (eid,)).fetchone()
        if not e:
            raise ApiError("El empleado no existe.", 404)
        items = employee_history(eid, request.args)
        open_tools = rows(conn().execute("SELECT tl.id, tl.folio, tl.loaned_at, tl.due_date, tl.loan_type, t.id AS tool_id, t.code, t.name "
                                         "FROM tool_loans tl JOIN tools t ON t.id=tl.tool_id WHERE tl.staff_id=? AND tl.status='abierto'", (eid,)))
        return jsonify({"employee": dict(e), "items": items, "open_tools": open_tools})

    @app.get("/api/employees/<int:eid>/history.xlsx")
    @login_required()
    def employee_history_xlsx(eid):
        if not can_see_employee(eid):
            raise ApiError("No tienes acceso al historial de este empleado.", 403)
        e = conn().execute("SELECT name FROM employees WHERE id=?", (eid,)).fetchone()
        if not e:
            raise ApiError("El empleado no existe.", 404)
        K = {"movimiento": "Movimiento de almacén", "solicitud": "Solicitud", "herramienta": "Herramienta", "gasto": "Gasto"}
        data = [(x["date"], K[x["kind"]], MOV_LABEL.get(x["type"], x["type"]), x["folio"], x["detail"], x.get("qty"), x.get("unit"),
                 x.get("project"), x.get("location"), x.get("status") or "", x.get("value")) for x in employee_history(eid, request.args)]
        return xlsx_response(f"historial_{e['name'].replace(' ', '_')}.xlsx", [("Historial", [
            "Fecha", "Registro", "Tipo o estatus", "Folio", "Detalle", "Cantidad", "Unidad", "Proyecto", "Ubicación", "Situación", "Importe"], data, None)])

    @app.get("/api/me/profile")
    @login_required()
    def my_profile():
        u = current_user()
        c = conn()
        e = c.execute("SELECT e.*, d.name AS department FROM employees e LEFT JOIN departments d ON d.id=e.department_id WHERE e.user_id=?",
                      (u["id"],)).fetchone()
        perms = sorted(perms_of(u))
        out = {"employee": dict(e) if e else None, "permissions": [db.PERMISSIONS.get(p_, p_) for p_ in perms],
               "requests": rows(c.execute("SELECT r.id, r.folio, r.created_at, r.status, p.code AS project_code FROM requests r "
                                          "LEFT JOIN projects p ON p.id=r.project_id WHERE r.requester_id=? OR r.staff_id=? "
                                          "ORDER BY r.created_at DESC LIMIT 100", (u["id"], e["id"] if e else -1)))}
        for r in out["requests"]:
            r["status_label"] = STATUS_LABEL.get(r["status"], r["status"])
        if e:
            hist = employee_history(e["id"], {})
            out["withdrawals"] = [x for x in hist if x["kind"] == "movimiento" and x["type"] == "salida"][:100]
            out["returns"] = [x for x in hist if x["kind"] == "movimiento" and x["type"] == "devolucion"][:100]
            out["history"] = hist[:200]
            out["open_tools"] = rows(c.execute("SELECT tl.folio, tl.loaned_at, tl.due_date, tl.loan_type, t.id AS tool_id, t.code, t.name "
                                               "FROM tool_loans tl JOIN tools t ON t.id=tl.tool_id WHERE tl.staff_id=? AND tl.status='abierto'",
                                               (e["id"],)))
        return jsonify(out)

    # ------------------------------------------------------------ QR de racks, secciones y cajas
    @app.get("/l/<int:lid>")
    def qr_location(lid):
        from flask import redirect
        return redirect(f"/#/ubicacion/{lid}")

    @app.get("/api/locations/<int:lid>/contents")
    @login_required()
    def location_contents(lid):
        c = conn()
        l = c.execute("SELECT * FROM locations WHERE id=?", (lid,)).fetchone()
        if not l:
            raise ApiError("La ubicación no existe.", 404)
        see = has_perm(current_user(), "ver_costos")
        items = rows(c.execute("SELECT m.id, m.code, m.description, m.unit, ms.qty" + (", ROUND(ms.qty*m.avg_cost,2) AS value" if see else "") +
                               " FROM material_stock ms JOIN materials m ON m.id=ms.material_id WHERE ms.location_id=? AND ms.qty>0 "
                               "ORDER BY m.code", (lid,)))
        tools = rows(c.execute("SELECT id, code, name, status FROM tools WHERE location_id=? AND active=1 ORDER BY code", (lid,)))
        return jsonify({"location": dict(l), "items": items, "tools": tools})

    @app.get("/api/labels/locations")
    @login_required()
    def labels_locations():
        """Etiquetas QR por caja, por sección o por rack completo."""
        from html import escape
        a = request.args
        c = conn()
        level = a.get("level") or "caja"
        where, args = ["active=1"], []
        for k in ("rack", "section"):
            if a.get(k):
                where.append(f"{k}=?"); args.append(a[k])
        if a.get("ids"):
            ids = [int(x) for x in a["ids"].split(",") if x.strip().isdigit()][:500]
            where.append(f"id IN ({','.join('?' * len(ids))})"); args += ids
        locs = c.execute(f"SELECT * FROM locations WHERE {' AND '.join(where)} ORDER BY rack, section, box", args).fetchall()
        if not locs:
            raise ApiError("No hay ubicaciones con ese filtro.")
        base = base_url()
        cards, seen = [], set()
        for l in locs:
            if level == "rack":
                key, title, sub, target = f"R{l['rack']}", f"RACK {l['rack']}", "Todas sus secciones y cajas", f"{base}/#/catalogo?rack={l['rack']}"
            elif level == "seccion":
                key, title, sub = f"R{l['rack']}-{l['section']}", f"R{l['rack']}-{l['section']}", f"Rack {l['rack']} · Sección {l['section']}"
                target = f"{base}/#/catalogo?rack={l['rack']}&section={l['section']}"
            else:
                key, title, sub, target = l["code"], l["code"], f"Rack {l['rack']} · Sección {l['section']} · Caja {l['box']}", f"{base}/l/{l['id']}"
            if key in seen:
                continue
            seen.add(key)
            svg = qr_svg(target, 4).decode("utf-8")
            svg = svg[svg.index("<svg"):]
            cards.append(f'<div class="lb"><img src="/static/logo-marca.png" alt="Solmei" class="lg"><div class="qr">{svg}</div>'
                         f'<div class="tx"><b style="font-size:16pt">{escape(title)}</b><div class="nm">{escape(sub)}</div></div></div>')
        return app.response_class(label_page("Etiquetas de ubicaciones", cards, base), mimetype="text/html")

    # ------------------------------------------------------------ reporte de herramientas
    @app.get("/api/reports/tools")
    @login_required()
    def report_tools():
        u = current_user()
        if not (u["role"] in STOCK_ROLES or u["role"] in REPORT_ROLES or has_perm(u, "admin_herramientas")):
            raise ApiError("Sin permiso.", 403)
        c = conn()
        today_ = date.today().isoformat()
        return jsonify({
            "by_status": [{"label": db.TOOL_STATUS.get(r["status"], r["status"]), "value": r["n"]} for r in
                          c.execute("SELECT status, COUNT(*) AS n FROM tools WHERE active=1 GROUP BY status ORDER BY n DESC")],
            "open": rows(c.execute("SELECT tl.folio, tl.loaned_at, tl.due_date, tl.loan_type, t.id AS tool_id, t.code, t.name, e.name AS employee, "
                                   "d.name AS department, (tl.due_date IS NOT NULL AND tl.due_date<?) AS overdue FROM tool_loans tl "
                                   "JOIN tools t ON t.id=tl.tool_id JOIN employees e ON e.id=tl.staff_id LEFT JOIN departments d ON d.id=tl.department_id "
                                   "WHERE tl.status='abierto' ORDER BY overdue DESC, tl.due_date", (today_,))),
            "by_employee": rows(c.execute("SELECT e.name AS label, COUNT(*) AS value FROM tool_loans tl JOIN employees e ON e.id=tl.staff_id "
                                          "GROUP BY e.id ORDER BY value DESC LIMIT 10")),
        })

    @app.get("/api/reports/indicators")
    @login_required(REPORT_ROLES)
    def indicators():
        u = current_user()
        frm = request.args.get("from") or (date.today() - timedelta(days=90)).isoformat()
        to = request.args.get("to") or date.today().isoformat()
        c = conn()
        days = int(setting("dias_sin_movimiento", "90"))
        see = has_perm(u, "ver_costos")
        top = rows(c.execute(
            "SELECT m.code, m.description, m.unit, SUM(mv.qty) AS qty, ROUND(SUM(mv.total_cost),2) AS value FROM movements mv "
            "JOIN materials m ON m.id=mv.material_id WHERE mv.type='salida' AND date(mv.created_at) BETWEEN ? AND ? "
            "GROUP BY m.id ORDER BY " + ("value" if see else "qty") + " DESC LIMIT 10", (frm, to)))
        idle = rows(c.execute(
            "SELECT m.code, m.description, m.unit, m.stock, ROUND(m.stock*m.avg_cost,2) AS value, "
            "(SELECT MAX(created_at) FROM movements WHERE material_id=m.id AND type IN ('salida','entrada')) AS last_move "
            "FROM materials m WHERE m.active=1 AND m.stock>0 AND NOT EXISTS (SELECT 1 FROM movements WHERE material_id=m.id "
            "AND type='salida' AND date(created_at)>=date('now','localtime',?)) ORDER BY value DESC",
            (f"-{days} days",)))
        inv_value = c.execute("SELECT COALESCE(SUM(stock*avg_cost),0) FROM materials WHERE active=1").fetchone()[0]
        out_12m = c.execute("SELECT COALESCE(SUM(total_cost),0) FROM movements WHERE type='salida' "
                            "AND date(created_at)>=date('now','localtime','-12 months')").fetchone()[0]
        purchases = rows(c.execute(
            "SELECT substr(p.created_at,1,7) AS label, COUNT(DISTINCT p.id) AS orders, SUM(p.urgent) AS urgent_lines, "
            "ROUND(SUM(l.qty*l.unit_price),2) AS value FROM purchase_orders p JOIN po_lines l ON l.po_id=p.id "
            "WHERE p.status<>'cancelada' AND date(p.created_at) BETWEEN ? AND ? GROUP BY label ORDER BY label", (frm, to)))
        diffs = rows(c.execute("SELECT folio, applied_at, diff_pct FROM counts WHERE status='aplicado' ORDER BY applied_at DESC LIMIT 12"))
        res = {
            "from": frm, "to": to,
            "metrics": metrics(),
            "summary": dict(c.execute("SELECT COUNT(*) AS materials, SUM(CASE WHEN stock>0 THEN 1 ELSE 0 END) AS available, "
                                      "SUM(CASE WHEN stock<=0 THEN 1 ELSE 0 END) AS out_of_stock, "
                                      "SUM(CASE WHEN min_stock>0 AND stock<=min_stock AND stock>0 THEN 1 ELSE 0 END) AS at_min "
                                      "FROM materials WHERE active=1").fetchone()),
            "top_consumed": top,
            "idle": idle,
            "idle_days": days,
            "by_department": consumption("department", frm, to),
            "by_project": consumption("project", frm, to),
            "purchases": purchases,
            "count_diffs": diffs,
            "out_of_stock": rows(c.execute("SELECT code, description, unit, min_stock FROM materials WHERE active=1 AND stock<=0")),
        }
        if see:
            res["inventory_value"] = round(inv_value, 2)
            res["rotation"] = round(out_12m / inv_value, 2) if inv_value else None
        else:
            for k in ("by_department", "by_project"):
                for r in res[k]:
                    r.pop("value")
            for r in res["idle"]:
                r.pop("value")
            for r in res["top_consumed"]:
                r.pop("value")
            res["purchases"] = [{"label": p["label"], "orders": p["orders"]} for p in purchases]
        return jsonify(res)

    # ------------------------------------------------------------ notificaciones y actividad
    @app.get("/api/notifications")
    @login_required()
    def notifications():
        u = current_user()
        items = rows(conn().execute("SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC, id DESC LIMIT 50", (u["id"],)))
        unread = conn().execute("SELECT COUNT(*) FROM notifications WHERE user_id=? AND read=0", (u["id"],)).fetchone()[0]
        return jsonify({"items": items, "unread": unread})

    @app.post("/api/notifications/read")
    @login_required()
    def notifications_read():
        ids = body().get("ids")
        u = current_user()
        if ids:
            conn().execute(f"UPDATE notifications SET read=1 WHERE user_id=? AND id IN ({','.join('?' * len(ids))})",
                           (u["id"], *ids))
        else:
            conn().execute("UPDATE notifications SET read=1 WHERE user_id=?", (u["id"],))
        conn().commit()
        return jsonify({"ok": True})

    @app.get("/api/activity")
    @login_required({"admin", "gerencia"})
    def activity():
        sql = ("SELECT a.*, u.name AS user_name FROM activity a LEFT JOIN users u ON u.id=a.user_id WHERE 1=1")
        a = []
        if request.args.get("user_id"):
            sql += " AND a.user_id=?"
            a.append(request.args["user_id"])
        if request.args.get("entity"):
            sql += " AND a.entity=?"
            a.append(request.args["entity"])
        sql += " ORDER BY a.created_at DESC, a.id DESC LIMIT 500"
        return jsonify(rows(conn().execute(sql, a)))

    # ------------------------------------------------------------ administración
    @app.get("/api/users")
    @login_required({"admin"})
    def users_list():
        return jsonify(rows(conn().execute(
            "SELECT u.id, u.username, u.name, u.email, u.role, u.department_id, d.name AS department, u.is_head, u.active, "
            "u.must_change FROM users u LEFT JOIN departments d ON d.id=u.department_id ORDER BY u.role, u.name")))

    @app.post("/api/users")
    @app.put("/api/users/<int:uid>")
    @login_required({"admin"})
    def user_save(uid=None):
        d = body()
        c = conn()
        username = (d.get("username") or "").strip().lower()
        if not username or not (d.get("name") or "").strip():
            raise ApiError("Usuario y nombre son obligatorios.")
        if d.get("role") not in ROLES:
            raise ApiError("Selecciona un perfil válido.")
        if c.execute("SELECT 1 FROM users WHERE username=? AND id<>?", (username, uid or 0)).fetchone():
            raise ApiError("Ese nombre de usuario ya existe.", 409)
        vals = (username, d["name"].strip(), d.get("email"), d["role"], d.get("department_id") or None,
                1 if d.get("is_head") else 0, 0 if d.get("active") is False else 1)
        if uid:
            if uid == current_user()["id"] and (d["role"] != "admin" or d.get("active") is False):
                raise ApiError("No puedes quitarte el perfil de administrador ni desactivarte.")
            c.execute("UPDATE users SET username=?, name=?, email=?, role=?, department_id=?, is_head=?, active=? WHERE id=?",
                      (*vals, uid))
        else:
            pw = d.get("password") or ""
            if len(pw) < 8:
                raise ApiError("La contraseña inicial debe tener al menos 8 caracteres.")
            c.execute("INSERT INTO users(username, name, email, role, department_id, is_head, active, password_hash, must_change) "
                      "VALUES (?,?,?,?,?,?,?,?,1)", (*vals, generate_password_hash(pw)))
            uid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        if d.get("password") and uid and request.method == "PUT":
            if len(d["password"]) < 8:
                raise ApiError("La contraseña debe tener al menos 8 caracteres.")
            c.execute("UPDATE users SET password_hash=?, must_change=1 WHERE id=?", (generate_password_hash(d["password"]), uid))
        log("guardar_usuario", "usuario", uid, f"{username} · {d['role']}")
        c.commit()
        return jsonify({"ok": True, "id": uid})

    SIMPLE = {"departments": ("name",), "projects": ("code", "name"), "categories": ("name",)}

    @app.post("/api/catalog/<kind>")
    @app.put("/api/catalog/<kind>/<int:item_id>")
    @login_required({"admin"})
    def simple_save(kind, item_id=None):
        if kind not in SIMPLE:
            raise ApiError("Catálogo no válido.", 404)
        d = body()
        fields = SIMPLE[kind]
        vals = [(d.get(f) or "").strip() for f in fields]
        if not all(vals):
            raise ApiError("Completa todos los campos.")
        c = conn()
        extra = ""
        args = list(vals)
        if kind != "categories" and "active" in d:
            extra = ", active=?"
            args.append(1 if d["active"] else 0)
        try:
            if item_id:
                c.execute(f"UPDATE {kind} SET {', '.join(f + '=?' for f in fields)}{extra} WHERE id=?", (*args, item_id))
            else:
                c.execute(f"INSERT INTO {kind}({', '.join(fields)}) VALUES ({','.join('?' * len(fields))})", vals)
        except Exception:
            raise ApiError("Ya existe un registro con ese nombre o clave.", 409)
        log(f"guardar_{kind}", kind, item_id, " · ".join(vals))
        c.commit()
        return jsonify({"ok": True})

    @app.get("/api/settings")
    @login_required({"admin", "gerencia"})
    def settings_get():
        out = {r["key"]: r["value"] for r in conn().execute("SELECT * FROM settings")}
        out["smtp_password_set"] = bool(out.pop("smtp_password", ""))  # la contraseña nunca sale del servidor
        return jsonify(out)

    @app.put("/api/settings")
    @login_required({"admin"})
    def settings_put():
        c = conn()
        for k, v in body().items():
            if k not in db.DEFAULT_SETTINGS:
                continue
            if k == "smtp_password" and not v:
                continue  # vacío = conservar la contraseña guardada
            if k not in ("empresa", "url_base") and not k.startswith("smtp_") and v not in ("", None):
                num(v, k, allow_zero=True)
            if k == "smtp_port" and v not in ("", None):
                num(v, "Puerto del correo")
            c.execute("UPDATE settings SET value=? WHERE key=?", ("" if v is None else str(v), k))
        log("configuracion", "settings")
        c.commit()
        return settings_get()

    @app.post("/api/settings/test-mail")
    @login_required({"admin"})
    def settings_test_mail():
        u = current_user()
        if not u["email"]:
            raise ApiError("Tu usuario no tiene correo. Agrégalo en Usuarios y vuelve a probar.")
        err = _send_mail(conn(), [u["id"]], "Prueba de correo", "Si recibiste este mensaje, los avisos por correo ya funcionan.",
                         wait=True)
        if err:
            raise ApiError(f"No se pudo enviar: {err}")
        return jsonify({"ok": True, "to": u["email"]})

    # ------------------------------------------------------------ departamentos (todos, para administrarlos)
    @app.get("/api/catalog/departments")
    @login_required({"admin"})
    def departments_all():
        return jsonify(rows(conn().execute(
            "SELECT d.*, (SELECT COUNT(*) FROM employees e WHERE e.department_id=d.id AND e.active=1) AS employees, "
            "(d.name IN (%s)) AS official FROM departments d ORDER BY d.active DESC, d.name"
            % ",".join("?" * len(db.OFFICIAL_DEPARTMENTS)), db.OFFICIAL_DEPARTMENTS)))

    # ------------------------------------------------------------ empleados
    EMP_COLS = ["NOMBRE", "DEPARTAMENTO", "PUESTO", "ACTIVO", "USUARIO", "OBSERVACIONES"]

    def employee_rows(where="1=1", args=()):
        return rows(conn().execute(
            "SELECT e.*, d.name AS department, u.username FROM employees e "
            "LEFT JOIN departments d ON d.id=e.department_id LEFT JOIN users u ON u.id=e.user_id "
            f"WHERE {where} ORDER BY e.active DESC, e.name", args))

    @app.get("/api/employees")
    @login_required()
    def employees_list():
        a = request.args
        where, args = ["1=1"], []
        if a.get("active") in ("0", "1"):
            where.append("e.active=?"); args.append(int(a["active"]))
        if a.get("department_id"):
            where.append("e.department_id=?"); args.append(a["department_id"])
        if a.get("q"):
            where.append("(e.name LIKE ? OR e.code LIKE ? OR e.position LIKE ?)"); args += [f"%{a['q']}%"] * 3
        return jsonify(employee_rows(" AND ".join(where), args))

    def employee_values(d, emp_id=None):
        c = conn()
        name = " ".join((d.get("name") or "").split())
        if not name:
            raise ApiError("Nombre completo: es obligatorio.")
        dept = c.execute("SELECT * FROM departments WHERE id=?", (d.get("department_id") or 0,)).fetchone()
        if not dept:
            raise ApiError("Departamento: selecciona uno de la lista.")
        old = c.execute("SELECT department_id FROM employees WHERE id=?", (emp_id or 0,)).fetchone()
        if not dept["active"] and not (old and old["department_id"] == dept["id"]):
            raise ApiError(f"Departamento: {dept['name']} está inactivo. Elige uno vigente o actívalo en Catálogos.")
        if c.execute("SELECT 1 FROM employees WHERE LOWER(name)=LOWER(?) AND id<>?", (name, emp_id or 0)).fetchone():
            raise ApiError(f"Ya existe un empleado llamado {name}.", 409)
        user_id = d.get("user_id") or None
        if user_id:
            if not c.execute("SELECT 1 FROM users WHERE id=?", (user_id,)).fetchone():
                raise ApiError("Usuario asociado: no existe.")
            other = c.execute("SELECT name FROM employees WHERE user_id=? AND id<>?", (user_id, emp_id or 0)).fetchone()
            if other:
                raise ApiError(f"Ese usuario ya está asociado a {other['name']}.", 409)
        return (name, dept["id"], (d.get("position") or "").strip() or None, user_id,
                0 if d.get("active") is False else 1, (d.get("notes") or "").strip() or None)

    @app.post("/api/employees")
    @app.put("/api/employees/<int:emp_id>")
    @perm_required("admin_empleados")
    def employee_save(emp_id=None):
        c = conn()
        vals = employee_values(body(), emp_id)
        if emp_id:
            if not c.execute("SELECT 1 FROM employees WHERE id=?", (emp_id,)).fetchone():
                raise ApiError("El empleado no existe.", 404)
            c.execute("UPDATE employees SET name=?, department_id=?, position=?, user_id=?, active=?, notes=?, "
                      "updated_at=datetime('now','localtime') WHERE id=?", (*vals, emp_id))
        else:
            code = db.next_folio(c, "EMP")
            c.execute("INSERT INTO employees(code, name, department_id, position, user_id, active, notes) "
                      "VALUES (?,?,?,?,?,?,?)", (code, *vals))
            emp_id = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        log("guardar_empleado", "empleado", emp_id, vals[0])
        c.commit()
        return jsonify(employee_rows("e.id=?", (emp_id,))[0])

    @app.get("/api/employees/template")
    @perm_required("admin_empleados")
    def employees_template():
        return xlsx_response("plantilla_empleados.xlsx",
                             [("Empleados", EMP_COLS, [], None),
                              ("Instrucciones", ["CAMPO", "CÓMO LLENARLO"],
                               [("NOMBRE", "Obligatorio. Nombre completo, sin repetir."),
                                ("DEPARTAMENTO", "Obligatorio. Uno de estos: " + ", ".join(
                                    r["name"] for r in conn().execute(
                                        "SELECT name FROM departments WHERE active=1 ORDER BY name"))),
                                ("PUESTO", "Opcional."),
                                ("ACTIVO", "Sí o No. Si se deja vacío se toma como Sí."),
                                ("USUARIO", "Opcional. Usuario de la app que corresponde a este empleado."),
                                ("OBSERVACIONES", "Opcional.")], None)])

    def _yes(v):
        t = str(v if v is not None else "").strip().lower()
        if t in ("", "si", "sí", "s", "1", "true", "activo", "x"):
            return True
        if t in ("no", "n", "0", "false", "inactivo"):
            return False
        return None

    @app.post("/api/employees/import")
    @perm_required("admin_empleados")
    def employees_import():
        """Sin confirm=1 solo devuelve la vista previa; con confirm=1 guarda los registros válidos."""
        f = request.files.get("file")
        if not f:
            raise ApiError("Selecciona el archivo de Excel.")
        headers, data = read_table(f)
        missing = [h for h in ("NOMBRE", "DEPARTAMENTO") if h not in headers]
        if missing:
            raise ApiError(f"Faltan columnas: {', '.join(missing)}. Descarga la plantilla para ver el formato.")
        c = conn()
        depts = {r["name"].lower(): r for r in c.execute("SELECT * FROM departments WHERE active=1")}
        existing = {r["name"].lower() for r in c.execute("SELECT name FROM employees")}
        users = {r["username"]: r["id"] for r in c.execute("SELECT id, username FROM users")}
        linked = {r["user_id"] for r in c.execute("SELECT user_id FROM employees WHERE user_id IS NOT NULL")}
        seen, out = set(), []
        for i, r in enumerate(data, start=2):
            name = " ".join(str(r.get("NOMBRE") or "").split())
            dname = str(r.get("DEPARTAMENTO") or "").strip()
            item = {"row": i, "name": name, "department": dname, "position": str(r.get("PUESTO") or "").strip(),
                    "username": str(r.get("USUARIO") or "").strip().lower(), "notes": str(r.get("OBSERVACIONES") or "").strip(),
                    "status": "valido", "errors": [], "pending": []}
            active = _yes(r.get("ACTIVO"))
            item["active"] = active is not False
            if not name:
                item["errors"].append("Falta el nombre")
            if not dname:
                item["errors"].append("Falta el departamento")
            elif dname.lower() not in depts:
                item["errors"].append(f"Departamento «{dname}» no existe o está inactivo")
            if active is None:
                item["errors"].append("ACTIVO debe ser Sí o No")
            if item["username"]:
                uid = users.get(item["username"])
                if not uid:
                    item["errors"].append(f"El usuario «{item['username']}» no existe")
                elif uid in linked:
                    item["errors"].append(f"El usuario «{item['username']}» ya está asociado a otro empleado")
                else:
                    item["user_id"] = uid
            if not item["position"]:
                item["pending"].append("Puesto")
            if name and (name.lower() in existing or name.lower() in seen):
                item["status"] = "duplicado"
            elif item["errors"]:
                item["status"] = "error"
            if name:
                seen.add(name.lower())
            out.append(item)
        summary = {"found": len(out), "valid": sum(x["status"] == "valido" for x in out),
                   "duplicates": sum(x["status"] == "duplicado" for x in out),
                   "errors": sum(x["status"] == "error" for x in out),
                   "pending_fields": sum(bool(x["pending"]) for x in out)}
        if request.args.get("confirm") != "1":
            return jsonify({"summary": summary, "rows": out})
        created = 0
        try:
            for x in out:
                if x["status"] != "valido":
                    continue
                c.execute("INSERT INTO employees(code, name, department_id, position, user_id, active, notes) "
                          "VALUES (?,?,?,?,?,?,?)", (db.next_folio(c, "EMP"), x["name"], depts[x["department"].lower()]["id"],
                                                     x["position"] or None, x.get("user_id"), 1 if x["active"] else 0,
                                                     x["notes"] or None))
                created += 1
            log("importar_empleados", "empleado", None, f"Nuevos {created}, duplicados {summary['duplicates']}, "
                                                          f"con error {summary['errors']}")
            c.commit()
        except Exception:
            c.rollback()
            raise
        return jsonify({"summary": summary, "created": created})

    @app.get("/api/employees/export")
    @perm_required("admin_empleados", "exportar")
    def employees_export():
        data = [(e["code"], e["name"], e["department"], e["position"], "Sí" if e["active"] else "No",
                 e["username"], e["notes"]) for e in employee_rows()]
        return xlsx_response("empleados.xlsx", [("Empleados", ["ID", "NOMBRE", "DEPARTAMENTO", "PUESTO", "ACTIVO",
                                                               "USUARIO", "OBSERVACIONES"], data, None)])

    # ------------------------------------------------------------ ubicaciones físicas
    def location_rows(where="1=1", args=()):
        c = conn()
        has_stock = c.execute("SELECT 1 FROM sqlite_master WHERE name='material_stock'").fetchone()
        stock = ("(SELECT COUNT(*) FROM material_stock ms WHERE ms.location_id=l.id AND ms.qty>0) AS materials, "
                 "(SELECT COALESCE(SUM(ms.qty),0) FROM material_stock ms WHERE ms.location_id=l.id) AS units"
                 if has_stock else "0 AS materials, 0 AS units")
        return rows(c.execute(f"SELECT l.*, {stock} FROM locations l WHERE {where} "
                              "ORDER BY l.rack, l.section, l.box", args))

    @app.get("/api/locations")
    @perm_required("ver_ubicaciones")
    def locations_list():
        a = request.args
        where, args = ["1=1"], []
        for k in ("rack", "section", "box"):
            if a.get(k):
                where.append(f"l.{k}=?"); args.append(a[k].upper() if k == "section" else int(a[k]))
        if a.get("active") in ("0", "1"):
            where.append("l.active=?"); args.append(int(a["active"]))
        return jsonify(location_rows(" AND ".join(where), args))

    def parse_location_parts(d):
        try:
            rack, box = int(d.get("rack")), int(d.get("box"))
        except (TypeError, ValueError):
            raise ApiError("Rack y caja deben ser números enteros.")
        section = str(d.get("section") or "").strip().upper()
        if rack <= 0 or box <= 0:
            raise ApiError("Rack y caja deben ser mayores que cero.")
        if not section.isalpha() or len(section) > 3:
            raise ApiError("Sección: usa letras (A, B, C…).")
        return rack, section, box

    @app.post("/api/locations")
    @login_required({"admin"})
    def location_create():
        """Agrega una ubicación o un bloque: rack + secciones (A,B,C) + número de cajas por sección."""
        d = body()
        c = conn()
        if d.get("sections") is not None:
            sections = [x.strip().upper() for x in str(d["sections"]).replace(";", ",").split(",") if x.strip()]
            try:
                boxes = int(d.get("boxes") or 0)
            except (TypeError, ValueError):
                boxes = 0
            if not sections or boxes <= 0:
                raise ApiError("Indica las secciones (A, B, C…) y cuántas cajas lleva cada una.")
            combos = [(d.get("rack"), s_, b) for s_ in sections for b in range(1, boxes + 1)]
        else:
            combos = [(d.get("rack"), d.get("section"), d.get("box"))]
        created = []
        for rack, section, box in combos:
            rack, section, box = parse_location_parts({"rack": rack, "section": section, "box": box})
            code = db.location_code(rack, section, box)
            if c.execute("SELECT 1 FROM locations WHERE code=?", (code,)).fetchone():
                continue
            c.execute("INSERT INTO locations(rack, section, box, code, notes) VALUES (?,?,?,?,?)",
                      (rack, section, box, code, (d.get("notes") or "").strip() or None))
            created.append(code)
        if not created:
            raise ApiError("Esas ubicaciones ya existen.", 409)
        log("agregar_ubicaciones", "ubicacion", None, ", ".join(created[:50]))
        c.commit()
        return jsonify({"created": created})

    def location_in_use(loc_id):
        c = conn()
        for t, col in (("material_stock", "location_id"), ("movements", "location_id")):
            if c.execute("SELECT 1 FROM sqlite_master WHERE name=?", (t,)).fetchone() and \
                    col in db.column_names(c, t) and \
                    c.execute(f"SELECT 1 FROM {t} WHERE {col}=? LIMIT 1", (loc_id,)).fetchone():
                return True
        return False

    @app.put("/api/locations/<int:loc_id>")
    @login_required({"admin"})
    def location_update(loc_id):
        d = body()
        c = conn()
        loc = c.execute("SELECT * FROM locations WHERE id=?", (loc_id,)).fetchone()
        if not loc:
            raise ApiError("La ubicación no existe.", 404)
        rack, section, box = loc["rack"], loc["section"], loc["box"]
        if any(k in d for k in ("rack", "section", "box")):
            rack, section, box = parse_location_parts({k: d.get(k, loc[k]) for k in ("rack", "section", "box")})
            if (rack, section, box) != (loc["rack"], loc["section"], loc["box"]):
                if location_in_use(loc_id):
                    raise ApiError("No se puede renombrar: la ubicación tiene existencias o movimientos. "
                                   "Crea una nueva y transfiere el material.")
                if c.execute("SELECT 1 FROM locations WHERE code=? AND id<>?",
                             (db.location_code(rack, section, box), loc_id)).fetchone():
                    raise ApiError("Ya existe una ubicación con ese código.", 409)
        active = loc["active"] if "active" not in d else (1 if d["active"] else 0)
        if loc["active"] and not active:
            st = location_rows("l.id=?", (loc_id,))[0]
            if st["units"]:
                raise ApiError(f"{loc['code']} todavía tiene {st['units']:g} unidades. Transfiérelas antes de deshabilitarla.")
        c.execute("UPDATE locations SET pending_validation=NULL WHERE id=?", (loc_id,))  # editarla la da por revisada
        c.execute("UPDATE locations SET rack=?, section=?, box=?, code=?, active=?, notes=? WHERE id=?",
                  (rack, section, box, db.location_code(rack, section, box), active,
                   (d.get("notes", loc["notes"]) or "").strip() or None, loc_id))
        log("editar_ubicacion", "ubicacion", loc_id, db.location_code(rack, section, box))
        c.commit()
        return jsonify(location_rows("l.id=?", (loc_id,))[0])

    # ------------------------------------------------------------ catálogos configurables
    @app.get("/api/catalog-items")
    @login_required()
    def catalog_items():
        kind = request.args.get("kind")
        if kind and kind not in db.CATALOG_KINDS:
            raise ApiError("Catálogo no válido.", 404)
        sql, args = "SELECT * FROM catalog_items", []
        if kind:
            sql += " WHERE kind=?"; args.append(kind)
        return jsonify(rows(conn().execute(sql + " ORDER BY kind, sort, name", args)))

    @app.post("/api/catalog-items")
    @app.put("/api/catalog-items/<int:item_id>")
    @login_required({"admin"})
    def catalog_item_save(item_id=None):
        d = body()
        c = conn()
        name = " ".join((d.get("name") or "").split())
        if item_id:
            it = c.execute("SELECT * FROM catalog_items WHERE id=?", (item_id,)).fetchone()
            if not it:
                raise ApiError("El registro no existe.", 404)
            kind = it["kind"]
        else:
            kind = d.get("kind")
            if kind not in db.CATALOG_KINDS:
                raise ApiError("Catálogo no válido.")
        if not name:
            raise ApiError("Escribe el nombre.")
        if kind == "unidades":
            name = name.upper()
        extra = d.get("extra")
        if kind == "categorias_presupuestales" and extra not in (None, "costo", "margen", "contingencia"):
            raise ApiError("Tipo de concepto: costo, margen o contingencia.")
        if c.execute("SELECT 1 FROM catalog_items WHERE kind=? AND LOWER(name)=LOWER(?) AND id<>?",
                     (kind, name, item_id or 0)).fetchone():
            raise ApiError("Ya existe esa opción.", 409)
        if item_id:
            c.execute("UPDATE catalog_items SET name=?, extra=COALESCE(?, extra), active=? WHERE id=?",
                      (name, extra, 0 if d.get("active") is False else 1, item_id))
        else:
            sort = c.execute("SELECT COALESCE(MAX(sort),0)+1 FROM catalog_items WHERE kind=?", (kind,)).fetchone()[0]
            c.execute("INSERT INTO catalog_items(kind, name, extra, sort) VALUES (?,?,?,?)", (kind, name, extra, sort))
        log("guardar_catalogo", kind, item_id, name)
        c.commit()
        return jsonify({"ok": True})

    # ------------------------------------------------------------ permisos por rol
    @app.get("/api/permissions")
    @login_required({"admin"})
    def permissions_get():
        m = {}
        for r in conn().execute("SELECT * FROM role_permissions"):
            m.setdefault(r["role"], {})[r["perm"]] = bool(r["allowed"])
        for p in db.PERMISSIONS:
            m.setdefault("admin", {})[p] = True
        return jsonify({"permissions": list(db.PERMISSIONS.items()), "roles": [{"id": r, "label": ROLE_LABEL[r]} for r in ROLES],
                        "matrix": m})

    @app.put("/api/permissions")
    @login_required({"admin"})
    def permissions_put():
        c = conn()
        changed = []
        for role, perms in (body() or {}).items():
            if role not in ROLES or role == "admin" or not isinstance(perms, dict):
                continue
            for p, allowed in perms.items():
                if p not in db.PERMISSIONS:
                    continue
                c.execute("INSERT INTO role_permissions(role, perm, allowed) VALUES (?,?,?) "
                          "ON CONFLICT(role, perm) DO UPDATE SET allowed=excluded.allowed",
                          (role, p, 1 if allowed else 0))
                changed.append(f"{role}:{p}={'sí' if allowed else 'no'}")
        log("permisos", "rol", None, "; ".join(changed)[:900])
        c.commit()
        return permissions_get()

    # ------------------------------------------------------------ accesos por usuario
    @app.get("/api/users/<int:uid>/permissions")
    @login_required({"admin"})
    def user_permissions_get(uid):
        c = conn()
        u = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if not u:
            raise ApiError("El usuario no existe.", 404)
        role = {r["perm"] for r in c.execute("SELECT perm FROM role_permissions WHERE role=? AND allowed=1", (u["role"],))} \
            if u["role"] != "admin" else set(db.PERMISSIONS)
        over = {r["perm"]: bool(r["allowed"]) for r in c.execute("SELECT perm, allowed FROM user_permissions WHERE user_id=?", (uid,))}
        return jsonify({"user": {"id": u["id"], "name": u["name"], "username": u["username"], "role": u["role"], "role_label": ROLE_LABEL[u["role"]],
                                 "is_head": u["is_head"]},
                        "modules": list(db.MODULES.items()),
                        "permissions": [(k, v) for k, v in db.PERMISSIONS.items() if k not in db.MODULE_PERMS],
                        "role_perms": sorted(role), "overrides": over,
                        "effective": sorted(role if u["role"] == "admin" else
                                            (role | {k for k, v in over.items() if v}) - {k for k, v in over.items() if not v})})

    @app.put("/api/users/<int:uid>/permissions")
    @login_required({"admin"})
    def user_permissions_put(uid):
        """Recibe los permisos marcados para el usuario. Solo se guarda lo que difiere de su perfil,
        así un cambio posterior al perfil le sigue aplicando en lo demás."""
        c = conn()
        u = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if not u:
            raise ApiError("El usuario no existe.", 404)
        if u["role"] == "admin":
            raise ApiError("El administrador siempre tiene todos los accesos.", 409)
        d = body()
        if d.get("reset"):
            c.execute("DELETE FROM user_permissions WHERE user_id=?", (uid,))
            log("accesos_usuario", "usuario", uid, "Restablecido al perfil")
            c.commit()
            return user_permissions_get(uid)
        wanted = d.get("perms")
        if not isinstance(wanted, dict):
            raise ApiError("Faltan los permisos.")
        role = {r["perm"] for r in c.execute("SELECT perm FROM role_permissions WHERE role=? AND allowed=1", (u["role"],))}
        changes = []
        for p_, on in wanted.items():
            if p_ not in db.PERMISSIONS:
                continue
            on = bool(on)
            if on == (p_ in role):
                c.execute("DELETE FROM user_permissions WHERE user_id=? AND perm=?", (uid, p_))
            else:
                c.execute("INSERT INTO user_permissions(user_id, perm, allowed, updated_at) VALUES (?,?,?,?) ON CONFLICT(user_id, perm) "
                          "DO UPDATE SET allowed=excluded.allowed, updated_at=excluded.updated_at", (uid, p_, 1 if on else 0, now_ts()))
                changes.append(f"{p_}={'sí' if on else 'no'}")
        log("accesos_usuario", "usuario", uid, "; ".join(changes)[:900] or "Igual que su perfil")
        c.commit()
        return user_permissions_get(uid)

    # ------------------------------------------------------------ Excel
    def xlsx_response(filename, sheets):
        """sheets: lista de (titulo, encabezados, filas, formatos_por_columna)."""
        wb = Workbook()
        wb.remove(wb.active)
        head_fill = PatternFill("solid", fgColor="6B1E35")
        for title, headers, data, fmts in sheets:
            ws = wb.create_sheet(title[:31])
            ws.append(headers)
            for cell in ws[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = head_fill
                cell.alignment = Alignment(vertical="center")
            for r in data:
                ws.append(list(r))
            for idx, h in enumerate(headers, 1):
                letter = get_column_letter(idx)
                width = max([len(str(h))] + [len(str(r[idx - 1])) for r in data[:300] if r[idx - 1] is not None]) + 2
                ws.column_dimensions[letter].width = min(max(width, 9), 60)
                f = (fmts or {}).get(idx)
                if f:
                    for cell in ws[letter][1:]:
                        cell.number_format = f
            ws.freeze_panes = "A2"
            if data:
                ws.auto_filter.ref = ws.dimensions
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return send_file(buf, as_attachment=True, download_name=filename,
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    MONEY = "#,##0.00"

    @app.get("/api/export/<kind>")
    @login_required()
    def export(kind):
        u = current_user()
        see = has_perm(u, "ver_costos")
        stamp = datetime.now().strftime("%Y%m%d_%H%M")
        a = request.args
        if kind == "existencias":
            where, args = material_filters(a)
            ms = conn().execute(f"{MAT_SELECT} WHERE {where} ORDER BY m.code", args).fetchall()
            label = {"agotado": "Agotado", "no_disponible": "No disponible", "por_debajo": "Por debajo del mínimo",
                     "en_minimo": "En inventario mínimo", "reservado_parcial": "Reservado parcialmente", "disponible": "Disponible"}
            # Se conservan las 8 columnas originales (y costo/valor) en el mismo orden; las nuevas van al final.
            headers = ["Código", "Descripción", "Unidad", "Categoría", "Ubicación", "Mínimo", "Máximo", "Existencia"]
            if see:
                headers += ["Costo promedio", "Valor"]
            headers += ["Número de parte", "Marca", "Tipo", "Reservada", "Disponible", "Sin ubicar",
                        "Ubicaciones (código: cantidad)", "Estado físico", "Estatus", "Pendiente de validación"]
            data = []
            for r in ms:
                o = material_out(r, see)
                row = [o["code"], o["description"], o["unit"], o["category"], o["location"], o["min_stock"],
                       o["max_stock"], o["stock"]]
                if see:
                    row += [o["avg_cost"], o["value"]]
                row += [o["part_number"], o["brand"], o["product_type"], o["reserved"], o["available"],
                        o["pending_location"], o["locations_txt"] or "", o["condition"], label[o["availability"]],
                        ", ".join(db.PENDING_FIELDS[k] for k in o["pending"] if k in db.PENDING_FIELDS)]
                data.append(tuple(row))
            return xlsx_response(f"existencias_{stamp}.xlsx", [("Existencias", headers, data, {9: MONEY, 10: MONEY})])
        if kind == "herramientas":
            ts = conn().execute("SELECT t.*, l.code AS loc FROM tools t LEFT JOIN locations l ON l.id=t.location_id WHERE t.active=1 ORDER BY t.code").fetchall()
            data = [(t["code"], t["name"], t["brand"], t["serial"], db.TOOL_STATUS.get(t["status"], t["status"]), t["loc"])
                    for t in ts]
            return xlsx_response(f"herramientas_{stamp}.xlsx", [("Herramientas", ["Código", "Nombre", "Marca", "Serie", "Estatus", "Ubicación"], data, None)])
        if kind == "prestamos":
            ls = conn().execute("SELECT tl.*, t.code, t.name, e.name AS emp, d.name AS dep FROM tool_loans tl JOIN tools t ON t.id=tl.tool_id "
                                "JOIN employees e ON e.id=tl.staff_id LEFT JOIN departments d ON d.id=tl.department_id ORDER BY tl.loaned_at DESC").fetchall()
            data = [(l["folio"], l["loaned_at"], "Resguardo" if l["loan_type"] == "resguardo" else "Préstamo", l["code"], l["name"], l["emp"], l["dep"],
                     l["due_date"], {"abierto": "Sin devolver", "devuelto": "Devuelta", "extraviado": "Extraviada"}[l["status"]], l["returned_at"],
                     l["condition_out"], l["condition_in"]) for l in ls]
            return xlsx_response(f"prestamos_herramienta_{stamp}.xlsx", [("Préstamos", ["Folio", "Fecha", "Tipo", "Código", "Herramienta", "Empleado",
                                 "Departamento", "Fecha compromiso", "Estatus", "Devuelta", "Condición salida", "Condición regreso"], data, None)])
        if kind == "movimientos":
            if u["role"] == "colaborador":
                raise ApiError("Tu perfil no puede exportar movimientos.", 403)
            data = query_movements(a, see, 100000)
            headers = ["Folio", "Fecha", "Tipo", "Código", "Descripción", "Cantidad", "Unidad", "Existencia después",
                       "Usuario", "Empleado", "Departamento", "Proyecto", "Solicitud", "Notas"]
            out = [(m["folio"], m["created_at"], m["type"], m["code"], m["description"], m["qty"], m["unit"], m["stock_after"],
                    m["user_name"], m["employee_name"], m["department"], m["project_code"], m["request_folio"], m["notes"])
                   + ((m["unit_cost"], m["total_cost"]) if see else ())
                   + (m["part_number"], m["location_code"], m["rack"], m["section"], m["box"], m["loc_before"], m["loc_after"],
                      m["stock_before"], m["reference"] or m["group_folio"], m["entry_type"], m["item_condition"], m["status"])
                   for m in data]
            if see:
                headers += ["Costo unitario", "Costo total"]
            headers += ["Número de parte", "Código de ubicación", "Rack", "Sección", "Caja", "Existencia anterior en ubicación",
                        "Existencia posterior en ubicación", "Existencia total anterior", "Documento de referencia",
                        "Tipo de entrada", "Estado físico", "Estatus"]
            return xlsx_response(f"movimientos_{stamp}.xlsx", [("Movimientos", headers, out, {15: MONEY, 16: MONEY})])
        if kind == "valorizado":
            if not see:
                raise ApiError("Tu perfil no puede ver costos.", 403)
            period = a.get("period") or date.today().strftime("%Y-%m")
            rep = period_report(period)
            headers = ["Código", "Descripción", "Unidad", "Categoría", "Saldo inicial", "Entradas", "Valor entradas", "Salidas",
                       "Valor salidas", "Ajustes y devoluciones", "Valor ajustes", "Saldo final", "Costo promedio", "Valor final"]
            data = [(i["code"], i["description"], i["unit"], i["category"], i["initial_qty"], i["in_qty"], i["in_value"],
                     i["out_qty"], i["out_value"], i["adj_qty"], i["adj_value"], i["final_qty"], i["unit_cost"], i["final_value"])
                    for i in rep["items"]]
            data.append(("TOTAL", "", "", "", None, None, rep["in_value"], None, rep["out_value"], None, None, None, None, rep["total"]))
            return xlsx_response(f"inventario_valorizado_{period}.xlsx",
                                 [(f"Valorizado {period}", headers, data, {7: MONEY, 9: MONEY, 11: MONEY, 13: MONEY, 14: MONEY})])
        if kind == "solicitudes":
            scope = "all" if u["role"] in ("admin", "almacen", "gerencia", "contabilidad", "compras") else "mine"
            sql = ("SELECT r.folio, r.created_at, u.name, d.name, p.code, r.reason, r.status, m.code, m.description, l.qty, "
                   "l.delivered_qty, l.returned_qty, r.delivered_at FROM requests r JOIN users u ON u.id=r.requester_id "
                   "LEFT JOIN departments d ON d.id=r.department_id LEFT JOIN projects p ON p.id=r.project_id "
                   "JOIN request_lines l ON l.request_id=r.id JOIN materials m ON m.id=l.material_id WHERE 1=1")
            args = []
            if scope == "mine":
                sql += " AND r.requester_id=?"
                args.append(u["id"])
            if a.get("status"):
                sql += " AND r.status=?"
                args.append(a["status"])
            data = [tuple(r[:6]) + (STATUS_LABEL[r[6]],) + tuple(r[7:]) for r in conn().execute(sql + " ORDER BY r.created_at DESC", args)]
            return xlsx_response(f"solicitudes_{stamp}.xlsx", [("Solicitudes", ["Folio", "Fecha", "Solicitante", "Departamento",
                                 "Proyecto", "Motivo", "Estatus", "Código", "Descripción", "Solicitado", "Entregado", "Devuelto",
                                 "Fecha de entrega"], data, None)])
        if kind == "compras":
            if u["role"] not in PO_VIEW_ROLES:
                raise ApiError("Tu perfil no puede exportar compras.", 403)
            sql = ("SELECT p.folio, p.created_at, s.name, pr.code, p.status, p.urgent, p.expected_date, p.arrived_at, p.received_at, "
                   "m.code, m.description, l.qty, l.qty_received, l.qty-l.qty_received, l.unit_price, ROUND(l.qty*l.unit_price,2) "
                   "FROM purchase_orders p LEFT JOIN suppliers s ON s.id=p.supplier_id LEFT JOIN projects pr ON pr.id=p.project_id "
                   "JOIN po_lines l ON l.po_id=p.id JOIN materials m ON m.id=l.material_id WHERE 1=1")
            args = []
            if a.get("status") == "pendientes":
                sql += " AND p.status IN ('abierta','llegada','parcial')"
            data = [tuple(r) for r in conn().execute(sql + " ORDER BY p.created_at DESC", args)]
            headers = ["Folio", "Fecha", "Proveedor", "Proyecto", "Estatus", "Urgente", "Fecha estimada", "Llegada", "Recepción",
                       "Código", "Descripción", "Cantidad", "Recibido", "Pendiente"]
            if see:
                headers += ["Precio unitario", "Importe"]
            else:
                data = [r[:14] for r in data]
            return xlsx_response(f"compras_{stamp}.xlsx", [("Compras", headers, data, {15: MONEY, 16: MONEY})])
        if kind == "consumo":
            if u["role"] not in REPORT_ROLES:
                raise ApiError("Tu perfil no puede exportar reportes.", 403)
            sheets = []
            for by, title in (("project", "Por proyecto"), ("department", "Por departamento"), ("employee", "Por empleado"),
                              ("material", "Por material")):
                d = consumption(by, a.get("from"), a.get("to"))
                if see:
                    sheets.append((title, ["Concepto", "Cantidad", "Costo", "Movimientos"],
                                   [(r["label"], r["qty"], r["value"], r["movements"]) for r in d], {3: MONEY}))
                else:
                    sheets.append((title, ["Concepto", "Cantidad", "Movimientos"],
                                   [(r["label"], r["qty"], r["movements"]) for r in d], None))
            return xlsx_response(f"consumo_{stamp}.xlsx", sheets)
        if kind == "indicadores":
            if u["role"] not in REPORT_ROLES:
                raise ApiError("Tu perfil no puede exportar reportes.", 403)
            data = [(m["label"], m["value"], m["unit"], m["baseline"], m["target"], m["detail"]) for m in metrics()]
            return xlsx_response(f"indicadores_{stamp}.xlsx", [("Indicadores", ["Indicador", "Valor", "Unidad", "Línea base",
                                                                                "Meta", "Detalle"], data, None)])
        if kind.startswith("conteo-"):
            if u["role"] not in STOCK_ROLES | COUNT_APPROVERS | {"contabilidad"}:
                raise ApiError("Tu perfil no puede exportar conteos.", 403)
            ct = count_full(int(kind.split("-")[1]))
            headers = ["Código", "Descripción", "Ubicación", "Unidad", "Sistema", "Contado", "Diferencia"]
            data = [(l["code"], l["description"], l["location"], l["unit"], l["system_qty"], l["counted_qty"], l["diff"])
                    + ((l.get("diff_value"),) if see else ()) for l in ct["lines"]]
            if see:
                headers.append("Valor diferencia")
            return xlsx_response(f"conteo_{ct['folio']}.xlsx", [(ct["folio"], headers, data, {8: MONEY})])
        raise ApiError("Reporte no disponible.", 404)

    # ------------------------------------------------------------ CONTPAQi (intercambio por archivos)
    LAYOUTS = {
        "productos": ["CODIGO", "NOMBRE", "UNIDAD", "CATEGORIA", "COSTO", "UBICACION", "MINIMO", "MAXIMO"],
        "proveedores": ["CODIGO", "RAZON_SOCIAL", "RFC", "CONTACTO", "TELEFONO", "EMAIL"],
        "compras": ["FOLIO_CONTPAQI", "FECHA", "CODIGO_PROVEEDOR", "CODIGO_PRODUCTO", "CANTIDAD", "PRECIO", "PROYECTO",
                    "FECHA_ESTIMADA"],
    }

    @app.get("/api/contpaqi/template/<kind>")
    @login_required(SYNC_ROLES)
    def contpaqi_template(kind):
        if kind not in LAYOUTS:
            raise ApiError("Formato no disponible.", 404)
        sample = {"productos": [("ELE-9001", "Ejemplo de producto", "PZA", "Eléctrico", 100.5, "Rack A-1", 5, 20)],
                  "proveedores": [("PRV-900", "Proveedor de ejemplo SA de CV", "XAXX010101000", "Ventas", "4440000000",
                                   "ventas@ejemplo.com")],
                  "compras": [("COMPRA-9001", date.today().isoformat(), "PRV-001", "ELE-0001", 100, 1.85, "PRY-001",
                               (date.today() + timedelta(days=5)).isoformat())]}[kind]
        return xlsx_response(f"formato_{kind}_contpaqi.xlsx", [(kind.capitalize(), LAYOUTS[kind], sample, None)])

    def norm_header(h):
        import unicodedata
        t = unicodedata.normalize("NFKD", str(h or "")).encode("ascii", "ignore").decode().upper()
        return " ".join(t.replace("_", " ").split())

    # Encabezados del Excel «COP Control de Gastos» de Solmei → columnas de la plantilla de la app
    HEADER_ALIASES = {"DESCRIPCION GENERAL": "DESCRIPCION", "FECHA DE LLEGADA": "TIEMPO DE ENTREGA", "FOLIO/COT": "FOLIO COTIZACION",
                      "FOLIO COT": "FOLIO COTIZACION", "COMPLEMENTO": "PAGO O COMPLEMENTO", "ENCARGADO": "RESPONSABLE",
                      "FECHA DE TERMINO": "FECHA ESTIMADA DE FINALIZACION", "STATUS": "ESTATUS", "ORDEN DE COMPRA DEL CLIENTE": "ORDEN DE COMPRA",
                      "MARKETING": "PRESUPUESTO MARKETING", "FACTOR DE RIESGO": "PRESUPUESTO FACTOR DE RIESGO", "GANANCIA": "PRESUPUESTO GANANCIA"}

    def read_table_flex(file, required, aliases=None):
        """Como read_table, pero busca la fila de encabezados en las primeras 40 filas (los Excel con título arriba)
        y acepta los nombres de columna de Solmei, con o sin acentos."""
        name = (file.filename or "").lower()
        raw = file.read()
        if name.endswith(".csv"):
            data = list(csv.reader(io.StringIO(raw.decode("utf-8-sig", errors="replace"))))
        elif name.endswith(".xlsx") or name.endswith(".xlsm"):
            wb = load_workbook(io.BytesIO(raw), data_only=True, read_only=True)
            data = [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)]
        elif name.endswith(".xlsb"):
            raise ApiError("Guarda el archivo como «Libro de Excel (.xlsx)» y vuelve a subirlo.")
        else:
            raise ApiError("Sube un archivo .xlsx o .csv.")
        al = {**HEADER_ALIASES, **(aliases or {})}
        for i, row in enumerate(data[:40]):
            hs = [al.get(norm_header(h), norm_header(h)) for h in row]
            if all(r in hs for r in required):
                return hs, [dict(zip(hs, r)) for r in data[i + 1:] if any(v not in (None, "") for v in r[:len(hs)])]
        raise ApiError(f"No encontré las columnas {', '.join(required)}. Descarga la plantilla para ver el formato.")

    def read_table(file):
        name = (file.filename or "").lower()
        raw = file.read()
        if name.endswith(".csv"):
            text = raw.decode("utf-8-sig", errors="replace")
            reader = csv.reader(io.StringIO(text))
            data = list(reader)
        elif name.endswith(".xlsx"):
            wb = load_workbook(io.BytesIO(raw), data_only=True, read_only=True)
            ws = wb.worksheets[0]
            data = [list(r) for r in ws.iter_rows(values_only=True)]
        else:
            raise ApiError("Sube un archivo .xlsx o .csv con el formato de la plantilla.")
        if not data:
            raise ApiError("El archivo está vacío.")
        headers = [str(h or "").strip().upper() for h in data[0]]
        return headers, [dict(zip(headers, r)) for r in data[1:] if any(v not in (None, "") for v in r)]

    @app.post("/api/contpaqi/import/<kind>")
    @login_required(SYNC_ROLES)
    def contpaqi_import(kind):
        if kind not in LAYOUTS:
            raise ApiError("Formato no disponible.", 404)
        f = request.files.get("file")
        if not f:
            raise ApiError("Selecciona el archivo exportado de CONTPAQi.")
        headers, data = read_table(f)
        missing = [h for h in LAYOUTS[kind] if h not in headers]
        if missing:
            raise ApiError(f"Faltan columnas: {', '.join(missing)}. Descarga la plantilla para ver el formato.")
        c = conn()
        created = updated = skipped = 0
        errors = []
        cats = {r["name"].lower(): r["id"] for r in c.execute("SELECT * FROM categories")}
        try:
            if kind == "productos":
                for i, r in enumerate(data, 2):
                    code = str(r["CODIGO"] or "").strip().upper()
                    if not code or not r["NOMBRE"]:
                        errors.append(f"Fila {i}: falta código o nombre")
                        continue
                    cat_name = str(r.get("CATEGORIA") or "").strip()
                    cat_id = None
                    if cat_name:
                        if cat_name.lower() not in cats:
                            c.execute("INSERT INTO categories(name) VALUES (?)", (cat_name,))
                            cats[cat_name.lower()] = c.execute("SELECT last_insert_rowid()").fetchone()[0]
                        cat_id = cats[cat_name.lower()]
                    cost = float(r.get("COSTO") or 0)
                    ex = c.execute("SELECT * FROM materials WHERE code=?", (code,)).fetchone()
                    if ex:
                        c.execute("UPDATE materials SET description=?, unit=?, category_id=COALESCE(?,category_id), "
                                  "last_cost=?, location=COALESCE(NULLIF(?,''),location), min_stock=COALESCE(?,min_stock), "
                                  "max_stock=COALESCE(?,max_stock), avg_cost=CASE WHEN stock=0 THEN ? ELSE avg_cost END, "
                                  "active=1 WHERE id=?",
                                  (str(r["NOMBRE"]).strip(), str(r.get("UNIDAD") or ex["unit"]).strip(), cat_id, cost,
                                   str(r.get("UBICACION") or ""), r.get("MINIMO"), r.get("MAXIMO"), cost, ex["id"]))
                        updated += 1
                    else:
                        c.execute("INSERT INTO materials(code, description, unit, category_id, last_cost, avg_cost, location, "
                                  "min_stock, max_stock) VALUES (?,?,?,?,?,?,?,?,?)",
                                  (code, str(r["NOMBRE"]).strip(), str(r.get("UNIDAD") or "PZA").strip(), cat_id, cost, cost,
                                   str(r.get("UBICACION") or ""), float(r.get("MINIMO") or 0), float(r.get("MAXIMO") or 0)))
                        created += 1
            elif kind == "proveedores":
                for i, r in enumerate(data, 2):
                    code = str(r["CODIGO"] or "").strip()
                    if not code or not r["RAZON_SOCIAL"]:
                        errors.append(f"Fila {i}: falta código o razón social")
                        continue
                    vals = (str(r["RAZON_SOCIAL"]).strip(), r.get("RFC"), r.get("CONTACTO"), str(r.get("TELEFONO") or ""),
                            r.get("EMAIL"))
                    ex = c.execute("SELECT id FROM suppliers WHERE code=?", (code,)).fetchone()
                    if ex:
                        c.execute("UPDATE suppliers SET name=?, rfc=?, contact=?, phone=?, email=? WHERE id=?", (*vals, ex["id"]))
                        updated += 1
                    else:
                        c.execute("INSERT INTO suppliers(code, name, rfc, contact, phone, email) VALUES (?,?,?,?,?,?)",
                                  (code, *vals))
                        created += 1
            else:  # compras -> órdenes en la app, pendientes de cargar
                groups = {}
                for i, r in enumerate(data, 2):
                    groups.setdefault(str(r["FOLIO_CONTPAQI"] or "").strip(), []).append((i, r))
                for ref, items in groups.items():
                    if not ref:
                        errors.append("Hay filas sin FOLIO_CONTPAQI")
                        continue
                    if c.execute("SELECT 1 FROM purchase_orders WHERE contpaqi_ref=?", (ref,)).fetchone():
                        skipped += 1  # ya importada: no se duplica
                        continue
                    first = items[0][1]
                    s = c.execute("SELECT id FROM suppliers WHERE code=?", (str(first["CODIGO_PROVEEDOR"] or "").strip(),)).fetchone()
                    if not s:
                        errors.append(f"{ref}: proveedor {first['CODIGO_PROVEEDOR']} no existe; importa proveedores primero")
                        continue
                    lines = []
                    bad = False
                    for i, r in items:
                        m = c.execute("SELECT id FROM materials WHERE code=?", (str(r["CODIGO_PRODUCTO"] or "").strip().upper(),)).fetchone()
                        if not m:
                            errors.append(f"Fila {i}: producto {r['CODIGO_PRODUCTO']} no existe; importa productos primero")
                            bad = True
                            continue
                        lines.append((m["id"], float(r["CANTIDAD"] or 0), float(r["PRECIO"] or 0)))
                    if bad or not lines:
                        continue
                    proj = c.execute("SELECT id FROM projects WHERE code=?", (str(first.get("PROYECTO") or "").strip(),)).fetchone()
                    folio = db.next_folio(c, "OC")
                    fecha = str(first.get("FECHA") or "")[:10] or date.today().isoformat()
                    c.execute("INSERT INTO purchase_orders(folio, supplier_id, project_id, status, expected_date, arrived_at, "
                              "contpaqi_ref, notes, created_by) VALUES (?,?,?,?,?,?,?,?,?)",
                              (folio, s["id"], proj["id"] if proj else None, "llegada",
                               str(first.get("FECHA_ESTIMADA") or "")[:10] or None, f"{fecha} 00:00:00", ref,
                               "Importada de CONTPAQi Comercial", current_user()["id"]))
                    pid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
                    for mid, q, pr in lines:
                        c.execute("INSERT INTO po_lines(po_id, material_id, qty, unit_price) VALUES (?,?,?,?)", (pid, mid, q, pr))
                    created += 1
                if created:
                    notify(users_by_role("almacen"), "Compras importadas de CONTPAQi",
                           f"{created} compras esperan su entrada al inventario.", "#/almacen/pendientes", "accion")
            status = "ok" if not errors else ("parcial" if created or updated else "error")
            detail = f"Nuevos {created}, actualizados {updated}, omitidos {skipped}" + (f". Errores: {'; '.join(errors[:20])}" if errors else "")
            c.execute("INSERT INTO sync_log(direction, kind, status, records, detail, user_id) VALUES (?,?,?,?,?,?)",
                      ("entrada", kind, status, created + updated, detail, current_user()["id"]))
            log("importar_contpaqi", kind, None, detail)
            c.commit()
        except ApiError:
            c.rollback()
            raise
        except Exception as e:
            c.rollback()
            raise ApiError(f"No se pudo leer el archivo: {e}")
        return jsonify({"created": created, "updated": updated, "skipped": skipped, "errors": errors, "status": status})

    @app.get("/api/contpaqi/pending")
    @login_required(SYNC_ROLES)
    def contpaqi_pending():
        return jsonify({"pending": conn().execute("SELECT COUNT(*) FROM movements WHERE synced=0").fetchone()[0]})

    @app.get("/api/contpaqi/export-movements")
    @login_required(SYNC_ROLES)
    def contpaqi_export():
        """Movimientos pendientes en el formato de importación de documentos de inventario."""
        c = conn()
        data = c.execute("SELECT mv.*, m.code, p.code AS project_code FROM movements mv JOIN materials m ON m.id=mv.material_id "
                         "LEFT JOIN projects p ON p.id=mv.project_id WHERE mv.synced=0 ORDER BY mv.created_at").fetchall()
        concept = {"entrada": "ENTRADA_ALMACEN", "salida": "SALIDA_ALMACEN", "devolucion": "ENTRADA_DEVOLUCION",
                   "ajuste_pos": "AJUSTE_ENTRADA", "ajuste_neg": "AJUSTE_SALIDA", "carga_inicial": "INVENTARIO_INICIAL"}
        out = [(m["folio"], m["created_at"][:10], concept[m["type"]], m["code"], m["qty"], m["unit_cost"], m["total_cost"],
                m["project_code"], m["notes"]) for m in data]
        if request.args.get("mark") == "1" and data:
            ids = [m["id"] for m in data]
            c.execute(f"UPDATE movements SET synced=1, synced_at=? WHERE id IN ({','.join('?' * len(ids))})", (now_ts(), *ids))
            c.execute("INSERT INTO sync_log(direction, kind, status, records, detail, user_id) VALUES (?,?,?,?,?,?)",
                      ("salida", "movimientos", "ok", len(ids), "Archivo generado para importar en CONTPAQi Comercial",
                       current_user()["id"]))
            log("exportar_contpaqi", "movimientos", None, f"{len(ids)} movimientos")
            c.commit()
        return xlsx_response(f"movimientos_para_contpaqi_{datetime.now():%Y%m%d_%H%M}.xlsx",
                             [("Movimientos", ["FOLIO", "FECHA", "CONCEPTO", "CODIGO_PRODUCTO", "CANTIDAD", "COSTO_UNITARIO",
                                               "IMPORTE", "PROYECTO", "REFERENCIA"], out, {6: MONEY, 7: MONEY})])

    # ------------------------------------------------------------ CONTPAQi: Inventario Actual Global
    INV_FIELDS = {"code": "Código del producto", "description": "Descripción", "unit": "Unidad de medida",
                  "warehouse": "Almacén", "qty": "Existencia actual", "cost": "Costo unitario",
                  "value": "Valor del inventario", "error": "Error (CONTPAQi)"}

    def _norm(v):
        import unicodedata
        t = unicodedata.normalize("NFKD", str(v or "")).encode("ascii", "ignore").decode().strip().lower()
        return " ".join(t.split())

    def parse_inventory_sheet(raw, mapping=None):
        """Lee el reporte «Inventario Actual Global» de CONTPAQi Comercial Premium.
        Encuentra el renglón de encabezados (Producto ... Existencia) y relaciona columnas por nombre.
        Si el formato no se reconoce, devuelve los encabezados para relacionarlos a mano."""
        import re
        wb = load_workbook(io.BytesIO(raw), data_only=True, read_only=True)
        ws = wb.worksheets[0]
        grid = [list(r) for r in ws.iter_rows(values_only=True)]
        if not grid:
            raise ApiError("El archivo está vacío.")
        hdr = None
        for i, r in enumerate(grid[:40]):
            names = [_norm(x) for x in r]
            if any(n in ("producto", "codigo", "codigo del producto", "clave") for n in names) and \
                    any(n.startswith("existencia") for n in names):
                hdr = i
                break
        cutoff, period = None, None
        for r in grid[:8]:
            for v in r:
                if isinstance(v, datetime) and not cutoff:
                    cutoff = v.date().isoformat()
                if isinstance(v, str) and re.search(r"\bdel:.*\bal:", v, re.I):
                    period = " ".join(v.split())
        if period and not cutoff:
            mm = re.search(r"al:\s*(\d{1,2})/([a-z]{3})/(\d{4})", period, re.I)
            mon = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12}
            if mm and mm.group(2).lower() in mon:
                cutoff = date(int(mm.group(3)), mon[mm.group(2).lower()], int(mm.group(1))).isoformat()
        headers = [str(x).strip() if x is not None else "" for x in grid[hdr]] if hdr is not None else \
            [str(x).strip() if x is not None else "" for x in grid[0]]
        start = (hdr if hdr is not None else 0) + 1
        if mapping is None:
            if hdr is None:
                return {"needs_mapping": True, "headers": headers, "sample": grid[1:6], "cutoff": cutoff, "period": period}
            names = [_norm(h) for h in headers]

            def first(*cands, prefix=False):
                for c_ in cands:
                    for j, n in enumerate(names):
                        if (n.startswith(c_) if prefix else n == c_):
                            return j
                return None
            mapping = {"code": first("producto", "codigo", "codigo del producto", "clave"),
                       "description": first("nombre", "descripcion"),
                       "qty": first("existencia", prefix=True), "value": first("inventario final", "importe", "valor"),
                       "cost": first("costo unitario", "costo promedio", "costo"), "warehouse": first("almacen"),
                       "error": first("error")}
            mu = first("unidad", "unidad de medida", "u.m.", "um")
            if mu is None:  # en el reporte la columna de unidad no tiene título: va junto a «Método Costeo»
                mc = first("metodo costeo", "metodo de costeo")
                if mc is not None and mc + 1 < len(names) and names[mc + 1] == "":
                    mu = mc + 1
            mapping["unit"] = mu
            if mapping["code"] is None or mapping["qty"] is None:
                return {"needs_mapping": True, "headers": headers, "sample": grid[start:start + 5], "cutoff": cutoff, "period": period}
        else:
            mapping = {k: (int(v) if v not in (None, "") else None) for k, v in mapping.items() if k in INV_FIELDS}
            if mapping.get("code") is None or mapping.get("qty") is None:
                raise ApiError("Relaciona al menos las columnas de código y existencia.")
        out = []
        get = lambda r, k: (r[mapping[k]] if mapping.get(k) is not None and mapping[k] < len(r) else None)
        for i, r in enumerate(grid[start:], start=start + 1):
            code = get(r, "code")
            qty = get(r, "qty")
            if code in (None, "") or (not isinstance(qty, (int, float)) and not str(qty or "").strip()):
                continue  # renglones de totales, notas y leyendas del reporte
            out.append({"row": i, "code": str(code).strip(), "description": str(get(r, "description") or "").strip(),
                        "unit": str(get(r, "unit") or "").strip(), "warehouse": str(get(r, "warehouse") or "").strip(),
                        "qty": qty, "cost": get(r, "cost"), "value": get(r, "value"),
                        "error": str(get(r, "error") or "").strip()})
        return {"needs_mapping": False, "rows": out, "mapping": mapping, "headers": headers, "cutoff": cutoff, "period": period}

    def inventory_import_full(iid, status=None):
        c = conn()
        imp = c.execute("SELECT i.*, u.name AS user_name, a.name AS applied_name FROM inventory_imports i "
                        "LEFT JOIN users u ON u.id=i.user_id LEFT JOIN users a ON a.id=i.applied_by WHERE i.id=?", (iid,)).fetchone()
        if not imp:
            raise ApiError("La importación no existe.", 404)
        d = dict(imp)
        d["summary"] = {r["status"]: r["n"] for r in c.execute(
            "SELECT status, COUNT(*) n FROM inventory_import_lines WHERE import_id=? GROUP BY status", (iid,))}
        d["decisions"] = c.execute("SELECT COUNT(*) FROM inventory_import_lines WHERE import_id=? AND needs_decision=1",
                                   (iid,)).fetchone()[0]
        sql = ("SELECT l.*, m.inventoriable, m.stock AS stock_now FROM inventory_import_lines l "
               "LEFT JOIN materials m ON m.id=l.material_id WHERE l.import_id=?")
        a = [iid]
        if status == "decidir":
            sql += " AND l.needs_decision=1"
        elif status:
            sql += " AND l.status=?"; a.append(status)
        d["lines"] = rows(c.execute(sql + " ORDER BY l.row_no", a))
        if not has_perm(current_user(), "ver_costos"):
            for l in d["lines"]:
                l.pop("unit_cost", None); l.pop("value_contpaqi", None)
        return d

    @app.post("/api/contpaqi/inventory/preview")
    @perm_required("importar")
    def inventory_preview():
        """Paso 1: lee el archivo y arma la vista previa de conciliación. No cambia existencias."""
        import hashlib
        import json
        f = request.files.get("file")
        if not f or not (f.filename or "").lower().endswith(".xlsx"):
            raise ApiError("Sube el archivo .xlsx exportado del reporte Inventario Actual Global.")
        raw = f.read()
        fhash = hashlib.sha256(raw).hexdigest()
        c = conn()
        done = c.execute("SELECT folio, applied_at FROM inventory_imports WHERE file_hash=? AND status='aplicada'", (fhash,)).fetchone()
        if done:
            raise ApiError(f"Este mismo archivo ya se aplicó en la importación {done['folio']} ({done['applied_at']}). No se vuelve a aplicar.", 409)
        mapping = request.form.get("mapping")
        parsed = parse_inventory_sheet(raw, json.loads(mapping) if mapping else None)
        if parsed["needs_mapping"]:
            return jsonify({"needs_mapping": True, "headers": parsed["headers"], "fields": INV_FIELDS,
                            "sample": [[("" if v is None else str(v)) for v in r] for r in parsed["sample"]]})
        if not parsed["rows"]:
            raise ApiError("No encontré productos en el archivo. Revisa que sea el reporte Inventario Actual Global.")
        # una vista previa anterior del mismo archivo se reemplaza
        c.execute("UPDATE inventory_imports SET status='cancelada', notes='Reemplazada por una vista previa nueva' "
                  "WHERE file_hash=? AND status='vista_previa'", (fhash,))
        folio = db.next_folio(c, "IMP")
        c.execute("INSERT INTO inventory_imports(folio, file_name, file_hash, cutoff_date, period_text, column_map, user_id) "
                  "VALUES (?,?,?,?,?,?,?)", (folio, f.filename, fhash, parsed["cutoff"], parsed["period"],
                                             json.dumps(parsed["mapping"]), current_user()["id"]))
        iid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        mats = {r["code"].strip().upper(): r for r in c.execute("SELECT id, code, stock, inventoriable FROM materials WHERE active=1")}
        unsynced = {r["material_id"]: r["n"] for r in c.execute(
            "SELECT material_id, COUNT(*) n FROM movements WHERE synced=0 GROUP BY material_id")}
        seen = {}
        for r in parsed["rows"]:
            seen[r["code"].upper()] = seen.get(r["code"].upper(), 0) + 1
        for r in parsed["rows"]:
            key = r["code"].upper()
            m = mats.get(key)
            qty, value = r["qty"], r["value"]
            ok_num = isinstance(qty, (int, float))
            unit_cost = r["cost"] if isinstance(r["cost"], (int, float)) else (
                round(value / qty, 4) if ok_num and qty and isinstance(value, (int, float)) and value > 0 else 0)
            st, reason, action, decide = None, None, None, 0
            diff = qty_app = None
            if seen[key] > 1:
                st, reason, action = "duplicado", "El código aparece más de una vez en el archivo", "No se aplica"
            elif not ok_num:
                st, reason, action = "invalido", "La existencia no es un número", "No se aplica"
            elif not m:
                st, reason, action = "no_encontrado", "El código no existe en el catálogo de la app", "Importar primero el catálogo de productos"
            else:
                qty_app = m["stock"]
                diff = round(qty - qty_app, 6)
                if not m["inventoriable"]:
                    st, reason, action = "no_inventariable", "Marcado como no inventariable", "No se aplica"
                elif qty < 0:
                    # Decisión de Solmei: la existencia negativa se deja en 0 hasta el ajuste o el conteo físico.
                    st, reason = "negativo_a_cero", f"Existencia negativa en CONTPAQi ({fmt(qty)})"
                    diff = round(-qty_app, 6)
                    action = "Queda en 0 hasta el conteo físico" if abs(qty_app) < 1e-9 else f"Ajuste a 0 ({fmt(diff)}) hasta el conteo físico"
                elif unsynced.get(m["id"]):
                    st = "pendiente_revision"
                    reason = f"Tiene {unsynced[m['id']]} movimiento(s) de la app sin enviar a CONTPAQi"
                    action = "Enviar movimientos a CONTPAQi y volver a exportar el reporte"
                elif abs(diff) < 1e-9:
                    st, action = "sin_diferencia", "Sin cambios"
                elif diff > 0:
                    st, action = "diferencia_positiva", f"Ajuste de conciliación +{fmt(diff)} (queda sin ubicar)"
                else:
                    st, action = "diferencia_negativa", f"Ajuste de conciliación {fmt(diff)}"
                if r["unit"] == "(N)" and m["inventoriable"]:
                    decide = 1
            if r["error"] and st in ("sin_diferencia", "diferencia_positiva", "diferencia_negativa"):
                reason = f"CONTPAQi marca error {r['error']}"
            c.execute("INSERT INTO inventory_import_lines(import_id, row_no, code, description, unit, qty_contpaqi, value_contpaqi, "
                      "unit_cost, contpaqi_error, material_id, qty_app, diff, status, reason, action, needs_decision) "
                      "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (iid, r["row"], r["code"], r["description"], r["unit"], qty if ok_num else None,
                       value if isinstance(value, (int, float)) else None, unit_cost, r["error"] or None,
                       m["id"] if m else None, qty_app, diff, st, reason, action, decide))
        summ = {r["status"]: r["n"] for r in c.execute(
            "SELECT status, COUNT(*) n FROM inventory_import_lines WHERE import_id=? GROUP BY status", (iid,))}
        c.execute("UPDATE inventory_imports SET processed=?, unchanged=?, errors=?, differences=?, review=? WHERE id=?",
                  (len(parsed["rows"]), summ.get("sin_diferencia", 0),
                   summ.get("invalido", 0) + summ.get("duplicado", 0) + summ.get("no_encontrado", 0),
                   summ.get("diferencia_positiva", 0) + summ.get("diferencia_negativa", 0),
                   summ.get("pendiente_revision", 0), iid))
        log("vista_previa_inventario", "contpaqi", iid, f"{folio} · {f.filename}")
        c.commit()
        return jsonify(inventory_import_full(iid))

    @app.get("/api/contpaqi/inventory")
    @perm_required("importar")
    def inventory_imports_list():
        return jsonify(rows(conn().execute(
            "SELECT i.id, i.folio, i.file_name, i.cutoff_date, i.period_text, i.status, i.processed, i.updated, i.unchanged, "
            "i.errors, i.differences, i.review, i.created_at, i.applied_at, u.name AS user_name, a.name AS applied_name "
            "FROM inventory_imports i LEFT JOIN users u ON u.id=i.user_id LEFT JOIN users a ON a.id=i.applied_by "
            "ORDER BY i.created_at DESC LIMIT 100")))

    @app.get("/api/contpaqi/inventory/<int:iid>")
    @perm_required("importar")
    def inventory_import_get(iid):
        return jsonify(inventory_import_full(iid, request.args.get("status")))

    @app.post("/api/contpaqi/inventory/<int:iid>/apply")
    @perm_required("autorizar_ajustes")
    def inventory_apply(iid):
        """Paso 2 (autorizado): aplica las diferencias como ajustes de conciliación, no como compras.
        Lo que sube queda «sin ubicar» hasta que Almacén lo acomode. Una diferencia negativa solo se
        aplica sobre lo pendiente de ubicar: si el material ya está en racks, queda para conteo por ubicación.
        Estos ajustes no se exportan de regreso a CONTPAQi."""
        d = body()
        c = conn()
        imp = c.execute("SELECT * FROM inventory_imports WHERE id=?", (iid,)).fetchone()
        if not imp:
            raise ApiError("La importación no existe.", 404)
        if imp["status"] != "vista_previa":
            raise ApiError(f"La importación {imp['folio']} ya está {imp['status']}.", 409)
        if c.execute("SELECT 1 FROM inventory_imports WHERE file_hash=? AND status='aplicada'", (imp["file_hash"],)).fetchone():
            raise ApiError("Este mismo archivo ya se aplicó antes.", 409)
        non_inv = {int(x) for x in (d.get("non_inventoriable") or [])}
        ref = f"{imp['folio']} · corte {imp['cutoff_date'] or '—'}"
        updated = 0
        try:
            for l in c.execute("SELECT * FROM inventory_import_lines WHERE import_id=? ORDER BY row_no", (iid,)).fetchall():
                if l["id"] in non_inv and l["material_id"]:
                    stock = c.execute("SELECT stock FROM materials WHERE id=?", (l["material_id"],)).fetchone()["stock"]
                    if stock > 0:
                        c.execute("UPDATE inventory_import_lines SET status='pendiente_revision', reason=? WHERE id=?",
                                  ("Tiene existencia en la app: no se puede marcar como no inventariable", l["id"]))
                        continue
                    c.execute("UPDATE materials SET inventoriable=0 WHERE id=?", (l["material_id"],))
                    c.execute("UPDATE inventory_import_lines SET status='no_inventariable', action='Marcado como no inventariable', "
                              "needs_decision=0 WHERE id=?", (l["id"],))
                    continue
                if l["status"] not in ("diferencia_positiva", "diferencia_negativa", "negativo_a_cero"):
                    continue
                cur = c.execute("SELECT stock FROM materials WHERE id=?", (l["material_id"],)).fetchone()["stock"]
                target = 0 if l["status"] == "negativo_a_cero" else l["qty_contpaqi"]
                diff = round(target - cur, 6)  # se recalcula por si hubo movimientos después de la vista previa
                if l["status"] == "negativo_a_cero" and abs(diff) < 1e-9:
                    c.execute("UPDATE inventory_import_lines SET applied=1, diff=0, action='Quedó en 0 hasta el conteo físico' WHERE id=?",
                              (l["id"],))
                    continue
                if abs(diff) < 1e-9:
                    c.execute("UPDATE inventory_import_lines SET status='sin_diferencia', action='Sin cambios' WHERE id=?", (l["id"],))
                    continue
                if diff > 0:
                    folio = apply_movement("carga_inicial" if l["unit_cost"] else "ajuste_pos", l["material_id"], diff,
                                           l["unit_cost"] or None, no_export=True, entry_type="Conciliación CONTPAQi",
                                           reference=ref, notes=f"Conciliación con Inventario Actual Global ({imp['folio']})")
                else:
                    _, _, pending = stock_split(l["material_id"])
                    if -diff > pending + 1e-9:
                        c.execute("UPDATE inventory_import_lines SET status='pendiente_revision', reason=? WHERE id=?",
                                  (f"La diferencia ({fmt(diff)}) es mayor que lo pendiente de ubicar ({fmt(pending)}). "
                                   "Aplícala con un conteo por ubicación.", l["id"]))
                        continue
                    folio = apply_movement("ajuste_neg", l["material_id"], -diff, no_export=True,
                                           entry_type="Conciliación CONTPAQi", reference=ref,
                                           notes=f"Conciliación con Inventario Actual Global ({imp['folio']})")
                mv = c.execute("SELECT id FROM movements WHERE folio=?", (folio,)).fetchone()["id"]
                c.execute("UPDATE inventory_import_lines SET applied=1, movement_id=?, diff=? WHERE id=?", (mv, diff, l["id"]))
                updated += 1
            summ = {r["status"]: r["n"] for r in c.execute(
                "SELECT status, COUNT(*) n FROM inventory_import_lines WHERE import_id=? GROUP BY status", (iid,))}
            c.execute("UPDATE inventory_imports SET status='aplicada', applied_by=?, applied_at=?, updated=?, unchanged=?, review=? "
                      "WHERE id=?", (current_user()["id"], now_ts(), updated, summ.get("sin_diferencia", 0),
                                     summ.get("pendiente_revision", 0), iid))
            c.execute("INSERT INTO sync_log(direction, kind, status, records, detail, user_id) VALUES (?,?,?,?,?,?)",
                      ("entrada", "inventario actual global", "ok" if not summ.get("pendiente_revision") else "parcial", updated,
                       f"{imp['folio']} · {imp['file_name']} · corte {imp['cutoff_date']}: actualizados {updated}, "
                       f"sin cambios {summ.get('sin_diferencia', 0)}, por revisar {summ.get('pendiente_revision', 0)}",
                       current_user()["id"]))
            log("aplicar_inventario_contpaqi", "contpaqi", iid, f"{imp['folio']}: {updated} ajustes")
            c.commit()
        except Exception:
            c.rollback()
            raise
        return jsonify(inventory_import_full(iid))

    @app.post("/api/contpaqi/inventory/<int:iid>/cancel")
    @perm_required("importar")
    def inventory_cancel(iid):
        c = conn()
        imp = c.execute("SELECT * FROM inventory_imports WHERE id=?", (iid,)).fetchone()
        if not imp or imp["status"] != "vista_previa":
            raise ApiError("Solo se cancela una vista previa sin aplicar.", 409)
        c.execute("UPDATE inventory_imports SET status='cancelada' WHERE id=?", (iid,))
        log("cancelar_importacion", "contpaqi", iid, imp["folio"])
        c.commit()
        return jsonify({"ok": True})

    @app.get("/api/contpaqi/inventory/<int:iid>/export")
    @perm_required("importar")
    def inventory_import_export(iid):
        d = inventory_import_full(iid)
        L = {"sin_diferencia": "Sin diferencias", "diferencia_positiva": "Diferencia positiva", "diferencia_negativa": "Diferencia negativa",
             "no_encontrado": "Producto no encontrado", "duplicado": "Producto duplicado", "invalido": "Registro inválido",
             "pendiente_revision": "Pendiente de revisión", "no_inventariable": "No inventariable",
             "negativo_a_cero": "Negativo en CONTPAQi: en 0 hasta conteo físico"}
        data = [(l["row_no"], l["code"], l["description"], l["unit"], l["qty_app"], l["qty_contpaqi"], l["diff"], L.get(l["status"], l["status"]),
                 l["action"], l["reason"], l["contpaqi_error"], "Sí" if l["applied"] else "No") for l in d["lines"]]
        return xlsx_response(f"conciliacion_{d['folio']}.xlsx", [("Conciliación", ["Renglón", "Código", "Descripción", "Unidad",
                             "Existencia app", "Existencia CONTPAQi", "Diferencia", "Estatus", "Acción propuesta", "Motivo",
                             "Error CONTPAQi", "Aplicado"], data, None)])

    @app.get("/api/contpaqi/log")
    @login_required(SYNC_ROLES)
    def contpaqi_log():
        return jsonify(rows(conn().execute("SELECT s.*, u.name AS user_name FROM sync_log s LEFT JOIN users u ON u.id=s.user_id "
                                           "ORDER BY s.created_at DESC LIMIT 100")))

    return app


# ---------------------------------------------------------------- utilidades
def fmt(x):
    return f"{x:,.2f}".rstrip("0").rstrip(".") if isinstance(x, float) else str(x)


def money(x):
    return f"${x:,.2f}"


def _secret_from_file():
    path = os.path.join(db.DATA_DIR, ".secret_key")
    os.makedirs(db.DATA_DIR, exist_ok=True)
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(uuid.uuid4().hex + uuid.uuid4().hex)
    with open(path) as f:
        return f.read().strip()


def _mail_config(c):
    """Datos del servidor de correo: los de Administración › Metas y parámetros; si están vacíos, las variables SMTP_*."""
    st = {r["key"]: r["value"] for r in c.execute("SELECT key, value FROM settings WHERE key LIKE 'smtp_%'")}
    get = lambda k: (st.get(f"smtp_{k}") or os.environ.get(f"SMTP_{k.upper()}") or "").strip()
    return {"host": get("host"), "port": int(get("port") or 587), "user": get("user"), "password": st.get("smtp_password") or
            os.environ.get("SMTP_PASSWORD", ""), "from": get("from") or get("user")}


def _send_mail(c, user_ids, title, body_txt, wait=False):
    """Envía el aviso por correo a los usuarios que tengan correo registrado. Si no hay servidor configurado,
    no hace nada: el aviso dentro de la app ya quedó guardado. Con wait=True devuelve el error (para la prueba)."""
    cfg = _mail_config(c)
    if not cfg["host"] or not user_ids:
        return "Falta el servidor de correo (SMTP)." if wait else None
    emails = [r["email"] for r in c.execute(
        f"SELECT email FROM users WHERE active=1 AND COALESCE(email,'')<>'' AND id IN ({','.join('?' * len(user_ids))})", list(user_ids))]
    if not emails:
        return None

    def worker():
        try:
            msg = EmailMessage()
            msg["Subject"] = f"[Inventarios Solmei] {title}"
            msg["From"] = cfg["from"]
            msg["To"] = cfg["from"]
            msg["Bcc"] = ", ".join(emails)
            msg.set_content(body_txt)
            if cfg["port"] == 465:
                s = smtplib.SMTP_SSL(cfg["host"], 465, timeout=15)
            else:
                s = smtplib.SMTP(cfg["host"], cfg["port"], timeout=15)
                s.ehlo()
                if s.has_extn("starttls"):
                    s.starttls()
            with s:
                if cfg["user"]:
                    s.login(cfg["user"], cfg["password"])
                s.send_message(msg)
            return None
        except Exception as e:  # el aviso dentro de la app ya quedó guardado
            print("Aviso por correo no enviado:", e)
            return str(e)

    if wait:
        return worker()
    threading.Thread(target=worker, daemon=True).start()
    return None


def _daily_backups():
    """Respaldo al arrancar (si no hay uno de hoy) y revisión cada hora."""
    while True:
        try:
            f = db.daily_backup_if_needed()
            if f:
                print(f"  Respaldo diario guardado: {os.path.basename(f)}")
        except Exception as e:  # un respaldo fallido no debe tumbar el servidor
            print("  No se pudo hacer el respaldo diario:", e)
        threading.Event().wait(3600)


if __name__ == "__main__":
    import atexit
    import sys
    import webbrowser

    port = int(os.environ.get("PORT", "8080"))
    ok, info = db.acquire_server_lock(port)
    if not ok:
        url = f"http://{info.get('ip')}:{info.get('port', port)}"
        print(f"\n  La aplicación ya está abierta en la computadora \"{info.get('host')}\".")
        print("  Para no dañar la base de datos solo puede haber un servidor a la vez.")
        print(f"  Entra desde el navegador a: {url}\n")
        webbrowser.open(url)
        sys.exit(3)
    atexit.register(db.release_server_lock)

    pw = db.init_db()
    if pw:
        print("\n  Datos de ejemplo cargados.")
        print(f"  Contraseña inicial de todos los usuarios: {pw}")
        print("  (También quedó en data/credenciales_iniciales.txt)\n")
    threading.Thread(target=_daily_backups, daemon=True).start()
    print(f"  Abre en esta computadora: http://localhost:{port}")
    print(f"  Desde celulares y otros equipos de la red: http://{info['ip']}:{port}")
    print("  Deja esta ventana abierta: si la cierras, nadie podrá entrar.\n")
    application = create_app()
    try:
        from waitress import serve
        serve(application, host="0.0.0.0", port=port, threads=8)
    except ImportError:
        application.run(host="0.0.0.0", port=port, debug=False)
