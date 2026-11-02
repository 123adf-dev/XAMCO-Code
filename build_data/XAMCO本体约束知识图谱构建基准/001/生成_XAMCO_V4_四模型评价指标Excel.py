"""从四个模型的 full_test_summary.json 关键字段核查 TXT 中提取指标并生成 Excel（仅保留核心和补充评价指标表）。
输入文件（放在同一目录）：
  DeepSeek-V4-Pro.txt
  Gemini3.8-Flash.txt
  GPT-5.5.txt
  Qwen3.8-Max.txt
默认输出：同目录 / XAMCO_V4_四模型正式评价指标汇总.xlsx
仅使用 Python 标准库，不需要安装第三方包。脚本不会修改原始 TXT。
生成_XAMCO_V4_四模型评价指标Excel.py
"""
from __future__ import annotations
import json
import math
import os
import re
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape
from xml.etree import ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple
DEFAULT_BASE_DIR = Path(
    r"H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\003_XAMCO本体Schema约束知识图谱构建基准_V4_自动Gold\关键字段核查"
)
OUTPUT_NAME = "XAMCO_V4_四模型正式评价指标汇总.xlsx"
MODEL_FILES = [
    ("DeepSeek-V4-Pro", "DeepSeek-V4-Pro.txt"),
    ("Gemini 3.8 Flash", "Gemini3.8-Flash.txt"),
    ("GPT-5.5", "GPT-5.5.txt"),
    ("Qwen3.8-Max", "Qwen3.8-Max.txt"),
]
CONDITIONS = [
    ("C0_VOCABULARY", "C0_规范词表基线"),
    ("C1_FLAT_SCHEMA", "C1_平铺Schema"),
    ("C2_HIERARCHICAL_SCHEMA", "C2_层级Schema"),
]
CORE_REQUIRED_SUFFIXES = [
    "typed_triple_micro_PRIMARY.precision",
    "typed_triple_micro_PRIMARY.recall",
    "typed_triple_micro_PRIMARY.f1",
    "schema_metrics_case_macro_mean.schema_type_pattern_alignment_rate_case_macro_mean",
    "evaluated_case_count",
    "api_success_n",
    "strict_format_valid_rate",
    "parseable_json_rate",
    "graph_shape_valid_rate",
    "entity_reference_integrity_rate",
]
def parse_scalar(text: str) -> Any:
    value = text.strip()
    if value == "":
        return ""
    low = value.lower()
    if low == "null":
        return None
    if low == "true":
        return True
    if low == "false":
        return False
    if value.startswith('"') and value.endswith('"'):
        try:
            return json.loads(value)
        except Exception:
            return value[1:-1]
    if re.fullmatch(r"[-+]?\d+", value):
        try:
            return int(value)
        except Exception:
            pass
    if re.fullmatch(r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?", value):
        try:
            number = float(value)
            if math.isfinite(number):
                return number
        except Exception:
            pass
    return value
def read_text_safely(path: Path) -> str:
    errors = []
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "utf-16"):
        try:
            return path.read_text(encoding=encoding)
        except Exception as exc:
            errors.append(f"{encoding}: {exc}")
    raise UnicodeError("无法按常见编码读取文件；" + " | ".join(errors))
def parse_dump(path: Path) -> Tuple[Dict[str, Any], List[str]]:
    data: Dict[str, Any] = {}
    notes: List[str] = []
    text = read_text_safely(path)
    scalar_line = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_.-]*)\s*=\s*(.*?)\s*$")
    for line_no, line in enumerate(text.splitlines(), start=1):
        match = scalar_line.match(line)
        if not match:
            continue
        key, raw_value = match.groups()
        if "已略过明细" in raw_value or "容器长度=" in raw_value and raw_value.startswith("<"):
            continue
        data[key] = parse_scalar(raw_value)
    if not data:
        notes.append("没有解析到 key = value 标量字段；请检查 TXT 是否为 full_test_summary.json 的字段核查输出格式。")
    return data, notes
def getv(data: Dict[str, Any], path: str, default: Any = None) -> Any:
    return data.get(path, default)
def first_nonempty(*values: Any) -> Any:
    for value in values:
        if value is not None and value != "":
            return value
    return None
def as_num(value: Any) -> Optional[float]:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None
def inspect_model(model_file_label: str, filename: str, path: Path,
                  data: Dict[str, Any], parse_notes: List[str]) -> Dict[str, Any]:
    model_label = first_nonempty(data.get("model_label"), data.get("model"), model_file_label)
    report_model = first_nonempty(data.get("model"), "")
    missing = []
    for cond, _ in CONDITIONS:
        for suffix in CORE_REQUIRED_SUFFIXES:
            key = f"conditions.{cond}.{suffix}"
            if key not in data or data[key] is None:
                missing.append(key)
    present_required = len(CORE_REQUIRED_SUFFIXES) * len(CONDITIONS) - len(missing)
    total_required = len(CORE_REQUIRED_SUFFIXES) * len(CONDITIONS)

    comparison_mismatches = []
    for cond, _ in CONDITIONS:
        pairs = [
            (
                f"conditions.{cond}.typed_triple_micro_PRIMARY.f1",
                f"condition_comparison.typed_triple_micro_PRIMARY.{cond}",
                "Typed Triple Micro-F1",
            ),
            (
                f"conditions.{cond}.schema_metrics_case_macro_mean.schema_type_pattern_alignment_rate_case_macro_mean",
                f"condition_comparison.schema_type_pattern_alignment_rate_case_macro_mean.{cond}",
                "类型组合符合率",
            ),
        ]
        for source_key, summary_key, label in pairs:
            left, right = as_num(data.get(source_key)), as_num(data.get(summary_key))
            if left is not None and right is not None and abs(left - right) > 1e-6:
                comparison_mismatches.append(f"{cond} {label}：conditions={left}, condition_comparison={right}")
    status_parts = []
    if not path.exists():
        status_parts.append("源文件不存在")
    elif data:
        status_parts.append("已解析" if not missing else f"核心字段部分缺失 {len(missing)}/{total_required}")
    else:
        status_parts.append("未解析到数据")
    if comparison_mismatches:
        status_parts.append(f"汇总交叉核对发现差异 {len(comparison_mismatches)} 项")
    if parse_notes:
        status_parts.append("存在解析提示")

    return {
        "source_filename": filename,
        "source_path": str(path),
        "exists": path.exists(),
        "model_label": model_label,
        "report_model": report_model,
        "missing_required_fields": missing,
        "comparison_mismatches": comparison_mismatches,
        "status": "；".join(status_parts) if status_parts else "已解析",
        "parse_notes": parse_notes,
    }
def build_sheets(parsed_models: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    core_headers = ["模型", "报告中的模型标识", "Schema条件", "条件说明", "Precision", "Recall", "Typed Triple Micro-F1", "类型组合符合率", "类型组合符合率口径"]
    supp_headers = ["模型", "Schema条件", "条件说明", "Entity Precision", "Entity Recall", "Entity Micro-F1", "Fact Triple Precision", "Fact Triple Recall", "Fact Triple Micro-F1", "Relation Macro-F1"]
    core_rows: List[List[Any]] = []
    supp_rows: List[List[Any]] = []
    for model in parsed_models:
        model_name = model["filename_label"]
        data = model["data"]
        for cond, cond_label in CONDITIONS:
            prefix = f"conditions.{cond}."
            p = data.get(prefix + "typed_triple_micro_PRIMARY.precision")
            r = data.get(prefix + "typed_triple_micro_PRIMARY.recall")
            f1 = data.get(prefix + "typed_triple_micro_PRIMARY.f1")
            pattern = data.get(prefix + "schema_metrics_case_macro_mean.schema_type_pattern_alignment_rate_case_macro_mean")
            if pattern is None:
                pattern = data.get(f"condition_comparison.schema_type_pattern_alignment_rate_case_macro_mean.{cond}")
            core_rows.append([
                model_name, data.get("model_label", data.get("model", model_name)), cond, cond_label,
                p, r, f1, pattern,
                "与固定自动参考图谱中实际观察到的12种主体类型—关系—客体类型组合比较；不等同于完整OWL合规率。"
            ])

            supp_rows.append([
                model_name, cond, cond_label,
                data.get(prefix + "entity_micro.precision"),
                data.get(prefix + "entity_micro.recall"),
                data.get(prefix + "entity_micro.f1"),
                data.get(prefix + "fact_triple_micro_SECONDARY.precision"),
                data.get(prefix + "fact_triple_micro_SECONDARY.recall"),
                data.get(prefix + "fact_triple_micro_SECONDARY.f1"),
                data.get(prefix + "relation_macro_f1"),
            ])
    return [
        {"name": "01_核心评价指标", "headers": core_headers, "rows": core_rows,
         "widths": [20, 22, 24, 20, 13, 13, 21, 18, 58]},
        {"name": "02_补充评价指标", "headers": supp_headers, "rows": supp_rows,
         "widths": [20, 24, 20, 16, 16, 17, 19, 19, 21, 18]},
    ]
def col_letter(n: int) -> str:
    result = ""
    while n:
        n, rem = divmod(n - 1, 26)
        result = chr(65 + rem) + result
    return result
def xml_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        if not math.isfinite(value):
            return ""
        return repr(value)
    return str(value)
def make_cell(ref: str, value: Any, header: Optional[str] = None, is_header: bool = False) -> str:
    if is_header:
        style = 1
        return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{escape(xml_text(value))}</t></is></c>'
    if value is None or value == "":
        return f'<c r="{ref}" s="2"/>'
    if isinstance(value, bool):
        return f'<c r="{ref}" s="2" t="b"><v>{1 if value else 0}</v></c>'
    if isinstance(value, (int, float)):
        style = 4 if isinstance(value, int) else 3
        return f'<c r="{ref}" s="{style}"><v>{xml_text(value)}</v></c>'
    text_value = xml_text(value)
    return f'<c r="{ref}" s="2" t="inlineStr"><is><t xml:space="preserve">{escape(text_value)}</t></is></c>'
def worksheet_xml(sheet: Dict[str, Any]) -> str:
    headers = sheet["headers"]
    rows = sheet["rows"]
    all_rows = [headers] + rows
    max_col = max((len(r) for r in all_rows), default=1)
    max_row = len(all_rows)
    last_col = col_letter(max_col)
    last_cell = f"{last_col}{max_row}"
    parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">',
        f'<dimension ref="A1:{last_cell}"/>',
        '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/><selection pane="bottomLeft" activeCell="A2" sqref="A2"/></sheetView></sheetViews>',
        '<sheetFormatPr defaultRowHeight="20"/>',
    ]
    widths = sheet.get("widths", [])
    if widths:
        parts.append('<cols>')
        for idx, width in enumerate(widths, start=1):
            parts.append(f'<col min="{idx}" max="{idx}" width="{float(width):g}" customWidth="1"/>')
        if len(widths) < max_col:
            parts.append(f'<col min="{len(widths)+1}" max="{max_col}" width="18" customWidth="1"/>')
        parts.append('</cols>')
    parts.append('<sheetData>')
    for row_idx, row in enumerate(all_rows, start=1):
        if row_idx == 1:
            parts.append(f'<row r="{row_idx}" ht="34" customHeight="1">')
        else:
            parts.append(f'<row r="{row_idx}" ht="32" customHeight="1">')
        for col_idx, value in enumerate(row, start=1):
            header = headers[col_idx - 1] if col_idx <= len(headers) else None
            parts.append(make_cell(f"{col_letter(col_idx)}{row_idx}", value, header, is_header=(row_idx == 1)))
        parts.append('</row>')
    parts.append('</sheetData>')
    if rows:
        parts.append(f'<autoFilter ref="A1:{last_col}{max_row}"/>')
    parts.append('<pageMargins left="0.25" right="0.25" top="0.5" bottom="0.5" header="0.2" footer="0.2"/>')
    parts.append('</worksheet>')
    return ''.join(parts)
def styles_xml() -> str:
    return '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <numFmts count="1"><numFmt numFmtId="164" formatCode="0.0000"/></numFmts>
  <fonts count="2">
    <font><sz val="10"/><name val="Aptos"/><family val="2"/></font>
    <font><b/><color rgb="FFFFFFFF"/><sz val="10"/><name val="Aptos"/><family val="2"/></font>
  </fonts>
  <fills count="3">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF1F4E78"/><bgColor indexed="64"/></patternFill></fill>
  </fills>
  <borders count="2">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border><left style="thin"><color rgb="FFD9E2F3"/></left><right style="thin"><color rgb="FFD9E2F3"/></right><top style="thin"><color rgb="FFD9E2F3"/></top><bottom style="thin"><color rgb="FFD9E2F3"/></bottom><diagonal/></border>
  </borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="5">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
    <xf numFmtId="164" fontId="0" fillId="0" borderId="1" xfId="0" applyNumberFormat="1" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="top"/></xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1"><alignment horizontal="right" vertical="top"/></xf>
  </cellXfs>
  <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>'''
def write_xlsx(path: Path, sheets: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook_ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel_ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    package_rel_ns = "http://schemas.openxmlformats.org/package/2006/relationships"
    content_types = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
    ]
    for idx in range(1, len(sheets) + 1):
        content_types.append(f'<Override PartName="/xl/worksheets/sheet{idx}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>')
    content_types.append('</Types>')

    root_rels = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>'''

    workbook = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        f'<workbook xmlns="{workbook_ns}" xmlns:r="{rel_ns}">',
        '<fileVersion appName="xl"/>',
        '<workbookPr/>',
        '<bookViews><workbookView xWindow="0" yWindow="0" windowWidth="24000" windowHeight="12000"/></bookViews>',
        '<sheets>',
    ]
    rels = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        f'<Relationships xmlns="{package_rel_ns}">',
    ]
    for idx, sheet in enumerate(sheets, start=1):
        workbook.append(f'<sheet name="{escape(sheet["name"])}" sheetId="{idx}" r:id="rId{idx}"/>')
        rels.append(f'<Relationship Id="rId{idx}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{idx}.xml"/>')
    style_rid = len(sheets) + 1
    rels.append(f'<Relationship Id="rId{style_rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>')
    rels.append('</Relationships>')
    workbook.append('</sheets><calcPr calcId="191029"/></workbook>')

    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", ''.join(content_types))
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", ''.join(workbook))
        zf.writestr("xl/_rels/workbook.xml.rels", ''.join(rels))
        zf.writestr("xl/styles.xml", styles_xml())
        for idx, sheet in enumerate(sheets, start=1):
            zf.writestr(f"xl/worksheets/sheet{idx}.xml", worksheet_xml(sheet))
def resolve_base_dir() -> Path:
    if len(sys.argv) > 1 and sys.argv[1].strip():
        return Path(sys.argv[1].strip().strip('"')).expanduser()
    if DEFAULT_BASE_DIR.exists():
        return DEFAULT_BASE_DIR
    script_dir = Path(__file__).resolve().parent
    expected_names = [filename for _, filename in MODEL_FILES]
    if any((script_dir / n).exists() for n in expected_names):
        return script_dir
    return DEFAULT_BASE_DIR
def main() -> int:
    base_dir = resolve_base_dir()
    print("=" * 78)
    print("XAMCO V4 四模型正式评价指标汇总（精简版：仅保留核心与补充指标）")
    print(f"输入/输出目录：{base_dir}")
    print("=" * 78)
    parsed_models: List[Dict[str, Any]] = []
    for model_label, filename in MODEL_FILES:
        path = base_dir / filename
        if not path.exists():
            data: Dict[str, Any] = {}
            parse_notes = ["文件不存在。"]
            print(f"[缺失] {filename}")
        else:
            try:
                data, parse_notes = parse_dump(path)
                print(f"[已读] {filename}：解析到 {len(data)} 个标量字段")
            except Exception as exc:
                data, parse_notes = {}, [f"读取失败：{type(exc).__name__}: {exc}"]
                print(f"[错误] {filename}：{parse_notes[-1]}")
        audit = inspect_model(model_label, filename, path, data, parse_notes)
        parsed_models.append({
            "filename_label": model_label,
            "filename": filename,
            "path": path,
            "data": data,
            "audit": audit,
        })
    if not any(model["data"] for model in parsed_models):
        print("\n错误：四个文件均未解析到有效字段。请确认 TXT 内容是关键字段核查导出文本，而非图片或截断内容。")
        return 2
    sheets = build_sheets(parsed_models)
    output_path = base_dir / OUTPUT_NAME
    write_xlsx(output_path, sheets)
    try:
        with zipfile.ZipFile(output_path, "r") as zf:
            bad_member = zf.testzip()
            if bad_member:
                raise RuntimeError(f"XLSX 压缩包校验失败：{bad_member}")
            xml_members = [name for name in zf.namelist() if name.endswith(".xml") or name.endswith(".rels")]
            for member in xml_members:
                ET.fromstring(zf.read(member))
    except Exception as exc:
        print(f"\n[错误] 输出文件校验失败：{exc}")
        return 3
    valid_source_count = sum(1 for x in parsed_models if x["data"])
    print("\n完成。")
    print(f"Excel：{output_path}")
    print(f"已解析模型文件：{valid_source_count}/4")
    print("工作表：01_核心评价指标、02_补充评价指标")
    return 0
if __name__ == "__main__":
    raise SystemExit(main())