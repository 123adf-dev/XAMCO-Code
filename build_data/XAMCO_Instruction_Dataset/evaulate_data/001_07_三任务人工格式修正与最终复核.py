# -*- coding: utf-8 -*-
"""001_07 三任务最终复核与派生结果生成
当前正式任务：T02 临床表现信息抽取、T03 疾病识别、T08 医案溯源识别。
每个模型预期 165 条（55 则病例 × 3 项任务），四个模型合计 660 条。
用途：
1. 读取 001_05 三任务正式推理的 API-safe 输入、正式 Schema 和四个模型规范化结果。
2. 独立检查任务键、记录数量、重复/缺失/额外记录、任务分布、prediction 与 prediction_json 一致性及 Schema 格式。
3. 将 API 未返回最终答案的 api_failed 记录单独统计；不把它误判为 JSON 格式错误，也不会因 prediction=None 而崩溃。
4. 为每个模型生成一份派生最终复核 JSONL，并生成汇总报告、逐条检查 CSV、问题明细和运行日志。
安全约束：
- 不调用 API、不读取 Ground Truth。
- 不修改源输入、Schema 或模型规范化 JSONL。
- 不自动修复、不补造任何模型答案；派生 JSONL 保留源记录内容。
- 只有全部记录齐全、无重复且所有记录均有有效最终回答并通过 Schema 时，整体状态才为 PASS。
  如果只有 API 失败而其余内容检查正常，则报告 INCOMPLETE_API_FAILURE；有结构或格式问题则报告 FAIL。
"""
from __future__ import annotations

import csv
import json
import re
import sys
import traceback
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
# 固定本地路径
EVALUATE_ROOT = Path("H:/LAB/out-data/out(build_data)/XAMCO_Instruction_Dataset/evaulate_data")
SOURCE_DIR = EVALUATE_ROOT / "001_05_三任务四模型正式推理"
API_SAFE_INPUT_FILE = SOURCE_DIR / "001_05_三任务待推理输入_不含GroundTruth.jsonl"
SCHEMA_FILE = SOURCE_DIR / "001_05_三任务正式输出Schema.json"
OUTPUT_DIR = EVALUATE_ROOT / "001_07_三任务人工格式修正与最终复核"
MODELS = {
    "deepseek-v4-pro": ("DeepSeek-V4-Pro", "001_05_deepseek-v4-pro_规范化结果.jsonl"),
    "gpt-5.5": ("GPT-5.5", "001_05_gpt-5.5_规范化结果.jsonl"),
    "qwen3.8-max": ("Qwen3.8-Max", "001_05_qwen3.8-max_规范化结果.jsonl"),
    "gemini-3.8-flash": ("Gemini-3.8-Flash", "001_05_gemini-3.8-flash_规范化结果.jsonl"),
}
EXPECTED_TASKS = {
    "T02": "临床表现信息抽取",
    "T03": "疾病识别",
    "T08": "医案溯源识别",
}
TASK_ORDER = ["T02", "T03", "T08"]
EXPECTED_CASES = 55
EXPECTED_PER_TASK = 55
EXPECTED_TASK_COUNTS = {task: EXPECTED_PER_TASK for task in TASK_ORDER}
EXPECTED_PER_MODEL = EXPECTED_CASES * len(TASK_ORDER)
ACCEPTED_FINAL_STATUSES = {"pass", "pass_after_format_repair"}
FORBIDDEN_MARKDOWN_MARKERS = ("**", "*", "#", "`", "•")
DETAIL_FIELDS = [
    "模型ID", "模型名称", "sample_order", "病例ID", "task_code", "task_type",
    "status", "format_valid", "prediction_available", "prediction_json_available",
    "schema_valid", "record_count_for_key", "复核分类", "问题说明", "源JSONL文件", "源行号",
]
SUMMARY_FIELDS = [
    "模型ID", "模型名称", "总体状态", "预期记录数", "实际非空行数", "成功解析记录数",
    "唯一键数", "重复键数", "缺失键数", "额外键数", "T02", "T03", "T08",
    "有效最终回答数", "Schema通过数", "格式不合格数", "API失败数", "其他非通过状态数",
]
def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
def log(message: str, lines: List[str]) -> None:
    line = f"[{now_iso()}] {message}"
    print(line)
    lines.append(line)
def read_jsonl_tolerant(path: Path) -> Tuple[List[Tuple[int, Dict[str, Any]]], List[Dict[str, Any]], int]:
    rows: List[Tuple[int, Dict[str, Any]]] = []
    errors: List[Dict[str, Any]] = []
    nonempty = 0
    with path.open("r", encoding="utf-8-sig") as handle:
        for line_no, raw in enumerate(handle, start=1):
            if not raw.strip():
                continue
            nonempty += 1
            try:
                item = json.loads(raw)
            except json.JSONDecodeError as exc:
                errors.append({"line_number": line_no, "issue": f"JSONL 解析失败：{exc.msg}"})
                continue
            if not isinstance(item, dict):
                errors.append({"line_number": line_no, "issue": "该行 JSON 顶层不是 object"})
                continue
            rows.append((line_no, item))
    return rows, errors, nonempty
def read_jsonl_strict(path: Path) -> List[Dict[str, Any]]:
    rows, errors, _ = read_jsonl_tolerant(path)
    if errors:
        raise ValueError(f"JSONL 文件存在解析问题：{path}；首个问题：{errors[0]}")
    return [row for _, row in rows]
def key_of(item: Dict[str, Any]) -> Optional[Tuple[int, str, str]]:
    try:
        order = int(item.get("sample_order"))
    except (TypeError, ValueError):
        return None
    if isinstance(item.get("sample_order"), bool) or item.get("id") is None or item.get("task_code") is None:
        return None
    return order, str(item.get("id", "")), str(item.get("task_code", ""))
def contains_ground_truth_key(value: Any) -> bool:
    forbidden = {"ground_truth", "groundtruth", "ground truth", "reference_answer", "gold_answer"}
    if isinstance(value, dict):
        return any(
            str(key).strip().lower() in forbidden or contains_ground_truth_key(nested)
            for key, nested in value.items()
        )
    if isinstance(value, list):
        return any(contains_ground_truth_key(item) for item in value)
    return False
def validate_schema_node(value: Any, node: Dict[str, Any], path: str = "$", check_order: bool = True) -> List[str]:
    errors: List[str] = []
    if "oneOf" in node:
        branch_errors = [validate_schema_node(value, branch, path, check_order) for branch in node["oneOf"]]
        matches = sum(1 for branch_error in branch_errors if not branch_error)
        if matches != 1:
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
        if len(value) < node.get("minLength", 0):
            errors.append(f"{path}: 字符串长度小于 minLength={node['minLength']}")
        if not value.strip():
            errors.append(f"{path}: 字符串为空或仅含空白字符")
        forbidden_found = [marker for marker in FORBIDDEN_MARKDOWN_MARKERS if marker in value]
        if forbidden_found:
            errors.append(f"{path}: 字段值含禁止的 Markdown 装饰符号 {forbidden_found}")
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
        if check_order and expected_order and list(value.keys()) != list(expected_order):
            errors.append(f"{path}: 字段顺序不符合冻结顺序，期望 {list(expected_order)}，实际 {list(value.keys())}")
        for key, child in value.items():
            if key in properties:
                errors.extend(validate_schema_node(child, properties[key], f"{path}.{key}", check_order))
    elif isinstance(value, list) and "items" in node:
        for index, child in enumerate(value):
            errors.extend(validate_schema_node(child, node["items"], f"{path}[{index}]", check_order))
    return errors
def validate_prediction(task_code: str, prediction: Any, schema_doc: Dict[str, Any]) -> List[str]:
    task_schema = schema_doc.get("tasks", {}).get(task_code)
    if not isinstance(task_schema, dict):
        return [f"正式 Schema 缺少任务 {task_code}"]
    errors = validate_schema_node(prediction, task_schema)
    if isinstance(prediction, dict):
        field_name = "疾病" if task_code == "T03" else None
        if field_name and isinstance(prediction.get(field_name), str):
            value = prediction[field_name]
            if "，" in value:
                errors.append("$.疾病: 多个疾病名称必须使用英文半角逗号分隔，不应使用中文逗号")
            if re.search(r"\s,|,\s", value):
                errors.append("$.疾病: 英文半角逗号前后不得有空格")
    return errors
def validate_input_contract(rows: List[Dict[str, Any]]) -> Tuple[Dict[Tuple[int, str, str], Dict[str, Any]], List[str]]:
    errors: List[str] = []
    key_map: Dict[Tuple[int, str, str], Dict[str, Any]] = {}
    if len(rows) != EXPECTED_PER_MODEL:
        errors.append(f"API-safe 输入应为 {EXPECTED_PER_MODEL} 条，实际 {len(rows)} 条")
    for line_no, row in enumerate(rows, start=1):
        key = key_of(row)
        if key is None:
            errors.append(f"API-safe 输入第 {line_no} 条缺少合法样本键")
            continue
        if key in key_map:
            errors.append(f"API-safe 输入存在重复键：{key}")
        key_map[key] = row
        _, _, task_code = key
        if task_code not in EXPECTED_TASKS:
            errors.append(f"API-safe 输入包含非预期任务：{key}")
        if row.get("task_type") != EXPECTED_TASKS.get(task_code):
            errors.append(f"API-safe 输入 task_type 不匹配：{key}")
        if contains_ground_truth_key(row):
            errors.append(f"API-safe 输入疑似包含 Ground Truth 字段：{key}")
    if len({key[1] for key in key_map}) != EXPECTED_CASES:
        errors.append(f"API-safe 输入唯一病例数应为 {EXPECTED_CASES}，实际 {len({key[1] for key in key_map})}")
    counts = Counter(key[2] for key in key_map)
    for task, expected_count in EXPECTED_TASK_COUNTS.items():
        if counts.get(task, 0) != expected_count:
            errors.append(f"API-safe 输入任务 {task} 应为 {expected_count} 条，实际 {counts.get(task, 0)} 条")
    expected_orders = set(range(1, EXPECTED_CASES + 1))
    actual_orders = {key[0] for key in key_map}
    if actual_orders != expected_orders:
        errors.append(f"API-safe 输入 sample_order 应连续为 1..{EXPECTED_CASES}")
    for case_id in {key[1] for key in key_map}:
        codes = [key[2] for key in key_map if key[1] == case_id]
        if set(codes) != set(TASK_ORDER) or len(codes) != len(TASK_ORDER):
            errors.append(f"病例 {case_id} 未恰好包含 T02/T03/T08：{codes}")
    return key_map, errors
def validate_schema_contract(schema_doc: Dict[str, Any]) -> None:
    tasks = schema_doc.get("tasks")
    if not isinstance(tasks, dict):
        raise ValueError("正式 Schema 缺少 tasks 对象")
    if set(tasks) != set(TASK_ORDER):
        raise ValueError(f"三任务正式 Schema 必须且只能包含 {TASK_ORDER}，实际为 {list(tasks)}")
    expected_top_fields = {"T02": ["临床表现信息"], "T03": ["疾病"]}
    for task, field_order in expected_top_fields.items():
        schema = tasks.get(task)
        if not isinstance(schema, dict):
            raise ValueError(f"Schema 缺少 {task}")
        if list(schema.get("properties", {}).keys()) != field_order:
            raise ValueError(f"Schema {task} 顶层字段不符合冻结定义")
        if schema.get("additionalProperties") is not False:
            raise ValueError(f"Schema {task} 必须设置 additionalProperties=false")
    clinical_schema = tasks["T02"]["properties"].get("临床表现信息", {})
    clinical_fields = ["症状", "舌象", "脉象"]
    if list(clinical_schema.get("properties", {}).keys()) != clinical_fields:
        raise ValueError("Schema T02 临床表现信息字段不符合冻结定义")
    if clinical_schema.get("required") != clinical_fields or clinical_schema.get("additionalProperties") is not False:
        raise ValueError("Schema T02 临床表现信息 required/additionalProperties 不符合冻结定义")
    if tasks["T02"].get("required") != ["临床表现信息"]:
        raise ValueError("Schema T02 required 不符合冻结定义")
    if tasks["T03"].get("required") != ["疾病"]:
        raise ValueError("Schema T03 required 不符合冻结定义")
    branches = tasks["T08"].get("oneOf", [])
    branch_orders = [list(branch.get("properties", {}).keys()) for branch in branches]
    if branch_orders != [["医家", "出处"], ["医家", "出处", "朝代"]]:
        raise ValueError("Schema T08 必须只允许“医家+出处”或“医家+出处+朝代”两种字段结构")
    if any(branch.get("additionalProperties") is not False for branch in branches):
        raise ValueError("Schema T08 的两个分支均必须设置 additionalProperties=false")
def backup_if_exists(path: Path) -> Optional[str]:
    if not path.exists():
        return None
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    candidate = path.with_name(f"{path.stem}__backup_{stamp}{path.suffix}")
    counter = 1
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}__backup_{stamp}_{counter}{path.suffix}")
        counter += 1
    path.rename(candidate)
    return str(candidate)
def write_json_atomic(path: Path, payload: Any) -> Optional[str]:
    path.parent.mkdir(parents=True, exist_ok=True)
    backup = backup_if_exists(path)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    temp.replace(path)
    return backup
def write_jsonl_atomic(path: Path, rows: Sequence[Dict[str, Any]]) -> Optional[str]:
    path.parent.mkdir(parents=True, exist_ok=True)
    backup = backup_if_exists(path)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    temp.replace(path)
    return backup
def write_csv(path: Path, rows: Sequence[Dict[str, Any]], fields: Sequence[str]) -> Optional[str]:
    path.parent.mkdir(parents=True, exist_ok=True)
    backup = backup_if_exists(path)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fields), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    return backup
def audit_model(
    model_id: str,
    model_name: str,
    source_filename: str,
    expected_map: Dict[Tuple[int, str, str], Dict[str, Any]],
    schema_doc: Dict[str, Any],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    source_path = SOURCE_DIR / source_filename
    summary: Dict[str, Any] = {
        "model": model_id, "model_name": model_name, "source_file": str(source_path),
        "file_exists": source_path.exists(), "expected_records": EXPECTED_PER_MODEL,
        "nonempty_lines": 0, "parsed_records": 0, "unique_keys": 0,
        "duplicate_keys": 0, "missing_records": 0, "extra_records": 0,
        "task_counts": {task: 0 for task in TASK_ORDER},
        "valid_final_answer_count": 0, "schema_pass_count": 0,
        "format_fail_count": 0, "api_failure_count": 0, "other_nonpass_status_count": 0,
        "issues": [], "warnings": [], "status": "FAIL",
    }
    details: List[Dict[str, Any]] = []
    issue_rows: List[Dict[str, Any]] = []
    source_rows_for_derived: List[Dict[str, Any]] = []
    if not source_path.exists():
        message = f"缺少模型规范化结果文件：{source_path}"
        summary["issues"].append(message)
        issue_rows.append({"级别": "ERROR", "模型ID": model_id, "源文件": str(source_path), "源行号": "", "sample_order": "", "病例ID": "", "task_code": "", "问题": message})
        return summary, details, issue_rows, source_rows_for_derived

    parsed_rows, parse_errors, nonempty = read_jsonl_tolerant(source_path)
    summary["nonempty_lines"] = nonempty
    summary["parsed_records"] = len(parsed_rows)
    source_rows_for_derived = [row for _, row in parsed_rows]
    for parse_error in parse_errors:
        message = f"第{parse_error['line_number']}行：{parse_error['issue']}"
        summary["issues"].append(message)
        issue_rows.append({"级别": "ERROR", "模型ID": model_id, "源文件": str(source_path), "源行号": parse_error["line_number"], "sample_order": "", "病例ID": "", "task_code": "", "问题": message})

    grouped: Dict[Tuple[int, str, str], List[Tuple[int, Dict[str, Any]]]] = defaultdict(list)
    invalid_key_rows: List[Tuple[int, Dict[str, Any]]] = []
    for line_no, row in parsed_rows:
        key = key_of(row)
        if key is None:
            invalid_key_rows.append((line_no, row))
            message = f"第{line_no}行缺少合法 sample_order/id/task_code"
            summary["issues"].append(message)
            issue_rows.append({"级别": "ERROR", "模型ID": model_id, "源文件": str(source_path), "源行号": line_no, "sample_order": row.get("sample_order", ""), "病例ID": row.get("id", ""), "task_code": row.get("task_code", ""), "问题": message})
            continue
        grouped[key].append((line_no, row))
        if key[2] in summary["task_counts"]:
            summary["task_counts"][key[2]] += 1

    summary["unique_keys"] = len(grouped)
    summary["duplicate_keys"] = sum(1 for entries in grouped.values() if len(entries) > 1)
    summary["missing_records"] = sum(1 for key in expected_map if key not in grouped)
    summary["extra_records"] = sum(1 for key in grouped if key not in expected_map)
    if summary["nonempty_lines"] != EXPECTED_PER_MODEL:
        summary["issues"].append(f"非空行数应为 {EXPECTED_PER_MODEL}，实际 {summary['nonempty_lines']}")
    if summary["parsed_records"] != EXPECTED_PER_MODEL:
        summary["issues"].append(f"成功解析记录数应为 {EXPECTED_PER_MODEL}，实际 {summary['parsed_records']}")
    if summary["unique_keys"] != EXPECTED_PER_MODEL:
        summary["issues"].append(f"唯一任务键数应为 {EXPECTED_PER_MODEL}，实际 {summary['unique_keys']}")
    if summary["duplicate_keys"]:
        summary["issues"].append(f"发现重复任务键 {summary['duplicate_keys']} 个")
    if summary["missing_records"]:
        summary["issues"].append(f"缺少预期任务键 {summary['missing_records']} 个")
    if summary["extra_records"]:
        summary["issues"].append(f"发现额外任务键 {summary['extra_records']} 个")
    for task, count in summary["task_counts"].items():
        if count != EXPECTED_PER_TASK:
            summary["issues"].append(f"任务 {task} 数量应为 {EXPECTED_PER_TASK}，实际 {count}")

    for key in sorted(expected_map):
        occurrences = grouped.get(key, [])
        row = occurrences[-1][1] if occurrences else {}
        line_no: Any = occurrences[-1][0] if occurrences else ""
        record_issues: List[str] = []
        category = ""
        status = str(row.get("status", "")) if occurrences else "MISSING_RECORD"
        format_valid = row.get("format_valid") is True if occurrences else False
        prediction = row.get("prediction") if occurrences else None
        prediction_json_text = row.get("prediction_json") if occurrences else None
        prediction_available = isinstance(prediction, dict)
        prediction_json_available = isinstance(prediction_json_text, str) and bool(prediction_json_text.strip())
        schema_valid: Optional[bool] = None

        if not occurrences:
            record_issues.append("缺少预期记录")
            category = "MISSING_RECORD"
        else:
            if len(occurrences) > 1:
                record_issues.append(f"该任务键重复出现 {len(occurrences)} 次")
            if row.get("task_type") != expected_map[key].get("task_type"):
                record_issues.append(f"task_type 不匹配：期望 {expected_map[key].get('task_type')!r}，实际 {row.get('task_type')!r}")
            if row and contains_ground_truth_key(row):
                record_issues.append("模型结果记录疑似包含 Ground Truth 字段")

            if status == "api_failed":
                summary["api_failure_count"] += 1
                category = "API_FAILURE_NOT_ASSESSABLE"
                summary["warnings"].append(f"{key}: API 调用失败，没有最终预测内容；不按 JSON 格式错误计数")
                if prediction is not None or prediction_json_text not in (None, ""):
                    record_issues.append("status=api_failed，但记录仍包含 prediction/prediction_json；请检查结果一致性")
                if format_valid:
                    record_issues.append("status=api_failed，但 format_valid 却为 true")
            else:
                pred_errors: List[str] = []
                pred_json_errors: List[str] = []
                if not prediction_available:
                    pred_errors.append(f"prediction 应为 JSON object，实际为 {type(prediction).__name__}")
                else:
                    pred_errors.extend(validate_prediction(key[2], prediction, schema_doc))
                parsed_pred_json: Any = None
                if not prediction_json_available:
                    pred_json_errors.append("prediction_json 缺失或不是非空字符串")
                else:
                    try:
                        parsed_pred_json = json.loads(prediction_json_text)
                    except json.JSONDecodeError as exc:
                        pred_json_errors.append(f"prediction_json 不是合法 JSON：{exc.msg}")
                    else:
                        if not isinstance(parsed_pred_json, dict):
                            pred_json_errors.append("prediction_json 顶层不是 JSON object")
                        else:
                            pred_json_errors.extend(validate_prediction(key[2], parsed_pred_json, schema_doc))
                        if parsed_pred_json != prediction:
                            pred_json_errors.append("prediction_json 解析结果与 prediction 对象不一致")
                schema_valid = prediction_available and prediction_json_available and not pred_errors and not pred_json_errors
                if schema_valid:
                    summary["schema_pass_count"] += 1
                else:
                    summary["format_fail_count"] += 1
                record_issues.extend([f"prediction Schema：{error}" for error in pred_errors])
                record_issues.extend([f"prediction_json Schema：{error}" for error in pred_json_errors])
                if status in ACCEPTED_FINAL_STATUSES and format_valid and schema_valid:
                    summary["valid_final_answer_count"] += 1
                    category = "VALID_FINAL_ANSWER"
                else:
                    if status not in ACCEPTED_FINAL_STATUSES:
                        summary["other_nonpass_status_count"] += 1
                        record_issues.append(f"最终状态不属于可接受状态：{status!r}")
                    if not format_valid:
                        record_issues.append(f"format_valid 不是 true：实际 {row.get('format_valid')!r}")
                    category = "FORMAT_OR_STATUS_FAILURE"

        if record_issues:
            for issue in record_issues:
                issue_row = {
                    "级别": "ERROR", "模型ID": model_id, "源文件": str(source_path), "源行号": line_no,
                    "sample_order": key[0], "病例ID": key[1], "task_code": key[2], "问题": issue,
                }
                issue_rows.append(issue_row)
                summary["issues"].append(f"{key}: {issue}")

        details.append({
            "模型ID": model_id, "模型名称": model_name, "sample_order": key[0], "病例ID": key[1],
            "task_code": key[2], "task_type": expected_map[key].get("task_type", ""),
            "status": status, "format_valid": format_valid, "prediction_available": prediction_available,
            "prediction_json_available": prediction_json_available, "schema_valid": schema_valid,
            "record_count_for_key": len(occurrences), "复核分类": category,
            "问题说明": "；".join(record_issues), "源JSONL文件": str(source_path), "源行号": line_no,
        })

    # 状态区分：结构/格式错误为 FAIL；只有 api_failed 等待响应记录时为 INCOMPLETE_API_FAILURE。
    has_hard_issues = bool(summary["issues"] or parse_errors or invalid_key_rows)
    if has_hard_issues:
        summary["status"] = "FAIL"
    elif summary["api_failure_count"] > 0:
        summary["status"] = "INCOMPLETE_API_FAILURE"
    elif summary["valid_final_answer_count"] == EXPECTED_PER_MODEL and summary["schema_pass_count"] == EXPECTED_PER_MODEL:
        summary["status"] = "PASS"
    else:
        summary["status"] = "FAIL"
    return summary, details, issue_rows, source_rows_for_derived
def main() -> int:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    log_lines: List[str] = []
    log("001_07 三任务最终复核启动（只读审计；不调用 API；不读取 Ground Truth；不修改 001_05 源结果）", log_lines)
    log(f"API-safe 输入：{API_SAFE_INPUT_FILE}", log_lines)
    log(f"正式 Schema：{SCHEMA_FILE}", log_lines)
    log(f"模型源结果目录：{SOURCE_DIR}", log_lines)
    log(f"输出目录：{OUTPUT_DIR}", log_lines)
    for path in (API_SAFE_INPUT_FILE, SCHEMA_FILE):
        if not path.is_file():
            log(f"必要输入文件不存在：{path}", log_lines)
            return 2
    try:
        input_rows = read_jsonl_strict(API_SAFE_INPUT_FILE)
        expected_map, input_errors = validate_input_contract(input_rows)
        schema_doc = json.loads(SCHEMA_FILE.read_text(encoding="utf-8-sig"))
        validate_schema_contract(schema_doc)
    except Exception as exc:
        log(f"预检查失败：{type(exc).__name__}: {exc}", log_lines)
        write_text_log(log_lines)
        return 2
    if input_errors:
        log(f"API-safe 输入检查 FAIL：{len(input_errors)} 个问题", log_lines)
        for error in input_errors:
            log(f"输入问题：{error}", log_lines)
    else:
        log("API-safe 输入检查 PASS：165 条、55 则病例、T02/T03/T08 各 55 条。", log_lines)
    log("三任务 Schema 契约检查 PASS。", log_lines)
    model_summaries: List[Dict[str, Any]] = []
    all_details: List[Dict[str, Any]] = []
    all_issues: List[Dict[str, Any]] = []
    derived_outputs: List[Dict[str, str]] = []

    for model_id, (model_name, filename) in MODELS.items():
        log(f"复核模型：{model_id}", log_lines)
        summary, details, issue_rows, derived_rows = audit_model(
            model_id, model_name, filename, expected_map, schema_doc
        )
        model_summaries.append(summary)
        all_details.extend(details)
        all_issues.extend(issue_rows)

        output_filename = filename.replace("_规范化结果.jsonl", "_最终复核结果.jsonl")
        output_path = OUTPUT_DIR / output_filename
        backup = write_jsonl_atomic(output_path, derived_rows) if derived_rows else None
        derived_outputs.append({"model": model_id, "path": str(output_path), "backup_of_previous_file": backup or ""})
        summary["derived_file"] = str(output_path)
        summary["derived_record_count"] = len(derived_rows)
        log(
            f"结果：{model_id} | {summary['status']} | 行数={summary['nonempty_lines']}/{EXPECTED_PER_MODEL}"
            f" | 有效最终回答={summary['valid_final_answer_count']}"
            f" | Schema通过={summary['schema_pass_count']}"
            f" | 格式不合格={summary['format_fail_count']}"
            f" | API失败={summary['api_failure_count']}"
            f" | 问题数={len(summary['issues'])}", log_lines
        )

    overall_has_hard_issues = bool(input_errors) or any(s["status"] == "FAIL" for s in model_summaries)
    any_api_failure = any(s["api_failure_count"] > 0 for s in model_summaries)
    all_models_pass = all(s["status"] == "PASS" for s in model_summaries)
    if overall_has_hard_issues:
        overall_status = "FAIL"
    elif any_api_failure:
        overall_status = "INCOMPLETE_API_FAILURE"
    elif all_models_pass:
        overall_status = "PASS"
    else:
        overall_status = "FAIL"

    created = now_iso()
    report = {
        "stage": "001_07_三任务人工格式修正与最终复核",
        "created_at": created,
        "overall_status": overall_status,
        "api_called": False,
        "ground_truth_loaded": False,
        "source_001_05_modified": False,
        "manual_corrections_applied": 0,
        "expected_records_per_model": EXPECTED_PER_MODEL,
        "expected_cases": EXPECTED_CASES,
        "tasks": EXPECTED_TASKS,
        "input_errors": input_errors,
        "models": model_summaries,
        "derived_outputs": derived_outputs,
        "policy": (
            "本阶段仅进行独立格式复核并生成源结果的派生副本，不修改任何预测内容。"
            "api_failed 且没有最终预测的记录单独统计为 API_FAILURE_NOT_ASSESSABLE，不计入 Schema 通过，也不当作 JSON 格式错误。"
            "只有四个模型全部 165/165 有效最终回答且全部通过 Schema，overall_status 才为 PASS。"
        ),
    }

    summary_path = OUTPUT_DIR / "001_07_三任务最终格式复核报告.json"
    write_json_atomic(summary_path, report)
    detail_path = OUTPUT_DIR / "001_07_三任务逐条检查明细.csv"
    write_csv(detail_path, all_details, DETAIL_FIELDS)
    summary_rows: List[Dict[str, Any]] = []
    for s in model_summaries:
        counts = s["task_counts"]
        summary_rows.append({
            "模型ID": s["model"], "模型名称": s["model_name"], "总体状态": s["status"],
            "预期记录数": s["expected_records"], "实际非空行数": s["nonempty_lines"],
            "成功解析记录数": s["parsed_records"], "唯一键数": s["unique_keys"],
            "重复键数": s["duplicate_keys"], "缺失键数": s["missing_records"],
            "额外键数": s["extra_records"], "T02": counts.get("T02", 0),
            "T03": counts.get("T03", 0), "T08": counts.get("T08", 0),
            "有效最终回答数": s["valid_final_answer_count"], "Schema通过数": s["schema_pass_count"],
            "格式不合格数": s["format_fail_count"], "API失败数": s["api_failure_count"],
            "其他非通过状态数": s["other_nonpass_status_count"],
        })
    summary_csv_path = OUTPUT_DIR / "001_07_三任务模型汇总.csv"
    write_csv(summary_csv_path, summary_rows, SUMMARY_FIELDS)
    issues_path = OUTPUT_DIR / "001_07_三任务问题明细.jsonl"
    write_jsonl_atomic(issues_path, all_issues)
    log(f"总体结果：{overall_status}", log_lines)
    log(f"最终复核报告：{summary_path}", log_lines)
    log(f"逐条检查明细：{detail_path}", log_lines)
    log(f"模型汇总：{summary_csv_path}", log_lines)
    log(f"问题明细：{issues_path}", log_lines)
    log(f"派生结果目录：{OUTPUT_DIR}", log_lines)
    write_text_log(log_lines)
    print("\n========== 001_07 三任务最终复核结果 ==========")
    print(f"总体状态：{overall_status}")
    print(f"派生结果目录：{OUTPUT_DIR}")
    print(f"报告：{summary_path}")
    return 0 if overall_status == "PASS" else (2 if overall_status == "FAIL" else 3)
def write_text_log(lines: List[str]) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    log_path = OUTPUT_DIR / "001_07_三任务复核运行日志.txt"
    backup_if_exists(log_path)
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        traceback.print_exc()
        raise SystemExit(1)

'''
[2026-10-13T09:58:36+08:00] 001_07 三任务最终复核启动（只读审计；不调用 API；不读取 Ground Truth；不修改 001_05 源结果）
[2026-10-13T09:58:36+08:00] API-safe 输入：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_05_三任务四模型正式推理\001_05_三任务待推理输入_不含GroundTruth.jsonl
[2026-10-13T09:58:36+08:00] 正式 Schema：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_05_三任务四模型正式推理\001_05_三任务正式输出Schema.json
[2026-10-13T09:58:36+08:00] 模型源结果目录：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_05_三任务四模型正式推理
[2026-10-13T09:58:36+08:00] 输出目录：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_07_三任务人工格式修正与最终复核
[2026-10-13T09:58:37+08:00] API-safe 输入检查 PASS：165 条、55 则病例、T02/T03/T08 各 55 条。
[2026-10-13T09:58:37+08:00] 三任务 Schema 契约检查 PASS。
[2026-10-13T09:58:37+08:00] 复核模型：deepseek-v4-pro
[2026-10-13T09:58:37+08:00] 结果：deepseek-v4-pro | PASS | 行数=165/165 | 有效最终回答=165 | Schema通过=165 | 格式不合格=0 | API失败=0 | 问题数=0
[2026-10-13T09:58:37+08:00] 复核模型：gpt-5.5
[2026-10-13T09:58:37+08:00] 结果：gpt-5.5 | PASS | 行数=165/165 | 有效最终回答=165 | Schema通过=165 | 格式不合格=0 | API失败=0 | 问题数=0
[2026-10-13T09:58:37+08:00] 复核模型：qwen3.8-max
[2026-10-13T09:58:37+08:00] 结果：qwen3.8-max | PASS | 行数=165/165 | 有效最终回答=165 | Schema通过=165 | 格式不合格=0 | API失败=0 | 问题数=0
[2026-10-13T09:58:37+08:00] 复核模型：gemini-3.8-flash
[2026-10-13T09:58:37+08:00] 结果：gemini-3.8-flash | PASS | 行数=165/165 | 有效最终回答=165 | Schema通过=165 | 格式不合格=0 | API失败=0 | 问题数=0
[2026-10-13T09:58:37+08:00] 总体结果：PASS
[2026-10-13T09:58:37+08:00] 最终复核报告：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_07_三任务人工格式修正与最终复核\001_07_三任务最终格式复核报告.json
[2026-10-13T09:58:37+08:00] 逐条检查明细：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_07_三任务人工格式修正与最终复核\001_07_三任务逐条检查明细.csv
[2026-10-13T09:58:37+08:00] 模型汇总：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_07_三任务人工格式修正与最终复核\001_07_三任务模型汇总.csv
[2026-10-13T09:58:37+08:00] 问题明细：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_07_三任务人工格式修正与最终复核\001_07_三任务问题明细.jsonl
[2026-10-13T09:58:37+08:00] 派生结果目录：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_07_三任务人工格式修正与最终复核

========== 001_07 三任务最终复核结果 ==========
总体状态：PASS
派生结果目录：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_07_三任务人工格式修正与最终复核
报告：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_07_三任务人工格式修正与最终复核\001_07_三任务最终格式复核报告.json

进程已结束,退出代码0

'''