"""基于 Python 标准库的零依赖安全 OOXML (.xlsx) 读写器。

特性：
1. 读取前校验 ZIP 魔数、限制成员数与解压总大小防 zip-bomb，并拒绝 DOCTYPE/ENTITY 防 XXE。
2. 精确按列字母定位单元格，兼容共享字符串、内联字符串、数字与公式缓存值。
3. 导出全部采用 inlineStr 文本单元格，防止订单号、货号与香港手机号丢失前导零或变科学计数法。
"""

from __future__ import annotations

import io
import posixpath
import re
import zipfile
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

_NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_NS_PKG_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
_CELL_REF_RE = re.compile(r"^([A-Za-z]+)(\d+)$")
_FORBIDDEN_XML_BYTES = (b"<!DOCTYPE", b"<!ENTITY")
_INVALID_XML_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


class XlsxFormatError(ValueError):
    """表格文件格式或安全校验失败。"""


def _col_letters_to_index(letters: str) -> int:
    index = 0
    for ch in letters.upper():
        index = index * 26 + (ord(ch) - ord("A") + 1)
    return index - 1


def _index_to_col_letters(index: int) -> str:
    n = index + 1
    chars: list[str] = []
    while n > 0:
        n, rem = divmod(n - 1, 26)
        chars.append(chr(ord("A") + rem))
    return "".join(reversed(chars))


def _safe_xml_from_bytes(raw: bytes) -> ET.Element:
    upper = raw[:4096].upper()
    for token in _FORBIDDEN_XML_BYTES:
        if token in upper:
            raise XlsxFormatError("表格 XML 包含不安全的实体声明，已拒绝解析")
    try:
        return ET.fromstring(raw)
    except ET.ParseError as exc:
        raise XlsxFormatError("表格内部 XML 结构损坏，无法解析") from exc


def _read_zip_member_limited(zf: zipfile.ZipFile, member_name: str, *, budget: list[int]) -> bytes:
    info = zf.getinfo(member_name)
    if info.file_size > budget[0]:
        raise XlsxFormatError("表格解压体积超过安全上限，已拒绝解析")
    data = zf.read(info)
    if len(data) > budget[0]:
        raise XlsxFormatError("表格解压体积超过安全上限，已拒绝解析")
    budget[0] -= len(data)
    return data


def _resolve_first_sheet_path(zf: zipfile.ZipFile, *, budget: list[int]) -> str:
    names = set(zf.namelist())
    if "xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names:
        wb_root = _safe_xml_from_bytes(_read_zip_member_limited(zf, "xl/workbook.xml", budget=budget))
        sheets = wb_root.findall(f".//{{{_NS_MAIN}}}sheet")
        if sheets:
            rel_id = sheets[0].attrib.get(f"{{{_NS_REL}}}id")
            if rel_id:
                rels_root = _safe_xml_from_bytes(
                    _read_zip_member_limited(zf, "xl/_rels/workbook.xml.rels", budget=budget)
                )
                for rel in rels_root.findall(f"{{{_NS_PKG_REL}}}Relationship"):
                    if rel.attrib.get("Id") == rel_id:
                        target = rel.attrib.get("Target", "").lstrip("/")
                        resolved = (
                            target if target.startswith("xl/") else posixpath.normpath(posixpath.join("xl", target))
                        )
                        if resolved in names:
                            return resolved
    for fallback in ("xl/worksheets/sheet1.xml", "xl/worksheets/sheet0.xml"):
        if fallback in names:
            return fallback
    raise XlsxFormatError("未在 .xlsx 文件中找到有效工作表")


def parse_xlsx_rows(
    data: bytes,
    *,
    max_file_bytes: int = 10 * 1024 * 1024,
    max_uncompressed_bytes: int = 50 * 1024 * 1024,
    max_rows: int = 5000,
    max_cols: int = 64,
) -> list[list[str]]:
    """安全解析 .xlsx 第一个工作表，返回二维字符串数组（保留行内空列位置）。"""
    if len(data) > max_file_bytes:
        raise XlsxFormatError("表格文件体积超过 10 MB 限制")
    if len(data) < 4 or not data.startswith(b"PK\x03\x04"):
        raise XlsxFormatError("仅支持真实的 .xlsx 表格文件，请使用 Excel 另存为 .xlsx 后上传")

    try:
        zf = zipfile.ZipFile(io.BytesIO(data), "r")
    except zipfile.BadZipFile as exc:
        raise XlsxFormatError("文件不是合法的 .xlsx 压缩包") from exc

    with zf:
        infos = zf.infolist()
        if len(infos) > 120:
            raise XlsxFormatError("表格压缩包结构异常，成员数量超过安全上限")
        budget = [max_uncompressed_bytes]

        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            ss_root = _safe_xml_from_bytes(_read_zip_member_limited(zf, "xl/sharedStrings.xml", budget=budget))
            for si in ss_root.findall(f"{{{_NS_MAIN}}}si"):
                text_parts = [node.text or "" for node in si.iter(f"{{{_NS_MAIN}}}t")]
                shared_strings.append("".join(text_parts))

        sheet_path = _resolve_first_sheet_path(zf, budget=budget)
        sheet_root = _safe_xml_from_bytes(_read_zip_member_limited(zf, sheet_path, budget=budget))

    sheet_data = sheet_root.find(f"{{{_NS_MAIN}}}sheetData")
    if sheet_data is None:
        return []

    rows_out: list[list[str]] = []
    for row_el in sheet_data.findall(f"{{{_NS_MAIN}}}row"):
        if len(rows_out) >= max_rows:
            raise XlsxFormatError(f"单次导入行数超过上限（最多 {max_rows} 行）")
        cells_by_col: dict[int, str] = {}
        fallback_col = 0
        for cell_el in row_el.findall(f"{{{_NS_MAIN}}}c"):
            ref = cell_el.attrib.get("r", "")
            matched = _CELL_REF_RE.match(ref)
            if matched:
                col_idx = _col_letters_to_index(matched.group(1))
                fallback_col = col_idx + 1
            else:
                col_idx = fallback_col
                fallback_col += 1
            if col_idx >= max_cols:
                continue

            cell_type = cell_el.attrib.get("t", "")
            value = ""
            if cell_type == "s":
                v_el = cell_el.find(f"{{{_NS_MAIN}}}v")
                if v_el is not None and v_el.text is not None:
                    try:
                        ss_idx = int(v_el.text)
                        if 0 <= ss_idx < len(shared_strings):
                            value = shared_strings[ss_idx]
                    except ValueError:
                        value = ""
            elif cell_type == "inlineStr":
                is_el = cell_el.find(f"{{{_NS_MAIN}}}is")
                if is_el is not None:
                    value = "".join(node.text or "" for node in is_el.iter(f"{{{_NS_MAIN}}}t"))
            elif cell_type == "b":
                v_el = cell_el.find(f"{{{_NS_MAIN}}}v")
                value = "TRUE" if (v_el is not None and v_el.text == "1") else "FALSE"
            else:
                v_el = cell_el.find(f"{{{_NS_MAIN}}}v")
                if v_el is not None and v_el.text is not None:
                    value = v_el.text
            cells_by_col[col_idx] = value

        if not cells_by_col:
            rows_out.append([])
            continue
        width = max(cells_by_col.keys()) + 1
        rows_out.append([cells_by_col.get(i, "") for i in range(width)])

    while rows_out and all(not cell.strip() for cell in rows_out[-1]):
        rows_out.pop()
    return rows_out


def _xml_text(value: str) -> str:
    cleaned = _INVALID_XML_CTRL.sub("", value)
    return escape(cleaned)


def build_xlsx_bytes(
    *,
    sheet_name: str,
    headers: list[str],
    rows: list[list[str]],
    col_widths: list[int] | None = None,
) -> bytes:
    """生成标准 OOXML .xlsx 二进制字节流，全部字段使用安全文本单元格防前导零丢失。"""
    safe_sheet_name = re.sub(r"[\\/*?:\[\]]", "_", sheet_name).strip()[:31] or "Sheet1"
    all_rows = [headers, *rows]

    cols_xml = ""
    if col_widths:
        col_defs = "".join(
            f'<col min="{idx}" max="{idx}" width="{width}" customWidth="1"/>'
            for idx, width in enumerate(col_widths, start=1)
        )
        cols_xml = f"<cols>{col_defs}</cols>"

    row_xml_parts: list[str] = []
    for row_idx, row_values in enumerate(all_rows, start=1):
        style_attr = ' s="1"' if row_idx == 1 else ""
        cell_parts: list[str] = []
        for col_idx, raw_value in enumerate(row_values):
            ref = f"{_index_to_col_letters(col_idx)}{row_idx}"
            text = _xml_text(str(raw_value))
            cell_parts.append(f'<c r="{ref}" t="inlineStr"{style_attr}><is><t xml:space="preserve">{text}</t></is></c>')
        row_xml_parts.append(f'<row r="{row_idx}">{"".join(cell_parts)}</row>')

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<worksheet xmlns="{_NS_MAIN}">'
        '<sheetViews><sheetView workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        "</sheetView></sheetViews>"
        f"{cols_xml}"
        f"<sheetData>{''.join(row_xml_parts)}</sheetData>"
        "</worksheet>"
    )

    styles_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<styleSheet xmlns="{_NS_MAIN}">'
        '<fonts count="2">'
        '<font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><name val="Calibri"/></font>'
        "</fonts>"
        '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="2">'
        '<xf numFmtId="49" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
        '<xf numFmtId="49" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1" applyNumberFormat="1"/>'
        "</cellXfs>"
        "</styleSheet>"
    )

    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<workbook xmlns="{_NS_MAIN}" xmlns:r="{_NS_REL}">'
        f'<sheets><sheet name="{escape(safe_sheet_name)}" sheetId="1" r:id="rId1"/></sheets>'
        "</workbook>"
    )

    workbook_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="{_NS_PKG_REL}">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        "</Relationships>"
    )

    root_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="{_NS_PKG_REL}">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )

    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        "</Types>"
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", root_rels_xml)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels_xml)
        zf.writestr("xl/styles.xml", styles_xml)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)
    return buf.getvalue()


__all__ = ["XlsxFormatError", "build_xlsx_bytes", "parse_xlsx_rows"]
