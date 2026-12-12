"""
Pure-Python CSV and Excel (.xlsx) spreadsheet parsing and template generation
utilities for MediLocate pharmacist inventory workflows.

Supports both standard CSV files and OOXML .xlsx workbooks using Python's
standard library (with zero mandatory third-party spreadsheet dependencies).
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as xml_escape
from typing import Any, Dict, List


INVENTORY_TEMPLATE_COLUMNS = [
    "generic_name",
    "brand_name",
    "dosage_form",
    "strength",
    "strength_level",
    "pack_size",
    "quantity",
    "price",
    "discount_percentage",
    "dosage_instructions",
    "usage_instructions",
    "side_effects_precautions",
    "symptom_tags",
]

INVENTORY_SAMPLE_ROWS = [
    {
        "generic_name": "Paracetamol",
        "brand_name": "Crocin",
        "dosage_form": "Tablet",
        "strength": "500mg",
        "strength_level": "Medium",
        "pack_size": "Strip of 10",
        "quantity": 120,
        "price": "25.00",
        "discount_percentage": "",
        "dosage_instructions": "1 tablet every 6 to 8 hours for adults (max 4g/day)",
        "usage_instructions": "Swallow whole with water after food",
        "side_effects_precautions": "Avoid alcohol; consult doctor if liver disease is present",
        "symptom_tags": "fever, headache, body pain",
    },
    {
        "generic_name": "Dextromethorphan",
        "brand_name": "Benadryl DR",
        "dosage_form": "Syrup",
        "strength": "10mg/5ml",
        "strength_level": "Medium",
        "pack_size": "Bottle of 100ml",
        "quantity": 45,
        "price": "115.00",
        "discount_percentage": "10",
        "dosage_instructions": "10 ml every 6 to 8 hours as needed for dry cough",
        "usage_instructions": "Shake well before use; measure with dosing cup",
        "side_effects_precautions": "May cause mild drowsiness; avoid driving",
        "symptom_tags": "cough, cold, throat irritation",
    },
    {
        "generic_name": "Clotrimazole",
        "brand_name": "Candid",
        "dosage_form": "Cream",
        "strength": "1% w/w",
        "strength_level": "Low",
        "pack_size": "Tube of 30g",
        "quantity": 30,
        "price": "95.00",
        "discount_percentage": "15",
        "dosage_instructions": "Apply to affected skin area twice daily for 2 to 4 weeks",
        "usage_instructions": "Clean and dry area, then apply a thin layer gently",
        "side_effects_precautions": "For external use only; avoid contact with eyes",
        "symptom_tags": "skin rash, fungal infection, itching",
    },
]

HEADER_ALIASES = {
    "generic_name": "generic_name",
    "generic": "generic_name",
    "medicine_name": "generic_name",
    "medicine": "generic_name",
    "name": "generic_name",
    "brand_name": "brand_name",
    "brand": "brand_name",
    "trade_name": "brand_name",
    "dosage_form": "dosage_form",
    "dosage": "dosage_form",
    "form": "dosage_form",
    "strength": "strength",
    "strength_level": "strength_level",
    "potency": "strength_level",
    "pack_size": "pack_size",
    "pack": "pack_size",
    "packaging": "pack_size",
    "quantity": "quantity",
    "qty": "quantity",
    "stock": "quantity",
    "stock_qty": "quantity",
    "available_quantity": "quantity",
    "price": "price",
    "unit_price": "price",
    "unit_price_inr": "price",
    "mrp": "price",
    "discount_percentage": "discount_percentage",
    "discount": "discount_percentage",
    "discount_pct": "discount_percentage",
    "discount_percent": "discount_percentage",
    "dosage_instructions": "dosage_instructions",
    "dosage_guidance": "dosage_instructions",
    "adult_dosage": "dosage_instructions",
    "usage_instructions": "usage_instructions",
    "usage": "usage_instructions",
    "how_to_use": "usage_instructions",
    "side_effects_precautions": "side_effects_precautions",
    "side_effects": "side_effects_precautions",
    "precautions": "side_effects_precautions",
    "warnings": "side_effects_precautions",
    "symptom_tags": "symptom_tags",
    "symptoms": "symptom_tags",
    "tags": "symptom_tags",
    "search_aliases": "search_aliases",
    "aliases": "search_aliases",
}

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB safety limit
_CELL_REF_RE = re.compile(r"^([A-Z]+)")


def normalize_header(raw_header: Any) -> str:
    """Normalize spreadsheet column header text into a canonical field key."""
    text = str(raw_header or "").strip().lower()
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return HEADER_ALIASES.get(text, text)


def _col_letters_to_index(letters: str) -> int:
    """Convert Excel column letters (e.g. A -> 0, Z -> 25, AA -> 26)."""
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def _index_to_col_letters(idx: int) -> str:
    """Convert zero-based column index to Excel column letters."""
    letters = []
    n = idx + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        letters.append(chr(65 + rem))
    return "".join(reversed(letters))


def parse_csv_bytes(raw_bytes: bytes) -> List[Dict[str, Any]]:
    """Parse UTF-8/Latin-1 CSV bytes into normalized item dictionaries."""
    if not raw_bytes:
        return []
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1")

    stripped = text.strip()
    if not stripped:
        return []

    reader = csv.reader(io.StringIO(stripped))
    rows = [row for row in reader if any(str(cell).strip() for cell in row)]
    if not rows:
        return []

    first_row_norm = [normalize_header(c) for c in rows[0]]
    has_header = any(
        col in {"generic_name", "brand_name", "dosage_form", "quantity", "price"}
        for col in first_row_norm
    )

    if has_header:
        headers = first_row_norm
        data_rows = rows[1:]
    else:
        # Legacy positional fallback: generic_name, brand_name, strength, dosage_form, pack_size, quantity, price
        headers = ["generic_name", "brand_name", "strength", "dosage_form", "pack_size", "quantity", "price"]
        data_rows = rows

    parsed_items: List[Dict[str, Any]] = []
    for raw_row in data_rows:
        item: Dict[str, Any] = {}
        for idx, value in enumerate(raw_row):
            if idx < len(headers) and headers[idx]:
                item[headers[idx]] = value.strip() if isinstance(value, str) else value
        if any(str(v).strip() for v in item.values()):
            parsed_items.append(item)

    return parsed_items


def _read_shared_strings(zf: zipfile.ZipFile) -> List[str]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    strings: List[str] = []
    for si in root.iter():
        if si.tag.endswith("}si") or si.tag == "si":
            parts = [el.text or "" for el in si.iter() if el.tag.endswith("}t") or el.tag == "t"]
            strings.append("".join(parts))
    return strings


def _resolve_first_sheet_path(zf: zipfile.ZipFile) -> str:
    """Resolve the first worksheet path inside an OOXML .xlsx archive."""
    names = set(zf.namelist())
    if "xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names:
        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rel_map: Dict[str, str] = {}
        for rel in rels_root:
            rid = rel.attrib.get("Id")
            target = rel.attrib.get("Target", "")
            if rid and target:
                normalized = target.lstrip("/")
                if not normalized.startswith("xl/"):
                    normalized = f"xl/{normalized}"
                rel_map[rid] = normalized

        for el in wb_root.iter():
            if el.tag.endswith("}sheet") or el.tag == "sheet":
                for attr_k, attr_v in el.attrib.items():
                    if attr_k.endswith("}id") or attr_k == "r:id":
                        target_path = rel_map.get(attr_v)
                        if target_path and target_path in names:
                            return target_path

    if "xl/worksheets/sheet1.xml" in names:
        return "xl/worksheets/sheet1.xml"

    sheet_candidates = sorted(n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
    if not sheet_candidates:
        raise ValueError("Excel workbook contains no worksheets.")
    return sheet_candidates[0]


def parse_xlsx_bytes(raw_bytes: bytes) -> List[Dict[str, Any]]:
    """Parse an OOXML .xlsx file into normalized item dictionaries."""
    if not raw_bytes:
        return []

    try:
        zf_ctx = zipfile.ZipFile(io.BytesIO(raw_bytes), "r")
    except zipfile.BadZipFile as exc:
        raise ValueError("Invalid Excel (.xlsx) file: archive could not be opened.") from exc

    with zf_ctx as zf:
        shared_strings = _read_shared_strings(zf)
        sheet_path = _resolve_first_sheet_path(zf)
        sheet_root = ET.fromstring(zf.read(sheet_path))

    grid_rows: List[List[str]] = []
    for row_el in sheet_root.iter():
        if not (row_el.tag.endswith("}row") or row_el.tag == "row"):
            continue
        row_cells: Dict[int, str] = {}
        fallback_col = 0
        for cell_el in row_el:
            if not (cell_el.tag.endswith("}c") or cell_el.tag == "c"):
                continue
            ref = cell_el.attrib.get("r", "")
            match = _CELL_REF_RE.match(ref)
            col_idx = _col_letters_to_index(match.group(1)) if match else fallback_col
            fallback_col = col_idx + 1

            cell_type = cell_el.attrib.get("t", "")
            val_text = ""

            if cell_type == "inlineStr":
                parts = [el.text or "" for el in cell_el.iter() if el.tag.endswith("}t") or el.tag == "t"]
                val_text = "".join(parts)
            else:
                v_el = next((c for c in cell_el if c.tag.endswith("}v") or c.tag == "v"), None)
                if v_el is not None and v_el.text is not None:
                    raw_val = v_el.text
                    if cell_type == "s":
                        try:
                            val_text = shared_strings[int(raw_val)]
                        except (ValueError, IndexError):
                            val_text = raw_val
                    else:
                        val_text = raw_val

            row_cells[col_idx] = val_text.strip()

        if row_cells and any(v for v in row_cells.values()):
            max_col = max(row_cells.keys())
            grid_rows.append([row_cells.get(i, "") for i in range(max_col + 1)])

    if not grid_rows:
        return []

    headers = [normalize_header(h) for h in grid_rows[0]]
    parsed_items: List[Dict[str, Any]] = []
    for raw_row in grid_rows[1:]:
        item: Dict[str, Any] = {}
        for idx, value in enumerate(raw_row):
            if idx < len(headers) and headers[idx]:
                item[headers[idx]] = value.strip() if isinstance(value, str) else value
        if any(str(v).strip() for v in item.values()):
            parsed_items.append(item)

    return parsed_items


def build_template_csv_bytes() -> bytes:
    """Generate UTF-8 CSV sample template bytes with Tablet, Syrup, and Cream rows."""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=INVENTORY_TEMPLATE_COLUMNS)
    writer.writeheader()
    for row in INVENTORY_SAMPLE_ROWS:
        writer.writerow(row)
    return buf.getvalue().encode("utf-8")


def build_template_xlsx_bytes() -> bytes:
    """Generate a valid OOXML .xlsx sample template workbook with Tablet, Syrup, and Cream rows."""
    rows: List[List[Any]] = [INVENTORY_TEMPLATE_COLUMNS]
    for row_dict in INVENTORY_SAMPLE_ROWS:
        rows.append([row_dict[col] for col in INVENTORY_TEMPLATE_COLUMNS])

    sheet_rows_xml: List[str] = []
    for r_idx, row_vals in enumerate(rows, start=1):
        cells_xml: List[str] = []
        for c_idx, val in enumerate(row_vals):
            col_ref = f"{_index_to_col_letters(c_idx)}{r_idx}"
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                cells_xml.append(f'<c r="{col_ref}" t="n"><v>{val}</v></c>')
            elif r_idx > 1 and INVENTORY_TEMPLATE_COLUMNS[c_idx] == "price":
                cells_xml.append(f'<c r="{col_ref}" t="n"><v>{val}</v></c>')
            else:
                escaped = xml_escape(str(val))
                cells_xml.append(f'<c r="{col_ref}" t="inlineStr"><is><t>{escaped}</t></is></c>')
        sheet_rows_xml.append(f'<row r="{r_idx}">{"".join(cells_xml)}</row>')

    sheet1_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(sheet_rows_xml)}</sheetData>'
        '</worksheet>'
    )

    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '</Types>'
    )

    root_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>'
    )

    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Inventory Template" sheetId="1" r:id="rId1"/></sheets>'
        '</workbook>'
    )

    workbook_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '</Relationships>'
    )

    out_buf = io.BytesIO()
    with zipfile.ZipFile(out_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", root_rels_xml)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet1_xml)

    return out_buf.getvalue()
