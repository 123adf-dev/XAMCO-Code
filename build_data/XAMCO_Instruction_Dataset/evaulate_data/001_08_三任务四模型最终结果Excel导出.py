"""001_08 三任务四模型最终结果 Excel 导出（本地 Windows 运行）
当前冻结任务：T02 临床表现信息抽取、T03 疾病识别、T08 医案溯源识别。
每个模型 55 则病例 × 3 项任务 = 165 条，四模型共 660 条。
用途：
1. 读取 001_07 三任务最终复核生成的四个派生 JSONL。
2. 读取 001_07 三任务最终格式复核报告、001_05 三任务 API-safe 输入和正式 Schema。
3. 独立复核任务键、记录数量、任务覆盖、状态、字段类型、层级、字段顺序、分隔符和 T08 朝代条件。
4. 通过 Python 标准库生成 Excel 工作簿、导出汇总 JSON 和运行日志。
不做的事情：
- 不调用 API，不读取 Ground Truth。
- 不修改或覆盖 001_05 / 001_07 的任何输入文件。
- 不做人工字段值修正；当前三任务流程没有 T01，因此旧版 T01 药物修正记录不适用。
- 不评价医学内容是否正确，不改变模型预测值。
- Excel 写入采用 Python 标准库生成最小 OOXML 工作簿，无需第三方 Excel 库。
"""
from __future__ import annotations

import json
import re
import sys
import traceback
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape
# 固定路径：直接写完整地址，便于定位
EVALUATE_ROOT = Path("H:/LAB/out-data/out(build_data)/XAMCO_Instruction_Dataset/evaulate_data")
SOURCE_DIR = EVALUATE_ROOT / "001_05_三任务四模型正式推理"
API_SAFE_INPUT_FILE = SOURCE_DIR / "001_05_三任务待推理输入_不含GroundTruth.jsonl"
SCHEMA_FILE = SOURCE_DIR / "001_05_三任务正式输出Schema.json"
FINAL_RESULT_DIR = EVALUATE_ROOT / "001_07_三任务人工格式修正与最终复核"
FINAL_REVIEW_REPORT = FINAL_RESULT_DIR / "001_07_三任务最终格式复核报告.json"
OUTPUT_DIR = EVALUATE_ROOT / "001_08_三任务四模型最终结果Excel导出"
WORKBOOK_FILE = OUTPUT_DIR / "001_08_三任务四模型最终结果汇总.xlsx"
SUMMARY_FILE = OUTPUT_DIR / "001_08_三任务导出汇总.json"
LOG_FILE = OUTPUT_DIR / "001_08_三任务运行日志.txt"
MODELS = [
    ("deepseek-v4-pro", "DeepSeek-V4-Pro", "001_05_deepseek-v4-pro_最终复核结果.jsonl"),
    ("gpt-5.5", "GPT-5.5", "001_05_gpt-5.5_最终复核结果.jsonl"),
    ("qwen3.8-max", "Qwen3.8-Max", "001_05_qwen3.8-max_最终复核结果.jsonl"),
    ("gemini-3.8-flash", "Gemini-3.8-Flash", "001_05_gemini-3.8-flash_最终复核结果.jsonl"),
]
EXPECTED_TASKS = {
    "T02": "临床表现信息抽取",
    "T03": "疾病识别",
    "T08": "医案溯源识别",
}
TASK_ORDER = ["T02", "T03", "T08"]
EXPECTED_CASES = 55
EXPECTED_PER_TASK_PER_MODEL = 55
EXPECTED_PER_MODEL = EXPECTED_CASES * len(TASK_ORDER)
EXPECTED_TOTAL = EXPECTED_PER_MODEL * len(MODELS)
ACCEPTED_FINAL_STATUSES = {"pass", "pass_after_format_repair"}
FORBIDDEN_MARKDOWN_MARKERS = ("**", "*", "#", "`", "•")
SUMMARY_HEADERS = [
    "模型ID", "模型名称", "文件存在", "记录数", "唯一任务键数", "重复键数", "病例数",
    "T02", "T03", "T08", "status=pass", "status=pass_after_format_repair",
    "曾使用格式修复", "本阶段人工修正条数", "最终Schema通过数", "最终Schema失败数", "最终状态",
]
DETAIL_HEADERS = [
    "模型ID", "模型名称", "sample_order", "病例ID", "task_code", "task_type", "模型状态",
    "format_valid原标记", "曾使用格式修复", "本阶段人工修正", "最终Schema校验",
    "疾病", "症状", "舌象", "脉象", "医家", "出处", "朝代",
    "prediction_json", "validation_errors", "来源JSONL", "源行号",
]
MANUAL_NOTE_HEADERS = ["项目", "说明"]
REPAIR_HEADERS = [
    "模型ID", "模型名称", "sample_order", "病例ID", "task_code", "task_type", "最终模型状态",
    "format_valid原标记", "最终Schema校验", "说明",
]
REVIEW_HEADERS = [
    "模型ID", "模型名称", "001_07最终报告状态", "本次独立复核状态", "记录数", "唯一键数", "重复键数",
    "T02", "T03", "T08", "status=pass数", "修复后通过状态数", "曾使用格式修复数",
    "本阶段人工修正数", "最终Schema通过数", "最终Schema失败数", "问题说明",
]
ISSUE_HEADERS = ["级别", "模型ID", "源文件", "源行号", "sample_order", "病例ID", "task_code", "问题"]
def log(message: str, log_lines: List[str]) -> None:
    line = f"[{datetime.now().astimezone().isoformat(timespec='seconds')}] {message}"
    print(line)
    log_lines.append(line)
def read_json(path: Path) -> Any:
    if not path.is_file():
        raise FileNotFoundError(f"必要 JSON 文件不存在：{path}")
    with path.open("r", encoding="utf-8-sig") as handle:
        return json.load(handle)
def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.is_file():
        raise FileNotFoundError(f"必要 JSONL 文件不存在：{path}")
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig") as handle:
        for line_number, raw in enumerate(handle, start=1):
            if not raw.strip():
                continue
            try:
                row = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError(f"JSONL 解析失败：{path} 第 {line_number} 行：{exc}") from exc
            if not isinstance(row, dict):
                raise ValueError(f"JSONL 第 {line_number} 行顶层必须是 JSON object：{path}")
            row["_source_line"] = line_number
            row["_source_file"] = str(path)
            rows.append(row)
    return rows
def key_of(row: Dict[str, Any]) -> Tuple[int, str, str]:
    try:
        sample_order = int(row.get("sample_order"))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"非法 sample_order：{row.get('sample_order')!r}") from exc
    case_id = str(row.get("id", "")).strip()
    task_code = str(row.get("task_code", "")).strip()
    if not case_id or not task_code:
        raise ValueError(f"记录缺少病例ID或 task_code：{row}")
    return sample_order, case_id, task_code
def compact_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
def value_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)
def repair_used(row: Dict[str, Any]) -> bool:
    return row.get("format_repair_used") is True or str(row.get("status", "")) == "pass_after_format_repair"
def validate_schema_node(value: Any, node: Dict[str, Any], path: str = "$") -> List[str]:
    errors: List[str] = []
    if "oneOf" in node:
        branches = node.get("oneOf", [])
        valid_count = sum(1 for branch in branches if not validate_schema_node(value, branch, path))
        if valid_count != 1:
            errors.append(f"{path}: 未恰好匹配一个合法 Schema 分支")
        return errors

    expected_type = node.get("type")
    type_ok = True
    if expected_type == "object":
        type_ok = isinstance(value, dict)
    elif expected_type == "string":
        type_ok = isinstance(value, str)
    elif expected_type == "array":
        type_ok = isinstance(value, list)
    elif expected_type == "integer":
        type_ok = isinstance(value, int) and not isinstance(value, bool)
    elif expected_type == "number":
        type_ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    elif expected_type == "boolean":
        type_ok = isinstance(value, bool)
    elif expected_type == "null":
        type_ok = value is None
    if expected_type and not type_ok:
        return [f"{path}: 类型错误，期望 {expected_type}，实际 {type(value).__name__}"]

    if isinstance(value, str):
        if len(value) < int(node.get("minLength", 0)):
            errors.append(f"{path}: 字符串长度小于 minLength")
        if not value.strip():
            errors.append(f"{path}: 字符串为空或仅含空白字符")
        forbidden = [marker for marker in FORBIDDEN_MARKDOWN_MARKERS if marker in value]
        if forbidden:
            errors.append(f"{path}: 字段值含禁止的 Markdown 装饰符号 {forbidden}")
        enum_values = node.get("enum")
        if isinstance(enum_values, list) and value not in enum_values:
            errors.append(f"{path}: 值不在 Schema enum 允许范围内")

    if isinstance(value, dict):
        properties = node.get("properties", {})
        if not isinstance(properties, dict):
            return [f"{path}: Schema properties 不是 object"]
        missing = [key for key in node.get("required", []) if key not in value]
        if missing:
            errors.append(f"{path}: 缺少必需字段 {missing}")
        if node.get("additionalProperties") is False:
            extras = [key for key in value if key not in properties]
            if extras:
                errors.append(f"{path}: 存在额外字段 {extras}")
        expected_order = node.get("x-field-order", list(properties.keys()))
        if expected_order and list(value.keys()) != list(expected_order):
            errors.append(f"{path}: 字段顺序不符合冻结顺序，期望 {list(expected_order)}，实际 {list(value.keys())}")
        for key, child_value in value.items():
            if key in properties:
                errors.extend(validate_schema_node(child_value, properties[key], f"{path}.{key}"))
    elif isinstance(value, list) and "items" in node:
        for index, child_value in enumerate(value):
            errors.extend(validate_schema_node(child_value, node["items"], f"{path}[{index}]"))
    return errors
def validate_prediction(task_code: str, prediction: Dict[str, Any], schema_doc: Dict[str, Any]) -> List[str]:
    task_schema = schema_doc.get("tasks", {}).get(task_code)
    if not isinstance(task_schema, dict):
        return [f"正式 Schema 缺少任务 {task_code}"]
    errors = validate_schema_node(prediction, task_schema)
    if task_code == "T03":
        disease = prediction.get("疾病")
        if isinstance(disease, str):
            if "，" in disease:
                errors.append("$.疾病: 多个疾病名称必须使用英文半角逗号分隔，不应使用中文逗号")
            if re.search(r"\s,|,\s", disease):
                errors.append("$.疾病: 英文半角逗号前后不得有空格")
    return errors
def parse_prediction(row: Dict[str, Any], model_id: str) -> Dict[str, Any]:
    prediction = row.get("prediction")
    if not isinstance(prediction, dict):
        raise ValueError(f"{model_id} {key_of(row)} 的 prediction 不是 JSON object")
    prediction_json = row.get("prediction_json")
    if not isinstance(prediction_json, str):
        raise ValueError(f"{model_id} {key_of(row)} 缺少字符串 prediction_json")
    try:
        parsed = json.loads(prediction_json)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{model_id} {key_of(row)} 的 prediction_json 无法解析") from exc
    if not isinstance(parsed, dict) or parsed != prediction:
        raise ValueError(f"{model_id} {key_of(row)} 的 prediction 与 prediction_json 内容不一致")
    return prediction
def check_input_contract(rows: List[Dict[str, Any]], schema_doc: Dict[str, Any]) -> set:
    if not isinstance(schema_doc, dict) or not isinstance(schema_doc.get("tasks"), dict):
        raise ValueError("正式 Schema JSON 结构不合法")
    schema_tasks = schema_doc["tasks"]
    if set(schema_tasks.keys()) != set(TASK_ORDER):
        raise ValueError(f"三任务正式 Schema 必须且只能包含 {TASK_ORDER}，实际为 {list(schema_tasks)}")
    if len(rows) != EXPECTED_PER_MODEL:
        raise ValueError(f"冻结 API-safe 输入应为 {EXPECTED_PER_MODEL} 条，实际 {len(rows)} 条")
    keys = [key_of(row) for row in rows]
    expected_keys = set(keys)
    if len(expected_keys) != EXPECTED_PER_MODEL:
        raise ValueError(f"冻结 API-safe 输入存在重复任务键：记录数={len(rows)}，唯一键={len(expected_keys)}")
    counts = Counter(key[2] for key in expected_keys)
    if dict(counts) != {task: EXPECTED_PER_TASK_PER_MODEL for task in TASK_ORDER}:
        raise ValueError(f"冻结 API-safe 输入任务分布异常：{dict(counts)}")
    case_ids = {key[1] for key in expected_keys}
    if len(case_ids) != EXPECTED_CASES:
        raise ValueError(f"冻结 API-safe 输入应包含 {EXPECTED_CASES} 个病例，实际 {len(case_ids)} 个")
    for case_id in case_ids:
        case_tasks = {key[2] for key in expected_keys if key[1] == case_id}
        if case_tasks != set(TASK_ORDER):
            raise ValueError(f"病例 {case_id} 的任务覆盖不完整：{sorted(case_tasks)}")
    for row in rows:
        task_code = str(row.get("task_code", ""))
        if row.get("task_type") != EXPECTED_TASKS.get(task_code):
            raise ValueError(f"API-safe 输入 task_type 与 task_code 不匹配：{key_of(row)} / {row.get('task_type')!r}")
    return expected_keys
def check_review_report(report: Any) -> Dict[str, Dict[str, Any]]:
    if not isinstance(report, dict) or report.get("overall_status") != "PASS":
        raise ValueError("001_07 三任务最终格式复核报告不存在或 overall_status 不是 PASS；停止导出。")
    if int(report.get("expected_records_per_model", -1)) != EXPECTED_PER_MODEL:
        raise ValueError("001_07 报告中的 expected_records_per_model 与当前三任务定义不一致。")
    if int(report.get("expected_cases", -1)) != EXPECTED_CASES:
        raise ValueError("001_07 报告中的病例数与当前冻结定义不一致。")
    report_tasks = report.get("tasks")
    if not isinstance(report_tasks, dict) or report_tasks != EXPECTED_TASKS:
        raise ValueError(f"001_07 报告任务定义不一致：{report_tasks}")
    models = report.get("models")
    if not isinstance(models, list):
        raise ValueError("001_07 最终格式复核报告缺少 models 列表。")
    by_model = {str(item.get("model", "")): item for item in models if isinstance(item, dict)}
    for model_id, _, _ in MODELS:
        item = by_model.get(model_id)
        if not item or item.get("status") != "PASS":
            raise ValueError(f"001_07 最终格式复核报告中 {model_id} 状态不是 PASS。")
        checks = {
            "expected_records": EXPECTED_PER_MODEL,
            "nonempty_lines": EXPECTED_PER_MODEL,
            "parsed_records": EXPECTED_PER_MODEL,
            "unique_keys": EXPECTED_PER_MODEL,
            "duplicate_keys": 0,
            "missing_records": 0,
            "extra_records": 0,
            "valid_final_answer_count": EXPECTED_PER_MODEL,
            "schema_pass_count": EXPECTED_PER_MODEL,
            "format_fail_count": 0,
            "api_failure_count": 0,
        }
        for field, expected_value in checks.items():
            if int(item.get(field, -1)) != expected_value:
                raise ValueError(f"001_07 报告中 {model_id} 的 {field} 应为 {expected_value}，实际为 {item.get(field)!r}")
        task_counts = item.get("task_counts")
        if not isinstance(task_counts, dict) or task_counts != {task: EXPECTED_PER_TASK_PER_MODEL for task in TASK_ORDER}:
            raise ValueError(f"001_07 报告中 {model_id} 的任务计数异常：{task_counts}")
    return by_model
def build_detail_row(
    model_id: str,
    model_name: str,
    row: Dict[str, Any],
    prediction: Dict[str, Any],
    final_ok: bool,
) -> List[Any]:
    clinical = prediction.get("临床表现信息") if isinstance(prediction.get("临床表现信息"), dict) else {}
    validation_errors = row.get("validation_errors", [])
    return [
        model_id, model_name, row.get("sample_order", ""), row.get("id", ""), row.get("task_code", ""), row.get("task_type", ""),
        row.get("status", ""), value_text(row.get("format_valid")), "是" if repair_used(row) else "否", "否",
        "PASS" if final_ok else "FAIL", prediction.get("疾病", ""), clinical.get("症状", ""), clinical.get("舌象", ""),
        clinical.get("脉象", ""), prediction.get("医家", ""), prediction.get("出处", ""), prediction.get("朝代", ""),
        compact_json(prediction), value_text(validation_errors), row.get("_source_file", ""), row.get("_source_line", ""),
    ]
def excel_col(n: int) -> str:
    result = ""
    while n:
        n, rem = divmod(n - 1, 26)
        result = chr(65 + rem) + result
    return result
def xml_safe_text(value: Any) -> str:
    text_value = str(value)
    # XML 1.0 禁止部分控制字符；清理它们，避免损坏 OOXML 工作簿。
    text_value = "".join(ch for ch in text_value if ch in "\t\n\r" or ord(ch) >= 32)
    return text_value
def make_cell(ref: str, value: Any, style_id: int) -> str:
    if value is None:
        return f'<c r="{ref}" s="{style_id}" t="inlineStr"><is><t></t></is></c>'
    if isinstance(value, bool):
        return f'<c r="{ref}" s="{style_id}" t="b"><v>{1 if value else 0}</v></c>'
    if isinstance(value, (int, float)):
        return f'<c r="{ref}" s="{style_id}" t="n"><v>{value}</v></c>'
    text_value = xml_safe_text(value)
    # Excel 单元格文本上限约 32767；避免非法或损坏工作簿。
    if len(text_value) > 32000:
        text_value = text_value[:31950] + "…[内容过长，已在 Excel 单元格截断；完整内容见 JSONL]"
    preserve = ' xml:space="preserve"' if text_value != text_value.strip() or "\n" in text_value or "\r" in text_value else ""
    return f'<c r="{ref}" s="{style_id}" t="inlineStr"><is><t{preserve}>{escape(text_value)}</t></is></c>'
def worksheet_xml(headers: List[str], rows: List[List[Any]], widths: List[int], body_styles: Optional[Dict[int, int]] = None) -> str:
    body_styles = body_styles or {}
    col_count = max(1, len(headers))
    row_count = len(rows) + 1
    last_cell = f"{excel_col(col_count)}{row_count}"
    pieces = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">',
        f'<dimension ref="A1:{last_cell}"/>',
        '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>',
        '<sheetFormatPr defaultRowHeight="30"/><cols>',
    ]
    for i, width in enumerate(widths[:col_count], start=1):
        pieces.append(f'<col min="{i}" max="{i}" width="{int(width)}" customWidth="1"/>')
    if len(widths) < col_count:
        pieces.append(f'<col min="{len(widths)+1}" max="{col_count}" width="18" customWidth="1"/>')
    pieces.append('</cols><sheetData>')
    header_cells = ''.join(make_cell(f'{excel_col(c)}1', headers[c - 1], 1) for c in range(1, col_count + 1))
    pieces.append(f'<row r="1" ht="34" customHeight="1">{header_cells}</row>')
    for excel_row, values in enumerate(rows, start=2):
        safe_values = list(values[:col_count]) + [""] * max(0, col_count - len(values))
        style_id = body_styles.get(excel_row, 2)
        cells = ''.join(make_cell(f'{excel_col(c)}{excel_row}', safe_values[c - 1], style_id) for c in range(1, col_count + 1))
        pieces.append(f'<row r="{excel_row}" ht="42" customHeight="1">{cells}</row>')
    pieces.append('</sheetData>')
    if rows:
        pieces.append(f'<autoFilter ref="A1:{excel_col(col_count)}{row_count}"/>')
    pieces.append('</worksheet>')
    return ''.join(pieces)
def write_xlsx(path: Path, sheets: List[Tuple[str, List[str], List[List[Any]], List[int], Dict[int, int]]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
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
    sheet_tags = ''.join(f'<sheet name="{escape(name[:31])}" sheetId="{i}" r:id="rId{i}"/>' for i, (name, *_rest) in enumerate(sheets, start=1))
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'<sheets>{sheet_tags}</sheets><calcPr calcId="191029"/></workbook>'
    )
    sheet_rels = ''.join(
        f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
        for i in range(1, len(sheets) + 1)
    )
    styles_rel = f'<Relationship Id="rId{len(sheets)+1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    workbook_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'{sheet_rels}{styles_rel}</Relationships>'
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
    <fill><patternFill patternType="solid"><fgColor rgb="FFFFF2CC"/><bgColor indexed="64"/></patternFill></fill>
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
        for index, (name, headers, rows, widths, highlights) in enumerate(sheets, start=1):
            zf.writestr(f"xl/worksheets/sheet{index}.xml", worksheet_xml(headers, rows, widths, highlights))
def run() -> int:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    log_lines: List[str] = []
    log("001_08 三任务四模型最终结果 Excel 导出启动（不调用 API；不读取 Ground Truth；不修改源文件）", log_lines)
    for required_path in (API_SAFE_INPUT_FILE, SCHEMA_FILE, FINAL_REVIEW_REPORT):
        if not required_path.is_file():
            raise FileNotFoundError(f"必要文件不存在：{required_path}")

    schema_doc = read_json(SCHEMA_FILE)
    api_input_rows = read_jsonl(API_SAFE_INPUT_FILE)
    expected_keys = check_input_contract(api_input_rows, schema_doc)
    final_report = read_json(FINAL_REVIEW_REPORT)
    final_report_by_model = check_review_report(final_report)

    all_detail_rows: List[List[Any]] = []
    summary_rows: List[List[Any]] = []
    review_rows: List[List[Any]] = []
    repair_rows: List[List[Any]] = []
    model_records: List[Dict[str, Any]] = []
    overall_issue_rows: List[List[Any]] = []
    details_by_task: Dict[str, List[List[Any]]] = {task: [] for task in TASK_ORDER}
    all_valid = True

    for model_id, model_name, filename in MODELS:
        source_path = FINAL_RESULT_DIR / filename
        rows = read_jsonl(source_path)
        keys = [key_of(row) for row in rows]
        unique_keys = set(keys)
        duplicates = len(keys) - len(unique_keys)
        counts = Counter(key[2] for key in keys)
        if unique_keys != expected_keys or len(rows) != EXPECTED_PER_MODEL or duplicates != 0:
            missing = sorted(expected_keys - unique_keys)[:10]
            extra = sorted(unique_keys - expected_keys)[:10]
            raise ValueError(
                f"{model_id} 与冻结输入清单不一致：rows={len(rows)}, duplicates={duplicates}, "
                f"missing={missing}, extra={extra}"
            )
        if dict(counts) != {task: EXPECTED_PER_TASK_PER_MODEL for task in TASK_ORDER}:
            raise ValueError(f"{model_id} 任务数量异常：{dict(counts)}")
        case_count = len({key[1] for key in unique_keys})
        if case_count != EXPECTED_CASES:
            raise ValueError(f"{model_id} 病例数异常：{case_count}")

        schema_pass = 0
        schema_fail = 0
        used_repairs = 0
        status_counter = Counter(str(row.get("status", "")) for row in rows)
        detail_for_model: List[List[Any]] = []
        model_problem_rows: List[List[Any]] = []
        schema_messages: List[str] = []

        for row in rows:
            sample_order, case_id, task_code = key_of(row)
            if task_code not in EXPECTED_TASKS:
                raise ValueError(f"{model_id} 出现非冻结任务 {task_code}")
            prediction_errors: List[str] = []
            try:
                prediction = parse_prediction(row, model_id)
            except Exception as exc:
                prediction = row.get("prediction") if isinstance(row.get("prediction"), dict) else {}
                prediction_errors.append(str(exc))
            if isinstance(prediction, dict):
                prediction_errors.extend(validate_prediction(task_code, prediction, schema_doc))
            else:
                prediction_errors.append(f"prediction 必须为 JSON object，实际为 {type(prediction).__name__}")

            # 最终导出同时要求 001_07 已接受的最终状态及 format_valid=true。
            status = str(row.get("status", ""))
            if status not in ACCEPTED_FINAL_STATUSES:
                prediction_errors.append(f"最终模型状态不属于可接受状态：{status!r}")
            if row.get("format_valid") is not True:
                prediction_errors.append(f"format_valid 必须为 true，实际为 {row.get('format_valid')!r}")
            source_validation_errors = row.get("validation_errors", [])
            if source_validation_errors:
                prediction_errors.append(f"源记录 validation_errors 非空：{value_text(source_validation_errors)}")

            if prediction_errors:
                schema_fail += 1
                all_valid = False
                joined = "；".join(prediction_errors)
                schema_messages.append(f"{sample_order}/{case_id}/{task_code}: {joined}")
                for error in prediction_errors:
                    model_problem_rows.append(["ERROR", model_id, filename, row.get("_source_line", ""), sample_order, case_id, task_code, error])
            else:
                schema_pass += 1

            if repair_used(row):
                used_repairs += 1
                repair_rows.append([
                    model_id, model_name, sample_order, case_id, task_code, row.get("task_type", ""), status,
                    value_text(row.get("format_valid")), "PASS" if not prediction_errors else "FAIL",
                    "曾使用上游格式修复；本次按冻结 Schema 再次独立复核。",
                ])

            detail_row = build_detail_row(model_id, model_name, row, prediction, not prediction_errors)
            detail_for_model.append(detail_row)
            details_by_task[task_code].append(detail_row)

        expected_report_model = final_report_by_model[model_id]
        if int(expected_report_model.get("schema_pass_count", -1)) != schema_pass or int(expected_report_model.get("format_fail_count", -1)) != schema_fail:
            all_valid = False
            message = (
                "本次独立复核计数与 001_07 报告不一致："
                f"本次通过/失败={schema_pass}/{schema_fail}；"
                f"001_07={expected_report_model.get('schema_pass_count')}/{expected_report_model.get('format_fail_count')}"
            )
            schema_messages.append(message)
            model_problem_rows.append(["ERROR", model_id, filename, "", "", "", "", message])

        if schema_pass != EXPECTED_PER_MODEL or schema_fail != 0:
            all_valid = False
        human_corrected = 0  # 当前三任务 001_07 不执行人工字段值修正。
        model_status = "PASS" if schema_pass == EXPECTED_PER_MODEL and schema_fail == 0 else "FAIL"

        summary_rows.append([
            model_id, model_name, True, len(rows), len(unique_keys), duplicates, case_count,
            counts.get("T02", 0), counts.get("T03", 0), counts.get("T08", 0),
            status_counter.get("pass", 0), status_counter.get("pass_after_format_repair", 0),
            used_repairs, human_corrected, schema_pass, schema_fail, model_status,
        ])
        report_model_status = str(expected_report_model.get("status", "UNKNOWN"))
        review_rows.append([
            model_id, model_name, report_model_status, model_status, len(rows), len(unique_keys), duplicates,
            counts.get("T02", 0), counts.get("T03", 0), counts.get("T08", 0),
            status_counter.get("pass", 0), status_counter.get("pass_after_format_repair", 0),
            used_repairs, human_corrected, schema_pass, schema_fail, "；".join(schema_messages),
        ])
        all_detail_rows.extend(detail_for_model)
        overall_issue_rows.extend(model_problem_rows)
        model_records.append({
            "model": model_id,
            "model_display_name": model_name,
            "source_file": str(source_path),
            "records": len(rows),
            "unique_keys": len(unique_keys),
            "duplicate_keys": duplicates,
            "cases": case_count,
            "task_counts": dict(counts),
            "status_counts": dict(status_counter),
            "format_repair_records": used_repairs,
            "manual_correction_records": 0,
            "independent_schema_pass": schema_pass,
            "independent_schema_fail": schema_fail,
            "status": model_status,
        })
        log(
            f"{model_id}: {model_status} | rows={len(rows)} | schema={schema_pass}/{EXPECTED_PER_MODEL} "
            f"| repairs={used_repairs} | manual_corrections=0",
            log_lines,
        )

    summary_row = [
        "合计", "四模型合计", True,
        sum(int(row[3]) for row in summary_rows), sum(int(row[4]) for row in summary_rows),
        sum(int(row[5]) for row in summary_rows), "55例/模型，不跨模型去重",
        sum(int(row[7]) for row in summary_rows), sum(int(row[8]) for row in summary_rows),
        sum(int(row[9]) for row in summary_rows), sum(int(row[10]) for row in summary_rows),
        sum(int(row[11]) for row in summary_rows), sum(int(row[12]) for row in summary_rows),
        sum(int(row[13]) for row in summary_rows), sum(int(row[14]) for row in summary_rows),
        sum(int(row[15]) for row in summary_rows),
        "PASS" if all_valid and len(all_detail_rows) == EXPECTED_TOTAL else "FAIL",
    ]
    summary_rows.append(summary_row)

    report_rows: List[List[Any]] = [
        ["总体状态", "PASS" if all_valid and len(all_detail_rows) == EXPECTED_TOTAL else "FAIL"],
        ["Excel导出总记录数", len(all_detail_rows)],
        ["预期总记录数", EXPECTED_TOTAL],
        ["每模型记录数", EXPECTED_PER_MODEL],
        ["每模型病例数", EXPECTED_CASES],
        ["任务范围", "T02 临床表现信息抽取；T03 疾病识别；T08 医案溯源识别"],
        ["人工字段值修正记录数", 0],
        ["API 调用", "否"],
        ["Ground Truth 读取", "否"],
        ["源文件修改", "否"],
        ["001_07 最终复核报告创建时间", final_report.get("created_at", "")],
        ["说明", "本工作簿展示 001_07 派生结果并再次独立复核格式；不评价医学内容正确性。"],
    ]

    instructions = [
        ["用途", "整理 001_07 三任务最终复核派生结果，便于阅读、统计与归档。"],
        ["数据来源", "读取 001_07 四个 *_最终复核结果.jsonl、最终格式复核报告，以及 001_05 三任务 API-safe 输入和正式 Schema。"],
        ["病例与任务", "固定 55 则病例；仅含 T02、T03、T08；每模型 165 条，四模型共 660 条。"],
        ["格式复核", "导出前重新核对记录数、任务覆盖、任务键、状态、format_valid、prediction 与 prediction_json 一致性、Schema 字段集合/层级/类型/顺序、疾病分隔符及 T08 朝代条件。"],
        ["人工修正", "当前三任务不包含 T01 药物字段修正；本阶段不人工修改预测值，人工字段值修正记录数为 0。"],
        ["修复历史", "pass_after_format_repair 或 format_repair_used=true 的记录列在‘格式修复历史’中，表示曾使用上游格式修复，不代表首次输出即通过。"],
        ["评估边界", "仅做结果整理与格式复核，不读取 Ground Truth、不评价医学内容是否正确、不调用 API。"],
        ["原始文件保护", "只读取 001_05 / 001_07 源文件并写入 001_08 输出目录，不会修改输入 JSONL、Schema 或复核报告。"],
    ]
    manual_notes = [
        ["人工字段值修正", "0 条。当前三任务仅包含 T02/T03/T08；001_07 不执行旧版 T01 药物分隔符人工修正。"],
        ["数据处理边界", "本工作簿只展示源派生结果，不手工改变模型预测字段。"],
        ["上游格式修复", "曾使用 API 格式修复的历史另见‘格式修复历史’，与人工字段值修正分开统计。"],
    ]

    detail_widths = [18, 20, 12, 16, 12, 24, 25, 16, 16, 16, 18, 22, 36, 32, 28, 20, 34, 14, 70, 45, 85, 12]
    summary_widths = [20, 22, 12, 12, 14, 12, 26, 10, 10, 10, 14, 24, 16, 20, 18, 18, 18]
    repair_widths = [20, 22, 12, 16, 12, 24, 26, 18, 18, 70]
    review_widths = [20, 22, 18, 18, 12, 12, 12, 10, 10, 10, 14, 24, 18, 18, 18, 18, 80]

    detail_highlights: Dict[int, int] = {}
    for row_no, row in enumerate(all_detail_rows, start=2):
        if row[8] == "是":
            detail_highlights[row_no] = 4
    repair_highlights = {i + 2: 4 for i in range(len(repair_rows))}
    issue_highlights = {i + 2: 3 for i in range(len(overall_issue_rows))}

    sheets: List[Tuple[str, List[str], List[List[Any]], List[int], Dict[int, int]]] = [
        ("使用说明", ["项目", "说明"], instructions, [24, 120], {}),
        ("模型汇总", SUMMARY_HEADERS, summary_rows, summary_widths, {len(summary_rows) + 1: 4}),
        ("全部结果_660条", DETAIL_HEADERS, all_detail_rows, detail_widths, detail_highlights),
    ]
    task_sheet_names = {
        "T02": "T02_临床表现", "T03": "T03_疾病识别", "T08": "T08_医案溯源",
    }
    for task_code in TASK_ORDER:
        task_rows = [row for row in all_detail_rows if row[4] == task_code]
        sheets.append((task_sheet_names[task_code], DETAIL_HEADERS, task_rows, detail_widths, {}))
    sheets.extend([
        ("人工修正说明", MANUAL_NOTE_HEADERS, manual_notes, [24, 115], {}),
        ("格式复核", ["项目", "结果"], report_rows, [30, 110], {}),
        ("模型复核明细", REVIEW_HEADERS, review_rows, review_widths, {}),
        ("格式修复历史", REPAIR_HEADERS, repair_rows, repair_widths, repair_highlights),
        ("导出问题", ISSUE_HEADERS, overall_issue_rows, [12, 20, 90, 12, 12, 16, 12, 78], issue_highlights),
    ])

    if len(all_detail_rows) != EXPECTED_TOTAL:
        raise ValueError(f"最终导出行数应为 {EXPECTED_TOTAL}，实际 {len(all_detail_rows)}；停止生成正式汇总。")
    if not all_valid:
        raise ValueError("独立复核未全部通过；为避免输出错误的‘最终汇总’，程序已停止。请检查各模型问题。")

    write_xlsx(WORKBOOK_FILE, sheets)
    summary_doc = {
        "stage": "001_08_三任务四模型最终结果Excel导出",
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "overall_status": "PASS",
        "api_called": False,
        "ground_truth_loaded": False,
        "source_files_modified": False,
        "total_records": len(all_detail_rows),
        "expected_total_records": EXPECTED_TOTAL,
        "expected_records_per_model": EXPECTED_PER_MODEL,
        "expected_cases": EXPECTED_CASES,
        "tasks": EXPECTED_TASKS,
        "manual_correction_records": 0,
        "models": model_records,
        "workbook": str(WORKBOOK_FILE),
        "sheets": [sheet[0] for sheet in sheets],
        "notes": [
            "输出基于 001_07 三任务最终复核派生结果及其 PASS 报告。",
            "本阶段独立复核格式，不评价医学内容，不读取 Ground Truth，不调用 API。",
            "001_05 原始输出和 001_07 派生结果均保持不变；本阶段人工字段值修正为 0 条。",
        ],
    }
    SUMMARY_FILE.write_text(json.dumps(summary_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"Excel 工作簿：{WORKBOOK_FILE}", log_lines)
    log(f"导出汇总：{SUMMARY_FILE}", log_lines)
    log(f"总记录：{len(all_detail_rows)}；模型数：{len(MODELS)}；人工字段值修正：0；独立 Schema 复核：PASS", log_lines)
    log("API 调用=否；Ground Truth 读取=否；源文件修改=否。", log_lines)
    LOG_FILE.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    print("\n========== 001_08 三任务导出完成：PASS ==========")
    print(f"四模型结果：{len(all_detail_rows)} 条（{EXPECTED_PER_MODEL} 条/模型）")
    print(f"Excel：{WORKBOOK_FILE}")
    print(f"汇总：{SUMMARY_FILE}")
    print(f"日志：{LOG_FILE}")
    return 0
def main() -> int:
    return run()
if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        traceback.print_exc()
        raise SystemExit(1)
'''
[2026-10-13T10:03:07+08:00] 001_08 三任务四模型最终结果 Excel 导出启动（不调用 API；不读取 Ground Truth；不修改源文件）
[2026-10-13T10:03:07+08:00] deepseek-v4-pro: PASS | rows=165 | schema=165/165 | repairs=0 | manual_corrections=0
[2026-10-13T10:03:07+08:00] gpt-5.5: PASS | rows=165 | schema=165/165 | repairs=0 | manual_corrections=0
[2026-10-13T10:03:07+08:00] qwen3.8-max: PASS | rows=165 | schema=165/165 | repairs=0 | manual_corrections=0
[2026-10-13T10:03:07+08:00] gemini-3.8-flash: PASS | rows=165 | schema=165/165 | repairs=0 | manual_corrections=0
[2026-10-13T10:03:07+08:00] Excel 工作簿：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_08_三任务四模型最终结果Excel导出\001_08_三任务四模型最终结果汇总.xlsx
[2026-10-13T10:03:07+08:00] 导出汇总：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_08_三任务四模型最终结果Excel导出\001_08_三任务导出汇总.json
[2026-10-13T10:03:07+08:00] 总记录：660；模型数：4；人工字段值修正：0；独立 Schema 复核：PASS
[2026-10-13T10:03:07+08:00] API 调用=否；Ground Truth 读取=否；源文件修改=否。

========== 001_08 三任务导出完成：PASS ==========
四模型结果：660 条（165 条/模型）
Excel：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_08_三任务四模型最终结果Excel导出\001_08_三任务四模型最终结果汇总.xlsx
汇总：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_08_三任务四模型最终结果Excel导出\001_08_三任务导出汇总.json
日志：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_08_三任务四模型最终结果Excel导出\001_08_三任务运行日志.txt
'''