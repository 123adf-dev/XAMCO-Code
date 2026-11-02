# -*- coding: utf-8 -*-
"""001_02 四任务输入集与 Schema 预检查

功能：
1. 读取已固定的 55 则病例随机抽样清单；不重新抽样。
2. 读取 001 基础 Instruction 数据集，验证 312 病例 × 9 任务 = 2,808 条。
3. 只筛选 T01、T02、T03、T08，得到 220 条/模型的待推理输入。
4. 将 API 输入与 Ground Truth 严格分开保存；API 输入文件不含 output/ground_truth 字段。
5. 使用用户明确给定的四套正式 JSON Schema，并审计原始 Ground Truth 与其结构兼容性。
6. 不导入 OpenAI SDK、不读取 API Key、不调用任何 API。

服务器目录约定：
代码：/home/tengzhaohang/HQD/demo/build_data/XAMCO_Instruction_Dataset/evaulate_data/
输出：/home/tengzhaohang/HQD/out_data/out(build_data)/XAMCO_Instruction_Dataset/evaulate_data/001_02_四任务输入集与Schema预检查/

运行示例：
python 001_02_四任务输入集与Schema预检查.py

如服务器上文件位置不同，可用 --input、--sample-xlsx、--output-root 指定。
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
# 本地 Windows 项目根目录
LOCAL_HOME = Path("H:/LAB")
# 本地输出根目录
OUTPUT_PARENT = (
    LOCAL_HOME
    / "out-data"
    / "out(build_data)"
    / "XAMCO_Instruction_Dataset"
    / "evaulate_data"
)
# 001 基础 Instruction 数据集
DEFAULT_INPUT_FILE = (
    OUTPUT_PARENT.parent
    / "001_构建基础Instruction数据集"
    / "XAMCO基础Instruction数据集.json"
)

# 55 则病例抽样清单：优先读取目前实际存在的目录
DEFAULT_SAMPLE_FILES = [
    OUTPUT_PARENT
    / "001_55则病例随机抽样"
    / "55则病例随机抽样清单.xlsx",
    # 兼容后续统一编号后的目录
    OUTPUT_PARENT
    / "001_01_55则病例随机抽样"
    / "55则病例随机抽样清单.xlsx",
]

STEP_NAME = "001_02_四任务输入集与Schema预检查"
EXPECTED_TOTAL_RECORDS = 2808
EXPECTED_CASES = 312
EXPECTED_TASKS_PER_CASE = 9
EXPECTED_SAMPLE_CASES = 55

# 本轮严格冻结的任务顺序：1、2、3、8。禁止自动扩展到其他任务。
TARGET_TASKS: List[Tuple[str, str]] = [
    ("T01", "医案结构化理解"),
    ("T02", "临床表现信息抽取"),
    ("T03", "疾病识别"),
    ("T08", "医案溯源识别"),
]

ALL_EXPECTED_TASKS = {
    "医案结构化理解",
    "临床表现信息抽取",
    "疾病识别",
    "证候生成",
    "病因病机生成",
    "治则治法生成",
    "处方药物关系",
    "医案溯源识别",
    "医案摘要生成",
}
# 属性顺序同时作为规范化 JSON 的字段顺序。
# 所有字段均为非空字符串；无法从输入中确定/未记载时使用“未记录”。
def _string_schema(description: str) -> Dict[str, Any]:
    return {"type": "string", "minLength": 1, "description": description}
CLINICAL_PRESENTATION_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "症状": _string_schema("症状；无相关记录时填“未记录”。"),
        "舌象": _string_schema("舌象；无相关记录时填“未记录”。"),
        "脉象": _string_schema("脉象；无相关记录时填“未记录”。"),
    },
    "required": ["症状", "舌象", "脉象"],
    "additionalProperties": False,
}
FROZEN_OUTPUT_SCHEMAS: Dict[str, Dict[str, Any]] = {
    "T01": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "T01 医案结构化理解正式输出 Schema",
        "type": "object",
        "properties": {
            "疾病": _string_schema("疾病名称；无依据时填“未记录”。"),
            "临床表现信息": CLINICAL_PRESENTATION_SCHEMA,
            "证候": _string_schema("证候；无依据时填“未记录”。此字段按本任务模板保留，不代表另设证候填补实验。"),
            "病因病机": _string_schema("病因病机；无依据时填“未记录”。此字段按本任务模板保留，不代表另设病因病机填补实验。"),
            "治则治法": _string_schema("治则治法；无依据时填“未记录”。此字段按本任务模板保留，不代表另设治则治法填补实验。"),
            "处方": _string_schema("处方名称；无依据时填“未记录”。"),
            "药物": _string_schema("药物名称组成的单个字符串；多个药物使用英文半角逗号分隔且不加空格；无依据时填“未记录”。"),
        },
        "required": ["疾病", "临床表现信息", "证候", "病因病机", "治则治法", "处方", "药物"],
        "additionalProperties": False,
        "x-field-order": ["疾病", "临床表现信息", "证候", "病因病机", "治则治法", "处方", "药物"],
    },
    "T02": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "T02 临床表现信息抽取正式输出 Schema",
        "type": "object",
        "properties": {"临床表现信息": CLINICAL_PRESENTATION_SCHEMA},
        "required": ["临床表现信息"],
        "additionalProperties": False,
        "x-field-order": ["临床表现信息"],
    },
    "T03": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "T03 疾病识别正式输出 Schema",
        "type": "object",
        "properties": {
            "疾病": _string_schema("疾病名称；多个名称使用英文半角逗号分隔且不加空格，例如“伤食,滞食”；不应据此虚构疾病。无依据时填“未记录”。")
        },
        "required": ["疾病"],
        "additionalProperties": False,
        "x-field-order": ["疾病"],
    },
    "T08": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "T08 医案溯源识别正式输出 Schema（朝代按来源条件出现）",
        "oneOf": [
            {
                "type": "object",
                "properties": {
                    "医家": _string_schema("医家姓名；无依据时填“未记录”。"),
                    "出处": _string_schema("医案直接出处；无依据时填“未记录”。不得用医家相关书目替代医案直接出处。"),
                },
                "required": ["医家", "出处"],
                "additionalProperties": False,
                "x-field-order": ["医家", "出处"],
                "description": "输入中没有明确且可靠的朝代信息时，使用此两字段结构。",
            },
            {
                "type": "object",
                "properties": {
                    "医家": _string_schema("医家姓名；无依据时填“未记录”。"),
                    "出处": _string_schema("医案直接出处；无依据时填“未记录”。不得用医家相关书目替代医案直接出处。"),
                    "朝代": _string_schema("仅在输入中有明确且可靠依据时填写，例如“清代”；不得仅凭医家姓名或出处猜测。"),
                },
                "required": ["医家", "出处", "朝代"],
                "additionalProperties": False,
                "x-field-order": ["医家", "出处", "朝代"],
                "description": "输入中存在明确且可靠的朝代信息时，使用此三字段结构。",
            },
        ],
        "x-dynasty-rule": "朝代不是恒定字段：只有输入信息有明确且可靠依据时才追加“朝代”；无此依据时省略“朝代”字段。T08 只允许上述两种键集合，其他额外字段均禁止。",
        "x-allowed-key-sets": [["医家", "出处"], ["医家", "出处", "朝代"]],
    },
}
# 2. 通用工具
LOGGER = logging.getLogger("001_02_preflight")
def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if math.isfinite(value) and value.is_integer():
            return str(int(value))
        return str(value).strip()
    return str(value).strip()


def normalize_id(value: Any) -> str:
    """尽量保留 ID 原样；只把 Excel 数值型整数转成无 .0 的字符串。"""
    return normalize_text(value)


def json_dump(value: Any, *, pretty: bool = False) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2 if pretty else None)


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def write_jsonl(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def setup_logger(output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    log_path = output_dir / "001_02_运行日志.log"
    LOGGER.setLevel(logging.INFO)
    LOGGER.handlers.clear()
    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s", "%Y-%m-%d %H:%M:%S")
    stream = logging.StreamHandler(sys.stdout)
    stream.setFormatter(formatter)
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(formatter)
    LOGGER.addHandler(stream)
    LOGGER.addHandler(file_handler)
    LOGGER.propagate = False
    return log_path


def extract_records(obj: Any) -> List[Dict[str, Any]]:
    if isinstance(obj, list):
        rows = obj
    elif isinstance(obj, dict):
        rows = None
        for key in ("data", "records", "samples", "items"):
            if isinstance(obj.get(key), list):
                rows = obj[key]
                break
        if rows is None:
            raise ValueError("无法识别 001 JSON 顶层结构：没有找到 data/records/samples/items 列表。")
    else:
        raise ValueError("001 JSON 顶层必须是 list，或包含样本列表的 dict。")
    if not all(isinstance(row, dict) for row in rows):
        raise ValueError("001 JSON 的样本列表中存在非对象记录。")
    return rows


def load_dataset(path: Path) -> List[Dict[str, Any]]:
    if not path.is_file():
        raise FileNotFoundError(f"001 基础 Instruction JSON 不存在：{path}")
    with path.open("r", encoding="utf-8-sig") as handle:
        obj = json.load(handle)
    raw_rows = extract_records(obj)
    rows: List[Dict[str, Any]] = []
    for row_number, source in enumerate(raw_rows, start=1):
        required = ("id", "task_type", "instruction", "input", "output")
        missing = [key for key in required if key not in source]
        if missing:
            raise ValueError(f"原始 JSON 第 {row_number} 条记录缺字段：{missing}")
        row = dict(source)
        row["id"] = normalize_id(row.get("id"))
        row["task_type"] = normalize_text(row.get("task_type"))
        row["instruction"] = normalize_text(row.get("instruction"))
        if not row["id"]:
            raise ValueError(f"原始 JSON 第 {row_number} 条记录的 id 为空。")
        if not row["task_type"]:
            raise ValueError(f"样本 {row['id']} 的 task_type 为空。")
        if not row["instruction"]:
            raise ValueError(f"样本 {row['id']} 的 instruction 为空。")
        row["_source_index"] = row_number
        rows.append(row)
    return rows


# 3. 检查 001 原始数据集完整性



def validate_source_dataset(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    if len(rows) != EXPECTED_TOTAL_RECORDS:
        raise ValueError(f"001 记录数错误：实际 {len(rows)}，预期 {EXPECTED_TOTAL_RECORDS}。")

    case_ids = {row["id"] for row in rows}
    if len(case_ids) != EXPECTED_CASES:
        raise ValueError(f"001 唯一病例 ID 数量错误：实际 {len(case_ids)}，预期 {EXPECTED_CASES}。")

    key_counts: Counter = Counter((row["id"], row["task_type"]) for row in rows)
    duplicates = [key for key, count in key_counts.items() if count > 1]
    if duplicates:
        raise ValueError(f"001 存在重复的 (id, task_type) 样本键，例如：{duplicates[:10]}")

    task_counts = Counter(row["task_type"] for row in rows)
    if set(task_counts) != ALL_EXPECTED_TASKS:
        extra = sorted(set(task_counts) - ALL_EXPECTED_TASKS)
        missing = sorted(ALL_EXPECTED_TASKS - set(task_counts))
        raise ValueError(f"001 任务集合异常：额外任务={extra}；缺少任务={missing}。")
    for task_name in sorted(ALL_EXPECTED_TASKS):
        if task_counts[task_name] != EXPECTED_CASES:
            raise ValueError(f"任务 {task_name} 记录数错误：实际 {task_counts[task_name]}，预期 {EXPECTED_CASES}。")

    case_task_counts = Counter(row["id"] for row in rows)
    invalid_cases = [(case_id, count) for case_id, count in case_task_counts.items() if count != EXPECTED_TASKS_PER_CASE]
    if invalid_cases:
        raise ValueError(f"存在任务数不是 9 的病例，例如：{invalid_cases[:10]}")

    return {
        "record_count": len(rows),
        "unique_case_count": len(case_ids),
        "task_counts": dict(sorted(task_counts.items())),
        "unique_sample_key_count": len(key_counts),
        "duplicate_sample_key_count": len(duplicates),
        "all_cases_have_nine_tasks": not invalid_cases,
    }
# 4. 读取已冻结的 55 则 Excel 清单
ID_HEADERS = {"id", "医案id", "病例id", "病例编号", "医案编号"}
ORDER_HEADERS = {"抽样序号", "抽样编号", "序号", "编号", "sample_order"}
def normalize_header(value: Any) -> str:
    return "".join(normalize_text(value).lower().split())
def find_sample_sheet(path: Path):
    if not path.is_file():
        raise FileNotFoundError(
            "55 则病例清单不存在。请先把已生成的 55则病例随机抽样清单.xlsx 复制到服务器的 "
            f"001_55则病例随机抽样/ 目录，或使用 --sample-xlsx 指定路径。尝试路径：{path}"
        )
    workbook = load_workbook(path, read_only=True, data_only=True)
    candidates = []
    for worksheet in workbook.worksheets:
        max_scan = min(15, worksheet.max_row or 15)
        for header_row in range(1, max_scan + 1):
            headers = [normalize_header(cell.value) for cell in worksheet[header_row]]
            id_indices = [index for index, header in enumerate(headers) if header in ID_HEADERS]
            if not id_indices:
                continue
            id_index = id_indices[0]
            order_indices = [index for index, header in enumerate(headers) if header in ORDER_HEADERS]
            order_index = order_indices[0] if order_indices else None
            ids = []
            for values in worksheet.iter_rows(min_row=header_row + 1, values_only=True):
                value = values[id_index] if id_index < len(values) else None
                case_id = normalize_id(value)
                if case_id:
                    ids.append(case_id)
            unique_count = len(set(ids))
            sheet_name_preference = 2 if "抽样清单" in worksheet.title else (1 if "清单" in worksheet.title else 0)
            candidates.append((sheet_name_preference, unique_count, len(ids), worksheet.title, header_row, id_index, order_index, headers, ids))
    workbook.close()
    if not candidates:
        raise ValueError("抽样 Excel 中未找到包含 ID 列的清单工作表。")
    # 优先抽样清单工作表，其次优先包含 55 个唯一 ID 的工作表。
    candidates.sort(key=lambda item: (item[0], int(item[1] == EXPECTED_SAMPLE_CASES), item[1], item[2]), reverse=True)
    best = candidates[0]
    _, unique_count, row_count, sheet_name, header_row, id_index, order_index, headers, ids = best
    if row_count != EXPECTED_SAMPLE_CASES or unique_count != EXPECTED_SAMPLE_CASES:
        details = [(item[3], item[2], item[1]) for item in candidates]
        raise ValueError(
            f"抽样清单必须恰好有 {EXPECTED_SAMPLE_CASES} 个唯一 ID；"
            f"当前选择工作表 {sheet_name!r} 有 {row_count} 行 ID、{unique_count} 个唯一 ID。候选情况={details}"
        )
    if len(ids) != len(set(ids)):
        dupes = [case_id for case_id, count in Counter(ids).items() if count > 1]
        raise ValueError(f"55 则抽样清单中存在重复 ID：{dupes[:10]}")
    return {
        "ids": ids,
        "sheet_name": sheet_name,
        "header_row": header_row,
        "id_column_index": id_index,
        "order_column_index": order_index,
        "headers": headers,
    }
# 5. 正式 Schema 与 Ground Truth 兼容性审计
def parse_ground_truth_for_audit(value: Any) -> Tuple[Any, str]:
    """只识别 Ground Truth 的结构，不把答案值写进结构报告。"""
    if isinstance(value, str):
        stripped = value.strip()
        if stripped:
            try:
                decoded = json.loads(stripped)
                return decoded, "json_text"
            except json.JSONDecodeError:
                return value, "plain_text"
        return value, "plain_text"
    if isinstance(value, (dict, list)):
        return value, "native_json"
    return value, "native_scalar"
def json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int) and not isinstance(value, bool):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__
def shape_signature(value: Any) -> Any:
    """返回不包含答案具体值的结构签名；数组长度不作为结构差异。"""
    if isinstance(value, dict):
        return {"type": "object", "properties": [[str(key), shape_signature(child)] for key, child in value.items()]}
    if isinstance(value, list):
        item_signatures = []
        seen = set()
        for item in value:
            signature = shape_signature(item)
            token = json_dump(signature)
            if token not in seen:
                seen.add(token)
                item_signatures.append(signature)
        return {"type": "array", "items": item_signatures if item_signatures else ["unknown_empty_array_item_schema"]}
    return {"type": json_type(value)}
def validate_against_frozen_schema(value: Any, schema: Dict[str, Any], path: str = "$", check_field_order: bool = False) -> List[str]:
    """按用户冻结的 Schema 验证类型、必需字段、额外字段与嵌套结构。"""
    errors: List[str] = []
    if isinstance(schema.get("oneOf"), list):
        variant_errors = [validate_against_frozen_schema(value, variant, path, check_field_order) for variant in schema["oneOf"]]
        matching_variants = sum(1 for variant_error in variant_errors if not variant_error)
        if matching_variants == 1:
            return []
        if matching_variants > 1:
            return [f"{path}: matches multiple oneOf schema variants; schema definitions are ambiguous"]
        shortest_errors = min(variant_errors, key=len) if variant_errors else ["no oneOf variants defined"]
        return [f"{path}: does not match any allowed schema variant"] + shortest_errors
    expected_type = schema.get("type")
    if expected_type == "object":
        if not isinstance(value, dict):
            return [f"{path}: expected object, got {json_type(value)}"]
        properties = schema.get("properties", {})
        required = schema.get("required", [])
        missing = [key for key in required if key not in value]
        extras = [key for key in value if key not in properties]
        if missing:
            errors.append(f"{path}: missing required fields {missing}")
        if extras and schema.get("additionalProperties") is False:
            errors.append(f"{path}: unexpected fields {extras}")
        if check_field_order and not missing and not extras:
            expected_order = list(properties.keys())
            actual_order = list(value.keys())
            if actual_order != expected_order:
                errors.append(f"{path}: field order expected {expected_order}, got {actual_order}")
        for key in properties:
            if key in value:
                errors.extend(validate_against_frozen_schema(value[key], properties[key], f"{path}.{key}", check_field_order))
        return errors
    if expected_type == "string":
        if not isinstance(value, str):
            return [f"{path}: expected string, got {json_type(value)}"]
        if schema.get("minLength", 0) > 0 and len(value) < schema["minLength"]:
            errors.append(f"{path}: empty string is not allowed; use “未记录” when information is absent")
        return errors

    errors.append(f"{path}: unsupported frozen schema type {expected_type!r}")
    return errors


def audit_task_outputs(rows: Sequence[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """审计真实 Ground Truth 与用户冻结 Schema 的兼容性；Schema 不再从首条答案推断。"""
    audit_rows: List[Dict[str, Any]] = []
    schema_document: Dict[str, Any] = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "001 T01/T02/T03/T08 用户冻结的正式输出 Schema 与 Ground Truth 兼容性审计",
        "schema_source": "用户明确提供并确认的 JSON 输出模板；不是由 Ground Truth 自动推断",
        "global_rules": {
            "output_format": "仅输出一个 JSON object；禁止 Markdown 代码围栏、前后解释和额外文本",
            "all_values": "所有叶子字段必须为非空字符串",
            "missing_value": "普通必需字符串字段缺失或无依据时使用“未记录”，不得使用 null 或空字符串；T08 的“朝代”为条件字段，仅在输入有明确依据时添加，否则省略",
            "extra_fields": "禁止出现 Schema 未定义的字段；T08 仅允许“医家+出处”或“医家+出处+朝代”两种键集合",
            "ground_truth_policy": "Ground Truth 仅用于离线结构兼容性审计与后续评价，不进入 API 输入",
            "field_order": "模型通过结构校验后，正式保存时按 x-field-order 规范化序列化；JSON 对象键顺序本身不改变其语义",
        },
        "tasks": {},
    }

    for task_code, task_name in TARGET_TASKS:
        task_rows = [row for row in rows if row["task_type"] == task_name]
        schema = FROZEN_OUTPUT_SCHEMAS[task_code]
        encoded_modes = Counter()
        signatures = Counter()
        examples_by_signature: Dict[str, Any] = {}
        parseable_json_count = 0
        nonempty_count = 0
        top_level_types = Counter()
        instruction_variants = len({row["instruction"] for row in task_rows})
        gt_match_count = 0
        gt_mismatch_examples: List[Dict[str, Any]] = []

        for row in task_rows:
            parsed_value, mode = parse_ground_truth_for_audit(row.get("output"))
            encoded_modes[mode] += 1
            is_json = mode in {"json_text", "native_json"}
            if is_json:
                parseable_json_count += 1
            if row.get("output") not in (None, ""):
                nonempty_count += 1
            top_level_types[json_type(parsed_value)] += 1
            signature = shape_signature(parsed_value)
            signature_token = json_dump(signature)
            signatures[signature_token] += 1
            examples_by_signature.setdefault(signature_token, signature)

            errors = validate_against_frozen_schema(parsed_value, schema) if is_json else ["$: Ground Truth is not a JSON object"]
            if not errors:
                gt_match_count += 1
            elif len(gt_mismatch_examples) < 12:
                gt_mismatch_examples.append({
                    "id": row["id"],
                    "error_paths": errors[:10],
                })
        gt_mismatch_count = len(task_rows) - gt_match_count
        schema_status = "FROZEN_SCHEMA_GT_COMPATIBLE" if task_rows and gt_mismatch_count == 0 else "REVIEW_REQUIRED_GT_SCHEMA_MISMATCH"
        task_audit = {
            "task_code": task_code,
            "task_type": task_name,
            "source_records_audited": len(task_rows),
            "instruction_variant_count": instruction_variants,
            "ground_truth_encoding_modes": dict(encoded_modes),
            "ground_truth_top_level_types": dict(top_level_types),
            "parseable_json_count": parseable_json_count,
            "nonempty_output_count": nonempty_count,
            "unique_structure_signature_count": len(signatures),
            "structure_signatures": [
                {"count": count, "signature": examples_by_signature[token]}
                for token, count in signatures.most_common()
            ],
            "frozen_schema": schema,
            "ground_truth_compatible_count": gt_match_count,
            "ground_truth_incompatible_count": gt_mismatch_count,
            "ground_truth_mismatch_examples": gt_mismatch_examples,
            "schema_status": schema_status,
            "human_review_required": gt_mismatch_count > 0,
        }
        schema_document["tasks"][task_code] = task_audit
        audit_rows.append(task_audit)
    return audit_rows, schema_document
# 6. 导出 Excel 审计报告
def style_sheet(ws) -> None:
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 30
    for column_cells in ws.columns:
        max_length = 0
        column_letter = get_column_letter(column_cells[0].column)
        for cell in column_cells[:200]:
            try:
                max_length = max(max_length, len(str(cell.value or "")))
            except Exception:
                pass
        ws.column_dimensions[column_letter].width = min(max(max_length + 2, 12), 52)
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
def export_audit_xlsx(
    path: Path,
    sample_ids: Sequence[str],
    selected_rows: Sequence[Dict[str, Any]],
    task_audits: Sequence[Dict[str, Any]],
    sample_meta: Dict[str, Any],
) -> None:
    workbook = Workbook()
    summary = workbook.active
    summary.title = "预检查汇总"
    summary.append(["检查项", "结果", "说明"])
    summary.append(["抽样清单工作表", sample_meta["sheet_name"], "读取已存在的随机抽样结果；不重新抽样"])
    summary.append(["抽样病例数", len(sample_ids), "要求恰好 55 个唯一病例 ID"])
    summary.append(["本次任务", "T01 / T02 / T03 / T08", "固定任务顺序，不含 T05、T07"])
    summary.append(["待推理记录数", len(selected_rows), "期望 55 × 4 = 220 条"])
    summary.append(["Ground Truth 是否进入 API 输入", "否", "API-safe JSONL 不含 output/ground_truth 字段"])
    summary.append(["Schema 状态", "见‘Schema结构审计’工作表", "正式 Schema 按用户给定模板冻结；兼容性审计不通过则必须人工复核"])
    style_sheet(summary)
    case_ws = workbook.create_sheet("55则病例覆盖")
    case_ws.append(["抽样序号", "病例ID", "T01", "T02", "T03", "T08", "覆盖检查"])
    selected_keys = {(row["id"], row["task_type"]) for row in selected_rows}
    task_name_by_code = {code: name for code, name in TARGET_TASKS}
    for sample_order, case_id in enumerate(sample_ids, start=1):
        coverage = ["PASS" if (case_id, task_name_by_code[code]) in selected_keys else "MISSING" for code, _ in TARGET_TASKS]
        case_ws.append([sample_order, case_id, *coverage, "PASS" if all(value == "PASS" for value in coverage) else "FAIL"])
    style_sheet(case_ws)
    schema_ws = workbook.create_sheet("Schema结构审计")
    schema_ws.append(["任务编号", "task_type", "审计样本数", "Instruction版本数", "Ground Truth编码方式", "顶层类型", "结构签名数", "正式Schema与GroundTruth兼容状态", "是否需人工复核"])
    for audit in task_audits:
        schema_ws.append([
            audit["task_code"],
            audit["task_type"],
            audit["source_records_audited"],
            audit["instruction_variant_count"],
            json_dump(audit["ground_truth_encoding_modes"]),
            json_dump(audit["ground_truth_top_level_types"]),
            audit["unique_structure_signature_count"],
            audit["schema_status"],
            "是" if audit["human_review_required"] else "否",
        ])
    style_sheet(schema_ws)
    details = workbook.create_sheet("结构差异详情")
    details.append(["任务编号", "task_type", "签名计数", "结构签名（不含答案值）"])
    for audit in task_audits:
        for signature_item in audit["structure_signatures"]:
            details.append([audit["task_code"], audit["task_type"], signature_item["count"], json_dump(signature_item["signature"], pretty=True)])
    style_sheet(details)
    workbook.save(path)
# 7. 主流程
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="001_02：55 则固定病例、T01/T02/T03/T08 输入筛选与 Schema 结构预检查（不调用 API）")
    parser.add_argument("--input", default=str(DEFAULT_INPUT_FILE), help="001 基础 Instruction JSON 路径")
    parser.add_argument("--sample-xlsx", default="", help="55 则病例随机抽样清单 XLSX 路径；默认自动查找服务器标准目录")
    parser.add_argument("--output-root", default=str(OUTPUT_PARENT), help="evaulate_data 输出根目录")
    parser.add_argument("--force", action="store_true", help="覆盖本阶段已有同名输出文件；默认保护已有结果")
    return parser.parse_args()
def main() -> int:
    args = parse_args()
    input_path = Path(args.input).expanduser()
    output_parent = Path(args.output_root).expanduser()
    output_dir = output_parent / STEP_NAME
    output_dir.mkdir(parents=True, exist_ok=True)
    log_path = setup_logger(output_dir)
    expected_files = [
        output_dir / "001_02_四任务待推理输入_不含GroundTruth.jsonl",
        output_dir / "001_02_GroundTruth_仅离线评价.jsonl",
        output_dir / "001_02_四任务正式输出Schema.json",
        output_dir / "001_02_四任务正式输出Schema与GroundTruth兼容性审计.json",
        output_dir / "001_02_预检查报告.json",
        output_dir / "001_02_结构审计.xlsx",
    ]
    existing_outputs = [str(path) for path in expected_files if path.exists()]
    if existing_outputs and not args.force:
        raise FileExistsError(
            "本阶段已有同名输出文件，为防止覆盖，请先检查输出，或确认后加 --force 重跑。已有文件：\n"
            + "\n".join(existing_outputs)
        )
    LOGGER.info("=" * 76)
    LOGGER.info("001_02 四任务输入集与 Schema 预检查开始；本脚本不会调用 API。")
    LOGGER.info("001 JSON：%s", input_path)
    LOGGER.info("输出目录：%s", output_dir)
    LOGGER.info("任务：%s", ", ".join(f"{code}={name}" for code, name in TARGET_TASKS))
    LOGGER.info("=" * 76)

    sample_path: Optional[Path] = None
    if args.sample_xlsx.strip():
        sample_path = Path(args.sample_xlsx.strip()).expanduser()
    else:
        sample_path = next((path for path in DEFAULT_SAMPLE_FILES if path.is_file()), None)
        if sample_path is None:
            raise FileNotFoundError(
                "服务器标准路径下找不到 55 则清单。请将已生成的 Excel 复制到以下任一目录，或运行时使用 --sample-xlsx：\n"
                + "\n".join(str(path) for path in DEFAULT_SAMPLE_FILES)
            )
    LOGGER.info("随机抽样清单：%s", sample_path)
    sample_meta = find_sample_sheet(sample_path)
    sample_ids = sample_meta["ids"]
    LOGGER.info("读取抽样清单：工作表=%s；唯一病例=%d。", sample_meta["sheet_name"], len(sample_ids))

    source_rows = load_dataset(input_path)
    source_stats = validate_source_dataset(source_rows)
    LOGGER.info("001 数据集检查 PASS：%d 条；%d 个病例；9 项任务完整。", source_stats["record_count"], source_stats["unique_case_count"])

    source_case_ids = {row["id"] for row in source_rows}
    sample_id_set = set(sample_ids)
    missing_ids = [case_id for case_id in sample_ids if case_id not in source_case_ids]
    if missing_ids:
        raise ValueError(
            "抽样清单中的病例 ID 无法在 001 Instruction 数据集中精确匹配。"
            "请勿自动删除后继续；先核对 Excel ID 与 Instruction id 是否同一编码。未匹配 ID："
            + ", ".join(missing_ids[:30])
        )
    if len(sample_id_set) != EXPECTED_SAMPLE_CASES:
        raise ValueError(f"抽样病例唯一 ID 数量不是 {EXPECTED_SAMPLE_CASES}。")
    rows_by_key: Dict[Tuple[str, str], Dict[str, Any]] = {}
    for row in source_rows:
        rows_by_key[(row["id"], row["task_type"])] = row
    selected_rows: List[Dict[str, Any]] = []
    api_rows: List[Dict[str, Any]] = []
    gt_rows: List[Dict[str, Any]] = []
    missing_task_pairs = []
    for sample_order, case_id in enumerate(sample_ids, start=1):
        for task_code, task_name in TARGET_TASKS:
            source = rows_by_key.get((case_id, task_name))
            if source is None:
                missing_task_pairs.append({"id": case_id, "task_code": task_code, "task_type": task_name})
                continue
            selected_rows.append(source)
            # 重要：API 输入文件白名单式构造，绝不复制 source['output']。
            api_rows.append({
                "sample_order": sample_order,
                "id": source["id"],
                "task_code": task_code,
                "task_type": task_name,
                "instruction": source["instruction"],
                "input": source["input"],
                "source_record_index": source["_source_index"],
            })
            # Ground Truth 单独保存为离线评价文件，不能传给 API 推理脚本。
            gt_rows.append({
                "sample_order": sample_order,
                "id": source["id"],
                "task_code": task_code,
                "task_type": task_name,
                "ground_truth": source["output"],
                "source_record_index": source["_source_index"],
            })
    if missing_task_pairs:
        raise ValueError(f"有 {len(missing_task_pairs)} 个病例-任务组合未匹配：{missing_task_pairs[:20]}")
    expected_selected_count = EXPECTED_SAMPLE_CASES * len(TARGET_TASKS)
    if len(selected_rows) != expected_selected_count:
        raise ValueError(f"四任务筛选记录数错误：实际 {len(selected_rows)}，预期 {expected_selected_count}。")
    selected_key_counter = Counter((row["id"], row["task_type"]) for row in selected_rows)
    repeated_selected_keys = [key for key, count in selected_key_counter.items() if count != 1]
    if repeated_selected_keys:
        raise ValueError(f"筛选后出现重复的病例-任务记录：{repeated_selected_keys[:10]}")
    task_audits, schema_candidates = audit_task_outputs(source_rows)
    schema_review_tasks = [audit["task_code"] for audit in task_audits if audit["human_review_required"]]
    if schema_review_tasks:
        schema_status = "REVIEW_REQUIRED"
    else:
        schema_status = "FROZEN_SCHEMA_GT_COMPATIBLE"
    # 导出文件。所有 API-safe 行由白名单字段构造，Ground Truth 文件完全独立。
    api_jsonl_path = output_dir / "001_02_四任务待推理输入_不含GroundTruth.jsonl"
    gt_jsonl_path = output_dir / "001_02_GroundTruth_仅离线评价.jsonl"
    schema_contract_path = output_dir / "001_02_四任务正式输出Schema.json"
    schema_json_path = output_dir / "001_02_四任务正式输出Schema与GroundTruth兼容性审计.json"
    report_json_path = output_dir / "001_02_预检查报告.json"
    audit_xlsx_path = output_dir / "001_02_结构审计.xlsx"
    write_jsonl(api_jsonl_path, api_rows)
    write_jsonl(gt_jsonl_path, gt_rows)
    write_json(schema_contract_path, {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "001 T01/T02/T03/T08 正式输出 Schema 契约",
        "schema_source": "用户明确提供并确认的四项 JSON 模板",
        "global_rules": schema_candidates["global_rules"],
        "tasks": FROZEN_OUTPUT_SCHEMAS,
    })
    write_json(schema_json_path, schema_candidates)
    task_counts_selected = Counter(row["task_type"] for row in selected_rows)
    report = {
        "stage": STEP_NAME,
        "created_at": now_iso(),
        "api_called": False,
        "source_input_json": str(input_path),
        "sample_workbook": str(sample_path),
        "sample_sheet": sample_meta["sheet_name"],
        "sample_count": len(sample_ids),
        "sample_ids_in_frozen_order": sample_ids,
        "source_dataset_validation": source_stats,
        "target_tasks": [{"task_code": code, "task_type": name} for code, name in TARGET_TASKS],
        "selected_record_count": len(selected_rows),
        "selected_task_counts": dict(task_counts_selected),
        "api_input_contains_output_or_ground_truth": False,
        "ground_truth_file_is_separate_for_offline_evaluation": True,
        "schema_audit_status": schema_status,
        "tasks_requiring_schema_review": schema_review_tasks,
        "output_files": {
            "api_safe_input_jsonl": str(api_jsonl_path),
            "offline_ground_truth_jsonl": str(gt_jsonl_path),
            "frozen_output_schema_json": str(schema_contract_path),
            "schema_compatibility_audit_json": str(schema_json_path),
            "audit_xlsx": str(audit_xlsx_path),
            "run_log": str(log_path),
        },
        "next_step": (
            "正式 Schema 已按用户模板冻结，但 Ground Truth 结构存在不兼容项；请先复核报告，不能直接进入 API 试跑。"
            if schema_review_tasks
            else "正式 Schema 与当前审计到的 Ground Truth 结构兼容；人工确认字段语义后再进行单病例 4 条 API 试跑。"
        ),
    }
    write_json(report_json_path, report)
    export_audit_xlsx(audit_xlsx_path, sample_ids, selected_rows, task_audits, sample_meta)
    LOGGER.info("四任务筛选 PASS：%d 条；%s。", len(selected_rows), dict(task_counts_selected))
    LOGGER.info("API-safe 输入记录：%s", api_jsonl_path)
    LOGGER.info("独立 Ground Truth 文件：%s", gt_jsonl_path)
    LOGGER.info("正式输出 Schema 契约：%s", schema_contract_path)
    LOGGER.info("正式 Schema / Ground Truth 兼容性审计状态：%s；待人工复核任务：%s", schema_status, schema_review_tasks or "无不兼容任务")
    LOGGER.info("预检查报告：%s", report_json_path)
    LOGGER.info("Excel 结构审计：%s", audit_xlsx_path)
    LOGGER.info("本阶段未调用 API，也未重新抽样。")
    LOGGER.info("001_02 预检查完成。")
    LOGGER.info("=" * 76)
    print("\n========== 001_02 预检查结果 ==========")
    print(f"数据检查：PASS（{source_stats['record_count']} 条 / {source_stats['unique_case_count']} 则病例）")
    print(f"抽样病例：{len(sample_ids)} 则（读取固定清单，未重新抽样）")
    print(f"任务筛选：{len(selected_rows)} 条（T01/T02/T03/T08，各 55 条）")
    print("API 输入含 Ground Truth：否")
    print(f"Schema 审计状态：{schema_status}")
    if schema_review_tasks:
        print("需要人工复核的任务：" + ", ".join(schema_review_tasks))
    print(f"输出目录：{output_dir}")
    print("下一步：先查看 001_02_结构审计.xlsx 与正式 Schema/GT 兼容性报告；确认 PASS 后再进入单病例试跑。")
    return 0
if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        LOGGER.error("001_02 执行失败：%s", exc)
        print(f"\n[FAIL] {exc}", file=sys.stderr)
        sys.exit(1)