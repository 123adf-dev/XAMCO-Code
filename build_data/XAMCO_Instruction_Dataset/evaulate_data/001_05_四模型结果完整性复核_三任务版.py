"""001_05 四模型结果完整性复核（三任务版；本地 Windows 运行）。
用途：
1. 检查四个模型的 T02/T03/T08 规范化 JSONL 是否完整、无重复、任务分布正确。
2. 按冻结 Schema 检查每条 prediction 和 prediction_json 的格式。
3. 将 pass_after_format_repair 作为“修复后输出状态”，若最终内容通过 Schema，则计入最终格式通过；另行统计修复记录，不把它误判为失败。
4. 严格报告 T03.疾病列表分隔符不合规问题。
重要：本脚本仅审计和报告；不调用 API、不读取 Ground Truth、不修改或覆盖正式推理结果，也不自动修复格式。
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
# 固定本地路径
API_SAFE_INPUT_FILE = Path(
    "H:/LAB/out-data/out(build_data)/XAMCO_Instruction_Dataset/evaulate_data/"
    "001_05_三任务四模型正式推理/001_05_三任务待推理输入_不含GroundTruth.jsonl"
)
SCHEMA_FILE = Path(
    "H:/LAB/out-data/out(build_data)/XAMCO_Instruction_Dataset/evaulate_data/"
    "001_05_三任务四模型正式推理/001_05_三任务正式输出Schema.json"
)
MODEL_RESULTS_DIR = Path(
    "H:/LAB/out-data/out(build_data)/XAMCO_Instruction_Dataset/evaulate_data/001_05_三任务四模型正式推理"
)
AUDIT_OUTPUT_DIR = Path(
    "H:/LAB/out-data/out(build_data)/XAMCO_Instruction_Dataset/evaulate_data/001_05_四模型结果完整性复核"
)
EXPECTED_MODELS = {
    "deepseek-v4-pro": "001_05_deepseek-v4-pro_规范化结果.jsonl",
    "gpt-5.5": "001_05_gpt-5.5_规范化结果.jsonl",
    "qwen3.8-max": "001_05_qwen3.8-max_规范化结果.jsonl",
    "gemini-3.8-flash": "001_05_gemini-3.8-flash_规范化结果.jsonl",
}
EXPECTED_TASKS = {
    "T02": "临床表现信息抽取",
    "T03": "疾病识别",
    "T08": "医案溯源识别",
}
EXPECTED_CASES = 55
EXPECTED_PER_TASK = 55
EXPECTED_PER_MODEL = 165
ACCEPTED_FINAL_STATUSES = {"pass", "pass_after_format_repair"}
def log(message: str) -> None:
    print(f"[{datetime.now().astimezone().isoformat(timespec='seconds')}] {message}")
def json_key(record: Dict[str, Any]) -> Optional[Tuple[int, str, str]]:
    try:
        sample_order = int(record.get("sample_order"))
    except (TypeError, ValueError):
        return None
    if record.get("id") is None or record.get("task_code") is None:
        return None
    return sample_order, str(record["id"]), str(record["task_code"])
def contains_ground_truth_key(value: Any) -> bool:
    forbidden = {"ground_truth", "groundtruth", "ground truth", "reference_answer", "gold_answer"}
    if isinstance(value, dict):
        for key, nested in value.items():
            if str(key).strip().lower() in forbidden or contains_ground_truth_key(nested):
                return True
    elif isinstance(value, list):
        return any(contains_ground_truth_key(item) for item in value)
    return False
def read_jsonl(path: Path) -> Tuple[List[Tuple[int, Dict[str, Any]]], List[Dict[str, Any]], int]:
    rows: List[Tuple[int, Dict[str, Any]]] = []
    errors: List[Dict[str, Any]] = []
    nonempty = 0
    with path.open("r", encoding="utf-8-sig") as f:
        for line_no, raw in enumerate(f, 1):
            if not raw.strip():
                continue
            nonempty += 1
            try:
                item = json.loads(raw)
            except json.JSONDecodeError as exc:
                errors.append({"line_number": line_no, "issue": f"JSONL 解析失败：{exc.msg}"})
                continue
            if not isinstance(item, dict):
                errors.append({"line_number": line_no, "issue": "记录不是 JSON object"})
                continue
            rows.append((line_no, item))
    return rows, errors, nonempty
def validate_schema_node(value: Any, node: Dict[str, Any], path: str = "$", check_order: bool = True) -> List[str]:
    errors: List[str] = []
    if "oneOf" in node:
        branches = [validate_schema_node(value, branch, path, check_order) for branch in node["oneOf"]]
        matches = sum(1 for branch_errors in branches if not branch_errors)
        if matches != 1:
            errors.append(f"{path}: 未恰好匹配一个合法 Schema 分支（T08 仅允许医家+出处，或医家+出处+朝代）")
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
    if isinstance(value, dict):
        properties = node.get("properties", {})
        if not isinstance(properties, dict):
            return [f"{path}: Schema properties 不是 object"]
        for required_key in node.get("required", []):
            if required_key not in value:
                errors.append(f"{path}: 缺少必需字段 {required_key!r}")
        if node.get("additionalProperties") is False:
            extras = [key for key in value if key not in properties]
            if extras:
                errors.append(f"{path}: 出现额外字段 {extras}")
        expected_order = node.get("x-field-order", list(properties.keys()))
        if check_order and expected_order and list(value.keys()) != list(expected_order):
            errors.append(f"{path}: 字段顺序不符，期望 {list(expected_order)}，实际 {list(value.keys())}")
        for key, child in value.items():
            if key in properties:
                errors.extend(validate_schema_node(child, properties[key], f"{path}.{key}", check_order))
    elif isinstance(value, list) and "items" in node:
        for i, child in enumerate(value):
            errors.extend(validate_schema_node(child, node["items"], f"{path}[{i}]", check_order))
    return errors
def validate_prediction(task_code: str, prediction: Any, schema_doc: Dict[str, Any]) -> List[str]:
    task_schema = schema_doc.get("tasks", {}).get(task_code)
    if not isinstance(task_schema, dict):
        return [f"正式 Schema 缺少 {task_code} 定义"]
    errors = validate_schema_node(prediction, task_schema)
    if isinstance(prediction, dict):
        field_name = {"T03": "疾病"}.get(task_code)
        if field_name and isinstance(prediction.get(field_name), str):
            value = prediction[field_name]
            if "，" in value or "、" in value:
                errors.append(f"$.{field_name}: 多个名称必须使用英文半角逗号分隔，不应使用中文逗号或顿号")
            if re.search(r"\s,|,\s", value):
                errors.append(f"$.{field_name}: 英文半角逗号前后不得有空格")
    return errors
def load_inputs() -> Tuple[Dict[Tuple[int, str, str], Dict[str, Any]], List[str]]:
    if not API_SAFE_INPUT_FILE.exists():
        raise FileNotFoundError(f"API-safe 输入不存在：{API_SAFE_INPUT_FILE}")
    rows, parse_errors, _ = read_jsonl(API_SAFE_INPUT_FILE)
    errors = [f"API-safe 输入第{e['line_number']}行：{e['issue']}" for e in parse_errors]
    key_map: Dict[Tuple[int, str, str], Dict[str, Any]] = {}
    for i, row in rows:
        key = json_key(row)
        if key is None:
            errors.append(f"API-safe 输入第{i}行缺少合法样本键")
            continue
        if key in key_map:
            errors.append(f"API-safe 输入存在重复键：{key}")
        key_map[key] = row
        if row.get("task_code") not in EXPECTED_TASKS:
            errors.append(f"API-safe 输入包含非预期任务：{key}")
        if row.get("task_type") != EXPECTED_TASKS.get(row.get("task_code")):
            errors.append(f"API-safe 输入 task_type 不匹配：{key}")
        if contains_ground_truth_key(row):
            errors.append(f"API-safe 输入疑似包含 Ground Truth 字段：{key}")
    if len(rows) != EXPECTED_PER_MODEL:
        errors.append(f"API-safe 输入应为 {EXPECTED_PER_MODEL} 条，实际 {len(rows)} 条")
    if len({key[1] for key in key_map}) != EXPECTED_CASES:
        errors.append(f"API-safe 输入唯一病例数应为 {EXPECTED_CASES}")
    task_counts = Counter(str(row.get("task_code", "")) for _, row in rows)
    for task in EXPECTED_TASKS:
        if task_counts.get(task, 0) != EXPECTED_PER_TASK:
            errors.append(f"API-safe 输入任务 {task} 应为 {EXPECTED_PER_TASK} 条，实际 {task_counts.get(task, 0)} 条")
    return key_map, errors
def audit_model(model_id: str, filename: str, expected_map: Dict[Tuple[int, str, str], Dict[str, Any]], schema_doc: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    path = MODEL_RESULTS_DIR / filename
    summary: Dict[str, Any] = {
        "model": model_id, "source_file": str(path), "file_exists": path.exists(),
        "expected_records": EXPECTED_PER_MODEL, "nonempty_lines": 0, "parsed_records": 0,
        "unique_keys": 0, "duplicate_keys": 0, "missing_records": 0, "extra_records": 0,
        "task_counts": {task: 0 for task in EXPECTED_TASKS}, "format_repair_records": 0,
        "format_pass_records": 0, "format_fail_records": 0, "status": "FAIL", "issues": []
    }
    detail_rows: List[Dict[str, Any]] = []
    issue_rows: List[Dict[str, Any]] = []
    if not path.exists():
        msg = f"缺少模型结果文件：{path}"
        summary["issues"].append(msg)
        issue_rows.append({"model": model_id, "sample_order": "", "id": "", "task_code": "", "issue": msg})
        return summary, detail_rows, issue_rows
    rows, parse_errors, nonempty = read_jsonl(path)
    summary["nonempty_lines"] = nonempty
    summary["parsed_records"] = len(rows)
    for error in parse_errors:
        msg = f"第{error['line_number']}行：{error['issue']}"
        summary["issues"].append(msg)
        issue_rows.append({"model": model_id, "sample_order": "", "id": "", "task_code": "", "issue": msg})
    by_key: Dict[Tuple[int, str, str], List[Tuple[int, Dict[str, Any]]]] = defaultdict(list)
    for line_no, row in rows:
        key = json_key(row)
        if key is not None:
            by_key[key].append((line_no, row))
        task = str(row.get("task_code", ""))
        if task in EXPECTED_TASKS:
            summary["task_counts"][task] += 1
    summary["unique_keys"] = len(by_key)
    summary["duplicate_keys"] = sum(1 for vals in by_key.values() if len(vals) > 1)
    summary["missing_records"] = sum(1 for key in expected_map if key not in by_key)
    summary["extra_records"] = sum(1 for key in by_key if key not in expected_map)
    for key, expected in sorted(expected_map.items()):
        occurrences = by_key.get(key, [])
        issues: List[str] = []
        row = occurrences[0][1] if occurrences else {}
        line_no = occurrences[0][0] if occurrences else ""
        if not occurrences:
            issues.append("缺少预期记录")
        if len(occurrences) > 1:
            issues.append(f"重复样本键：出现 {len(occurrences)} 次")
        raw_status = str(row.get("status", "")) if occurrences else ""
        if occurrences and raw_status not in ACCEPTED_FINAL_STATUSES:
            issues.append(f"最终状态不属于可接受状态：{raw_status!r}")
        if raw_status == "pass_after_format_repair":
            summary["format_repair_records"] += 1
        format_valid = row.get("format_valid") is True if occurrences else False
        if occurrences and not format_valid:
            issues.append(f"format_valid 不是 true：实际 {row.get('format_valid')!r}")
        prediction = row.get("prediction") if occurrences else None
        task_code = key[2]
        prediction_errors = validate_prediction(task_code, prediction, schema_doc) if occurrences else []
        prediction_json_text = row.get("prediction_json") if occurrences else None
        prediction_json_errors: List[str] = []
        parsed_prediction_json = None
        if not isinstance(prediction_json_text, str):
            prediction_json_errors.append("prediction_json 缺失或不是字符串")
        else:
            try:
                parsed_prediction_json = json.loads(prediction_json_text)
            except json.JSONDecodeError as exc:
                prediction_json_errors.append(f"prediction_json 不是合法 JSON：{exc.msg}")
        if parsed_prediction_json is not None:
            prediction_json_errors.extend(validate_prediction(task_code, parsed_prediction_json, schema_doc))
            if parsed_prediction_json != prediction:
                prediction_json_errors.append("prediction_json 解析结果与 prediction 对象不一致")
        if row and contains_ground_truth_key(row):
            issues.append("模型结果记录中发现 Ground Truth 类字段")
        issues.extend([f"prediction Schema：{err}" for err in prediction_errors])
        issues.extend([f"prediction_json Schema：{err}" for err in prediction_json_errors])
        schema_valid = bool(occurrences) and not prediction_errors and not prediction_json_errors
        if schema_valid:
            summary["format_pass_records"] += 1
        else:
            summary["format_fail_records"] += 1
        if occurrences and row.get("task_type") != expected.get("task_type"):
            issues.append(f"task_type 不匹配：期望 {expected.get('task_type')!r}，实际 {row.get('task_type')!r}")
        if issues:
            summary["issues"].extend([f"{key}: {issue}" for issue in issues])
            for issue in issues:
                issue_rows.append({"model": model_id, "line_number": line_no, "sample_order": key[0], "id": key[1], "task_code": key[2], "issue": issue})
        detail_rows.append({
            "model": model_id, "sample_order": key[0], "id": key[1], "task_code": key[2],
            "task_type": expected.get("task_type", ""), "record_count": len(occurrences),
            "status": raw_status, "format_repair_used": raw_status == "pass_after_format_repair",
            "format_valid_flag": format_valid, "schema_valid": schema_valid,
            "audit_status": "PASS" if not issues and len(occurrences) == 1 else "FAIL",
            "prediction_json": json.dumps(prediction, ensure_ascii=False) if isinstance(prediction, (dict, list)) else "",
            "issues": "；".join(issues),
        })
    for task, count in summary["task_counts"].items():
        if count != EXPECTED_PER_TASK:
            summary["issues"].append(f"任务 {task} 数量应为 {EXPECTED_PER_TASK}，实际 {count}")
    if summary["nonempty_lines"] != EXPECTED_PER_MODEL:
        summary["issues"].append(f"行数应为 {EXPECTED_PER_MODEL}，实际 {summary['nonempty_lines']}")
    if summary["format_pass_records"] != EXPECTED_PER_MODEL:
        summary["issues"].append(f"格式通过数应为 {EXPECTED_PER_MODEL}，实际 {summary['format_pass_records']}")
    summary["status"] = "PASS" if not summary["issues"] and summary["format_pass_records"] == EXPECTED_PER_MODEL else "FAIL"
    return summary, detail_rows, issue_rows
def write_csv(path: Path, rows: Sequence[Dict[str, Any]], fields: Sequence[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fields), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
def main() -> int:
    log("=" * 76)
    log("001_05 四模型结果完整性复核启动（三任务：T02/T03/T08；只读审计；不调用 API；不读取 Ground Truth；不改写原结果）")
    log(f"API-safe 输入：{API_SAFE_INPUT_FILE}")
    log(f"Schema：{SCHEMA_FILE}")
    log(f"模型结果目录：{MODEL_RESULTS_DIR}")
    log(f"输出目录：{AUDIT_OUTPUT_DIR}")
    try:
        expected_map, input_errors = load_inputs()
        with SCHEMA_FILE.open("r", encoding="utf-8-sig") as f:
            schema_doc = json.load(f)
        if not isinstance(schema_doc.get("tasks"), dict) or set(EXPECTED_TASKS) - set(schema_doc["tasks"]):
            raise ValueError("正式 Schema 缺少一个或多个预期任务")
    except Exception as exc:
        log(f"预检查失败：{exc}")
        return 2

    AUDIT_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    summaries, details, issues_all = [], [], []
    for model_id, filename in EXPECTED_MODELS.items():
        log(f"复核模型：{model_id}")
        summary, detail_rows, issue_rows = audit_model(model_id, filename, expected_map, schema_doc)
        summaries.append(summary)
        details.extend(detail_rows)
        issues_all.extend(issue_rows)
        log(f"结果：{model_id} | {summary['status']} | 记录={summary['nonempty_lines']}/{EXPECTED_PER_MODEL} | 格式通过={summary['format_pass_records']}/{EXPECTED_PER_MODEL} | 格式修复记录={summary['format_repair_records']} | 问题数={len(summary['issues'])}")

    if input_errors:
        issues_all.extend({"model": "ALL", "sample_order": "", "id": "", "task_code": "", "issue": msg} for msg in input_errors)
    overall_pass = not input_errors and all(s["status"] == "PASS" for s in summaries)
    created = datetime.now().astimezone().isoformat(timespec="seconds")
    report = {
        "stage": "001_05_四模型结果完整性复核",
        "created_at": created,
        "overall_status": "PASS" if overall_pass else "FAIL",
        "api_called": False,
        "ground_truth_loaded": False,
        "source_files_modified": False,
        "policy": "pass 和 pass_after_format_repair 均可接受，但最终 prediction/prediction_json 必须严格通过冻结 Schema；本脚本只审计，不自动修复任何输出。",
        "expected_records_per_model": EXPECTED_PER_MODEL,
        "expected_cases": EXPECTED_CASES,
        "tasks": EXPECTED_TASKS,
        "input_errors": input_errors,
        "models": summaries,
    }
    (AUDIT_OUTPUT_DIR / "001_05_完整性复核汇总.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    write_csv(AUDIT_OUTPUT_DIR / "001_05_模型汇总.csv", [
        {"model": s["model"], "status": s["status"], "records": s["nonempty_lines"], "unique_keys": s["unique_keys"],
         "duplicates": s["duplicate_keys"], "missing": s["missing_records"], "extra": s["extra_records"],
         "T02": s["task_counts"]["T02"], "T03": s["task_counts"]["T03"], "T08": s["task_counts"]["T08"],
         "format_repair_records": s["format_repair_records"], "format_pass_records": s["format_pass_records"],
         "format_fail_records": s["format_fail_records"], "issue_count": len(s["issues"])} for s in summaries
    ], ["model", "status", "records", "unique_keys", "duplicates", "missing", "extra", "T02", "T03", "T08", "format_repair_records", "format_pass_records", "format_fail_records", "issue_count"])
    write_csv(AUDIT_OUTPUT_DIR / "001_05_逐条检查明细.csv", details, [
        "model", "sample_order", "id", "task_code", "task_type", "record_count", "status", "format_repair_used",
        "format_valid_flag", "schema_valid", "audit_status", "prediction_json", "issues"
    ])
    with (AUDIT_OUTPUT_DIR / "001_05_问题明细.jsonl").open("w", encoding="utf-8") as f:
        for issue in issues_all:
            f.write(json.dumps(issue, ensure_ascii=False) + "\n")
    with (AUDIT_OUTPUT_DIR / "001_05_复核运行日志.txt").open("w", encoding="utf-8") as f:
        f.write(f"创建时间：{created}\n总体状态：{'PASS' if overall_pass else 'FAIL'}\nAPI 调用：否\nGround Truth 读取：否\n原始结果修改：否\n\n")
        for s in summaries:
            f.write(f"{s['model']}: {s['status']} | {s['format_pass_records']}/{EXPECTED_PER_MODEL} | 修复后通过状态记录={s['format_repair_records']} | 问题数={len(s['issues'])}\n")
            for msg in s["issues"]:
                f.write(f"  - {msg}\n")
        if input_errors:
            f.write("\n输入错误：\n" + "\n".join(input_errors) + "\n")
    log(f"总体结果：{'PASS' if overall_pass else 'FAIL'}")
    log(f"报告目录：{AUDIT_OUTPUT_DIR}")
    return 0 if overall_pass else 1
if __name__ == "__main__":
    sys.exit(main())

'''
[2026-10-13T09:50:28+08:00] ============================================================================
[2026-10-13T09:50:28+08:00] 001_05 四模型结果完整性复核启动（三任务：T02/T03/T08；只读审计；不调用 API；不读取 Ground Truth；不改写原结果）
[2026-10-13T09:50:28+08:00] API-safe 输入：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_05_三任务四模型正式推理\001_05_三任务待推理输入_不含GroundTruth.jsonl
[2026-10-13T09:50:28+08:00] Schema：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_05_三任务四模型正式推理\001_05_三任务正式输出Schema.json
[2026-10-13T09:50:28+08:00] 模型结果目录：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_05_三任务四模型正式推理
[2026-10-13T09:50:28+08:00] 输出目录：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_05_四模型结果完整性复核
[2026-10-13T09:50:28+08:00] 复核模型：deepseek-v4-pro
[2026-10-13T09:50:28+08:00] 结果：deepseek-v4-pro | PASS | 记录=165/165 | 格式通过=165/165 | 格式修复记录=0 | 问题数=0
[2026-10-13T09:50:28+08:00] 复核模型：gpt-5.5
[2026-10-13T09:50:28+08:00] 结果：gpt-5.5 | PASS | 记录=165/165 | 格式通过=165/165 | 格式修复记录=0 | 问题数=0
[2026-10-13T09:50:28+08:00] 复核模型：qwen3.8-max
[2026-10-13T09:50:28+08:00] 结果：qwen3.8-max | PASS | 记录=165/165 | 格式通过=165/165 | 格式修复记录=0 | 问题数=0
[2026-10-13T09:50:28+08:00] 复核模型：gemini-3.8-flash
[2026-10-13T09:50:28+08:00] 结果：gemini-3.8-flash | PASS | 记录=165/165 | 格式通过=165/165 | 格式修复记录=0 | 问题数=0
[2026-10-13T09:50:31+08:00] 总体结果：PASS
[2026-10-13T09:50:31+08:00] 报告目录：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_05_四模型结果完整性复核

进程已结束,退出代码0

'''