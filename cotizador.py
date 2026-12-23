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
FOLIO = re.compile(r"COTIZACI[OÓ]N\s*(?:NO\.?|N[UÚ]M(?:ERO)?\.?|#|FOLIO)?\s*[:#]?\s*([A-Z0-9][A-Z0-9-]{1,20})", re.I)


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


def rows_from_pdf(data):
    try:
        import pdfplumber
    except ImportError:
        raise LecturaError("El lector de PDF no está instalado en esta computadora. Cierra la aplicación y vuelve a abrir "
                           "iniciar.bat para que se instale.")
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
    # PDF escaneado: se convierte cada página en imagen y se lee con OCR
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(data)
    out = []
    for i in range(min(len(doc), 5)):
        img = doc[i].render(scale=200 / 72).to_pil()
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        out += rows_from_image(buf.getvalue())
    return out, "ocr"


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
            nums.append((x, to_num(tt)))
            continue
        if tn in UNITS and unit is None and not desc:
            unit = tn
            continue
        desc.append((x, tt))
    if not desc or not money:
        return None
    dx = min(x for x, _ in desc)
    amount = money[-1][1] if money else None
    price = money[-2][1] if len(money) >= 2 else None
    lead = [v for x, v in nums if x < dx]
    qty = lead[0] if lead else None
    descr = " ".join(t for _, t in desc)
    # palabras sueltas que en realidad son números de la descripción (calibres, medidas) se quedan en la descripción
    tail_nums = [v for x, v in nums if x > dx and (not money or x < money[0][0])]
    if tail_nums:
        descr += "".join(f" {int(v) if v == int(v) else v}" for v in tail_nums)
    derived = False
    if price is None and amount is not None and qty:
        price = round(amount / qty, 4)
        derived = True
    if qty is None and price and amount:
        q = amount / price
        if abs(q - round(q)) < 0.02:
            qty, derived = round(q), True
    ok = bool(qty and price and amount and abs(qty * price - amount) <= max(0.05, amount * 0.02))
    if not qty and not price:
        return None
    return {"text": text, "description": descr.strip(), "qty": qty, "unit": unit, "unit_price": price, "amount": amount,
            "check": "ok" if ok and not derived else "revisar"}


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
    lines = []
    for r in rows:
        p = parse_line(r)
        if not p:
            continue
        cands = match_material(p["description"], mats, index)
        best = cands[0] if cands and cands[0]["score"] >= 0.62 else None
        p["candidates"] = cands
        p["material_id"] = best["id"] if best else None
        p["material_label"] = best["label"] if best else None
        if not best or best["score"] < 0.8:
            p["check"] = "revisar"
        if not p["unit"] and best:
            p["unit"] = best["unit"]
        lines.append(p)
    fol = FOLIO.search(full)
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
