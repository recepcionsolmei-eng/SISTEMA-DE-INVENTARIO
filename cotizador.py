"""Lectura de cotizaciones de proveedores (PDF o foto).

Extrae los renglones del documento, reconoce cantidad, unidad, descripción, precio unitario e importe,
y propone el material del catálogo y el proveedor que más se parecen. Todo es una propuesta:
la persona revisa y corrige antes de guardar. No usa internet.

- PDF con texto: se leen las palabras con su posición (pdfplumber).
- PDF escaneado o foto: se reconoce el texto con RapidOCR (si está instalado).
"""
import difflib
import io
import math
import re
import statistics
import unicodedata

UNITS = {"PZA", "PZAS", "PZ", "PZS", "PIEZA", "PIEZAS", "M", "MT", "MTS", "MTO", "MTR", "METRO", "METROS", "KG", "KGS", "G", "L", "LT", "LTS",
         "ROL", "ROLLO", "ROLLOS", "PAQ", "PAQUETE", "CAJA", "CJA", "KIT", "JGO", "JUEGO", "PAR", "BOL", "BOLSA", "SERV", "SERVICIO", "H", "HR",
         "LOTE", "TRAMO", "TRAMOS", "CUB", "GAL", "GALON", "PIE", "PIES", "UNIDAD", "UND", "UN", "U", "E48", "H87", "MTK", "XBX", "ACT"}
SKIP = re.compile(r"\b(SUB\s*-?\s*TOTAL|TOTAL|I\.?V\.?A|IMPUESTO|DESCUENTO|ANTICIPO|R\.?F\.?C|FECHA|TEL[EÉ]FONO|CORREO|E-?MAIL|P[AÁ]GINA|VIGENCIA|"
                  r"CONDICIONES|ATENTAMENTE|BANCO|CLABE|CUENTA|CANT\.?|CANTIDAD|DESCRIPCI[OÓ]N|P\.?\s*UNIT|PRECIO\s+UNIT|IMPORTE)\b", re.I)
MONEY = re.compile(r"^\$?\s*-?\d{1,3}(?:[,\s]\d{3})*(?:\.\d{1,4})$|^\$?\s*-?\d+(?:\.\d{1,4})$|^\$\s*-?\d+(?:[.,]\d+)*$")
NUM = re.compile(r"^-?\d+(?:[.,]\d+)?$")
RFC = re.compile(r"\b([A-ZÑ&]{3,4})[-\s]?(\d{6})[-\s]?([A-Z0-9]{3})\b")
FOLIO = re.compile(r"\b(?:COTIZACI[OÓ]N|PEDIDO|FOLIO|PRESUPUESTO|QUOTE|QUOTATION|PROPUESTA)[ \t]*(?:NO\.?|N[UÚ]M(?:ERO)?\.?|N°|#|FOLIO)?"
                   r"[ \t]*[:#.]?[ \t]*([A-Z]{0,4}-?\d[A-Z0-9-]{1,20})", re.I)
CURRENCY = {"MXP", "MXN", "MN", "M.N.", "M.N", "USD", "DLS", "DLLS", "PESOS", "DOLARES", "IVA", "INMEDIATA", "INMEDIATO", "STOCK"}


class LecturaError(Exception):
    pass


def norm(t):
    t = unicodedata.normalize("NFKD", str(t or "").upper())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^A-Z0-9/\.\"]+", " ", t).split())


def compact(t):
    return re.sub(r"[^A-Z0-9/]", "", norm(t))


def to_num(t):
    s = str(t).replace("$", "").replace(" ", "").strip()
    if s.count(",") and s.count("."):
        s = s.replace(",", "")
    elif s.count(",") == 1 and len(s.split(",")[1]) in (1, 2):
        s = s.replace(",", ".")  # 14,50 → 14.50
    else:
        s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


# ------------------------------------------------------------------ extracción de renglones
def _rows_from_items(items, tol):
    """items: (x, y, h, texto). Agrupa por renglón usando la altura del texto."""
    items = sorted(items, key=lambda i: i[1])
    rows, cur, cy = [], [], None
    for it in items:
        if cur and abs(it[1] - cy) > tol(it):
            rows.append(sorted(cur, key=lambda i: i[0]))
            cur = []
        cur.append(it)
        cy = statistics.mean(i[1] for i in cur)
    if cur:
        rows.append(sorted(cur, key=lambda i: i[0]))
    return [[(i[0], i[3]) for i in r] for r in rows]


def status():
    """Qué partes del lector están instaladas en esta computadora."""
    import importlib.util as u
    has = lambda m: u.find_spec(m) is not None
    return {"pdf": has("pdfplumber") or has("pypdfium2"), "escaneo": has("pypdfium2") and has("rapidocr_onnxruntime"),
            "foto": has("rapidocr_onnxruntime")}


def _rows_pdfium(data):
    """Respaldo: lee las letras del PDF con su posición usando pypdfium2 (un solo componente, sin dependencias)."""
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(data)
    out, text_len = [], 0
    for pi in range(min(len(doc), 10)):
        page = doc[pi]
        H = page.get_height()
        tp = page.get_textpage()
        words, cur, last = [], [], None
        for i in range(tp.count_chars()):
            ch = tp.get_text_range(i, 1)
            l, b, r, t = tp.get_charbox(i, loose=True)
            h = max(t - b, 1.0)
            gap = last is not None and (l - last[2] > h * 0.33 or abs(b - last[1]) > h * 0.6 or l < last[0] - h)
            if not ch.strip() or gap:
                if cur:
                    words.append(cur)
                cur = []
            if ch.strip():
                cur.append((l, b, r, t, ch))
                last = (l, b, r)
        if cur:
            words.append(cur)
        items = []
        for w in words:
            l = min(c[0] for c in w); b = min(c[1] for c in w); t = max(c[3] for c in w)
            txt = "".join(c[4] for c in w)
            items.append((l, H - (b + t) / 2, t - b, txt))
        text_len += sum(len(i[3]) for i in items)
        out += _rows_from_items(items, lambda it: max(2.5, it[2] * 0.45))
    return out, text_len


def rows_from_pdf(data):
    try:
        import pdfplumber
    except ImportError:
        pdfplumber = None
    if pdfplumber is None:
        try:
            out, text_len = _rows_pdfium(data)
        except ImportError:
            raise LecturaError("El lector de PDF no está instalado en esta computadora. Cierra la ventana negra de la aplicación "
                               "y vuelve a abrir iniciar.bat con internet para que se instale.")
        if text_len >= 40:
            return out, "pdf"
        return _rows_scanned(data), "ocr"
    out, text_len = [], 0
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        pages = pdf.pages[:10]
        for p in pages:
            words = p.extract_words(keep_blank_chars=False, use_text_flow=False, x_tolerance=1.5)
            text_len += sum(len(w["text"]) for w in words)
            items = [(w["x0"], (w["top"] + w["bottom"]) / 2, w["bottom"] - w["top"], w["text"]) for w in words]
            # palabras de un mismo renglón separadas por espacio normal se vuelven a unir más adelante
            out += _rows_from_items(items, lambda it: max(2.5, it[2] * 0.45))
    if text_len >= 40:
        return out, "pdf"
    return _rows_scanned(data), "ocr"


def _rows_scanned(data):
    """PDF escaneado: se convierte cada página en imagen y se lee con OCR."""
    try:
        import pypdfium2 as pdfium
    except ImportError:
        raise LecturaError("Este PDF es una imagen escaneada y el lector de escaneos no está instalado en esta computadora. "
                           "Cierra la ventana negra de la aplicación y vuelve a abrir iniciar.bat con internet.")
    doc = pdfium.PdfDocument(data)
    out = []
    for i in range(min(len(doc), 5)):
        img = doc[i].render(scale=200 / 72).to_pil()
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        out += rows_from_image(buf.getvalue())
    return out


_OCR = None


def rows_from_image(data):
    global _OCR
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError:
        raise LecturaError("El lector de fotos no está instalado en esta computadora. Cierra la aplicación y vuelve a abrir "
                           "iniciar.bat para que se instale, o carga la cotización en PDF.")
    import numpy as np
    from PIL import Image, ImageOps
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    if max(img.size) > 2600:
        img.thumbnail((2600, 2600))
    if _OCR is None:
        _OCR = RapidOCR()
    res, _ = _OCR(np.array(img))
    if not res:
        return []
    # inclinación de la foto: ángulo mediano de las cajas de texto
    angs = [math.atan2(b[1][1] - b[0][1], b[1][0] - b[0][0]) for b, t, s in res if (b[1][0] - b[0][0]) > 40]
    ang = statistics.median(angs) if angs else 0.0
    items = []
    for b, t, s in res:
        cx = sum(p[0] for p in b) / 4
        cy = sum(p[1] for p in b) / 4
        hh = abs(b[3][1] - b[0][1]) or 20
        items.append((b[0][0], cy - cx * math.tan(ang), hh, t))
    return _rows_from_items(items, lambda it: max(6, it[2] * 0.55))


# ------------------------------------------------------------------ interpretación
def _split_tokens(row):
    """Convierte un renglón [(x, texto)] en fichas: separa '$1,450.00' de palabras pegadas."""
    toks = []
    for x, t in row:
        for i, part in enumerate(re.findall(r"\$\s*[\d.,]+|[^\s]+", t)):
            toks.append((x + i * 0.01, part))
    return toks


def _close(a, b):
    return a is not None and b is not None and abs(a - b) <= max(0.05, abs(b) * 0.015)


def parse_line(row):
    toks = _split_tokens(row)
    text = " ".join(t for _, t in toks)
    if not text.strip() or SKIP.search(norm(text)) and not re.search(r"[A-Z]{4,}.*\d", norm(text).replace("TOTAL", "")):
        return None
    money, nums, unit, desc = [], [], None, []
    for x, t in toks:
        tt = t.strip()
        tn = norm(tt)
        if MONEY.match(tt.replace(" ", "")) and ("$" in tt or "." in tt or "," in tt):
            v = to_num(tt)
            if v is not None:
                money.append((x, v))
                continue
        if NUM.match(tt):
            nums.append((x, to_num(tt), tt))
            continue
        if tn in UNITS and unit is None and not desc:
            unit = tn
            continue
        if tn in CURRENCY or tt in ("$", "-", "|"):
            continue
        desc.append((x, tt))
    if not desc or not money:
        return None
    dx = min(x for x, _ in desc)
    amount = money[-1][1]
    price = money[-2][1] if len(money) >= 2 else None
    # la cantidad es el número que cumple cantidad × precio = importe (puede venir antes o después de la descripción,
    # y junto a claves como «07578» que no son cantidades)
    cands = [(x, v, t) for x, v, t in nums] + [(x, v, str(v)) for x, v in money[:-2]]
    qty, qx = None, None
    if price:
        for x, v, t in cands:
            if v and _close(v * price, amount):
                qty, qx = v, x
                break
    if qty is None:
        lead = [(x, v) for x, v, t in nums if x < dx and not (t.startswith("0") and len(t) > 1 and "." not in t)]
        if lead:
            qx, qty = lead[0]
        elif money[:-2]:
            qx, qty = money[0]
    descr = " ".join(t for _, t in desc)
    # números dentro de la descripción (calibres, medidas) se quedan en la descripción
    tail = [t for x, v, t in nums if x > dx and x != qx and (x < money[0][0])]
    if tail:
        descr += " " + " ".join(tail)
    derived = False
    if price is None and qty:
        price = round(amount / qty, 4)
        derived = True
    if qty is None and price and amount:
        q = amount / price
        if abs(q - round(q)) < 0.02:
            qty, derived = round(q), True
    ok = bool(qty and price and amount and _close(qty * price, amount))
    if not qty and not price:
        return None
    return {"text": text, "description": descr.strip(), "qty": qty, "unit": unit, "unit_price": price, "amount": amount,
            "check": "ok" if ok and not derived else "revisar", "model": _model(desc)}


def _model(desc):
    """Modelo o número de parte: la primera palabra que mezcla letras y números (p. ej. AD16B-22DS-W)."""
    for _, t in desc:
        c = t.strip(".,;:")
        if 4 <= len(c) <= 24 and re.search(r"[A-Za-z]", c) and (len(re.findall(r"\d", c)) >= 2 or "-" in c) \
                and not re.search(r"[A-Za-z]{7,}", c) and not re.fullmatch(r"\d+(?:[.,/]\d+)?[A-Za-zØ°\"]{1,3}", c):
            return c
    return None


def match_material(desc, mats, index):
    """mats: lista de dict con id, code, description, part_number, unit. Regresa los 3 más parecidos."""
    nd, cd = norm(desc), compact(desc)
    if not cd:
        return []
    words = set(w for w in nd.split() if len(w) > 2)
    out = []
    for m in mats:
        code = compact(m["code"])
        pn = compact(m.get("part_number") or "")
        if (code and len(code) >= 4 and code in cd) or (pn and len(pn) >= 4 and pn in cd):
            out.append((1.0, m))
            continue
        md = index[m["id"]]
        sm = difflib.SequenceMatcher(None, cd, md)
        if sm.real_quick_ratio() < 0.45 or sm.quick_ratio() < 0.5:
            continue
        r = sm.ratio()
        mw = set(w for w in norm(m["description"]).split() if len(w) > 2)
        if words and mw:
            r = max(r, 0.5 * r + 0.5 * len(words & mw) / max(len(words), len(mw)))
        out.append((r, m))
    out.sort(key=lambda x: -x[0])
    return [{"id": m["id"], "label": f"{m['code']} · {m['description']}", "unit": m.get("unit"), "score": round(s, 2)} for s, m in out[:3]]


def match_supplier(text, sups):
    T = norm(text)
    for m in RFC.finditer(T.replace(" ", " ")):
        rfc = "".join(m.groups())
        for s in sups:
            if s.get("rfc") and compact(s["rfc"]) == rfc:
                return {"id": s["id"], "name": s["name"], "score": 1.0, "rfc": rfc}
    head = compact(" ".join(T.split()[:40]))
    best, bs = None, 0
    for s in sups:
        for nm in (s.get("name"), s.get("legal_name")):
            n = compact(nm or "")
            if len(n) < 4:
                continue
            if n in head:
                sc = 0.95
            else:
                sm = difflib.SequenceMatcher(None, n, head)
                blk = max((b.size for b in sm.get_matching_blocks()), default=0)
                sc = blk / len(n)
            if sc > bs:
                best, bs = s, sc
    if best and bs >= 0.7:
        return {"id": best["id"], "name": best["name"], "score": round(bs, 2)}
    return None


def read_quote(data, filename, mats, sups):
    name = (filename or "").lower()
    if data[:4] == b"%PDF" or name.endswith(".pdf"):
        rows, method = rows_from_pdf(data)
    else:
        rows, method = rows_from_image(data), "ocr"
    if not rows:
        raise LecturaError("No se encontró texto en el archivo. Si es una foto, tómala de frente, con buena luz y sin sombras.")
    full = "\n".join(" ".join(t for _, t in r) for r in rows)
    index = {m["id"]: compact(m["description"]) for m in mats}
    lines, prev_item = [], False
    for r in rows:
        p = parse_line(r)
        if not p:
            # renglón corto sin precios justo debajo de una partida: es la continuación de la descripción
            t = " ".join(x for _, x in r).strip()
            if prev_item and t and len(t.split()) <= 6 and not SKIP.search(norm(t)) and not re.search(r"\d[.,]\d{2}\b", t) \
                    and not t.startswith("*"):
                have = set(norm(lines[-1]["description"]).split())
                extra = " ".join(w for w in t.split() if norm(w) not in have)
                if extra:
                    lines[-1]["description"] += " " + extra
                lines[-1]["text"] += " " + t
            else:
                prev_item = False
            continue
        prev_item = True
        lines.append(p)
    for p in lines:
        cands = match_material(p["description"], mats, index)
        best = cands[0] if cands and cands[0]["score"] >= 0.62 else None
        p["candidates"] = cands
        p["material_id"] = best["id"] if best else None
        p["material_label"] = best["label"] if best else None
        if not best or best["score"] < 0.8:
            p["check"] = "revisar"
        if not p["unit"] and best:
            p["unit"] = best["unit"]
    fol = None
    for r in rows:
        fol = FOLIO.search(" ".join(x for _, x in r))
        if fol:
            break
    total = None
    for r in rows:
        t = norm(" ".join(x for _, x in r))
        if re.search(r"\bTOTAL\b", t) and "SUB" not in t:
            vals = [to_num(x) for _, x in _split_tokens(r) if MONEY.match(x.replace(" ", "")) and ("$" in x or "." in x)]
            vals = [v for v in vals if v]
            if vals:
                total = vals[-1]
    return {"method": method, "supplier": match_supplier(full, sups), "folio": fol.group(1) if fol else None, "total": total,
            "lines": lines, "text": full[:6000]}
