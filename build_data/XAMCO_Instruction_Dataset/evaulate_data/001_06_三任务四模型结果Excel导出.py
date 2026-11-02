"""001_06 三任务四模型结果 Excel 导出（本地 Windows 运行）
用途：
1. 读取 001_05 三任务正式推理的四个模型规范化 JSONL。
2. 检查记录数量、唯一键、任务分布，并统计格式通过、API 失败和其他未通过记录。
3. 导出 Excel 工作簿，包含汇总、全部结果、分模型结果、需关注记录、格式修复记录、导入问题和填写说明。
4. 本脚本只读源 JSONL；不调用 API、不读取 Ground Truth、不修改模型结果、不自动修复内容。
正式任务：T02 临床表现信息抽取、T03 疾病识别、T08 医案溯源识别。
数据规模：55 则病例 × 3 项任务 = 165 条/模型；4 个模型共 660 条目标记录。
仅使用 Python 标准库生成 XLSX，不需要额外安装 Excel 操作包。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import traceback
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple
from xml.sax.saxutils import escape
# 固定本地路径
LOCAL_HOME = Path("H:/LAB")
EVALUATE_ROOT = (LOCAL_HOME / "out-data" / "out(build_data)" / "XAMCO_Instruction_Dataset" / "evaulate_data")
DEFAULT_INPUT_DIR = EVALUATE_ROOT / "001_05_三任务四模型正式推理"
DEFAULT_OUTPUT_DIR = EVALUATE_ROOT / "001_06_三任务四模型结果Excel导出"
MODELS = [
    ("deepseek-v4-pro", "DeepSeek-V4-Pro", "001_05_deepseek-v4-pro_规范化结果.jsonl"),
    ("gpt-5.5", "GPT-5.5", "001_05_gpt-5.5_规范化结果.jsonl"),
    ("qwen3.8-max", "Qwen3.8-Max", "001_05_qwen3.8-max_规范化结果.jsonl"),
    ("gemini-3.8-flash", "Gemini-3.8-Flash", "001_05_gemini-3.8-flash_规范化结果.jsonl"),
]
EXPECTED_CASES = 55
EXPECTED_PER_TASK = 55
EXPECTED_PER_MODEL = 165
EXPECTED_TASKS = {"T02": 55, "T03": 55, "T08": 55}
ACCEPTED_FINAL_STATUSES = {"pass", "pass_after_format_repair"}
DETAIL_HEADERS = [
    "模型", "sample_order", "病例ID", "task_code", "task_type", "status",
    "format_valid", "format_repair_used", "疾病", "症状", "舌象", "脉象",
    "医家", "出处", "朝代", "prediction_json", "validation_errors", "源文件", "源行号",
]
SUMMARY_HEADERS = [
    "模型ID", "模型名称", "文件存在", "记录数", "唯一键数", "重复键数",
    "T02", "T03", "T08", "pass状态数", "修复后通过状态数", "format_valid为TRUE数",
    "API失败数", "未通过记录数", "导出完整性状态",
]
FOCUS_HEADERS = [
    "模型ID", "模型名称", "sample_order", "病例ID", "task_code", "task_type",
    "status", "format_valid", "prediction_json", "validation_errors", "error", "源JSONL文件", "源行号",
]
REPAIR_HEADERS = [
    "模型ID", "模型名称", "sample_order", "病例ID", "task_code", "task_type",
    "status", "format_valid", "说明", "源JSONL文件", "源行号",
]
ISSUE_HEADERS = ["级别", "模型ID", "源文件", "源行号", "sample_order", "病例ID", "task_code", "问题"]
def log(message: str, log_lines: List[str]) -> None:
    line = f"[{datetime.now().astimezone().isoformat(timespec='seconds')}] {message}"
    print(line)
    log_lines.append(line)
def parse_jsonl(
    path: Path,
    model_id: str,
    model_name: str,
    issues: List[List[Any]],
    log_lines: List[str],
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if not path.exists():
        issues.append(["ERROR", model_id, str(path), "", "", "", "", "规范化结果文件不存在"])
        log(f"文件缺失：{path}", log_lines)
        return rows
    with path.open("r", encoding="utf-8-sig") as handle:
        for line_number, raw in enumerate(handle, start=1):
            if not raw.strip():
                continue
            try:
                item = json.loads(raw)
            except json.JSONDecodeError as exc:
                issues.append(["ERROR", model_id, str(path), line_number, "", "", "", f"JSONL 解析失败：{exc}"])
                continue
            if not isinstance(item, dict):
                issues.append(["ERROR", model_id, str(path), line_number, "", "", "", "该行 JSON 顶层不是对象"])
                continue
            item = dict(item)
            item["_model_id"] = model_id
            item["_model_name"] = model_name
            item["_source_file"] = str(path)
            item["_source_line"] = line_number
            rows.append(item)
    return rows
def bool_display(value: Any) -> str:
    if value is True:
        return "TRUE"
    if value is False:
        return "FALSE"
    if value is None:
        return ""
    return str(value)
def extract_prediction(item: Dict[str, Any]) -> Dict[str, Any]:
    pred = item.get("prediction")
    if isinstance(pred, dict):
        return pred
    raw = item.get("prediction_json")
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return {}
def compact_json(value: Any) -> str:
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            return json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
        except json.JSONDecodeError:
            return value
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")) if value is not None else ""
def parse_repair_used(item: Dict[str, Any]) -> bool:
    return bool(
        item.get("format_repair_used") is True
        or str(item.get("status", "")) == "pass_after_format_repair"
    )
def validation_errors_text(item: Dict[str, Any]) -> str:
    errors = item.get("validation_errors", [])
    if isinstance(errors, (dict, list)):
        return json.dumps(errors, ensure_ascii=False)
    return str(errors or "")
def build_detail_row(item: Dict[str, Any]) -> List[Any]:
    pred = extract_prediction(item)
    clinical = pred.get("临床表现信息") if isinstance(pred.get("临床表现信息"), dict) else {}
    return [
        item.get("_model_id", item.get("model", "")),
        item.get("sample_order", ""),
        item.get("id", ""),
        item.get("task_code", ""),
        item.get("task_type", ""),
        item.get("status", ""),
        bool_display(item.get("format_valid")),
        bool_display(parse_repair_used(item)),
        pred.get("疾病", ""),
        clinical.get("症状", ""),
        clinical.get("舌象", ""),
        clinical.get("脉象", ""),
        pred.get("医家", ""),
        pred.get("出处", ""),
        pred.get("朝代", ""),
        compact_json(item.get("prediction_json", pred)),
        validation_errors_text(item),
        item.get("_source_file", ""),
        item.get("_source_line", ""),
    ]
def build_focus_row(item: Dict[str, Any]) -> List[Any]:
    return [
        item.get("_model_id", item.get("model", "")),
        item.get("_model_name", ""),
        item.get("sample_order", ""),
        item.get("id", item.get("case_id", "")),
        item.get("task_code", ""),
        item.get("task_type", ""),
        item.get("status", ""),
        bool_display(item.get("format_valid")),
        compact_json(item.get("prediction_json", item.get("prediction"))),
        validation_errors_text(item),
        str(item.get("error") or ""),
        item.get("_source_file", ""),
        item.get("_source_line", ""),
    ]
def excel_col(n: int) -> str:
    out = ""
    while n:
        n, rem = divmod(n - 1, 26)
        out = chr(65 + rem) + out
    return out
def xml_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    return str(value)
def make_cell(ref: str, value: Any, style_id: int) -> str:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'<c r="{ref}" s="{style_id}" t="n"><v>{value}</v></c>'
    if isinstance(value, bool):
        return f'<c r="{ref}" s="{style_id}" t="b"><v>{1 if value else 0}</v></c>'
    text = xml_text(value)
    if not text:
        return f'<c r="{ref}" s="{style_id}" t="inlineStr"><is><t></t></is></c>'
    preserve = ' xml:space="preserve"' if text != text.strip() or "\n" in text or "\r" in text else ""
    return f'<c r="{ref}" s="{style_id}" t="inlineStr"><is><t{preserve}>{escape(text)}</t></is></c>'
def safe_sheet_name(name: str) -> str:
    return name[:31]
def sheet_xml(
    rows: List[List[Any]],
    headers: List[str],
    widths: List[int],
    highlight_rows: Dict[int, int] | None = None,
) -> str:
    highlight_rows = highlight_rows or {}
    max_cols = len(headers)
    max_rows = max(1, len(rows) + 1)
    last_cell = f"{excel_col(max_cols)}{max_rows}"
    parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">',
        f'<dimension ref="A1:{last_cell}"/>',
        '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>',
        '<sheetFormatPr defaultRowHeight="30"/>', '<cols>',
    ]
    for idx, width in enumerate(widths, start=1):
        parts.append(f'<col min="{idx}" max="{idx}" width="{width}" customWidth="1"/>')
    parts.append('</cols><sheetData>')
    header_cells = ''.join(make_cell(f'{excel_col(c)}1', headers[c - 1], 1) for c in range(1, max_cols + 1))
    parts.append(f'<row r="1" ht="32" customHeight="1">{header_cells}</row>')
    for row_idx, values in enumerate(rows, start=2):
        values = list(values) + [""] * max(0, max_cols - len(values))
        style_id = highlight_rows.get(row_idx - 1, 2)
        cells = ''.join(make_cell(f'{excel_col(c)}{row_idx}', values[c - 1], style_id) for c in range(1, max_cols + 1))
        parts.append(f'<row r="{row_idx}" ht="42" customHeight="1">{cells}</row>')
    parts.append('</sheetData>')
    if rows:
        parts.append(f'<autoFilter ref="A1:{excel_col(max_cols)}{max_rows}"/>')
    parts.append('</worksheet>')
    return ''.join(parts)
def write_xlsx(path: Path, sheets: List[Tuple[str, List[str], List[List[Any]], List[int], Dict[int, int]]]) -> None:
    """仅使用标准库写入最小 OOXML 工作簿。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet_names = [safe_sheet_name(sheet[0]) for sheet in sheets]
    if len(sheet_names) != len(set(sheet_names)):
        raise ValueError(f"Excel 工作表名称重复：{sheet_names}")
    content_overrides = ''.join(
        f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for i in range(1, len(sheets) + 1)
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        f'{content_overrides}</Types>'
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>'
    )
    workbook_sheets = ''.join(
        f'<sheet name="{escape(name)}" sheetId="{i}" r:id="rId{i}"/>'
        for i, name in enumerate(sheet_names, start=1)
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets>{workbook_sheets}</sheets><calcPr calcId="191029"/></workbook>'
    )
    sheet_rels = ''.join(
        f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
        for i in range(1, len(sheets) + 1)
    )
    styles_rel_id = len(sheets) + 1
    workbook_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'{sheet_rels}<Relationship Id="rId{styles_rel_id}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '</Relationships>'
    )
    styles_xml = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <fonts count="3">
    <font><sz val="10"/><name val="等线"/><family val="2"/></font>
    <font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="等线"/><family val="2"/></font>
    <font><b/><sz val="10"/><color rgb="FF9C0006"/><name val="等线"/><family val="2"/></font>
  </fonts>
  <fills count="5">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF1F4E78"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFFC7CE"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFE2F0D9"/><bgColor indexed="64"/></patternFill></fill>
  </fills>
  <borders count="2">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border><left style="thin"><color rgb="FFD9E2F3"/></left><right style="thin"><color rgb="FFD9E2F3"/></right><top style="thin"><color rgb="FFD9E2F3"/></top><bottom style="thin"><color rgb="FFD9E2F3"/></bottom><diagonal/></border>
  </borders>
  <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
  <cellXfs count="5">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyAlignment="1"><alignment vertical="center" wrapText="1" horizontal="center"/></xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="2" fillId="3" borderId="1" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="0" fillId="4" borderId="1" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
  </cellXfs>
  <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
</styleSheet>'''
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", workbook_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        zf.writestr("xl/styles.xml", styles_xml)
        for i, (name, headers, rows, widths, highlights) in enumerate(sheets, start=1):
            zf.writestr(f"xl/worksheets/sheet{i}.xml", sheet_xml(rows, headers, widths, highlights))
def main() -> int:
    parser = argparse.ArgumentParser(
        description="001_06 三任务四模型规范化 JSONL 导出 Excel（只读源文件，不调用 API）"
    )
    parser.add_argument("--input-dir", default=str(DEFAULT_INPUT_DIR), help="001_05 三任务规范化 JSONL 所在目录")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR), help="001_06 三任务 Excel 输出目录")
    args = parser.parse_args()
    input_dir = Path(args.input_dir)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    log_lines: List[str] = []
    log("001_06 三任务四模型结果 Excel 导出启动；不调用 API、不读取 Ground Truth、不修改源 JSONL。", log_lines)
    log(f"输入目录：{input_dir}", log_lines)
    log(f"输出目录：{output_dir}", log_lines)
    all_items: List[Dict[str, Any]] = []
    import_issues: List[List[Any]] = []
    summary_rows: List[List[Any]] = []
    focus_rows: List[List[Any]] = []
    repair_rows: List[List[Any]] = []
    per_model_rows: Dict[str, List[List[Any]]] = {}
    model_export_states: Dict[str, str] = {}
    model_counts: Dict[str, Dict[str, Any]] = {}
    for model_id, model_name, filename in MODELS:
        path = input_dir / filename
        model_items = parse_jsonl(path, model_id, model_name, import_issues, log_lines)
        all_items.extend(model_items)
        per_model_rows[model_name] = [build_detail_row(item) for item in model_items]
        counts = Counter(str(item.get("task_code", "")) for item in model_items)
        keys = []
        for item in model_items:
            try:
                sample_key = (int(item.get("sample_order")), str(item.get("id", "")), str(item.get("task_code", "")))
            except (TypeError, ValueError):
                sample_key = (str(item.get("sample_order", "")), str(item.get("id", "")), str(item.get("task_code", "")))
            keys.append(sample_key)
            status = str(item.get("status", ""))
            format_valid = item.get("format_valid") is True
            has_prediction = isinstance(item.get("prediction"), dict)
            valid_final = status in ACCEPTED_FINAL_STATUSES and format_valid and has_prediction
            if not valid_final:
                focus_rows.append(build_focus_row(item))
            if parse_repair_used(item):
                repair_rows.append([
                    model_id, model_name, item.get("sample_order", ""), item.get("id", ""),
                    item.get("task_code", ""), item.get("task_type", ""), status,
                    bool_display(item.get("format_valid")),
                    "该记录曾使用格式修复；本表仅登记状态，不代表首次输出通过。",
                    item.get("_source_file", ""), item.get("_source_line", ""),
                ])
        unique_keys = len(set(keys))
        duplicates = len(keys) - unique_keys
        expected_task_counts = counts == Counter(EXPECTED_TASKS)
        structure_complete = (
            path.exists()
            and len(model_items) == EXPECTED_PER_MODEL
            and unique_keys == EXPECTED_PER_MODEL
            and duplicates == 0
            and expected_task_counts
        )
        api_failed_count = sum(1 for item in model_items if str(item.get("status", "")) == "api_failed")
        pass_count = sum(
            1 for item in model_items
            if str(item.get("status", "")) == "pass"
            and item.get("format_valid") is True
            and isinstance(item.get("prediction"), dict)
        )
        repaired_pass_count = sum(
            1 for item in model_items
            if str(item.get("status", "")) == "pass_after_format_repair"
            and item.get("format_valid") is True
            and isinstance(item.get("prediction"), dict)
        )
        format_valid_count = sum(1 for item in model_items if item.get("format_valid") is True)
        not_pass_count = sum(
            1 for item in model_items
            if not (
                str(item.get("status", "")) in ACCEPTED_FINAL_STATUSES
                and item.get("format_valid") is True
                and isinstance(item.get("prediction"), dict)
            )
        )
        state = "PASS_STRUCTURE" if structure_complete else "CHECK_REQUIRED"
        model_export_states[model_id] = state
        model_counts[model_id] = {
            "records": len(model_items),
            "unique_keys": unique_keys,
            "duplicates": duplicates,
            "task_counts": {task: counts.get(task, 0) for task in EXPECTED_TASKS},
            "pass": pass_count,
            "pass_after_format_repair": repaired_pass_count,
            "format_valid_true": format_valid_count,
            "api_failed": api_failed_count,
            "not_pass": not_pass_count,
            "structure_state": state,
        }
        summary_rows.append([
            model_id, model_name, path.exists(), len(model_items), unique_keys, duplicates,
            counts.get("T02", 0), counts.get("T03", 0), counts.get("T08", 0),
            pass_count, repaired_pass_count, format_valid_count, api_failed_count, not_pass_count, state,
        ])
        log(
            f"读取完成：{model_id} | 记录={len(model_items)}/{EXPECTED_PER_MODEL} | 唯一键={unique_keys} "
            f"| T02/T03/T08={counts.get('T02', 0)}/{counts.get('T03', 0)}/{counts.get('T08', 0)} "
            f"| API失败={api_failed_count} | 未通过={not_pass_count} | {state}",
            log_lines,
        )
    all_detail_rows = [build_detail_row(item) for item in all_items]
    detail_widths = [18, 12, 16, 12, 24, 24, 12, 16, 28, 34, 22, 22, 20, 36, 14, 68, 44, 76, 12]
    summary_widths = [20, 22, 12, 12, 12, 12, 10, 10, 10, 14, 20, 18, 14, 16, 22]
    focus_widths = [20, 22, 12, 16, 12, 24, 22, 14, 68, 44, 60, 76, 12]
    repair_widths = [20, 22, 12, 16, 12, 24, 24, 14, 60, 76, 12]
    issue_widths = [12, 20, 80, 12, 12, 16, 12, 64]
    instruction_widths = [22, 120]
    instruction_rows = [
        ["用途", "导出当前三任务（T02、T03、T08）四模型规范化 JSONL，便于人工查看；不调用 API、不读取 Ground Truth、不修改源 JSONL。"],
        ["数据规模", "55 则病例 × 3 项任务 = 165 条/模型；四个模型目标总数为 660 条。"],
        ["工作表说明", "汇总：每个模型的数量与状态；全部结果：所有模型合并；各模型工作表：分模型结果；需关注记录：API 失败、格式标记未通过或预测对象缺失的记录。"],
        ["格式修复记录", "记录 status 为 pass_after_format_repair 或 format_repair_used 为 true 的记录。该表只登记信息，不修改输出。"],
        ["结果保护", "所有来源 JSONL 均只读；本脚本不会调用模型 API、不会读取 Ground Truth，也不会自动修正任何预测内容。"],
        ["状态说明", "PASS_STRUCTURE 只表示记录数、唯一键和任务分布符合预期；具体有效输出数、API 失败数和未通过记录数请分别查看汇总列。"],
    ]
    sheets: List[Tuple[str, List[str], List[List[Any]], List[int], Dict[int, int]]] = [
        ("汇总", SUMMARY_HEADERS, summary_rows, summary_widths, {}),
        ("全部结果", DETAIL_HEADERS, all_detail_rows, detail_widths, {}),
    ]
    for _, model_name, _ in MODELS:
        sheets.append((model_name, DETAIL_HEADERS, per_model_rows.get(model_name, []), detail_widths, {}))
    sheets.append(("需关注记录", FOCUS_HEADERS, focus_rows, focus_widths, {i + 2: 3 for i in range(len(focus_rows))}))
    sheets.append(("格式修复记录", REPAIR_HEADERS, repair_rows, repair_widths, {}))
    sheets.append(("导入问题", ISSUE_HEADERS, import_issues, issue_widths, {i + 2: 3 for i in range(len(import_issues))}))
    sheets.append(("填写说明", ["项目", "说明"], instruction_rows, instruction_widths, {}))
    workbook_path = output_dir / "001_06_三任务四模型结果人工复核工作簿.xlsx"
    write_xlsx(workbook_path, sheets)
    overall_summary = {
        "stage": "001_06_三任务四模型结果Excel导出",
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "api_called": False,
        "ground_truth_loaded": False,
        "source_jsonl_modified": False,
        "expected_tasks": list(EXPECTED_TASKS),
        "expected_cases": EXPECTED_CASES,
        "expected_records_per_task": EXPECTED_PER_TASK,
        "expected_records_per_model": EXPECTED_PER_MODEL,
        "expected_total_records": EXPECTED_PER_MODEL * len(MODELS),
        "total_records_read": len(all_items),
        "focus_record_count": len(focus_rows),
        "format_repair_record_count": len(repair_rows),
        "model_export_states": model_export_states,
        "model_counts": model_counts,
        "workbook": str(workbook_path),
        "note": "本阶段只导出和登记；即使存在 API 失败或格式未通过记录，也会保留并列入需关注记录，不自动补写预测内容。",
    }
    summary_path = output_dir / "001_06_三任务导出汇总.json"
    summary_path.write_text(json.dumps(overall_summary, ensure_ascii=False, indent=2), encoding="utf-8")
    log_path = output_dir / "001_06_三任务运行日志.txt"
    log_lines.append(f"[{datetime.now().astimezone().isoformat(timespec='seconds')}] 工作簿：{workbook_path}")
    log_lines.append(f"[{datetime.now().astimezone().isoformat(timespec='seconds')}] 导出汇总：{summary_path}")
    log_path.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    print("\n========== 001_06 三任务导出结果 ==========")
    print(f"读取记录总数：{len(all_items)} / {EXPECTED_PER_MODEL * len(MODELS)}")
    print(f"需关注记录：{len(focus_rows)}")
    print(f"格式修复记录：{len(repair_rows)}")
    print(f"Excel：{workbook_path}")
    print(f"汇总：{summary_path}")
    print(f"日志：{log_path}")
    print("注意：只读导出；未调用 API、未读取 Ground Truth、未修改源 JSONL。")
    return 0 if not import_issues else 1
if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        traceback.print_exc()
        raise SystemExit(1)
'''
D:\ProgramData\Anaconda\envs\torch311\python.exe H:\LAB\demo\build_data\XAMCO_Instruction_Dataset\evaulate_data\001_06_三任务四模型结果Excel导出.py 
[2026-10-13T09:55:37+08:00] 001_06 三任务四模型结果 Excel 导出启动；不调用 API、不读取 Ground Truth、不修改源 JSONL。
[2026-10-13T09:55:37+08:00] 输入目录：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_05_三任务四模型正式推理
[2026-10-13T09:55:37+08:00] 输出目录：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_06_三任务四模型结果Excel导出
[2026-10-13T09:55:37+08:00] 读取完成：deepseek-v4-pro | 记录=165/165 | 唯一键=165 | T02/T03/T08=55/55/55 | API失败=0 | 未通过=0 | PASS_STRUCTURE
[2026-10-13T09:55:37+08:00] 读取完成：gpt-5.5 | 记录=165/165 | 唯一键=165 | T02/T03/T08=55/55/55 | API失败=0 | 未通过=0 | PASS_STRUCTURE
[2026-10-13T09:55:37+08:00] 读取完成：qwen3.8-max | 记录=165/165 | 唯一键=165 | T02/T03/T08=55/55/55 | API失败=0 | 未通过=0 | PASS_STRUCTURE
[2026-10-13T09:55:37+08:00] 读取完成：gemini-3.8-flash | 记录=165/165 | 唯一键=165 | T02/T03/T08=55/55/55 | API失败=0 | 未通过=0 | PASS_STRUCTURE
========== 001_06 三任务导出结果 ==========
读取记录总数：660 / 660
需关注记录：0
格式修复记录：0
Excel：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_06_三任务四模型结果Excel导出\001_06_三任务四模型结果人工复核工作簿.xlsx
汇总：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_06_三任务四模型结果Excel导出\001_06_三任务导出汇总.json
日志：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_06_三任务四模型结果Excel导出\001_06_三任务运行日志.txt
注意：只读导出；未调用 API、未读取 Ground Truth、未修改源 JSONL。
进程已结束,退出代码0
'''