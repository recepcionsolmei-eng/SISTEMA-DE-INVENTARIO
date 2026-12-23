"""Pruebas de los criterios de aceptación del PRD (CA-01 a CA-18), permisos y automatizaciones.
Ejecutar: python -m pytest -q tests
"""
import importlib
import io
import os
import sqlite3
import sys
from datetime import date, datetime, timedelta

import pytest
from openpyxl import Workbook, load_workbook

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
PW = "prueba-1234"


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("SOLMEI_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SOLMEI_DEMO_PASSWORD", PW)
    monkeypatch.setenv("SOLMEI_SECRET_KEY", "test")
    monkeypatch.delenv("SOLMEI_DB", raising=False)
    import db
    importlib.reload(db)
    import app as appmod
    importlib.reload(appmod)
    db.init_db()
    dbfile = db.db_path()
    con = sqlite3.connect(dbfile)
    con.execute("UPDATE users SET must_change=0")
    con.commit()
    con.close()
    application = appmod.create_app()
    application.testing = True

    def client(username):
        c = application.test_client()
        r = c.post("/api/login", json={"username": username, "password": PW})
        assert r.status_code == 200, r.json
        return c

    def sql(q, args=()):
        con = sqlite3.connect(dbfile)
        con.row_factory = sqlite3.Row
        r = con.execute(q, args).fetchall()
        con.commit()
        con.close()
        return r

    return {"client": client, "sql": sql, "app": application}


def mat(env, code):
    return env["sql"]("SELECT * FROM materials WHERE code=?", (code,))[0]


def new_request(c, material_id, qty=2, project_id=1, reason="Trabajo en línea", **kw):
    return c.post("/api/requests", json={"project_id": project_id, "reason": reason,
                                         "lines": [{"material_id": material_id, "qty": qty}], **kw})


def full_flow(env, requester="colab5", head="colab1", code="CON-0004", qty=5):
    """Solicitud completa: solicita, jefe autoriza, almacén autoriza, prepara y entrega."""
    col, jefe, alm = env["client"](requester), env["client"](head), env["client"]("almacen1")
    m = mat(env, code)
    r = new_request(col, m["id"], qty).json
    assert jefe.post(f"/api/requests/{r['id']}/head", json={"approve": True}).status_code == 200
    assert alm.post(f"/api/requests/{r['id']}/authorize", json={"approve": True}).status_code == 200
    assert alm.post(f"/api/requests/{r['id']}/prepare").status_code == 200
    d = alm.post(f"/api/requests/{r['id']}/deliver", json={})
    assert d.status_code == 200, d.json
    return r["id"], col, jefe, alm, m


# ------------------------------------------------------------------ CA-01
def test_ca01_colaborador_sin_costos_ni_modificar_existencias(env):
    c = env["client"]("colab5")
    items = c.get("/api/materials").json
    assert items and all("avg_cost" not in m and "last_cost" not in m and "value" not in m for m in items)
    mid = items[0]["id"]
    assert "avg_cost" not in c.get(f"/api/materials/{mid}").json
    assert c.put(f"/api/materials/{mid}", json={"min_stock": 1}).status_code == 403
    assert c.post("/api/materials", json={"code": "X1", "description": "x"}).status_code == 403
    assert c.post("/api/purchase-orders/1/receive", json={"lines": []}).status_code == 403
    assert c.get("/api/valuation").status_code == 403
    assert c.post("/api/counts", json={}).status_code == 403
    wb = load_workbook(io.BytesIO(c.get("/api/export/existencias").data))
    headers = [x.value for x in wb.active[1]]
    assert "Costo promedio" not in headers and "Valor" not in headers


# ------------------------------------------------------------------ CA-02
def test_ca02_busqueda_por_codigo_y_descripcion(env):
    c = env["client"]("colab5")
    by_desc = c.get("/api/materials?q=Rodamiento").json
    assert len(by_desc) >= 2
    for m in by_desc:
        for k in ("unit", "category", "location", "min_stock", "stock"):
            assert k in m
    by_code = c.get("/api/materials?q=REF-0001").json
    assert [m["code"] for m in by_code] == ["REF-0001"]
    assert c.get("/api/materials/by-code/REF-0001").json["code"] == "REF-0001"


# ------------------------------------------------------------------ CA-03
def test_ca03_entrada_contra_oc_sube_existencia(env):
    alm = env["client"]("almacen1")
    po = env["sql"]("SELECT * FROM purchase_orders WHERE status='abierta'")[0]
    line = env["sql"]("SELECT * FROM po_lines WHERE po_id=?", (po["id"],))[0]
    before = env["sql"]("SELECT stock FROM materials WHERE id=?", (line["material_id"],))[0]["stock"]
    r = alm.post(f"/api/purchase-orders/{po['id']}/receive", json={"lines": [{"line_id": line["id"], "qty": line["qty"]}]})
    assert r.status_code == 200, r.json
    after = env["sql"]("SELECT stock FROM materials WHERE id=?", (line["material_id"],))[0]["stock"]
    assert after == before + line["qty"]
    mv = env["sql"]("SELECT mv.*, u.username FROM movements mv JOIN users u ON u.id=mv.user_id WHERE po_line_id=? AND type='entrada'",
                    (line["id"],))[0]
    assert mv["username"] == "almacen1" and len(mv["created_at"]) == 19
    assert r.json["status"] == "recibida"
    # no se puede recibir más de lo pendiente ni dos veces
    assert alm.post(f"/api/purchase-orders/{po['id']}/receive",
                    json={"lines": [{"line_id": line["id"], "qty": 1}]}).status_code == 409


# ------------------------------------------------------------------ CA-04
def test_ca04_compra_llegada_sin_cargar_en_bandeja_y_alerta(env):
    comp, alm = env["client"]("compras1"), env["client"]("almacen1")
    m = mat(env, "EPP-0002")
    po = comp.post("/api/purchase-orders", json={"supplier_id": 1, "lines": [{"material_id": m["id"], "qty": 10, "unit_price": 30}]}).json
    assert comp.post(f"/api/purchase-orders/{po['id']}/arrived").status_code == 200
    pending = alm.get("/api/pending-loads").json
    assert po["id"] in [p["id"] for p in pending]
    # la OC demo lleva 30 h sin cargar: se generó alerta a almacén
    notes = alm.get("/api/notifications").json["items"]
    assert any("sin cargar" in n["title"] for n in notes)
    # al envejecer la nueva, también alerta, una sola vez
    old = (datetime.now() - timedelta(hours=30)).strftime("%Y-%m-%d %H:%M:%S")
    env["sql"]("UPDATE purchase_orders SET arrived_at=? WHERE id=?", (old, po["id"]))
    alm.get("/api/pending-loads")
    alm.get("/api/pending-loads")
    titles = [n["title"] for n in alm.get("/api/notifications").json["items"]]
    assert titles.count(f"{po['folio']} sin cargar al inventario") == 1


# ------------------------------------------------------------------ CA-05
def test_ca05_solo_almacen_registra_salida_con_trazabilidad(env):
    col, jefe, alm = env["client"]("colab5"), env["client"]("colab1"), env["client"]("almacen1")
    m = mat(env, "CON-0004")
    r = new_request(col, m["id"], 5).json
    jefe.post(f"/api/requests/{r['id']}/head", json={"approve": True})
    alm.post(f"/api/requests/{r['id']}/authorize", json={"approve": True})
    alm.post(f"/api/requests/{r['id']}/prepare")
    for who in ("colab5", "colab1", "compras1", "gerencia1", "conta1"):
        assert env["client"](who).post(f"/api/requests/{r['id']}/deliver", json={}).status_code == 403
    assert alm.post(f"/api/requests/{r['id']}/deliver", json={}).status_code == 200
    req = env["sql"]("SELECT * FROM requests WHERE id=?", (r["id"],))[0]
    assert all(req[k] for k in ("head_id", "auth_id", "prepared_by", "delivered_by"))
    mv = env["sql"]("SELECT * FROM movements WHERE request_id=? AND type='salida'", (r["id"],))[0]
    colab = env["sql"]("SELECT id FROM users WHERE username='colab5'")[0]["id"]
    assert mv["employee_id"] == colab and mv["project_id"] == 1 and mv["user_id"]
    # repetir la entrega no duplica la salida
    assert alm.post(f"/api/requests/{r['id']}/deliver", json={}).status_code == 409
    assert len(env["sql"]("SELECT * FROM movements WHERE request_id=? AND type='salida'", (r["id"],))) == 1


# ------------------------------------------------------------------ CA-06
def test_ca06_existencia_actualizada_al_momento(env):
    before = mat(env, "CON-0004")["stock"]
    rid, col, *_ = full_flow(env, qty=7)
    otro = env["client"]("colab9")  # otro usuario, otro dispositivo
    m = otro.get("/api/materials?q=CON-0004").json[0]
    assert m["stock"] == before - 7


# ------------------------------------------------------------------ CA-07
def test_ca07_validaciones_folio_y_estatus(env):
    c = env["client"]("colab5")
    mid = mat(env, "CON-0004")["id"]
    # ampliación: el proyecto ya no es obligatorio (material de uso general)
    sin_proy = c.post("/api/requests", json={"reason": "x", "lines": [{"material_id": mid, "qty": 1}]})
    assert sin_proy.status_code == 201 and sin_proy.json["project_id"] is None
    assert c.post("/api/requests", json={"project_id": 1, "reason": "  ", "lines": [{"material_id": mid, "qty": 1}]}).status_code == 400
    assert c.post("/api/requests", json={"project_id": 1, "reason": "x", "lines": []}).status_code == 400
    assert new_request(c, mid, 0).status_code == 400
    a = new_request(c, mid, 1, client_key="k-1")
    b = new_request(c, mid, 1)
    assert a.status_code == 201 and b.status_code == 201
    assert a.json["folio"] != b.json["folio"] and a.json["folio"].startswith("SOL-")
    assert a.json["status"] == "pendiente_jefe"
    # doble clic con la misma clave no duplica
    again = new_request(c, mid, 1, client_key="k-1")
    assert again.json["id"] == a.json["id"]


# ------------------------------------------------------------------ CA-08
def test_ca08_almacen_no_prepara_sin_autorizacion_del_jefe(env):
    col, alm = env["client"]("colab5"), env["client"]("almacen1")
    r = new_request(col, mat(env, "CON-0004")["id"], 1).json
    assert alm.post(f"/api/requests/{r['id']}/prepare").status_code == 409
    assert alm.post(f"/api/requests/{r['id']}/authorize", json={"approve": True}).status_code == 409
    assert alm.post(f"/api/requests/{r['id']}/deliver", json={}).status_code == 409
    # un jefe de otro departamento tampoco puede autorizar
    otro_jefe = env["client"]("colab2")
    assert otro_jefe.post(f"/api/requests/{r['id']}/head", json={"approve": True}).status_code == 403


# ------------------------------------------------------------------ CA-09
def test_ca09_avisos_en_cada_cambio_de_estatus(env):
    rid, col, *_ = full_flow(env)
    folio = env["sql"]("SELECT folio FROM requests WHERE id=?", (rid,))[0]["folio"]
    titles = [n["title"] for n in col.get("/api/notifications").json["items"] if n["title"].startswith(folio)]
    for s in ("enviada", "Pendiente de autorización (Almacén)", "Autorizada", "En preparación", "Entregada"):
        assert any(s in t for t in titles), (s, titles)
    # el jefe recibió aviso de la solicitud nueva
    jefe = env["client"]("colab1")
    assert any(folio in n["title"] for n in jefe.get("/api/notifications").json["items"])


# ------------------------------------------------------------------ CA-10
def test_ca10_confirmacion_cierra_la_solicitud(env):
    rid, col, jefe, alm, m = full_flow(env)
    assert jefe.post(f"/api/requests/{rid}/confirm").status_code == 403  # solo el solicitante
    r = col.post(f"/api/requests/{rid}/confirm")
    assert r.status_code == 200 and r.json["status"] == "recibida" and r.json["received_at"]


# ------------------------------------------------------------------ CA-11
def test_ca11_alerta_a_compras_al_llegar_al_minimo(env):
    m = mat(env, "CON-0005")  # taquete: mínimo 150
    env["sql"]("UPDATE materials SET stock=160, min_alerted=0 WHERE id=?", (m["id"],))
    full_flow(env, code="CON-0005", qty=15)
    comp = env["client"]("compras1")
    n = [x for x in comp.get("/api/notifications").json["items"] if x["title"].startswith("CON-0005")]
    assert n, "Compras no recibió alerta"
    on_order = env["sql"]("SELECT COALESCE(SUM(l.qty-l.qty_received),0) AS q FROM po_lines l JOIN purchase_orders p ON p.id=l.po_id "
                          "WHERE l.material_id=? AND p.status IN ('abierta','llegada','parcial')", (m["id"],))[0]["q"]
    expected = m["max_stock"] - 145 - on_order
    assert f"{expected:,.0f}" in n[0]["body"] or f"{expected:,.2f}" in n[0]["body"]
    sugg = [x for x in comp.get("/api/reorder").json if x["code"] == "CON-0005"][0]
    assert sugg["suggested"] == expected


# ------------------------------------------------------------------ CA-12
def test_ca12_valor_total_igual_a_suma(env):
    c = env["client"]("conta1")
    v = c.get("/api/valuation").json
    expected = sum(round(r["stock"] * r["avg_cost"], 2) for r in env["sql"]("SELECT stock, avg_cost FROM materials WHERE active=1"))
    assert abs(v["total"] - expected) < 0.05
    assert abs(sum(x["value"] for x in v["by_category"]) - v["total"]) < 0.05
    cat = env["sql"]("SELECT id FROM categories WHERE name='Eléctrico'")[0]["id"]
    vc = c.get(f"/api/valuation?category={cat}").json
    exp_c = sum(round(r["stock"] * r["avg_cost"], 2) for r in env["sql"](
        "SELECT stock, avg_cost FROM materials WHERE active=1 AND category_id=?", (cat,)))
    assert abs(vc["total"] - exp_c) < 0.05


# ------------------------------------------------------------------ CA-13
def test_ca13_reporte_valorizado_mensual_y_excel(env):
    c = env["client"]("conta1")
    first = date.today().replace(day=1)
    prev = (first - timedelta(days=1)).strftime("%Y-%m")
    env["sql"]("DELETE FROM closings WHERE period=?", (prev,))
    r = c.post("/api/closings", json={"period": prev})
    assert r.status_code == 201, r.json
    assert c.post("/api/closings", json={"period": prev}).status_code == 409
    assert c.post("/api/closings", json={"period": date.today().strftime("%Y-%m")}).status_code == 400
    x = c.get(f"/api/export/valorizado?period={prev}")
    assert x.status_code == 200 and x.mimetype.endswith("sheet")
    ws = load_workbook(io.BytesIO(x.data)).active
    last = [cell.value for cell in ws[ws.max_row]]
    assert last[0] == "TOTAL" and abs(last[-1] - r.json["total"]) < 0.05
    # el saldo final del reporte cuadra: inicial + entradas - salidas + ajustes
    rep = c.get(f"/api/valuation/period?period={prev}").json
    for i in rep["items"]:
        assert abs(i["initial_qty"] + i["in_qty"] - i["out_qty"] + i["adj_qty"] - i["final_qty"]) < 1e-6


# ------------------------------------------------------------------ CA-14
def test_ca14_orden_muestra_pendientes_y_fechas(env):
    comp, alm = env["client"]("compras1"), env["client"]("almacen1")
    m1, m2 = mat(env, "EPP-0001"), mat(env, "EPP-0003")
    est = (date.today() + timedelta(days=3)).isoformat()
    po = comp.post("/api/purchase-orders", json={"supplier_id": 4, "expected_date": est, "lines": [
        {"material_id": m1["id"], "qty": 10, "unit_price": 50}, {"material_id": m2["id"], "qty": 4, "unit_price": 150}]}).json
    assert po["pending_qty"] == 14 and po["expected_date"] == est and po["received_at"] is None
    l1 = po["lines"][0]
    r = alm.post(f"/api/purchase-orders/{po['id']}/receive", json={"lines": [{"line_id": l1["id"], "qty": 10}]}).json
    assert r["status"] == "parcial" and r["pending_qty"] == 4
    r = alm.post(f"/api/purchase-orders/{po['id']}/receive", json={"lines": [{"line_id": po["lines"][1]["id"], "qty": 4}]}).json
    assert r["status"] == "recibida" and r["received_at"] and r["pending_qty"] == 0


# ------------------------------------------------------------------ CA-15
def xlsx(headers, rows_):
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows_:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf


def test_ca15_intercambio_con_contpaqi(env):
    c = env["client"]("conta1")
    f = xlsx(["CODIGO", "NOMBRE", "UNIDAD", "CATEGORIA", "COSTO", "UBICACION", "MINIMO", "MAXIMO"],
             [["NUE-0001", "Material nuevo desde CONTPAQi", "PZA", "Eléctrico", 99.5, "Rack Z", 2, 10]])
    r = c.post("/api/contpaqi/import/productos", data={"file": (f, "productos.xlsx")}, content_type="multipart/form-data")
    assert r.status_code == 200 and r.json["created"] == 1, r.json
    assert c.get("/api/materials?q=NUE-0001").json[0]["description"] == "Material nuevo desde CONTPAQi"
    compra = lambda: xlsx(["FOLIO_CONTPAQI", "FECHA", "CODIGO_PROVEEDOR", "CODIGO_PRODUCTO", "CANTIDAD", "PRECIO", "PROYECTO", "FECHA_ESTIMADA"],
                          [["CMP-77", date.today().isoformat(), "PRV-001", "NUE-0001", 5, 99.5, "PRY-001", ""]])
    r = c.post("/api/contpaqi/import/compras", data={"file": (compra(), "c.xlsx")}, content_type="multipart/form-data")
    assert r.json["created"] == 1
    r = c.post("/api/contpaqi/import/compras", data={"file": (compra(), "c.xlsx")}, content_type="multipart/form-data")
    assert r.json["created"] == 0 and r.json["skipped"] == 1  # no se duplica
    assert env["sql"]("SELECT status FROM purchase_orders WHERE contpaqi_ref='CMP-77'")[0]["status"] == "llegada"
    # salida registrada en la app -> sale en el archivo para CONTPAQi
    rid, *_ = full_flow(env)
    pend = c.get("/api/contpaqi/pending").json["pending"]
    assert pend >= 1
    x = c.get("/api/contpaqi/export-movements?mark=1")
    ws = load_workbook(io.BytesIO(x.data)).active
    data = [[cell.value for cell in row] for row in ws.iter_rows(min_row=2)]
    assert any(r[2] == "SALIDA_ALMACEN" and r[3] == "CON-0004" for r in data)
    assert c.get("/api/contpaqi/pending").json["pending"] == 0
    assert len(c.get("/api/contpaqi/log").json) >= 3
    # columnas faltantes -> mensaje claro
    bad = xlsx(["CODIGO"], [["X"]])
    r = c.post("/api/contpaqi/import/productos", data={"file": (bad, "b.xlsx")}, content_type="multipart/form-data")
    assert r.status_code == 400 and "Faltan columnas" in r.json["error"]


# ------------------------------------------------------------------ CA-16
def test_ca16_exportaciones_con_filtros(env):
    c = env["client"]("gerencia1")
    cat = env["sql"]("SELECT id FROM categories WHERE name='Neumático'")[0]["id"]
    ws = load_workbook(io.BytesIO(c.get(f"/api/export/existencias?category={cat}").data)).active
    cats = {row[3].value for row in ws.iter_rows(min_row=2)}
    assert cats == {"Neumático"}
    ws = load_workbook(io.BytesIO(c.get("/api/export/movimientos?type=entrada").data)).active
    types = {row[2].value for row in ws.iter_rows(min_row=2)}
    assert types == {"entrada"}
    for kind in ("solicitudes", "compras", "consumo", "indicadores", "valorizado"):
        r = c.get(f"/api/export/{kind}")
        assert r.status_code == 200 and r.data[:2] == b"PK", kind


# ------------------------------------------------------------------ CA-17
def test_ca17_historial_por_material_y_empleado(env):
    full_flow(env, requester="colab5", head="colab1")
    full_flow(env, requester="colab9", head="colab1")
    c = env["client"]("almacen1")
    m = mat(env, "CON-0004")
    allm = c.get(f"/api/materials/{m['id']}/movements").json
    assert all(x["created_at"] and x["user_name"] for x in allm)
    assert any(x["project_code"] for x in allm)
    colab9 = env["sql"]("SELECT id, name FROM users WHERE username='colab9'")[0]
    only = c.get(f"/api/materials/{m['id']}/movements?employee_id={colab9['id']}").json
    assert only and all(x["employee_name"] == colab9["name"] for x in only)
    # el colaborador ve solo sus propios movimientos
    own = env["client"]("colab5").get(f"/api/materials/{m['id']}/movements").json
    assert own and all(x["employee_name"] != colab9["name"] for x in own)


# ------------------------------------------------------------------ CA-18
def test_ca18_conteo_fisico_y_ajuste_autorizado(env):
    alm, ger = env["client"]("almacen1"), env["client"]("gerencia1")
    cat = env["sql"]("SELECT id FROM categories WHERE name='Equipo de protección'")[0]["id"]
    ct = alm.post("/api/counts", json={"category_id": cat}).json
    assert alm.post("/api/counts", json={}).status_code == 409  # uno a la vez
    lines = [{"id": l["id"], "counted_qty": l["system_qty"]} for l in ct["lines"]]
    lines[0]["counted_qty"] = ct["lines"][0]["system_qty"] - 3
    assert alm.post(f"/api/counts/{ct['id']}/submit").status_code == 400  # faltan capturas
    upd = alm.put(f"/api/counts/{ct['id']}/lines", json={"lines": lines}).json
    assert upd["lines"][0]["diff"] == -3 and upd["with_diff"] == 1
    assert alm.post(f"/api/counts/{ct['id']}/submit").status_code == 200
    mid = ct["lines"][0]["material_id"]
    before = env["sql"]("SELECT stock FROM materials WHERE id=?", (mid,))[0]["stock"]
    assert alm.post(f"/api/counts/{ct['id']}/apply").status_code == 403  # almacén no autoriza
    assert env["sql"]("SELECT stock FROM materials WHERE id=?", (mid,))[0]["stock"] == before
    r = ger.post(f"/api/counts/{ct['id']}/apply")
    assert r.status_code == 200 and r.json["status"] == "aplicado"
    assert env["sql"]("SELECT stock FROM materials WHERE id=?", (mid,))[0]["stock"] == before - 3
    assert env["sql"]("SELECT COUNT(*) AS n FROM movements WHERE count_id=? AND type='ajuste_neg'", (ct["id"],))[0]["n"] == 1


# ------------------------------------------------------------------ pruebas adicionales
def test_permisos_por_perfil(env):
    checks = [
        ("colab5", "GET", "/api/purchase-orders", 403), ("colab5", "GET", "/api/movements", 403),
        ("colab5", "GET", "/api/users", 403), ("almacen1", "GET", "/api/valuation", 403),
        ("almacen1", "POST", "/api/purchase-orders", 403), ("compras1", "POST", "/api/closings", 403),
        ("conta1", "POST", "/api/purchase-orders/1/receive", 403), ("gerencia1", "GET", "/api/users", 403),
        ("gerencia1", "GET", "/api/activity", 200), ("conta1", "GET", "/api/valuation", 200),
        ("compras1", "GET", "/api/reorder", 200), ("admin", "GET", "/api/users", 200),
    ]
    for user, method, path, code in checks:
        c = env["client"](user)
        r = c.open(path, method=method, json={})
        assert r.status_code == code, (user, method, path, r.status_code)
    assert env["app"].test_client().get("/api/materials").status_code == 401


def test_sin_existencia_no_entrega_ni_deja_cambios_parciales(env):
    col, jefe, alm = env["client"]("colab5"), env["client"]("colab1"), env["client"]("almacen1")
    ok, agotado = mat(env, "CON-0004"), mat(env, "ELE-0009")
    assert agotado["stock"] == 0
    r = col.post("/api/requests", json={"project_id": 1, "reason": "x", "lines": [
        {"material_id": ok["id"], "qty": 2}, {"material_id": agotado["id"], "qty": 1}]}).json
    jefe.post(f"/api/requests/{r['id']}/head", json={"approve": True})
    alm.post(f"/api/requests/{r['id']}/authorize", json={"approve": True})
    alm.post(f"/api/requests/{r['id']}/prepare")
    res = alm.post(f"/api/requests/{r['id']}/deliver", json={})
    assert res.status_code == 409 and "existencia suficiente" in res.json["error"]
    assert mat(env, "CON-0004")["stock"] == ok["stock"]  # sin cambios parciales
    # entrega parcial explícita sí procede
    lines = {l["material_id"]: l["id"] for l in env["sql"]("SELECT * FROM request_lines WHERE request_id=?", (r["id"],))}
    res = alm.post(f"/api/requests/{r['id']}/deliver", json={"quantities": {lines[agotado["id"]]: 0}})
    assert res.status_code == 200


def test_devolucion_de_herramienta(env):
    rid = env["sql"]("SELECT r.id FROM requests r JOIN request_lines l ON l.request_id=r.id JOIN materials m ON m.id=l.material_id "
                     "WHERE m.code='HER-0001'")[0]["id"]
    col, alm = env["client"]("colab8"), env["client"]("almacen1")
    line = env["sql"]("SELECT id FROM request_lines WHERE request_id=?", (rid,))[0]["id"]
    before = mat(env, "HER-0001")["stock"]
    assert col.post(f"/api/requests/{rid}/returns", json={"lines": [{"line_id": line, "qty": 2}]}).status_code == 400
    assert col.post(f"/api/requests/{rid}/returns", json={"lines": [{"line_id": line, "qty": 1}]}).status_code == 200
    assert mat(env, "HER-0001")["stock"] == before  # aún no regresa: falta que Almacén reciba
    rt = alm.get("/api/returns?status=pendiente").json[0]
    assert col.post(f"/api/returns/{rt['id']}/receive").status_code == 403
    assert alm.post(f"/api/returns/{rt['id']}/receive").status_code == 200
    assert alm.post(f"/api/returns/{rt['id']}/receive").status_code == 409
    assert mat(env, "HER-0001")["stock"] == before + 1
    assert not [t for t in alm.get("/api/tools-out").json if t["request_id"] == rid]


def test_costo_promedio_ponderado(env):
    comp, alm = env["client"]("compras1"), env["client"]("almacen1")
    env["sql"]("UPDATE materials SET stock=10, avg_cost=100 WHERE code='REF-0004'")
    m = mat(env, "REF-0004")
    po = comp.post("/api/purchase-orders", json={"supplier_id": 5, "lines": [{"material_id": m["id"], "qty": 10, "unit_price": 200}]}).json
    alm.post(f"/api/purchase-orders/{po['id']}/receive", json={"lines": [{"line_id": po["lines"][0]["id"], "qty": 10}]})
    m = mat(env, "REF-0004")
    assert m["stock"] == 20 and abs(m["avg_cost"] - 150) < 1e-6 and m["last_cost"] == 200


def test_indicadores_y_dashboard(env):
    g = env["client"]("gerencia1")
    d = g.get("/api/dashboard").json
    keys = [m["key"] for m in d["metrics"]]
    assert keys == ["dif_conteo", "compras_urgentes", "horas_entrega", "dias_cierre", "salidas_registradas", "compras_cargadas"]
    assert d["inventory_value"] > 0
    rep = g.get("/api/reports/indicators").json
    assert rep["rotation"] is not None and rep["by_department"] and rep["top_consumed"]
    col = env["client"]("colab5").get("/api/dashboard").json
    assert "metrics" not in col and "inventory_value" not in col


def test_cambio_de_contrasena_obligatorio(env):
    env["sql"]("UPDATE users SET must_change=1 WHERE username='colab3'")
    c = env["client"]("colab3")
    assert c.get("/api/materials").status_code == 403
    assert c.post("/api/me/password", json={"current": PW, "new": "corta"}).status_code == 400
    assert c.post("/api/me/password", json={"current": PW, "new": "NuevaClave2026"}).status_code == 200
    assert c.get("/api/materials").status_code == 200
    bad = env["app"].test_client().post("/api/login", json={"username": "colab3", "password": PW})
    assert bad.status_code == 401


# ---------------------------------------------------------------- etapa 1: respaldos, migraciones y servidor único

def test_e1_migraciones_registradas_y_respaldo(env, tmp_path):
    import db
    v = env["sql"]("SELECT MAX(version) v FROM schema_version")[0]["v"]
    assert v == max(m[0] for m in db.MIGRATIONS)
    f = db.backup_db(reason="prueba")
    assert os.path.exists(f)
    con = sqlite3.connect(f)
    assert con.execute("SELECT COUNT(*) FROM materials").fetchone()[0] == len(env["sql"]("SELECT id FROM materials"))
    con.close()
    assert db.daily_backup_if_needed() is not None
    assert db.daily_backup_if_needed() is None  # solo uno por día


def test_e1_reconstruir_tabla_conserva_registros(env):
    import db
    con = db.connect()
    antes = con.execute("SELECT COUNT(*) FROM movements").fetchone()[0]
    con.execute("BEGIN IMMEDIATE")
    sql = con.execute("SELECT sql FROM sqlite_master WHERE name='movements'").fetchone()[0]
    import re
    db.rebuild_table(con, "movements", re.sub(r'^CREATE TABLE "?movements"?', "CREATE TABLE {name}", sql, count=1))
    con.commit()
    assert con.execute("SELECT COUNT(*) FROM movements").fetchone()[0] == antes
    assert con.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='index' AND tbl_name='movements'").fetchone()[0] >= 2
    con.close()


def test_e1_migracion_fallida_no_deja_cambios(env):
    import db
    con = db.connect()
    db.MIGRATIONS.append((999, "falla a propósito", lambda c: (c.execute("DELETE FROM materials"), 1 / 0)))
    try:
        with pytest.raises(ZeroDivisionError):
            db.run_migrations(con)
    finally:
        db.MIGRATIONS.pop()
    assert con.execute("SELECT COUNT(*) FROM materials").fetchone()[0] > 0
    assert con.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] < 999
    con.close()


def test_e1_un_solo_servidor(env, monkeypatch):
    import json
    import time
    import db
    with open(db.lock_path(), "w", encoding="utf-8") as f:
        json.dump({"host": "otra-pc", "ip": "192.168.1.9", "port": 8080, "heartbeat": time.time()}, f)
    ok, info = db.acquire_server_lock(8080)
    assert not ok and info["host"] == "otra-pc"
    with open(db.lock_path(), "w", encoding="utf-8") as f:  # la otra PC dejó de responder
        json.dump({"host": "otra-pc", "ip": "192.168.1.9", "port": 8080, "heartbeat": time.time() - 600}, f)
    ok, info = db.acquire_server_lock(8080)
    assert ok and db.read_lock()["pid"] == os.getpid()


# ---------------------------------------------------------------- etapa 2: catálogos y configuración

def test_e2_departamentos_oficiales(env):
    meta = env["client"]("admin").get("/api/meta").json
    assert sorted(d["name"] for d in meta["departments"]) == sorted(["Administración", "Proyectos", "Controles", "Taller", "Aplicaciones"])
    # los de ejemplo siguen existiendo para el historial
    assert env["sql"]("SELECT active FROM departments WHERE name='Mantenimiento'")[0]["active"] == 0
    assert env["sql"]("SELECT COUNT(*) n FROM requests r JOIN departments d ON d.id=r.department_id WHERE d.active=0")[0]["n"] > 0


def test_e2_ubicaciones_iniciales_y_codigo(env):
    a = env["client"]("admin")
    locs = a.get("/api/locations?active=1").json
    assert len(locs) == 48 and {l["code"] for l in locs} >= {"R1-A1", "R2-B3", "R3-C2", "R4-D1"}
    assert [l["code"] for l in a.get("/api/locations?rack=3&section=b&box=2").json] == ["R3-B2"]
    # escalable: rack 5 con secciones A,B y 2 cajas
    r = a.post("/api/locations", json={"rack": 5, "sections": "A,B", "boxes": 2})
    assert r.status_code == 200 and r.json["created"] == ["R5-A1", "R5-A2", "R5-B1", "R5-B2"]
    assert a.post("/api/locations", json={"rack": 5, "section": "A", "box": 1}).status_code == 409
    loc = env["sql"]("SELECT id FROM locations WHERE code='R5-B2'")[0]["id"]
    assert a.put(f"/api/locations/{loc}", json={"active": False}).json["active"] == 0
    meta = a.get("/api/meta").json
    assert "R5-B2" not in {l["code"] for l in meta["locations"]} and "R5-B1" in {l["code"] for l in meta["locations"]}
    # solo el administrador crea ubicaciones; todos los perfiles las consultan
    assert env["client"]("almacen1").post("/api/locations", json={"rack": 6, "section": "A", "box": 1}).status_code == 403
    assert env["client"]("colab5").get("/api/locations").status_code == 200


def test_e2_empleados_alta_validaciones_y_departamento(env):
    a = env["client"]("admin")
    proy = env["sql"]("SELECT id FROM departments WHERE name='Proyectos'")[0]["id"]
    r = a.post("/api/employees", json={"name": "  Empleado   Prueba Uno ", "department_id": proy, "position": "Técnico"})
    assert r.status_code == 200 and r.json["code"].startswith("EMP-") and r.json["department"] == "Proyectos"
    assert r.json["name"] == "Empleado Prueba Uno"
    assert a.post("/api/employees", json={"name": "empleado prueba uno", "department_id": proy}).status_code == 409
    assert a.post("/api/employees", json={"name": "Sin depto"}).status_code == 400
    old = env["sql"]("SELECT id FROM departments WHERE name='Embalaje'")[0]["id"]
    assert a.post("/api/employees", json={"name": "Depto viejo", "department_id": old}).status_code == 400
    # inactivo: no aparece en las listas para movimientos nuevos, pero se conserva
    eid = r.json["id"]
    a.put(f"/api/employees/{eid}", json={"name": "Empleado Prueba Uno", "department_id": proy, "active": False})
    assert eid not in {e["id"] for e in a.get("/api/meta").json["employees"]}
    assert a.get("/api/employees").json[-1]["active"] == 0 or any(e["id"] == eid for e in a.get("/api/employees").json)
    # un colaborador no administra empleados
    assert env["client"]("colab5").post("/api/employees", json={"name": "X", "department_id": proy}).status_code == 403


def test_e2_importar_empleados_con_vista_previa(env):
    a = env["client"]("admin")
    wb = Workbook()
    ws = wb.active
    ws.append(["NOMBRE", "DEPARTAMENTO", "PUESTO", "ACTIVO", "USUARIO", "OBSERVACIONES"])
    ws.append(["Persona Ficticia A", "Taller", "Soldador", "Sí", "", "registro de prueba"])
    ws.append(["Persona Ficticia B", "Controles", "", "", "colab5", ""])
    ws.append(["Persona Ficticia A", "Taller", "", "Sí", "", ""])          # duplicado en el archivo
    ws.append(["Persona Ficticia C", "Mantenimiento", "", "Sí", "", ""])   # departamento no oficial
    ws.append(["", "Taller", "", "Sí", "", ""])                            # sin nombre
    buf = io.BytesIO(); wb.save(buf)

    def up(confirm):
        buf.seek(0)
        return a.post("/api/employees/import" + ("?confirm=1" if confirm else ""),
                      data={"file": (io.BytesIO(buf.getvalue()), "empleados.xlsx")}, content_type="multipart/form-data")
    prev = up(False).json
    assert prev["summary"] == {"found": 5, "valid": 2, "duplicates": 1, "errors": 2, "pending_fields": 4}
    assert env["sql"]("SELECT COUNT(*) n FROM employees")[0]["n"] == 0  # la vista previa no guarda
    done = up(True).json
    assert done["created"] == 2
    b = env["sql"]("SELECT e.*, u.username FROM employees e JOIN users u ON u.id=e.user_id WHERE e.name='Persona Ficticia B'")[0]
    assert b["username"] == "colab5"
    assert up(True).json["created"] == 0  # el mismo archivo no duplica


def test_e2_catalogos_configurables(env):
    a = env["client"]("admin")
    meta = a.get("/api/meta").json
    assert [x["name"] for x in meta["catalog"]["prioridades"]] == ["Baja", "Media", "Alta", "Urgente"]
    assert "PZA" in [x["name"] for x in meta["catalog"]["unidades"]]
    # sistemas y clasificaciones: los del Excel «COP Control de Gastos» de Solmei (diciembre 2026)
    assert [x["name"] for x in meta["catalog"]["sistemas"]][:2] == ["Eléctrico", "Mecánico"]
    assert [x["name"] for x in meta["catalog"]["clasificaciones_proyecto"]] == ["Job", "Servicio", "Refacción", "Póliza"]
    cp = {x["name"]: x["extra"] for x in meta["catalog"]["categorias_presupuestales"]}
    assert cp["Ganancia"] == "margen" and cp["Eléctrico"] == "costo"
    assert a.post("/api/catalog-items", json={"kind": "marcas", "name": "Marca de prueba"}).status_code == 200
    assert a.post("/api/catalog-items", json={"kind": "marcas", "name": "marca de prueba"}).status_code == 409
    assert env["client"]("almacen1").post("/api/catalog-items", json={"kind": "marcas", "name": "Otra"}).status_code == 403


def test_e2_permisos_configurables_se_validan_en_servidor(env):
    a = env["client"]("admin")
    m = a.get("/api/permissions").json["matrix"]
    assert all(m["admin"].values())
    assert m["almacen"]["registrar_salidas"] and not m["colaborador"]["registrar_salidas"]
    assert m["compras"]["ver_costos"] == m["contabilidad"]["ver_costos"] == True
    proy = env["sql"]("SELECT id FROM departments WHERE name='Proyectos'")[0]["id"]
    g = env["client"]("gerencia1")
    assert g.post("/api/employees", json={"name": "Alta por gerencia", "department_id": proy}).status_code == 200
    a.put("/api/permissions", json={"gerencia": {"admin_empleados": False}, "admin": {"ver_costos": False}})
    assert env["client"]("gerencia1").post("/api/employees", json={"name": "Otra alta", "department_id": proy}).status_code == 403
    assert "ver_costos" in a.get("/api/me").json["perms"]  # el admin no puede perder permisos
    assert "admin_empleados" not in env["client"]("gerencia1").get("/api/me").json["perms"]


def test_e2_departamentos_editables(env):
    a = env["client"]("admin")
    assert a.post("/api/catalog/departments", json={"name": "Calidad"}).status_code == 200
    dep = env["sql"]("SELECT id FROM departments WHERE name='Calidad'")[0]["id"]
    assert a.put(f"/api/catalog/departments/{dep}", json={"name": "Calidad y seguridad", "active": True}).status_code == 200
    assert "Calidad y seguridad" in [d["name"] for d in a.get("/api/meta").json["departments"]]
    a.put(f"/api/catalog/departments/{dep}", json={"name": "Calidad y seguridad", "active": False})
    assert "Calidad y seguridad" not in [d["name"] for d in a.get("/api/meta").json["departments"]]
    assert a.post("/api/catalog/departments", json={"name": "Taller"}).status_code == 409
    wb = load_workbook(io.BytesIO(a.get("/api/employees/template").data))
    instr = [r[1] for r in wb["Instrucciones"].iter_rows(values_only=True) if r[0] == "DEPARTAMENTO"][0]
    assert "Taller" in instr and "Calidad" not in instr and "Embalaje" not in instr


# ---------------------------------------------------------------- etapa 3A: materiales, ubicaciones y QR

def loc_id(env, code):
    return env["sql"]("SELECT id FROM locations WHERE code=?", (code,))[0]["id"]


def test_e3a_ubicar_y_transferir_sin_cambiar_total(env):
    a = env["client"]("almacen1")
    m = mat(env, "ELE-0004")
    total = m["stock"]
    assert total >= 4
    # al migrar, toda la existencia queda pendiente de ubicar
    d = a.get(f"/api/materials/{m['id']}").json
    assert d["pending_location"] == total and d["stock_by_location"] == []
    r = a.post("/api/transfers", json={"material_id": m["id"], "qty": 3, "to_location_id": loc_id(env, "R1-A1"), "token": "t1"})
    assert r.status_code == 200 and r.json["folio"].startswith("TRF-")
    # doble clic: el mismo formulario no se registra dos veces
    assert a.post("/api/transfers", json={"material_id": m["id"], "qty": 3, "to_location_id": loc_id(env, "R1-A1"), "token": "t1"}).status_code == 409
    r = a.post("/api/transfers", json={"material_id": m["id"], "qty": 1, "from_location_id": loc_id(env, "R1-A1"),
                                       "to_location_id": loc_id(env, "R3-B2")})
    assert r.status_code == 200
    d = a.get(f"/api/materials/{m['id']}").json
    assert d["stock"] == total
    assert {x["code"]: x["qty"] for x in d["stock_by_location"]} == {"R1-A1": 2, "R3-B2": 1}
    assert d["pending_location"] == total - 3
    movs = env["sql"]("SELECT type, loc_before, loc_after, total_cost, synced FROM movements WHERE group_folio=? ORDER BY id",
                      (r.json["folio"],))
    assert [(x["type"], x["loc_before"], x["loc_after"]) for x in movs] == [("transferencia_sal", 2 + 1, 2), ("transferencia_ent", 0, 1)]
    assert all(x["total_cost"] == 0 and x["synced"] == 2 for x in movs)  # internas: no van a CONTPAQi
    # no se puede sacar más de lo que hay en una ubicación
    r = a.post("/api/transfers", json={"material_id": m["id"], "qty": 5, "from_location_id": loc_id(env, "R3-B2"),
                                       "to_location_id": loc_id(env, "R1-A1")})
    assert r.status_code == 409 and "R3-B2" in r.json["error"]
    # una ubicación con existencias no se puede deshabilitar
    adm = env["client"]("admin")
    assert adm.put(f"/api/locations/{loc_id(env, 'R3-B2')}", json={"active": False}).status_code == 400
    # el colaborador consulta pero no mueve material
    assert env["client"]("colab5").post("/api/transfers", json={"material_id": m["id"], "qty": 1,
                                                                "to_location_id": loc_id(env, "R1-A2")}).status_code == 403


def test_e3a_salida_sin_ubicacion_no_toma_de_racks(env):
    """Una salida sin ubicación solo puede usar lo pendiente de ubicar; nunca reparte entre racks por su cuenta."""
    alm = env["client"]("almacen1")
    m = mat(env, "CON-0004")
    alm.post("/api/transfers", json={"material_id": m["id"], "qty": m["stock"], "to_location_id": loc_id(env, "R2-A1")})
    col, jefe = env["client"]("colab5"), env["client"]("colab1")
    r = new_request(col, m["id"], 5).json
    jefe.post(f"/api/requests/{r['id']}/head", json={"approve": True})
    alm.post(f"/api/requests/{r['id']}/authorize", json={"approve": True})
    alm.post(f"/api/requests/{r['id']}/prepare")
    bad = alm.post(f"/api/requests/{r['id']}/deliver", json={})
    assert bad.status_code == 409 and "rack" in bad.json["error"]
    line = env["sql"]("SELECT id FROM request_lines WHERE request_id=?", (r["id"],))[0]["id"]
    ok = alm.post(f"/api/requests/{r['id']}/deliver", json={"locations": {str(line): loc_id(env, "R2-A1")}})
    assert ok.status_code == 200
    d = alm.get(f"/api/materials/{m['id']}").json
    assert d["stock"] == m["stock"] - 5 and d["stock_by_location"][0]["qty"] == m["stock"] - 5


def test_e3a_filtros_combinados_por_ubicacion(env):
    a = env["client"]("almacen1")
    m1, m2 = mat(env, "ELE-0004"), mat(env, "ELE-0005")
    a.post("/api/transfers", json={"material_id": m1["id"], "qty": 1, "to_location_id": loc_id(env, "R3-B2")})
    a.post("/api/transfers", json={"material_id": m2["id"], "qty": 1, "to_location_id": loc_id(env, "R3-B1")})
    res = a.get("/api/materials?rack=3&section=B&box=2").json
    assert [x["code"] for x in res] == ["ELE-0004"]
    assert [x["code"] for x in a.get("/api/materials?location=r3-b1").json] == ["ELE-0005"]
    assert {x["code"] for x in a.get("/api/materials?rack=3&section=B").json} == {"ELE-0004", "ELE-0005"}
    assert a.get("/api/materials?rack=3&section=B&box=2&description=inexistente").json == []
    ag = a.get("/api/materials?status=agotado").json
    assert all(x["stock"] <= 0 and x["availability"] == "agotado" for x in ag)
    assert all(x["pending_location"] > 0 for x in a.get("/api/materials?status=sin_ubicar").json)


def test_e3a_ficha_fotos_qr_y_etiquetas(env):
    a = env["client"]("almacen1")
    m = mat(env, "ELE-0004")
    png = (b"\x89PNG\r\n\x1a\n" + b"0" * 50)
    r = a.post(f"/api/materials/{m['id']}/photos", data={"kind": "principal", "photos": [(io.BytesIO(png), "a.png"), (io.BytesIO(png), "b.png")]},
               content_type="multipart/form-data")
    assert r.status_code == 200 and len(r.json["photos"]) == 2
    a.post(f"/api/materials/{m['id']}/photos", data={"kind": "etiqueta", "photos": [(io.BytesIO(png), "e.png")]}, content_type="multipart/form-data")
    d = a.get(f"/api/materials/{m['id']}").json
    assert [p["kind"] for p in d["photos"]] == ["principal", "adicional", "etiqueta"]
    assert d["main_photo"] == d["photos"][0]["file"]
    # el colaborador ve la ficha completa (sin costos) pero no edita
    col = env["client"]("colab5")
    dc = col.get(f"/api/materials/{m['id']}").json
    assert "avg_cost" not in dc and dc["photos"] and "stock_by_location" in dc
    assert col.put(f"/api/materials/{m['id']}", json={"description": "x"}).status_code == 403
    assert col.post(f"/api/materials/{m['id']}/photos", data={"photos": [(io.BytesIO(png), "c.png")]}, content_type="multipart/form-data").status_code == 403
    # QR con enlace fijo a la ficha
    env["client"]("admin").put("/api/settings", json={"url_base": "http://192.168.100.41:8080"})
    assert a.get(f"/api/materials/{m['id']}").json["qr_url"] == f"http://192.168.100.41:8080/m/{m['id']}"
    r = a.get(f"/m/{m['id']}")
    assert r.status_code == 302 and r.headers["Location"].endswith(f"/#/catalogo/{m['id']}")
    html = a.get(f"/api/labels/materials?ids={m['id']},{mat(env, 'ELE-0005')['id']}").data.decode()
    assert html.count('class="lb"') == 2 and "ELE-0004" in html and "logo-marca.png" in html


def test_e3a_campos_nuevos_del_material(env):
    a = env["client"]("almacen1")
    r = a.post("/api/materials", json={"code": "prb-001", "description": "Material de prueba", "unit": "pza",
                                       "part_number": "LC1D25", "brand": "Marca X", "specs": "220V", "condition": "Nuevo",
                                       "min_stock": 2, "max_stock": 10})
    assert r.status_code == 200 and r.json["code"] == "PRB-001" and r.json["unit"] == "PZA"
    assert r.json["part_number"] == "LC1D25" and r.json["availability"] == "agotado"
    assert [x["code"] for x in a.get("/api/materials?part_number=lc1d").json] == ["PRB-001"]
    assert a.post("/api/materials", json={"code": "PRB-001", "description": "dup", "unit": "PZA"}).status_code == 409


# ---------------------------------------------------------------- etapa 3B: almacén (pruebas 1 a 5, 13 y 15 del documento)

def emp(env, name="Empleado Ficticio Almacén", dept="Taller"):
    a = env["client"]("admin")
    d = env["sql"]("SELECT id FROM departments WHERE name=?", (dept,))[0]["id"]
    r = a.post("/api/employees", json={"name": name, "department_id": d, "position": "Técnico"})
    assert r.status_code == 200, r.json
    a.get("/api/meta")
    return r.json


def nuevo_material(env, code="PRB-ALM"):
    r = env["client"]("almacen1").post("/api/materials", json={"code": code, "description": "Material ficticio de prueba", "unit": "PZA"})
    assert r.status_code == 200
    return r.json


def ms(env, mid):
    d = env["client"]("almacen1").get(f"/api/materials/{mid}").json
    return d["stock"], {x["code"]: x["qty"] for x in d["stock_by_location"]}


def test_e3b_pruebas_1_a_5_entrada_salida_devolucion_transferencia_insuficiente(env):
    alm = env["client"]("almacen1")
    adm = env["client"]("admin")
    e = emp(env)
    m = nuevo_material(env)
    # Prueba 1: entrada de 10 piezas en R1-A1 (ajuste autorizado: la registra el administrador)
    r = adm.post("/api/warehouse/entries", json={"entry_type": "Entrada por inventario inicial", "material_id": m["id"], "qty": 10,
                                                 "location_id": loc_id(env, "R1-A1"), "staff_id": e["id"], "unit_cost": 5, "token": "p1"})
    assert r.status_code == 200, r.json
    assert ms(env, m["id"]) == (10, {"R1-A1": 10})
    # Almacén no puede hacer ajustes ni inventario inicial; las compras van por su orden
    assert alm.post("/api/warehouse/entries", json={"entry_type": "Entrada por ajuste autorizado", "material_id": m["id"], "qty": 1,
                                                    "location_id": loc_id(env, "R1-A1"), "staff_id": e["id"]}).status_code == 403
    assert alm.post("/api/warehouse/entries", json={"entry_type": "Entrada por compra", "material_id": m["id"], "qty": 1,
                                                    "location_id": loc_id(env, "R1-A1"), "staff_id": e["id"]}).status_code == 400
    # Prueba 2: salida de 3 piezas de R1-A1, con empleado responsable y sin proyecto
    r = alm.post("/api/warehouse/exits", json={"material_id": m["id"], "qty": 3, "location_id": loc_id(env, "R1-A1"),
                                               "staff_id": e["id"], "token": "p2"})
    assert r.status_code == 200, r.json
    assert r.json["employee_name"] == e["name"] and r.json["department"] == "Taller" and r.json["project_id"] is None
    assert (r.json["loc_before"], r.json["loc_after"], r.json["stock_after"]) == (10, 7, 7)
    assert ms(env, m["id"]) == (7, {"R1-A1": 7})
    salida = r.json["id"]
    # Prueba 3: devolución de 2 piezas en buen estado
    r = alm.post("/api/warehouse/returns", json={"material_id": m["id"], "qty": 2, "staff_id": e["id"], "condition": "Buen estado",
                                                 "location_id": loc_id(env, "R1-A1"), "origin_movement_id": salida, "token": "p3"})
    assert r.status_code == 200 and r.json["reintegrated"]
    assert ms(env, m["id"]) == (9, {"R1-A1": 9})
    # no se puede devolver más de lo retirado en esa salida (quedan 1)
    assert alm.post("/api/warehouse/returns", json={"material_id": m["id"], "qty": 2, "staff_id": e["id"], "condition": "Buen estado",
                                                    "location_id": loc_id(env, "R1-A1"), "origin_movement_id": salida}).status_code == 409
    # dañado: queda separado, no suma a la existencia
    r = alm.post("/api/warehouse/returns", json={"material_id": m["id"], "qty": 1, "staff_id": e["id"], "condition": "Dañado",
                                                 "origin_movement_id": salida})
    assert r.status_code == 200 and not r.json["reintegrated"]
    assert ms(env, m["id"])[0] == 9
    assert alm.get("/api/warehouse/damaged").json[0]["condition"] == "Dañado"
    # Prueba 4: transferir 4 de R1-A1 a R3-B2
    r = alm.post("/api/transfers", json={"material_id": m["id"], "qty": 4, "from_location_id": loc_id(env, "R1-A1"),
                                         "to_location_id": loc_id(env, "R3-B2"), "staff_id": e["id"]})
    assert r.status_code == 200
    assert ms(env, m["id"]) == (9, {"R1-A1": 5, "R3-B2": 4})
    # Prueba 5: retirar 6 de R1-A1 (solo hay 5) se impide
    r = alm.post("/api/warehouse/exits", json={"material_id": m["id"], "qty": 6, "location_id": loc_id(env, "R1-A1"), "staff_id": e["id"]})
    assert r.status_code == 409 and "R1-A1" in r.json["error"] and "5" in r.json["error"]
    assert ms(env, m["id"]) == (9, {"R1-A1": 5, "R3-B2": 4})


def test_e3b_validaciones_de_salida(env):
    alm = env["client"]("almacen1")
    e = emp(env)
    m = nuevo_material(env)
    env["client"]("admin").post("/api/warehouse/entries", json={"entry_type": "Entrada por inventario inicial", "material_id": m["id"],
                                                                "qty": 5, "location_id": loc_id(env, "R2-A1"), "staff_id": e["id"]})
    base = {"material_id": m["id"], "location_id": loc_id(env, "R2-A1"), "staff_id": e["id"]}
    assert alm.post("/api/warehouse/exits", json={**base, "qty": 0}).status_code == 400
    assert alm.post("/api/warehouse/exits", json={**base, "qty": -1}).status_code == 400
    assert alm.post("/api/warehouse/exits", json={**base, "qty": 1.5}).status_code == 400  # PZA no admite decimales
    assert alm.post("/api/warehouse/exits", json={**base, "qty": 1, "staff_id": None}).status_code == 400
    assert alm.post("/api/warehouse/exits", json={**base, "qty": 1, "location_id": loc_id(env, "R4-D3")}).status_code == 409
    # empleado inactivo
    a = env["client"]("admin")
    a.put(f"/api/employees/{e['id']}", json={"name": e["name"], "department_id": e["department_id"], "active": False})
    r = alm.post("/api/warehouse/exits", json={**base, "qty": 1})
    assert r.status_code == 400 and "inactivo" in r.json["error"]
    # el colaborador no registra salidas
    assert env["client"]("colab5").post("/api/warehouse/exits", json={**base, "qty": 1}).status_code == 403


def test_e3b_prueba_15_simultaneas_y_doble_envio(env):
    import threading
    alm1, alm2 = env["client"]("almacen1"), env["client"]("almacen2")
    e = emp(env)
    m = nuevo_material(env)
    env["client"]("admin").post("/api/warehouse/entries", json={"entry_type": "Entrada por inventario inicial", "material_id": m["id"],
                                                                "qty": 5, "location_id": loc_id(env, "R1-A1"), "staff_id": e["id"]})
    res, bar = [], threading.Barrier(2)

    def go(cl):
        bar.wait()
        res.append(cl.post("/api/warehouse/exits", json={"material_id": m["id"], "qty": 4, "location_id": loc_id(env, "R1-A1"),
                                                         "staff_id": e["id"]}).status_code)
    ts = [threading.Thread(target=go, args=(c,)) for c in (alm1, alm2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(res) == [200, 409]
    assert ms(env, m["id"]) == (1, {"R1-A1": 1})
    # el mismo formulario enviado dos veces genera un solo movimiento
    body = {"material_id": m["id"], "qty": 1, "location_id": loc_id(env, "R1-A1"), "staff_id": e["id"], "token": "dup-1"}
    env["client"]("admin").post("/api/warehouse/entries", json={"entry_type": "Entrada por inventario inicial", "material_id": m["id"],
                                                                "qty": 3, "location_id": loc_id(env, "R1-A1"), "staff_id": e["id"]})
    assert alm1.post("/api/warehouse/exits", json=body).status_code == 200
    assert alm1.post("/api/warehouse/exits", json=body).status_code == 409
    assert env["sql"]("SELECT COUNT(*) n FROM movements WHERE material_id=? AND type='salida'", (m["id"],))[0]["n"] == 2
    assert env["sql"]("SELECT MIN(qty) q FROM material_stock")[0]["q"] >= 0


def test_e3b_prueba_13_control_diario_y_cierre(env):
    alm = env["client"]("almacen1")
    e = emp(env)
    m = nuevo_material(env)
    adm = env["client"]("admin")
    adm.post("/api/warehouse/entries", json={"entry_type": "Entrada por inventario inicial", "material_id": m["id"], "qty": 10,
                                             "location_id": loc_id(env, "R1-A1"), "staff_id": e["id"]})
    alm.post("/api/warehouse/exits", json={"material_id": m["id"], "qty": 2, "location_id": loc_id(env, "R1-A1"), "staff_id": e["id"]})
    alm.post("/api/warehouse/returns", json={"material_id": m["id"], "qty": 1, "staff_id": e["id"], "condition": "Nuevo",
                                             "location_id": loc_id(env, "R1-A2")})
    alm.post("/api/transfers", json={"material_id": m["id"], "qty": 3, "from_location_id": loc_id(env, "R1-A1"), "to_location_id": loc_id(env, "R2-B1")})
    d = alm.get("/api/warehouse/daily").json
    assert d["counts"]["entradas"] >= 1 and d["counts"]["salidas"] >= 1 and d["counts"]["devoluciones"] >= 1 and d["counts"]["transferencias"] >= 1
    pm = [x for x in d["per_material"] if x["code"] == "PRB-ALM"][0]
    assert (pm["entradas"], pm["salidas"], pm["devoluciones"], pm["unit"]) == (10, 2, 1, "PZA")
    assert all(x["code"] for x in d["movements"])
    only = alm.get(f"/api/warehouse/daily?staff_id={e['id']}").json["movements"]
    assert only and all(x["staff_id"] == e["id"] for x in only)
    assert alm.get("/api/export/diario").data[:2] == b"PK"
    assert alm.post("/api/warehouse/daily-closing", json={"incidents": "Ninguna", "notes": "Revisión de prueba"}).status_code == 200
    assert alm.post("/api/warehouse/daily-closing", json={}).status_code == 409
    # el cierre no impide operar
    assert alm.post("/api/warehouse/exits", json={"material_id": m["id"], "qty": 1, "location_id": loc_id(env, "R1-A1"), "staff_id": e["id"]}).status_code == 200
    from datetime import date as _d
    assert alm.post(f"/api/warehouse/daily-closing/{_d.today().isoformat()}/reopen", json={"reason": "x"}).status_code == 403
    assert adm.post(f"/api/warehouse/daily-closing/{_d.today().isoformat()}/reopen", json={"reason": "Corrección"}).status_code == 200


def test_e3b_reversion_y_conteo_por_ubicacion(env):
    alm, adm = env["client"]("almacen1"), env["client"]("admin")
    e = emp(env)
    m = nuevo_material(env)
    adm.post("/api/warehouse/entries", json={"entry_type": "Entrada por inventario inicial", "material_id": m["id"], "qty": 8,
                                             "location_id": loc_id(env, "R4-A1"), "staff_id": e["id"]})
    s = alm.post("/api/warehouse/exits", json={"material_id": m["id"], "qty": 2, "location_id": loc_id(env, "R4-A1"), "staff_id": e["id"]}).json
    assert alm.post(f"/api/movements/{s['id']}/reverse", json={"reason": "error de captura"}).status_code == 403
    assert adm.post(f"/api/movements/{s['id']}/reverse", json={"reason": "error de captura"}).status_code == 200
    assert adm.post(f"/api/movements/{s['id']}/reverse", json={"reason": "otra vez"}).status_code == 409
    assert ms(env, m["id"]) == (8, {"R4-A1": 8})
    # conteo del rack 4: no cambia nada hasta que se autoriza
    c = alm.post("/api/counts", json={"rack": 4}).json
    lines = [l for l in c["lines"] if l["code"] == "PRB-ALM"]
    assert len(lines) == 1 and lines[0]["location_code"] == "R4-A1" and lines[0]["system_qty"] == 8
    alm.put(f"/api/counts/{c['id']}/lines", json={"lines": [{"id": l["id"], "counted_qty": l["system_qty"] - (1 if l["code"] == "PRB-ALM" else 0),
                                                              "condition": "Buen estado"} for l in c["lines"]]})
    assert ms(env, m["id"]) == (8, {"R4-A1": 8})
    assert alm.post(f"/api/counts/{c['id']}/submit").status_code == 200
    assert adm.post(f"/api/counts/{c['id']}/apply").status_code == 200
    assert ms(env, m["id"]) == (7, {"R4-A1": 7})


# ---------------------------------------------------------------- etapa 6: Inventario Actual Global de CONTPAQi (prueba 10)

def reporte_contpaqi(filas):
    """Arma un archivo con la misma estructura del reporte de CONTPAQi Comercial Premium (datos ficticios)."""
    wb = Workbook()
    ws = wb.active
    ws.append(["CONTPAQ i", None, None, None, None, None, "EMPRESA FICTICIA", None, None, None, None, None, None, datetime(2026, 12, 15)])
    ws.append(["Moneda: Peso Mexicano", None, None, None, None, None, "I N V E N T A R I O  A C T U A L  G L O B A L"])
    ws.append([])
    ws.append(["Del: 01/ENE/2026 Al: 15/DIC/2026"])
    ws.append([None, None, None, None, None, "EN UNIDADES", None, None, None, "EN IMPORTES (COSTO HISTORICO)"])
    ws.append([None, "Producto", "Nombre", "Método Costeo", " ", "Inventario Inicial", "Entradas", "Salidas", "Existencia",
               "Inventario Inicial", "Entradas", "Salidas", "Inventario Final", "Error"])
    for code, name, unit, qty, value, err in filas:
        ws.append([None, code, name, "Costo Promedio", unit, 0, qty if isinstance(qty, str) else max(qty, 0), 0, qty, 0, value, 0, value, err])
    ws.append([None, None, None, "Total:"])
    ws.append(["Errores de existencias o costos:"])
    ws.append([None, "(3)  Existencias negativas"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_e6_prueba_10_conciliacion_inventario_actual_global(env):
    adm, alm = env["client"]("admin"), env["client"]("almacen1")
    e = emp(env)
    ids = {}
    for code in ("FIC-001", "FIC-002", "FIC-003", "FIC-004", "FIC-005"):
        ids[code] = alm.post("/api/materials", json={"code": code, "description": f"Ficticio {code}", "unit": "PZA"}).json["id"]
    serv = alm.post("/api/materials", json={"code": "FIC-SRV", "description": "Servicio ficticio", "unit": "(N)"}).json["id"]
    # FIC-002 ya tiene 15 en la app (inventario inicial en R2-C1) y foto; FIC-003 tiene 8 sin ubicar
    adm.post("/api/warehouse/entries", json={"entry_type": "Entrada por inventario inicial", "material_id": ids["FIC-002"], "qty": 15,
                                             "location_id": loc_id(env, "R2-C1"), "staff_id": e["id"], "unit_cost": 10})
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 40
    alm.post(f"/api/materials/{ids['FIC-002']}/photos", data={"kind": "principal", "photos": [(io.BytesIO(png), "f.png")]}, content_type="multipart/form-data")
    env["sql"]("UPDATE movements SET synced=1")  # todo lo anterior ya se envió a CONTPAQi
    raw = reporte_contpaqi([("FIC-001", "Ficticio 1", "PZA", 12, 120.0, ""),      # positiva desde 0
                            ("FIC-002", "Ficticio 2", "PZA", 20, 200.0, ""),      # 15 → 20
                            ("FIC-003", "Ficticio 3", "PZA", 0, 0, ""),           # sin diferencia
                            ("FIC-004", "Ficticio 4", "PZA", -3, 0, "(3)"),       # negativa en CONTPAQi
                            ("FIC-005", "Ficticio 5", "PZA", "x", 0, ""),         # inválida
                            ("NO-EXISTE", "No está en la app", "PZA", 4, 40.0, ""),
                            ("FIC-SRV", "Servicio", "(N)", 2, 500.0, ""),
                            ("DUP-1", "Duplicado", "PZA", 1, 1.0, ""), ("DUP-1", "Duplicado", "PZA", 1, 1.0, "")])
    up = lambda: adm.post("/api/contpaqi/inventory/preview", data={"file": (io.BytesIO(raw), "inventario.xlsx")}, content_type="multipart/form-data")
    antes = env["sql"]("SELECT COUNT(*) n FROM movements")[0]["n"]
    r = up()
    assert r.status_code == 200, r.json
    p = r.json
    assert p["cutoff_date"] == "2026-12-15" and p["processed"] == 9
    st = {l["code"]: l["status"] for l in p["lines"]}
    assert st["FIC-001"] == "diferencia_positiva" and st["FIC-002"] == "diferencia_positiva" and st["FIC-003"] == "sin_diferencia"
    assert st["FIC-004"] == "negativo_a_cero" and st["FIC-005"] == "invalido" and st["NO-EXISTE"] == "no_encontrado"
    assert st["DUP-1"] == "duplicado"
    srv = [l for l in p["lines"] if l["code"] == "FIC-SRV"][0]
    assert srv["needs_decision"] == 1
    l2 = [l for l in p["lines"] if l["code"] == "FIC-002"][0]
    assert (l2["qty_app"], l2["qty_contpaqi"], l2["diff"]) == (15, 20, 5)
    # la vista previa no cambia nada
    assert env["sql"]("SELECT COUNT(*) n FROM movements")[0]["n"] == antes
    # aplicar requiere autorización
    assert alm.post(f"/api/contpaqi/inventory/{p['id']}/apply", json={}).status_code == 403
    r = adm.post(f"/api/contpaqi/inventory/{p['id']}/apply", json={"non_inventoriable": [srv["id"]]})
    assert r.status_code == 200, r.json
    assert ms(env, ids["FIC-001"]) == (12, {})                # entra como «sin ubicar»
    assert ms(env, ids["FIC-002"]) == (20, {"R2-C1": 15})     # ubicación y foto se conservan; +5 sin ubicar
    assert alm.get(f"/api/materials/{ids['FIC-002']}").json["photos"]
    assert env["sql"]("SELECT inventoriable FROM materials WHERE id=?", (serv,))[0]["inventoriable"] == 0
    assert env["sql"]("SELECT stock FROM materials WHERE id=?", (serv,))[0]["stock"] == 0
    # no se duplican materiales ni se crean entradas de compra; los ajustes no regresan a CONTPAQi
    assert env["sql"]("SELECT COUNT(*) n FROM materials WHERE code IN ('NO-EXISTE','DUP-1')")[0]["n"] == 0
    movs = env["sql"]("SELECT type, synced, entry_type FROM movements WHERE id>?", (antes,))
    assert len(movs) == 2 and all(m["synced"] == 2 and m["type"] != "entrada" and m["entry_type"] == "Conciliación CONTPAQi" for m in movs)
    # el mismo archivo no se aplica dos veces
    assert up().status_code == 409
    assert env["sql"]("SELECT COUNT(*) n FROM movements")[0]["n"] == antes + 2
    hist = adm.get("/api/contpaqi/inventory").json[0]
    assert hist["status"] == "aplicada" and hist["updated"] == 2 and hist["cutoff_date"] == "2026-12-15"


def test_e6_pendientes_locales_y_negativa_en_rack(env):
    adm, alm = env["client"]("admin"), env["client"]("almacen1")
    e = emp(env)
    a = alm.post("/api/materials", json={"code": "FIC-A", "description": "Ficticio A", "unit": "PZA"}).json["id"]
    b = alm.post("/api/materials", json={"code": "FIC-B", "description": "Ficticio B", "unit": "PZA"}).json["id"]
    for mid in (a, b):
        adm.post("/api/warehouse/entries", json={"entry_type": "Entrada por inventario inicial", "material_id": mid, "qty": 10,
                                                 "location_id": loc_id(env, "R1-B1"), "staff_id": e["id"], "unit_cost": 1})
    env["sql"]("UPDATE movements SET synced=1 WHERE material_id=?", (b,))  # A tiene movimientos sin enviar
    raw = reporte_contpaqi([("FIC-A", "A", "PZA", 7, 7.0, ""), ("FIC-B", "B", "PZA", 6, 6.0, "")])
    p = adm.post("/api/contpaqi/inventory/preview", data={"file": (io.BytesIO(raw), "inv2.xlsx")}, content_type="multipart/form-data").json
    st = {l["code"]: l for l in p["lines"]}
    assert st["FIC-A"]["status"] == "pendiente_revision" and "sin enviar" in st["FIC-A"]["reason"]
    assert st["FIC-B"]["status"] == "diferencia_negativa"
    r = adm.post(f"/api/contpaqi/inventory/{p['id']}/apply", json={}).json
    b_line = [l for l in r["lines"] if l["code"] == "FIC-B"][0]
    assert b_line["status"] == "pendiente_revision" and "ubicación" in b_line["reason"]   # no saca de racks por su cuenta
    assert ms(env, b) == (10, {"R1-B1": 10}) and ms(env, a) == (10, {"R1-B1": 10})


def test_e6_relacion_manual_de_columnas(env):
    adm = env["client"]("admin")
    m = env["client"]("almacen1").post("/api/materials", json={"code": "FIC-M", "description": "M", "unit": "PZA"}).json
    wb = Workbook(); ws = wb.active
    ws.append(["Clave art", "Artículo", "Cant"]); ws.append(["FIC-M", "M", 3])
    buf = io.BytesIO(); wb.save(buf)
    r = adm.post("/api/contpaqi/inventory/preview", data={"file": (io.BytesIO(buf.getvalue()), "otro.xlsx")}, content_type="multipart/form-data").json
    assert r["needs_mapping"] and r["headers"] == ["Clave art", "Artículo", "Cant"]
    import json as _j
    r = adm.post("/api/contpaqi/inventory/preview", data={"file": (io.BytesIO(buf.getvalue()), "otro.xlsx"),
                                                          "mapping": _j.dumps({"code": 0, "description": 1, "qty": 2})}, content_type="multipart/form-data").json
    assert r["lines"][0]["status"] == "diferencia_positiva" and r["lines"][0]["diff"] == 3


# ---------------------------------------------------------------- etapa 3C: solicitudes con reserva

def test_e3c_reserva_entrega_parcial_y_cancelacion(env):
    col, jefe, alm = env["client"]("colab5"), env["client"]("colab1"), env["client"]("almacen1")
    m = mat(env, "CON-0004")
    stock = m["stock"]
    r = col.post("/api/requests", json={"reason": "Uso general en taller", "lines": [{"material_id": m["id"], "qty": 6}]}).json
    assert r["project_id"] is None
    jefe.post(f"/api/requests/{r['id']}/head", json={"approve": True})
    alm.post(f"/api/requests/{r['id']}/authorize", json={"approve": True})
    # autorizar aparta, pero no baja la existencia física
    d = alm.get(f"/api/materials/{m['id']}").json
    assert d["stock"] == stock and d["reserved"] == 6 and d["available"] == stock - 6
    # una salida directa no puede tomar lo apartado
    e = emp(env)
    loc = loc_id(env, "R1-C1")
    alm.post("/api/transfers", json={"material_id": m["id"], "qty": stock, "to_location_id": loc})
    big = alm.post("/api/warehouse/exits", json={"material_id": m["id"], "qty": stock - 5, "location_id": loc, "staff_id": e["id"]})
    assert big.status_code == 409 and "reservadas" in big.json["error"]
    alm.post(f"/api/requests/{r['id']}/prepare")
    line = env["sql"]("SELECT id FROM request_lines WHERE request_id=?", (r["id"],))[0]["id"]
    p1 = alm.post(f"/api/requests/{r['id']}/deliver", json={"quantities": {str(line): 4}, "locations": {str(line): loc}})
    assert p1.status_code == 200 and p1.json["status"] == "entregada_parcial"
    d = alm.get(f"/api/materials/{m['id']}").json
    assert d["stock"] == stock - 4 and d["reserved"] == 2
    # se cancela el resto: libera lo apartado y no toca lo ya entregado
    assert env["client"]("colab9").post(f"/api/requests/{r['id']}/cancel", json={"reason": "x"}).status_code == 403
    c = col.post(f"/api/requests/{r['id']}/cancel", json={"reason": "Ya no se necesita"})
    assert c.status_code == 200 and c.json["status"] == "cancelada"
    d = alm.get(f"/api/materials/{m['id']}").json
    assert d["stock"] == stock - 4 and d["reserved"] == 0


def test_e3c_completar_entrega_parcial(env):
    col, jefe, alm = env["client"]("colab5"), env["client"]("colab1"), env["client"]("almacen1")
    m = mat(env, "CON-0004")
    r = new_request(col, m["id"], 5).json
    jefe.post(f"/api/requests/{r['id']}/head", json={"approve": True})
    alm.post(f"/api/requests/{r['id']}/authorize", json={"approve": True})
    alm.post(f"/api/requests/{r['id']}/prepare")
    line = env["sql"]("SELECT id FROM request_lines WHERE request_id=?", (r["id"],))[0]["id"]
    alm.post(f"/api/requests/{r['id']}/deliver", json={"quantities": {str(line): 2}})
    done = alm.post(f"/api/requests/{r['id']}/deliver", json={})
    assert done.status_code == 200 and done.json["status"] == "entregada" and done.json["lines"][0]["delivered_qty"] == 5
    assert alm.get(f"/api/materials/{m['id']}").json["reserved"] == 0
    assert alm.post(f"/api/requests/{r['id']}/cancel", json={"reason": "x"}).status_code == 409
    # rechazar antes de autorizar no deja reservas
    r2 = new_request(col, m["id"], 1).json
    jefe.post(f"/api/requests/{r2['id']}/head", json={"approve": False, "reason": "No"})
    assert alm.get(f"/api/materials/{m['id']}").json["reserved"] == 0


def test_e3c_solicitud_a_nombre_de_empleado(env):
    a = env["client"]("almacen1")
    e = emp(env, "Empleado Ficticio Solicitante", "Controles")
    m = mat(env, "CON-0004")
    r = a.post("/api/requests", json={"reason": "Pide en ventanilla", "staff_id": e["id"], "lines": [{"material_id": m["id"], "qty": 1}]})
    assert r.status_code == 201 and r.json["staff_name"] == e["name"] and r.json["department"] == "Controles"
    # un colaborador no puede registrar a nombre de otro
    assert env["client"]("colab5").post("/api/requests", json={"reason": "x", "staff_id": e["id"],
                                                               "lines": [{"material_id": m["id"], "qty": 1}]}).status_code == 403


# ---------------------------------------------------------------- etapa 4: herramientas (pruebas 7 y 8)

def test_e4_pruebas_7_y_8_prestamo_y_devolucion(env):
    adm, alm = env["client"]("admin"), env["client"]("almacen1")
    e = emp(env, "Empleado Ficticio Campo", "Proyectos")
    r = alm.post("/api/tools", json={"name": "Taladro inalámbrico", "brand": "Marca X", "code": "TAL-01", "quantity": 2,
                                     "location_id": loc_id(env, "R4-D1"), "accessories": "2 baterías, cargador"})
    assert r.status_code == 200 and len(r.json["ids"]) == 2
    t1, t2 = r.json["ids"]
    assert {x["code"] for x in alm.get("/api/tools").json} >= {"TAL-01-01", "TAL-01-02"}
    from datetime import date as _d, timedelta as _td
    due = (_d.today() + _td(days=3)).isoformat()
    # Prueba 7: préstamo
    ln = alm.post("/api/tool-loans", json={"tool_id": t1, "staff_id": e["id"], "due_date": due, "condition": "Buen estado",
                                           "accessories": "2 baterías", "token": "pr-1"})
    assert ln.status_code == 200, ln.json
    assert alm.post("/api/tool-loans", json={"tool_id": t1, "staff_id": e["id"], "due_date": due, "token": "pr-1"}).status_code == 409
    assert alm.post("/api/tool-loans", json={"tool_id": t1, "staff_id": e["id"], "due_date": due}).status_code == 409  # ya no está disponible
    t = alm.get(f"/api/tools/{t1}").json
    assert t["status"] == "prestada" and t["holder"] == e["name"] and t["holder_department"] == "Proyectos"
    assert [x["code"] for x in alm.get("/api/tools?status=disponible").json] == ["TAL-01-02"]
    hist = alm.get(f"/api/tool-loans?staff_id={e['id']}").json
    assert hist[0]["code"] == "TAL-01-01" and hist[0]["status"] == "abierto"
    # Prueba 8: devolución en buen estado
    rt = alm.post(f"/api/tool-loans/{ln.json['id']}/return", json={"condition": "Buen estado", "location_id": loc_id(env, "R4-D2")})
    assert rt.status_code == 200
    assert alm.post(f"/api/tool-loans/{ln.json['id']}/return", json={"condition": "Buen estado"}).status_code == 409
    t = alm.get(f"/api/tools/{t1}").json
    assert t["status"] == "disponible" and t["location_code"] == "R4-D2" and len(t["loans"]) == 1 and len(t["events"]) >= 3


def test_e4_estatus_vencidas_y_permisos(env):
    adm, alm = env["client"]("admin"), env["client"]("almacen1")
    e = emp(env)
    tid = alm.post("/api/tools", json={"name": "Multímetro", "serial": "SN-123"}).json["ids"][0]
    assert alm.post("/api/tools", json={"name": "Otro", "serial": "SN-123"}).status_code == 409
    ln = alm.post("/api/tool-loans", json={"tool_id": tid, "staff_id": e["id"], "loan_type": "resguardo"}).json
    env["sql"]("UPDATE tool_loans SET due_date='2020-01-01' WHERE id=?", (ln["id"],))
    over = alm.get("/api/tools?status=devolucion_vencida").json
    assert [x["id"] for x in over] == [tid] and over[0]["status_label"] == "Devolución vencida"
    assert alm.get("/api/tool-loans?open=1&overdue=1").json[0]["id"] == ln["id"]
    # devuelta dañada cambia de estatus
    alm.post(f"/api/tool-loans/{ln['id']}/return", json={"condition": "Dañado"})
    assert alm.get(f"/api/tools/{tid}").json["status"] == "danada"
    assert alm.post(f"/api/tools/{tid}/status", json={"status": "en_mantenimiento", "notes": "Cambio de puntas"}).status_code == 200
    assert alm.post(f"/api/tools/{tid}/status", json={"status": "baja_autorizada", "notes": "x"}).status_code == 403
    assert adm.post(f"/api/tools/{tid}/status", json={"status": "baja_autorizada", "notes": "Irreparable"}).status_code == 200
    col = env["client"]("colab5")
    assert col.post("/api/tool-loans", json={"tool_id": tid, "staff_id": e["id"]}).status_code == 403
    assert col.post("/api/tools", json={"name": "x"}).status_code == 403
    assert col.get("/api/tools").status_code == 200
    r = alm.get(f"/h/{tid}")
    assert r.status_code == 302 and r.headers["Location"].endswith(f"/#/herramientas/{tid}")
    assert 'class="lb"' in alm.get(f"/api/labels/tools?ids={tid}").data.decode()
    # el control diario cuenta préstamos y devoluciones de herramienta
    d = alm.get("/api/warehouse/daily").json["counts"]
    assert d["prestamos_herramienta"] >= 1 and d["devoluciones_herramienta"] >= 1


# ---------------------------------------------------------------- etapa 5: gastos, proyectos y control presupuestal (prueba 9)

def cat_id(env, name):
    return env["sql"]("SELECT id FROM catalog_items WHERE kind='categorias_presupuestales' AND name=?", (name,))[0]["id"]


def test_e5_prueba_9_control_presupuestal(env):
    g = env["client"]("gerencia1")   # registra, autoriza y administra presupuestos
    e = emp(env, "Responsable Ficticio", "Proyectos")
    elec = cat_id(env, "Eléctrico")
    pr = g.post("/api/projects", json={"name": "Proyecto ficticio de prueba", "client": "Cliente ficticio", "responsible_id": e["id"],
                                       "status": "activo", "budgets": [{"category_id": elec, "amount": 100000, "mode": "monto"},
                                                                        {"category_id": cat_id(env, "Ganancia"), "amount": 15, "mode": "porcentaje"}]})
    assert pr.status_code == 200, pr.json
    pid = pr.json["id"]
    assert pr.json["code"].startswith("PRY-") and len(pr.json["budgets"]) == 2
    assert g.post("/api/projects", json={"name": "Proyecto ficticio de prueba", "client": "Cliente ficticio"}).status_code == 409
    ex = g.post("/api/expenses", json={"staff_id": e["id"], "project_id": pid, "system": "Eléctrico", "description": "Tablero eléctrico",
                                       "amount": 25000, "currency": "MXN", "priority": "Alta", "token": "g1"})
    assert ex.status_code == 200, ex.json
    eid = ex.json["id"]
    assert ex.json["department"] == "Proyectos" and ex.json["status"] == "pendiente_autorizacion"
    b = g.get(f"/api/budget?project_id={pid}").json["projects"][0]
    line = [l for l in b["lines"] if l["category"] == "Eléctrico"][0]
    assert line["exercised"] == 0 and b["pending_authorization"] == 25000
    for st in ("autorizado", "en_proceso_compra", "compra_realizada"):
        assert g.post(f"/api/expenses/{eid}/status", json={"status": st}).status_code == 200
    b = g.get(f"/api/budget?project_id={pid}").json["projects"][0]
    line = [l for l in b["lines"] if l["category"] == "Eléctrico"][0]
    assert (line["assigned"], line["exercised"], line["available"], line["pct"], line["light"]) == (100000, 25000, 75000, 25, "verde")
    gan = [l for l in b["lines"] if l["category"] == "Ganancia"][0]
    assert gan["mode"] == "porcentaje" and gan["percentage"] == 15 and gan["pct"] is None and gan["light"] == "na"   # sin división entre cero
    assert b["totals"]["assigned"] == 100000   # la ganancia no se suma a los costos operativos
    # pagar no vuelve a sumar el mismo gasto
    g.post(f"/api/expenses/{eid}/status", json={"status": "pagado"})
    line = [l for l in g.get(f"/api/budget?project_id={pid}").json["projects"][0]["lines"] if l["category"] == "Eléctrico"][0]
    assert (line["exercised"], line["paid"], line["available"]) == (25000, 25000, 75000)
    ev = g.get(f"/api/expenses/{eid}").json["events"]
    assert [x["to_status"] for x in ev] == ["pendiente_autorizacion", "autorizado", "en_proceso_compra", "compra_realizada", "pagado"]
    assert all(x["user_name"] and x["created_at"] for x in ev)


def test_e5_flujo_permisos_y_semaforo(env):
    g, comp, alm = env["client"]("gerencia1"), env["client"]("compras1"), env["client"]("almacen1")
    e = emp(env)
    pid = g.post("/api/projects", json={"name": "Otro proyecto ficticio", "status": "activo",
                                        "budgets": [{"category_id": cat_id(env, "Mecánico"), "amount": 1000}]}).json["id"]
    ex = comp.post("/api/expenses", json={"staff_id": e["id"], "project_id": pid, "system": "Mecánico",
                                          "description": "Rodamientos", "amount": 50, "currency": "USD", "exchange_rate": 20})
    assert ex.status_code == 200 and ex.json["amount_mxn"] == 1000
    eid = ex.json["id"]
    assert comp.post(f"/api/expenses/{eid}/status", json={"status": "autorizado"}).status_code == 403   # compras no autoriza
    assert comp.post(f"/api/expenses/{eid}/status", json={"status": "pagado"}).status_code == 409       # flujo inválido
    assert g.post(f"/api/expenses/{eid}/status", json={"status": "rechazado"}).status_code == 400       # falta motivo
    g.post(f"/api/expenses/{eid}/status", json={"status": "autorizado"})
    # OC ligada al gasto: pasa a «en proceso de compra»; al recibirla completa, a «compra realizada»
    m = mat(env, "CON-0004")
    po = comp.post("/api/purchase-orders", json={"supplier_id": 1, "expense_id": eid, "lines": [{"material_id": m["id"], "qty": 1, "unit_price": 1000}]}).json
    assert po["project_id"] == pid and po["expense_folio"] == ex.json["folio"]
    assert g.get(f"/api/expenses/{eid}").json["status"] == "en_proceso_compra"
    b = g.get(f"/api/budget?project_id={pid}").json["projects"][0]["lines"][0]
    assert (b["committed"], b["exercised"], b["available_after_commitments"]) == (1000, 0, 0)
    alm.post(f"/api/purchase-orders/{po['id']}/receive", json={"lines": [{"line_id": po["lines"][0]["id"], "qty": 1}]})
    assert g.get(f"/api/expenses/{eid}").json["status"] == "compra_realizada"
    b = g.get(f"/api/budget?project_id={pid}").json["projects"][0]["lines"][0]
    assert (b["exercised"], b["pct"], b["light"]) == (1000, 100, "naranja")
    # el colaborador y almacén no ven presupuesto
    assert env["client"]("colab5").get("/api/budget").status_code == 403
    assert alm.get("/api/budget").status_code == 403
    assert env["client"]("colab5").post("/api/expenses", json={}).status_code == 403
    assert g.get("/api/expenses/summary").json["by_project"]
    assert g.get("/api/budget/export").data[:2] == b"PK" and g.get("/api/expenses/export").data[:2] == b"PK"


def test_e5_importar_gastos_y_proyectos(env):
    g = env["client"]("gerencia1")
    adm = env["client"]("admin")
    e = emp(env, "Solicitante Ficticio", "Taller")
    wb = Workbook(); ws = wb.active
    ws.append(["FECHA", "SOLICITANTE", "DEPARTAMENTO", "PROYECTO", "SISTEMA", "PROVEEDOR", "DESCRIPCION", "TIEMPO DE ENTREGA",
               "MONTO", "MONEDA", "TIPO DE CAMBIO", "FOLIO", "PRIORIDAD", "CATEGORIA PRESUPUESTAL", "ESTATUS", "OBSERVACIONES"])
    ws.append([datetime(2026, 11, 3), "Solicitante Ficticio", "", "", "", "", "Compra de prueba", "3 días", 1500, "MXN", "", "H-1", "Alta", "Eléctrico", "Pagado", ""])
    ws.append(["2026-11-04", "Nadie", "", "", "", "", "Otra", "", 10, "MXN", "", "H-2", "", "", "", ""])
    ws.append(["2026-11-05", "Solicitante Ficticio", "", "", "", "", "Repetida", "", 10, "MXN", "", "H-1", "", "", "", ""])
    buf = io.BytesIO(); wb.save(buf)
    up = lambda c: adm.post("/api/expenses/import" + ("?confirm=1" if c else ""), data={"file": (io.BytesIO(buf.getvalue()), "g.xlsx")}, content_type="multipart/form-data")
    pv = up(False).json["summary"]
    assert pv == {"found": 3, "valid": 1, "duplicates": 1, "errors": 1, "pending_fields": 3}
    assert up(True).json["created"] == 1
    assert up(True).json["created"] == 0   # el mismo archivo no duplica
    x = g.get("/api/expenses?folio=H-1").json[0]
    assert x["status"] == "pagado" and x["expense_date"] == "2026-11-03" and x["department"] == "Taller"
    wb = Workbook(); ws = wb.active
    ws.append(["ID", "RESPONSABLE", "CLIENTE", "ORDEN DE COMPRA", "NOMBRE DEL PROYECTO", "IDENTIFICACION", "CLASIFICACION", "MONTO TOTAL",
               "FECHA DE INICIO", "FECHA ESTIMADA DE FINALIZACION", "ESTATUS", "OBSERVACIONES", "PRESUPUESTO ELÉCTRICO", "PRESUPUESTO GANANCIA"])
    ws.append(["", "Solicitante Ficticio", "Cliente X", "OC-1", "Proyecto importado", "", "", 50000, "2026-12-01", "", "Activo", "", 20000, "10%"])
    ws.append(["", "", "Cliente X", "", "Proyecto importado", "", "", "", "", "", "", "", "", ""])
    buf2 = io.BytesIO(); wb.save(buf2)
    r = g.post("/api/projects/import?confirm=1", data={"file": (io.BytesIO(buf2.getvalue()), "p.xlsx")}, content_type="multipart/form-data").json
    assert r["created"] == 1 and r["summary"]["duplicates"] == 1
    p_ = [p for p in g.get("/api/projects").json if p["name"] == "Proyecto importado"][0]
    d = g.get(f"/api/projects/{p_['id']}").json
    assert d["responsible"] == "Solicitante Ficticio" and {b["mode"] for b in d["budgets"]} == {"monto", "porcentaje"}
    assert g.get("/api/projects/export").data[:2] == b"PK"


def test_e5_proveedores_ampliados_sin_duplicar(env):
    comp = env["client"]("compras1")
    r = comp.post("/api/suppliers", json={"code": "PRV-FIC", "name": "Proveedor Ficticio", "legal_name": "Proveedor Ficticio SA de CV",
                                          "rfc": "fic010101ab1", "terms": "Crédito 30 días", "lead_time_days": 5, "address": "Calle 1"})
    assert r.status_code == 200 and r.json["rfc"] == "FIC010101AB1" and r.json["lead_time_days"] == 5
    assert comp.post("/api/suppliers", json={"name": "Otro", "rfc": "FIC010101AB1"}).status_code == 409
    assert comp.post("/api/suppliers", json={"name": "Público 1", "rfc": "XAXX010101000"}).status_code == 200
    assert comp.post("/api/suppliers", json={"name": "Público 2", "rfc": "XAXX010101000"}).status_code == 200
    d = comp.get(f"/api/suppliers/{r.json['id']}").json
    assert d["terms"] == "Crédito 30 días" and d["purchase_orders"] == []


# ---------------------------------------------------------------- etapa 7: tablero, costos, historial por empleado, perfil, QR de ubicaciones

def test_e7_tablero_alertas_por_permiso(env):
    adm, alm = env["client"]("admin"), env["client"]("almacen1")
    m = nuevo_material(env, "PRB-T7")
    e = emp(env)
    adm.post("/api/warehouse/entries", json={"entry_type": "Entrada por inventario inicial", "material_id": m["id"], "qty": 4,
                                             "location_id": loc_id(env, "R2-B2"), "staff_id": e["id"], "unit_cost": 0, "token": "t7"})
    d = alm.get("/api/dashboard").json
    assert "tools" in d and "pending_locate" in d and len(d["recent_movements"]) >= 1
    assert "inventory_value" not in d and "budget_watch" not in d          # almacén no ve dinero ni presupuesto
    g = env["client"]("gerencia1").get("/api/dashboard").json
    assert "budget_watch" in g and "expenses_pending" in g and any("sin costo" in a["text"] for a in g["alerts"])
    col = env["client"]("colab5").get("/api/dashboard").json
    assert not any(k in col for k in ("inventory_value", "budget_watch", "expenses_pending", "no_cost", "recent_movements"))


def test_e7_costos_por_ubicacion_historial_y_sin_costo(env):
    adm, conta = env["client"]("admin"), env["client"]("conta1")
    m = nuevo_material(env, "PRB-C7")
    e = emp(env)
    adm.post("/api/warehouse/entries", json={"entry_type": "Entrada por inventario inicial", "material_id": m["id"], "qty": 10,
                                             "location_id": loc_id(env, "R3-C1"), "staff_id": e["id"], "unit_cost": 12.5, "token": "c7"})
    d = conta.get("/api/costs/by-location").json
    loc = [l for l in d["locations"] if l["code"] == "R3-C1"][0]
    assert loc["value"] == 125 and loc["materials"] == 1 and d["total"] >= 125
    h = conta.get(f"/api/costs/history?material_id={m['id']}").json
    assert h["history"][0]["unit_cost"] == 12.5 and h["history"][0]["avg_after"] == 12.5
    nc = conta.get("/api/costs/no-cost?all=1").json
    assert all(x["code"] != "PRB-C7" for x in nc)
    for path in ("/api/costs/by-location", f"/api/costs/history?material_id={m['id']}", "/api/costs/no-cost"):
        assert env["client"]("colab5").get(path).status_code == 403
        assert env["client"]("almacen1").get(path).status_code == 403


def test_e7_historial_por_empleado_y_mi_perfil(env):
    adm, alm = env["client"]("admin"), env["client"]("almacen1")
    e = emp(env, "Empleado Historial Ficticio")
    m = nuevo_material(env, "PRB-H7")
    adm.post("/api/warehouse/entries", json={"entry_type": "Entrada por inventario inicial", "material_id": m["id"], "qty": 5,
                                             "location_id": loc_id(env, "R1-A1"), "staff_id": e["id"], "token": "h1"})
    assert alm.post("/api/warehouse/exits", json={"material_id": m["id"], "qty": 2, "location_id": loc_id(env, "R1-A1"),
                                                  "staff_id": e["id"], "token": "h2"}).status_code == 200
    h = alm.get(f"/api/employees/{e['id']}/history").json
    assert {x["type"] for x in h["items"] if x["kind"] == "movimiento"} >= {"salida", "carga_inicial"} or \
           any(x["type"] == "salida" for x in h["items"])
    only = alm.get(f"/api/employees/{e['id']}/history?type=movimientos").json["items"]
    assert only and all(x["kind"] == "movimiento" for x in only)
    assert alm.get(f"/api/employees/{e['id']}/history.xlsx").data[:2] == b"PK"
    assert env["client"]("colab5").get(f"/api/employees/{e['id']}/history").status_code == 403   # otro empleado: sin acceso
    # Mi perfil: el usuario ligado a un empleado ve sus retiros
    uid = env["sql"]("SELECT id FROM users WHERE username='colab5'")[0]["id"]
    env["sql"]("UPDATE employees SET user_id=? WHERE id=?", (uid, e["id"]))
    pf = env["client"]("colab5").get("/api/me/profile").json
    assert pf["employee"]["name"] == "Empleado Historial Ficticio" and len(pf["withdrawals"]) == 1 and pf["permissions"]
    assert env["client"]("colab5").get(f"/api/employees/{e['id']}/history").status_code == 200   # su propio historial sí


def test_e7_qr_de_ubicaciones_y_reportes_de_herramientas(env):
    alm = env["client"]("almacen1")
    for lvl in ("caja", "seccion", "rack"):
        r = alm.get(f"/api/labels/locations?level={lvl}&rack=1")
        assert r.status_code == 200 and b"<svg" in r.data
    assert alm.get("/api/labels/locations?level=rack&rack=1").data.count(b'class="lb"') == 1
    assert alm.get("/api/labels/locations?level=seccion&rack=1").data.count(b'class="lb"') == 4
    lid = loc_id(env, "R1-A1")
    assert alm.get(f"/l/{lid}").status_code == 302
    assert alm.get(f"/api/locations/{lid}/contents").json["location"]["code"] == "R1-A1"
    assert alm.get("/api/reports/tools").status_code == 200
    assert env["client"]("colab5").get("/api/reports/tools").status_code == 403
    for k in ("herramientas", "prestamos"):
        assert alm.get(f"/api/export/{k}").data[:2] == b"PK"


def test_e5_formularios_multipart_sin_archivos(env):
    """La pantalla manda FormData aunque no se adjunte nada: proyecto y gasto se guardan igual."""
    import json
    g = env["client"]("gerencia1")
    e = emp(env)
    r = g.post("/api/projects", data={"name": "Proyecto multipart", "status": "activo", "budgets": json.dumps([{"category_id": cat_id(env, "Eléctrico"), "amount": 500, "mode": "monto"}])},
               content_type="multipart/form-data")
    assert r.status_code == 200, r.json
    assert r.json["budgets"][0]["amount"] == 500
    r = g.post("/api/expenses", data={"staff_id": str(e["id"]), "description": "Gasto multipart", "amount": "10", "currency": "MXN", "project_id": str(r.json["id"])},
               content_type="multipart/form-data")
    assert r.status_code == 200, r.json


# ---------------------------------------------------------------- autorización por Gerencia y avisos (diciembre 2026)

def nueva_solicitud_empleado(env, client, dept="Taller", reason="Material para trabajo ficticio"):
    e = emp(env, f"Empleado Ficticio {dept}", dept)
    m = mat(env, "CON-0004")
    return client.post("/api/requests", json={"staff_id": e["id"], "reason": reason, "lines": [{"material_id": m["id"], "qty": 1}]})


def test_gerencia_autoriza_solicitudes_de_area_sin_jefe(env):
    alm, ger = env["client"]("almacen1"), env["client"]("gerencia2")   # gerencia2 no es jefe de área
    r = nueva_solicitud_empleado(env, alm)                             # Taller no tiene jefe asignado
    assert r.status_code == 201, r.json
    assert r.json["status"] == "pendiente_jefe"                       # ya no pasa directo a Almacén
    folio = r.json["folio"]
    for u in ("gerencia1", "gerencia2", "gerencia3"):
        assert any(folio in n["title"] for n in env["client"](u).get("/api/notifications").json["items"])
    assert not any(folio in n["title"] and "autorizar" in n["title"] for n in env["client"]("compras1").get("/api/notifications").json["items"])
    assert ger.get("/api/requests?scope=jefe").status_code == 200
    assert any(x["id"] == r.json["id"] for x in ger.get("/api/requests?scope=jefe").json)
    assert ger.get("/api/dashboard").json["head_pending"] >= 1
    # Almacén no puede saltarse la autorización
    assert alm.post(f"/api/requests/{r.json['id']}/authorize", json={"approve": True}).status_code == 409
    assert env["client"]("colab5").post(f"/api/requests/{r.json['id']}/head", json={"approve": True}).status_code == 403
    assert ger.post(f"/api/requests/{r.json['id']}/head", json={"approve": True}).status_code == 200
    assert env["sql"]("SELECT status FROM requests WHERE id=?", (r.json["id"],))[0]["status"] == "pendiente_almacen"
    assert any(folio in n["title"] for n in alm.get("/api/notifications").json["items"])
    # quien tiene el permiso y solicita, pasa directo a Almacén
    r2 = nueva_solicitud_empleado(env, ger, "Controles")
    assert r2.json["status"] == "pendiente_almacen"


def test_gasto_autorizado_avisa_a_compras(env):
    g, comp = env["client"]("gerencia1"), env["client"]("compras1")
    e = emp(env)
    ex = comp.post("/api/expenses", json={"staff_id": e["id"], "description": "Refacción ficticia", "amount": 800})
    folio = ex.json["folio"]
    assert any(folio in n["title"] for n in g.get("/api/notifications").json["items"])         # gerencia recibe «por autorizar»
    g.post(f"/api/expenses/{ex.json['id']}/status", json={"status": "autorizado"})
    titles = [n["title"] for n in env["client"]("compras2").get("/api/notifications").json["items"]]
    assert any(folio in t and "realizar compra" in t for t in titles)


def test_correo_configurable_y_contrasena_oculta(env, monkeypatch):
    import app as appmod
    adm = env["client"]("admin")
    r = adm.put("/api/settings", json={"smtp_host": "smtp.ficticio.test", "smtp_port": "587", "smtp_user": "avisos", "smtp_password": "secreta",
                                       "smtp_from": "avisos@ficticio.test"})
    assert r.status_code == 200 and "smtp_password" not in r.json and r.json["smtp_password_set"] is True
    adm.put("/api/settings", json={"smtp_password": ""})                                   # vacío no borra la guardada
    assert env["sql"]("SELECT value FROM settings WHERE key='smtp_password'")[0]["value"] == "secreta"
    assert adm.put("/api/settings", json={"smtp_port": "abc"}).status_code == 400
    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=None): sent.append((host, port))
        def ehlo(self): pass
        def has_extn(self, x): return False
        def login(self, u, p): sent.append((u, p))
        def send_message(self, m): sent.append(m["Bcc"])
        def __enter__(self): return self
        def __exit__(self, *a): pass
    monkeypatch.setattr(appmod.smtplib, "SMTP", FakeSMTP)
    env["sql"]("UPDATE users SET email='admin@ficticio.test' WHERE username='admin'")
    r = adm.post("/api/settings/test-mail")
    assert r.status_code == 200, r.json
    assert ("smtp.ficticio.test", 587) in sent and ("avisos", "secreta") in sent and "admin@ficticio.test" in sent
    assert env["client"]("gerencia1").post("/api/settings/test-mail").status_code == 403



# ---------------------------------------------------------------- accesos por usuario, (N) y negativos (diciembre 2026)

def uid(env, username):
    return env["sql"]("SELECT id FROM users WHERE username=?", (username,))[0]["id"]


def test_accesos_por_usuario_quitar_y_agregar(env):
    adm, comp2 = env["client"]("admin"), env["client"]("compras2")
    u = uid(env, "compras2")
    d = adm.get(f"/api/users/{u}/permissions").json
    assert "mod_gastos" in d["effective"] and "registrar_gastos" in d["effective"] and d["overrides"] == {}
    # quitar el módulo de gastos y agregar «Ver proyectos» ya lo tiene; agregar «Autorizar gastos» solo a esta persona
    r = adm.put(f"/api/users/{u}/permissions", json={"perms": {"mod_gastos": False, "autorizar_gastos": True, "registrar_gastos": True}})
    assert r.status_code == 200 and r.json["overrides"] == {"mod_gastos": False, "autorizar_gastos": True}
    assert comp2.get("/api/expenses").status_code == 403                                   # el servidor bloquea el módulo
    me = comp2.get("/api/me").json
    assert "mod_gastos" not in me["perms"] and "autorizar_gastos" in me["perms"]
    assert env["client"]("compras1").get("/api/expenses").status_code == 200              # su compañero con el mismo perfil no cambia
    # quitar costos a un usuario de contabilidad
    c2 = uid(env, "conta2")
    adm.put(f"/api/users/{c2}/permissions", json={"perms": {"mod_costos": False}})
    assert env["client"]("conta2").get("/api/costs/by-location").status_code == 403
    assert env["client"]("conta1").get("/api/costs/by-location").status_code == 200
    # quitar «Registrar solicitudes» y el módulo a un colaborador
    c5 = uid(env, "colab5")
    adm.put(f"/api/users/{c5}/permissions", json={"perms": {"mod_solicitudes": False}})
    m = mat(env, "CON-0004")
    assert env["client"]("colab5").post("/api/requests", json={"reason": "x", "lines": [{"material_id": m["id"], "qty": 1}]}).status_code == 403
    # restablecer al perfil
    assert adm.put(f"/api/users/{u}/permissions", json={"reset": True}).json["overrides"] == {}
    assert comp2.get("/api/expenses").status_code == 200
    # solo el administrador administra accesos, y al administrador no se le quitan
    assert env["client"]("gerencia1").get(f"/api/users/{u}/permissions").status_code == 403
    assert adm.put(f"/api/users/{uid(env, 'admin')}/permissions", json={"perms": {"mod_admin": False}}).status_code == 409


def test_modulo_quitado_al_perfil_completo(env):
    adm = env["client"]("admin")
    adm.put("/api/permissions", json={"almacen": {"mod_herramientas": False}})
    assert env["client"]("almacen1").get("/api/tools").status_code == 403
    assert env["client"]("almacen1").get("/api/warehouse/daily").status_code != 403
    assert adm.get("/api/tools").status_code == 200                                      # el administrador nunca pierde acceso


def test_negativos_contpaqi_quedan_en_cero_y_n_editable(env):
    adm, alm = env["client"]("admin"), env["client"]("almacen1")
    e = emp(env)
    neg = alm.post("/api/materials", json={"code": "FIC-NEG", "description": "Negativo ficticio", "unit": "PZA"}).json["id"]
    neg2 = alm.post("/api/materials", json={"code": "FIC-NEG2", "description": "Negativo ficticio con existencia", "unit": "PZA"}).json["id"]
    srv = alm.post("/api/materials", json={"code": "FIC-N", "description": "Servicio ficticio", "unit": "(N)"}).json["id"]
    p0 = adm.post("/api/contpaqi/inventory/preview", data={"file": (io.BytesIO(reporte_contpaqi([("FIC-NEG2", "N2", "PZA", 4, 8.0, "")])), "p0.xlsx")},
                  content_type="multipart/form-data").json
    adm.post(f"/api/contpaqi/inventory/{p0['id']}/apply", json={})                      # 4 piezas «sin ubicar»
    assert env["sql"]("SELECT stock FROM materials WHERE id=?", (neg2,))[0]["stock"] == 4
    env["sql"]("UPDATE movements SET synced=1")
    raw = reporte_contpaqi([("FIC-NEG", "N", "PZA", -5, 0, "(5)"), ("FIC-NEG2", "N2", "PZA", -2, 0, ""), ("FIC-N", "S", "(N)", 3, 30.0, "")])
    p = adm.post("/api/contpaqi/inventory/preview", data={"file": (io.BytesIO(raw), "neg.xlsx")}, content_type="multipart/form-data").json
    L = {l["code"]: l for l in p["lines"]}
    assert L["FIC-NEG"]["status"] == "negativo_a_cero" and L["FIC-NEG"]["diff"] == 0
    assert L["FIC-NEG2"]["status"] == "negativo_a_cero" and L["FIC-NEG2"]["diff"] == -4
    r = adm.post(f"/api/contpaqi/inventory/{p['id']}/apply", json={"non_inventoriable": [L["FIC-N"]["id"]]}).json
    st = {l["code"]: l for l in r["lines"]}
    assert st["FIC-NEG"]["applied"] == 1 and st["FIC-NEG2"]["applied"] == 1
    assert env["sql"]("SELECT stock FROM materials WHERE id=?", (neg,))[0]["stock"] == 0
    assert env["sql"]("SELECT stock FROM materials WHERE id=?", (neg2,))[0]["stock"] == 0   # nunca queda negativo
    # (N): no inventariable, y se puede volver a cambiar desde la ficha
    assert env["sql"]("SELECT inventoriable FROM materials WHERE id=?", (srv,))[0]["inventoriable"] == 0
    assert [m["code"] for m in alm.get("/api/materials?inventoriable=0").json] == ["FIC-N"]
    assert alm.put(f"/api/materials/{srv}", json={"inventoriable": 1}).status_code == 200
    assert env["sql"]("SELECT inventoriable FROM materials WHERE id=?", (srv,))[0]["inventoriable"] == 1
    assert alm.put(f"/api/materials/{srv}", json={"inventoriable": 0}).status_code == 200


def test_documentos_del_gasto_varios_y_despues(env):
    comp, g = env["client"]("compras1"), env["client"]("gerencia1")
    e = emp(env)
    pdf = b"%PDF-1.4 ficticio"
    r = comp.post("/api/expenses", data={"staff_id": str(e["id"]), "description": "Gasto con cotización", "amount": "100", "doc_type": "Cotización",
                                         "quote_ref": "COT-1", "files": [(io.BytesIO(pdf), "cot1.pdf"), (io.BytesIO(pdf), "cot2.pdf")]},
                  content_type="multipart/form-data")
    assert r.status_code == 200, r.json
    eid = r.json["id"]
    g.post(f"/api/expenses/{eid}/status", json={"status": "autorizado"})
    # días después llega la factura: se sube aparte, en cualquier estatus
    r = comp.post(f"/api/expenses/{eid}/files", data={"doc_type": "Factura", "files": [(io.BytesIO(pdf), "factura.pdf"), (io.BytesIO(b"<xml/>"), "factura.xml")]},
                  content_type="multipart/form-data")
    assert r.status_code == 200 and len(r.json) == 4
    d = comp.get(f"/api/expenses/{eid}").json
    assert sorted(a["doc_type"] for a in d["attachments"]) == ["Cotización", "Cotización", "Factura", "Factura"]
    assert d["quote_ref"] == "COT-1" and d["docs"] == 4
    assert comp.put(f"/api/expenses/{eid}/refs", json={"invoice_ref": "FAC-9"}).json["invoice_ref"] == "FAC-9"
    # el archivo se consulta con sesión iniciada
    assert comp.get("/fotos/" + d["attachments"][0]["file"]).status_code == 200
    # quitar un documento: solo quien lo subió o el administrador; se oculta pero el archivo se conserva
    aid = d["attachments"][0]["id"]
    assert g.post(f"/api/attachments/{aid}/remove").status_code == 403
    assert comp.post(f"/api/attachments/{aid}/remove").status_code == 200
    assert len(comp.get(f"/api/expenses/{eid}").json["attachments"]) == 3
    assert env["sql"]("SELECT active FROM attachments WHERE id=?", (aid,))[0]["active"] == 0
    assert comp.post(f"/api/expenses/{eid}/files", data={"doc_type": "Inventado", "files": [(io.BytesIO(pdf), "x.pdf")]},
                     content_type="multipart/form-data").status_code == 400



def test_importar_con_formato_excel_solmei(env):
    """El Excel de Solmei (título arriba, encabezados propios, Aprobado/Pagado) se acepta tal cual. Datos ficticios."""
    g, adm = env["client"]("gerencia1"), env["client"]("admin")
    emp(env, "PERSONA FICTICIA COMPLETA UNO", "Taller")
    wb = Workbook(); ws = wb.active
    ws.append(["Base de Datos de Job/Servicio/Refacción/Póliza"]); ws.append([]); ws.append([])
    ws.append(["Encargado", "Cliente", "Orden de Compra", "Proyecto", "Identificación", "Clasificación", "Presupuesto eléctrico", "Presupuesto Mecánico",
               "Presupuesto Viáticos", "Presupuesto Transporte", "Presupuesto Mano de Obra", "Marketing", "Factor de riesgo", "Ganancia", "Monto Total",
               "Fecha de Inicio", "Fecha de Termino", "Status"])
    ws.append(["Persona Ficticia", "Cliente Ficticio ", 4500000001.0, "Proyecto ficticio de importación", "", "servicio", 1000, 500, 0, 0, 0, 0, 0, 0, 9000,
               "Febrero 2026", None, "En Progreso"])
    buf = io.BytesIO(); wb.save(buf)
    r = g.post("/api/projects/import?confirm=1", data={"file": (io.BytesIO(buf.getvalue()), "proy.xlsx")}, content_type="multipart/form-data").json
    assert r["created"] == 1, r
    pr = [p for p in g.get("/api/projects").json if p["name"] == "Proyecto ficticio de importación"][0]
    d = g.get(f"/api/projects/{pr['id']}").json
    assert d["identification"] == "Cliente Ficticio 4500000001 Proyecto ficticio de importación" and d["classification"] == "Servicio"
    assert d["start_date"] == "2026-02-01" and d["status"] == "en_proceso" and d["responsible"] == "PERSONA FICTICIA COMPLETA UNO"
    assert {b["name"]: b["amount"] for b in d["budgets"]} == {"Eléctrico": 1000, "Mecánico": 500}
    wb = Workbook(); ws = wb.active
    ws.append(['BASE DE DATOS "GASTOS"']); ws.append([])
    ws.append(["Fecha", "Solicitante", "Proyecto", "Sistema", "Proveedor", "Descripción General", "Fecha de Llegada", "Monto", "Folio/Cot", "Prioridad",
               "Aprobado", "Pagado", "Factura", "COMPLEMENTO"])
    ws.append([datetime(2026, 12, 1), "Persona Ficticia", "Cliente Ficticio 4500000001 Proyecto ficticio de importación", "Eléctrico", "", "Cable ficticio",
               "INMEDIATO", 300, "COT-1", "Media", "OK", "OK", "FAC-1", "TRANSFERENCIA"])
    ws.append([datetime(2026, 12, 2), "Persona Ficticia", "", "Mecánico", "", "Tornillos ficticios", "N/A", 50, "n/a", "**Urgente", "OK", None, None, None])
    ws.append([datetime(2026, 12, 3), "Persona Ficticia", "", "Viáticos", "", "Comida ficticia", "", 80, "", "Baja", "NOK", None, None, None])
    ws.append([datetime(2026, 12, 4), "Persona Ficticia", "", "Viáticos", "", "Pendiente ficticio", "", 90, "", "Baja", None, None, None, None])
    buf = io.BytesIO(); wb.save(buf)
    r = adm.post("/api/expenses/import?confirm=1", data={"file": (io.BytesIO(buf.getvalue()), "gastos.xlsx")}, content_type="multipart/form-data").json
    assert r["created"] == 4, r
    xs = {x["description"]: x for x in g.get("/api/expenses").json}
    a = xs["Cable ficticio"]
    assert (a["status"], a["quote_ref"], a["invoice_ref"], a["payment_ref"], a["budget_category"], a["project_id"]) == \
           ("pagado", "COT-1", "FAC-1", "TRANSFERENCIA", "Eléctrico", pr["id"])
    assert xs["Tornillos ficticios"]["status"] == "pendiente_pago" and xs["Tornillos ficticios"]["priority"] == "Urgente"
    assert xs["Tornillos ficticios"]["quote_ref"] is None
    assert xs["Comida ficticia"]["status"] == "rechazado" and xs["Pendiente ficticio"]["status"] == "pendiente_autorizacion"
    line = [l for l in g.get(f"/api/budget?project_id={pr['id']}").json["projects"][0]["lines"] if l["category"] == "Eléctrico"][0]
    assert (line["exercised"], line["available"]) == (300, 700)


def test_gasto_sin_categoria_presupuestal_la_decide_el_sistema(env):
    comp = env["client"]("compras1")
    e = emp(env)
    r = comp.post("/api/expenses", json={"staff_id": e["id"], "description": "Gasto ficticio", "amount": 10, "system": "Viáticos",
                                         "budget_category_id": cat_id(env, "Eléctrico")}).json
    assert r["budget_category"] == "Viáticos"                   # el campo ya no se captura: manda el sistema
    r = comp.put(f"/api/expenses/{r['id']}", json={"staff_id": e["id"], "description": "Gasto ficticio", "amount": 10, "system": "Mecánico"}).json
    assert r["budget_category"] == "Mecánico"
    r = comp.post("/api/expenses", json={"staff_id": e["id"], "description": "Sin sistema", "amount": 5}).json
    assert r["budget_category"] is None


# ---------------------------------------------------------------- datos provisionales, evidencia de salida y avisos de Compras
PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="


def stock_en(env, code, qty=10, loc="R1-A1", cost=5):
    adm = env["client"]("admin")
    m = mat(env, code)
    e = emp(env, name=f"Empleado Ficticio {code}")
    r = adm.post("/api/warehouse/entries", json={"entry_type": "Entrada por inventario inicial", "material_id": m["id"], "qty": qty,
                                                 "location_id": loc_id(env, loc), "staff_id": e["id"], "unit_cost": cost})
    assert r.status_code == 200, r.json
    return m, e


def test_datos_provisionales_se_marcan_filtran_y_validan(env):
    adm = env["client"]("admin")
    m = mat(env, "ELE-0001")
    env["sql"]("UPDATE materials SET pending_validation='existencia,costo,ubicacion' WHERE id=?", (m["id"],))
    lst = adm.get("/api/materials?pending=1").json
    assert [x["code"] for x in lst] == ["ELE-0001"] and lst[0]["pending"] == ["existencia", "costo", "ubicacion"]
    assert [x["code"] for x in adm.get("/api/materials?pending=costo").json] == ["ELE-0001"]
    assert adm.get("/api/materials?pending=1").json and not [x for x in adm.get("/api/materials?pending=1").json if x["code"] != "ELE-0001"]
    # validar a mano solo la ubicación
    r = adm.post(f"/api/materials/{m['id']}/validate", json={"fields": ["ubicacion"]})
    assert r.status_code == 200 and r.json["pending"] == ["existencia", "costo"]
    # el Excel de existencias trae la columna para localizarlos
    ws = load_workbook(io.BytesIO(adm.get("/api/export/existencias?pending=1").data)).active
    assert ws.cell(1, ws.max_column).value == "Pendiente de validación" and ws.cell(2, ws.max_column).value == "Existencia, Costo"
    # un colaborador no puede validar
    assert env["client"]("colab1").post(f"/api/materials/{m['id']}/validate", json={}).status_code == 403


def test_dato_real_quita_lo_provisional(env):
    m, e = stock_en(env, "ELE-0002")
    adm = env["client"]("admin")
    env["sql"]("UPDATE materials SET pending_validation='existencia,costo,ubicacion' WHERE id=?", (m["id"],))
    r = adm.post("/api/transfers", json={"material_id": m["id"], "qty": 1, "from_location_id": loc_id(env, "R1-A1"),
                                         "to_location_id": loc_id(env, "R3-B2"), "staff_id": e["id"]})
    assert r.status_code == 200, r.json
    assert env["sql"]("SELECT pending_validation FROM materials WHERE id=?", (m["id"],))[0][0] == "existencia,costo"


def test_gastos_historicos_no_quedan_pendientes(env):
    comp = env["client"]("compras1")
    ger = env["client"]("gerencia1")
    e = emp(env)
    r = comp.post("/api/expenses", json={"staff_id": e["id"], "description": "Gasto ficticio histórico", "amount": 10, "system": "Viáticos"}).json
    before = ger.get("/api/dashboard").json.get("expenses_pending")
    env["sql"]("UPDATE expenses SET status='historico' WHERE id=?", (r["id"],))
    assert ger.get("/api/dashboard").json.get("expenses_pending") == before - 1
    assert ger.get(f"/api/expenses/{r['id']}").json["status_label"] == "Histórico (COP)"
    # se puede regularizar después
    assert ger.post(f"/api/expenses/{r['id']}/status", json={"status": "autorizado"}).status_code == 200


def test_avisos_de_compras_a_usuario_con_permiso(env):
    adm = env["client"]("admin")
    uid = env["sql"]("SELECT id FROM users WHERE username='admin'")[0]["id"]
    perms = adm.get(f"/api/users/{uid}/permissions").json
    assert any(k == "avisos_compras" for k, _ in perms["permissions"])
    env["sql"]("INSERT INTO user_permissions(user_id, perm, allowed) VALUES (?, 'avisos_compras', 1)", (uid,))
    comp = env["client"]("compras1")
    ger = env["client"]("gerencia1")
    e = emp(env)
    g = comp.post("/api/expenses", json={"staff_id": e["id"], "description": "Gasto ficticio para comprar", "amount": 10, "system": "Viáticos"}).json
    env["sql"]("DELETE FROM notifications")
    assert ger.post(f"/api/expenses/{g['id']}/status", json={"status": "autorizado"}).status_code == 200
    who = {r[0] for r in env["sql"]("SELECT u.username FROM notifications n JOIN users u ON u.id=n.user_id WHERE n.title LIKE '%realizar compra%'")}
    assert "admin" in who and any(w.startswith("compras") for w in who)


def test_evidencia_fotografica_de_salida(env):
    alm = env["client"]("almacen1")
    m, e = stock_en(env, "ELE-0003")
    lid = loc_id(env, "R1-A1")
    s = alm.post("/api/warehouse/exits", json={"material_id": m["id"], "qty": 1, "location_id": lid, "staff_id": e["id"], "token": "ev1"}).json
    assert s["photo"] is None
    r = alm.post(f"/api/movements/{s['id']}/evidence", json={"photo": PNG})
    assert r.status_code == 200 and r.json["folio"] == s["folio"]
    mv = env["sql"]("SELECT photo FROM movements WHERE id=?", (s["id"],))[0]
    assert mv["photo"] == r.json["photo"]
    # no cambia las fotos de identificación del material
    assert not env["sql"]("SELECT 1 FROM material_photos WHERE file=?", (r.json["photo"],))
    # otro usuario no puede cambiar la evidencia; tampoco aplica a entradas
    assert env["client"]("almacen2").post(f"/api/movements/{s['id']}/evidence", json={"photo": PNG}).status_code == 403
    ent = env["sql"]("SELECT id FROM movements WHERE type<>'salida' LIMIT 1")[0]["id"]
    assert alm.post(f"/api/movements/{ent}/evidence", json={"photo": PNG}).status_code == 404


def test_herramienta_con_ubicacion_provisional(env):
    adm = env["client"]("admin")
    t = adm.post("/api/tools", json={"name": "Taladro ficticio", "location_id": loc_id(env, "R1-A1")}).json
    tid = t["ids"][0]
    env["sql"]("UPDATE tools SET pending_validation='ubicacion' WHERE id=?", (tid,))
    assert adm.get(f"/api/tools/{tid}").json["pending"] == ["ubicacion"]
    r = adm.put(f"/api/tools/{tid}", json={"location_id": loc_id(env, "R3-B2")})
    assert r.status_code == 200 and r.json["pending"] == []


def test_factura_y_conteo_sustituyen_costo_y_existencia_provisionales(env):
    alm, ger = env["client"]("almacen1"), env["client"]("gerencia1")
    # compra recibida con su costo: el costo deja de ser provisional
    po = env["sql"]("SELECT * FROM purchase_orders WHERE status='abierta'")[0]
    line = env["sql"]("SELECT * FROM po_lines WHERE po_id=?", (po["id"],))[0]
    env["sql"]("UPDATE materials SET pending_validation='costo,ubicacion' WHERE id=?", (line["material_id"],))
    assert alm.post(f"/api/purchase-orders/{po['id']}/receive", json={"lines": [{"line_id": line["id"], "qty": line["qty"]}]}).status_code == 200
    assert env["sql"]("SELECT pending_validation FROM materials WHERE id=?", (line["material_id"],))[0][0] == "ubicacion"
    # conteo físico autorizado: la existencia deja de ser provisional aunque no haya diferencia
    cat = env["sql"]("SELECT id FROM categories WHERE name='Equipo de protección'")[0]["id"]
    ct = alm.post("/api/counts", json={"category_id": cat}).json
    mid = ct["lines"][0]["material_id"]
    env["sql"]("UPDATE materials SET pending_validation='existencia' WHERE id=?", (mid,))
    alm.put(f"/api/counts/{ct['id']}/lines", json={"lines": [{"id": l["id"], "counted_qty": l["system_qty"]} for l in ct["lines"]]})
    assert alm.post(f"/api/counts/{ct['id']}/submit").status_code == 200
    assert ger.post(f"/api/counts/{ct['id']}/apply").status_code == 200
    assert env["sql"]("SELECT pending_validation FROM materials WHERE id=?", (mid,))[0][0] is None


def test_proveedores_en_meta_traen_razon_social_y_rfc(env):
    """La búsqueda predictiva de proveedores necesita nombre, razón social y RFC."""
    comp = env["client"]("compras1")
    sid = comp.post("/api/suppliers", json={"name": "Ferretera Prueba", "legal_name": "Ferretera Prueba del Centro SA de CV",
                                             "rfc": "FPC010101AAA"}).json
    sups = comp.get("/api/meta").json["suppliers"]
    s = next(x for x in sups if x["name"] == "Ferretera Prueba")
    assert s["legal_name"].startswith("Ferretera Prueba del Centro") and s["rfc"] == "FPC010101AAA"


def test_busqueda_general_respeta_permisos(env):
    adm = env["client"]("admin")
    r = adm.get("/api/search?q=a").json
    assert r["groups"] == []
    g = {x["key"]: x for x in adm.get("/api/search?q=R1").json["groups"]}
    assert "ubicaciones" in g and g["ubicaciones"]["items"][0]["link"].startswith("#/ubicacion/")
    prov = env["sql"]("SELECT name FROM suppliers LIMIT 1")[0]["name"]
    keys = {x["key"] for x in adm.get("/api/search", query_string={"q": prov[:4]}).json["groups"]}
    assert "proveedores" in keys
    # un colaborador no ve órdenes de compra ni proveedores, y solo sus propias solicitudes
    col = env["client"]("colab1")
    keys = {x["key"] for x in col.get("/api/search", query_string={"q": prov[:4]}).json["groups"]}
    assert "proveedores" not in keys and "compras" not in keys
    folios = [i["title"] for x in col.get("/api/search?q=SOL").json["groups"] if x["key"] == "solicitudes" for i in x["items"]]
    me = env["sql"]("SELECT id, department_id, is_head FROM users WHERE username='colab1'")[0]
    mine = {r["folio"] for r in env["sql"]("SELECT folio FROM requests WHERE requester_id=? OR (?=1 AND department_id=?)",
                                           (me["id"], me["is_head"], me["department_id"]))}
    assert folios and set(folios) <= mine
    for f in folios:  # cada resultado se puede abrir con los permisos de siempre
        rid = env["sql"]("SELECT id FROM requests WHERE folio=?", (f,))[0]["id"]
        assert col.get(f"/api/requests/{rid}").status_code == 200


def test_tendencia_de_indicadores(env):
    adm = env["client"]("admin")
    t = adm.get("/api/dashboard/trend").json
    assert len(t["days"]) == 30 and len(t["products"]) == 30 and t["value"] is not None
    d = adm.get("/api/dashboard").json
    assert t["products"][-1] == d["stock_summary"]["materials"]
    assert t["out"][-1] == d["stock_summary"]["out_of_stock"]
    assert abs(t["value"][-1] - d["inventory_value"]) < 0.05
    assert env["client"]("colab1").get("/api/dashboard/trend").json["value"] is None


def _pdf_simple(lineas):
    """PDF mínimo con texto (sin dependencias) para probar la lectura de cotizaciones."""
    ops = ["BT /F1 11 Tf"]
    y = 740
    for ln in lineas:
        x = 40
        for celda, ancho in ln:
            txt = celda.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
            ops.append(f"1 0 0 1 {x} {y} Tm ({txt}) Tj")
            x += ancho
        y -= 22
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{o:010d} 00000 n \n".encode() for o in offs)
    out += f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return out


def test_leer_cotizacion_pdf_propone_y_se_guarda(env):
    pytest.importorskip("pdfplumber")
    comp = env["client"]("compras1")
    sup = env["sql"]("SELECT id, name FROM suppliers ORDER BY id LIMIT 1")[0]
    mats = env["sql"]("SELECT id, code, description, unit FROM materials WHERE active=1 ORDER BY id LIMIT 2")
    W = [(60, 0), (50, 0)]
    filas = [[(sup["name"].upper(), 500)], [("Cotizacion No. Q-77", 300)],
             [("Cant.", 50), ("Unid.", 50), ("Descripcion", 280), ("P. Unit.", 80), ("Importe", 80)],
             [("10", 50), ("PZA", 50), (mats[0]["description"], 280), ("$12.50", 80), ("$125.00", 80)],
             [("3", 50), ("PZA", 50), (mats[1]["description"], 280), ("$1,000.00", 80), ("$3,000.00", 80)],
             [("Total", 380), ("$3,625.00", 80)]]
    pdf = _pdf_simple(filas)
    r = comp.post("/api/quotes/read", data={"file": (io.BytesIO(pdf), "cotizacion.pdf")}, content_type="multipart/form-data")
    assert r.status_code == 200, r.json
    d = r.json
    assert d["method"] == "pdf" and d["supplier"] and d["supplier"]["id"] == sup["id"] and d["folio"] == "Q-77"
    assert len(d["lines"]) == 2
    l0, l1 = d["lines"]
    assert l0["qty"] == 10 and l0["unit_price"] == 12.5 and l0["material_id"] == mats[0]["id"] and l0["check"] == "ok"
    assert l1["qty"] == 3 and l1["unit_price"] == 1000 and l1["material_id"] == mats[1]["id"]
    assert comp.get(f"/api/quotes/file/{d['file']}").status_code == 200
    # la persona corrige el precio antes de guardar
    s = comp.post("/api/quotes/batch", json={"supplier_id": sup["id"], "ref": d["folio"], "file": d["file"],
                                              "lines": [{"material_id": l0["material_id"], "unit_price": 12.0, "qty": 10, "text": l0["text"]},
                                                        {"material_id": l1["material_id"], "unit_price": 1000, "qty": 3}]})
    assert s.status_code == 201 and s.json["saved"] == 2
    q = env["sql"]("SELECT unit_price, file, ref FROM quotes WHERE material_id=? ORDER BY id DESC LIMIT 1", (mats[0]["id"],))[0]
    assert q["unit_price"] == 12.0 and q["file"] == d["file"] and q["ref"] == "Q-77"
    # sin material no se guarda nada
    assert comp.post("/api/quotes/batch", json={"supplier_id": sup["id"], "lines": [{"material_id": None, "unit_price": 1}]}).status_code == 400
    # colaborador y almacén no pueden leer cotizaciones
    assert env["client"]("colab1").post("/api/quotes/read", data={"file": (io.BytesIO(pdf), "c.pdf")}, content_type="multipart/form-data").status_code == 403


def test_leer_cotizacion_foto(env):
    pytest.importorskip("rapidocr_onnxruntime")
    from PIL import Image, ImageDraw, ImageFont
    comp = env["client"]("compras1")
    m = env["sql"]("SELECT id, description FROM materials WHERE active=1 ORDER BY id LIMIT 1")[0]
    img = Image.new("RGB", (1400, 400), "white")
    dr = ImageDraw.Draw(img)
    try:
        f = ImageFont.truetype("DejaVuSans.ttf", 28)
    except OSError:
        f = ImageFont.load_default(size=28)
    for x, t in ((40, "25"), (140, "PZA"), (280, m["description"].upper()), (1000, "$40.00"), (1200, "$1,000.00")):
        dr.text((x, 180), t, font=f, fill="black")
    buf = io.BytesIO(); img.save(buf, format="JPEG", quality=90)
    r = comp.post("/api/quotes/read", data={"file": (io.BytesIO(buf.getvalue()), "foto.jpg")}, content_type="multipart/form-data")
    assert r.status_code == 200, r.json
    ln = r.json["lines"]
    assert ln and ln[0]["unit_price"] == 40 and ln[0]["material_id"] == m["id"]


def test_cotizacion_con_clave_antes_de_cantidad_y_alta_de_material(env):
    """Formato tipo Kombitec: clave SAP antes de la cantidad, precios con «MXP», folio como «Pedido No.»
    y descripción que sigue en el renglón de abajo. El material no existe y se da de alta desde la cotización."""
    pytest.importorskip("pdfplumber")
    comp = env["client"]("compras1")
    sup = env["sql"]("SELECT id, name FROM suppliers ORDER BY id LIMIT 1")[0]
    filas = [[(sup["name"].upper(), 300), ("Pedido No.", 80), ("537600", 80)], [("COTIZACION", 300)],
             [("CLAVE SAP", 60), ("CANT", 30), ("MODELO", 100), ("DESCRIPCION", 200), ("PRECIO UNITARIO", 80), ("IMPORTE", 80)],
             [("07578", 60), ("2", 30), ("AD16B-22DS-W", 100), ("PILOTO BLANCO 22mm", 200), ("17.19 MXP", 80), ("34.38 MXP", 80)],
             [("", 190), ("450V", 100)],
             [("SUBTOTAL", 470), ("34.38 MXP", 80)], [("TOTAL:", 470), ("39.88 MXP", 80)]]
    r = comp.post("/api/quotes/read", data={"file": (io.BytesIO(_pdf_simple(filas)), "537600.pdf")}, content_type="multipart/form-data")
    assert r.status_code == 200, r.json
    d = r.json
    assert d["folio"] == "537600" and d["total"] == 39.88 and d["supplier"]["id"] == sup["id"]
    assert len(d["lines"]) == 1
    ln = d["lines"][0]
    assert ln["qty"] == 2 and ln["unit_price"] == 17.19 and ln["amount"] == 34.38
    assert "MXP" not in ln["description"] and "450V" in ln["description"] and ln["model"] == "AD16B-22DS-W"
    # alta del material que no está en el catálogo: código provisional y marcado para validar
    m = comp.post("/api/quotes/new-material", json={"description": ln["description"], "unit": "pza", "part_number": ln["model"]})
    assert m.status_code == 201 and m.json["code"] == "COT-0001"
    row = env["sql"]("SELECT unit, part_number, pending_validation FROM materials WHERE id=?", (m.json["id"],))[0]
    assert row["unit"] == "PZA" and row["part_number"] == "AD16B-22DS-W" and row["pending_validation"] == "codigo"
    assert comp.post("/api/quotes/new-material", json={"description": "OTRO"}).json["code"] == "COT-0002"
    s = comp.post("/api/quotes/batch", json={"supplier_id": sup["id"], "ref": d["folio"], "file": d["file"],
                                              "lines": [{"material_id": m.json["id"], "unit_price": ln["unit_price"], "qty": ln["qty"]}]})
    assert s.status_code == 201
    # al ponerle el código real de CONTPAQi deja de estar pendiente
    adm = env["client"]("admin")
    assert adm.put(f"/api/materials/{m.json['id']}", json={"code": "M2001"}).status_code == 200
    assert env["sql"]("SELECT pending_validation FROM materials WHERE id=?", (m.json["id"],))[0]["pending_validation"] is None
    assert env["client"]("almacen1").post("/api/quotes/new-material", json={"description": "X"}).status_code == 403
    st = comp.get("/api/quotes/reader-status").json
    assert st["pdf"] is True
