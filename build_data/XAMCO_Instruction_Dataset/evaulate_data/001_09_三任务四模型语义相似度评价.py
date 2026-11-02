"""001_09 三任务四模型语义相似度评价
评价范围：T02 临床表现信息抽取、T03 疾病识别、T08 医案溯源识别。
每个待测模型55则病例×3项任务=165条；四模型共660条模型输出。
三个评价模型：multilingual-e5-large、M3E-large、text2vec-large-chinese。
"""
from __future__ import annotations
import argparse
import json
import os
import re
import sys
import traceback
import unicodedata
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape
# 离线设置
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"
# 固定定义
DEFAULT_EVALUATE_ROOT = r"H:/LAB/out-data/out(build_data)/XAMCO_Instruction_Dataset/evaulate_data"
MODEL_PATHS = {
    "multilingual-e5-large": Path("/home/tengzhaohang/HQD/model/multilingual-e5-large"),
    "text2vec-large-chinese": Path("/home/tengzhaohang/HQD/model/text2vec-large-chinese-main"),
    "m3e-large": Path("/home/tengzhaohang/HQD/model/M3E-large"),
}
SCORING_MODELS = [
    {"id": "multilingual-e5-large", "name": "multilingual-e5-large", "kind": "sentence_transformer", "path": MODEL_PATHS["multilingual-e5-large"]},
    {"id": "m3e-large", "name": "M3E-large", "kind": "sentence_transformer", "path": MODEL_PATHS["m3e-large"]},
    {"id": "text2vec-large-chinese", "name": "text2vec-large-chinese", "kind": "sentence_transformer", "path": MODEL_PATHS["text2vec-large-chinese"]},
]
MODELS = [
    ("deepseek-v4-pro", "DeepSeek-V4-Pro", "001_05_deepseek-v4-pro_最终复核结果.jsonl"),
    ("gpt-5.5", "GPT-5.5", "001_05_gpt-5.5_最终复核结果.jsonl"),
    ("qwen3.8-max", "Qwen3.8-Max", "001_05_qwen3.8-max_最终复核结果.jsonl"),
    ("gemini-3.8-flash", "Gemini-3.8-Flash", "001_05_gemini-3.8-flash_最终复核结果.jsonl"),
]
TASK_NAMES = {
    "T02": "临床表现信息抽取",
    "T03": "疾病识别",
    "T08": "医案溯源识别",
}
TASK_ORDER = ["T02", "T03", "T08"]
EXPECTED_CASES = 55
EXPECTED_PER_TASK = 55
EXPECTED_PER_MODEL = 165
EXPECTED_TOTAL_MODEL_RECORDS = 660
MAX_EXTRA_CHARS = 25
TASK_FIELDS: Dict[str, List[Tuple[str, Tuple[str, ...]]]] = {
    "T02": [
        ("临床表现信息.症状", ("临床表现信息", "症状")),
        ("临床表现信息.舌象", ("临床表现信息", "舌象")),
        ("临床表现信息.脉象", ("临床表现信息", "脉象")),
    ],
    "T03": [
        ("疾病", ("疾病",)),
    ],
    "T08": [
        ("医家", ("医家",)),
        ("出处", ("出处",)),
    ],
}
DISEASE_ALIASES = {
    "胃痛": "胃痛",
    "胃脘痛": "胃痛",
    "脘痛": "胃痛",
}
USER_CONFIRMED_TERM_ALIASES = {
    "肝胃病": "肝胃气痛",
}

NEGATION_PREFIXES = (
    "无明显", "未见", "未闻", "否认", "没有", "不见", "无", "未", "不",
)
ITEM_SPLIT_RE = re.compile(r"[,;\n\r]+")
# 基础读写、校验
def log(message: str) -> None:
    print(f"[{datetime.now().astimezone().isoformat(timespec='seconds')}] {message}", flush=True)
def read_json(path: Path) -> Any:
    if not path.is_file():
        raise FileNotFoundError(f"必要 JSON 文件不存在：{path}")
    with path.open("r", encoding="utf-8-sig") as stream:
        return json.load(stream)
def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.is_file():
        raise FileNotFoundError(f"必要 JSONL 文件不存在：{path}")
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig") as stream:
        for line_no, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"JSONL 解析失败：{path} 第 {line_no} 行：{exc}") from exc
            if not isinstance(row, dict):
                raise ValueError(f"JSONL 顶层不是 object：{path} 第 {line_no} 行")
            row["_source_line"] = line_no
            row["_source_file"] = str(path)
            rows.append(row)
    return rows
def parse_order(row: Dict[str, Any]) -> int:
    value = row.get("sample_order")
    if isinstance(value, bool):
        raise ValueError(f"sample_order 不能是布尔值：{value!r}")
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"sample_order 不是有效整数：{value!r}") from exc


def key_of(row: Dict[str, Any]) -> Tuple[int, str, str]:
    return (parse_order(row), str(row.get("id", "")).strip(), str(row.get("task_code", "")).strip())


def map_by_key(rows: List[Dict[str, Any]], label: str) -> Dict[Tuple[int, str, str], Dict[str, Any]]:
    result: Dict[Tuple[int, str, str], Dict[str, Any]] = {}
    for row in rows:
        key = key_of(row)
        if not key[1] or key[2] not in TASK_NAMES:
            raise ValueError(f"{label} 出现空病例 ID 或非目标任务：{key}")
        if key in result:
            raise ValueError(f"{label} 存在重复键：{key}")
        result[key] = row
    return result


def get_path_value(obj: Any, path: Sequence[str]) -> Any:
    current = obj
    for part in path:
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


def as_text(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)
def validate_review_report(report: Any) -> None:
    if not isinstance(report, dict) or report.get("overall_status") != "PASS":
        raise ValueError("001_07 最终格式复核报告不存在，或 overall_status 不是 PASS；停止评价。")
    if int(report.get("expected_records_per_model", -1)) != EXPECTED_PER_MODEL:
        raise ValueError("001_07 报告中的每模型预期记录数不符合当前定义。")
    if int(report.get("expected_cases", -1)) != EXPECTED_CASES:
        raise ValueError("001_07 报告中的病例数不符合当前定义。")
    if report.get("tasks") != TASK_NAMES:
        raise ValueError(f"001_07 报告任务定义不一致：{report.get('tasks')}")
    model_rows = report.get("models")
    if not isinstance(model_rows, list):
        raise ValueError("001_07 报告缺少 models 列表。")
    by_id = {str(row.get("model", "")): row for row in model_rows if isinstance(row, dict)}
    for model_id, _name, _filename in MODELS:
        item = by_id.get(model_id)
        if not item or item.get("status") != "PASS":
            raise ValueError(f"001_07 报告中 {model_id} 不是 PASS。")
        expected_fields = {
            "expected_records": EXPECTED_PER_MODEL,
            "valid_final_answer_count": EXPECTED_PER_MODEL,
            "schema_pass_count": EXPECTED_PER_MODEL,
            "format_fail_count": 0,
            "api_failure_count": 0,
            "duplicate_keys": 0,
            "missing_records": 0,
            "extra_records": 0,
        }
        for field, expected in expected_fields.items():
            if int(item.get(field, -1)) != expected:
                raise ValueError(f"001_07 报告中 {model_id}.{field} 应为 {expected}，实际 {item.get(field)!r}")
def parse_and_validate_prediction(row: Dict[str, Any], model_id: str, key: Tuple[int, str, str]) -> Dict[str, Any]:
    status = str(row.get("status", ""))
    if status not in {"pass", "pass_after_format_repair"}:
        raise ValueError(f"{model_id} {key} 的 status 非可接受状态：{status!r}")
    if row.get("format_valid") is not True:
        raise ValueError(f"{model_id} {key} 的 format_valid 不是 true")
    prediction = row.get("prediction")
    if not isinstance(prediction, dict):
        raise ValueError(f"{model_id} {key} 的 prediction 不是 JSON object")
    prediction_json = row.get("prediction_json")
    if not isinstance(prediction_json, str) or not prediction_json.strip():
        raise ValueError(f"{model_id} {key} 缺少 prediction_json 字符串")
    try:
        parsed_json = json.loads(prediction_json)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{model_id} {key} 的 prediction_json 不是合法 JSON") from exc
    if not isinstance(parsed_json, dict) or parsed_json != prediction:
        raise ValueError(f"{model_id} {key} 的 prediction 与 prediction_json 不一致")
    task = key[2]
    if task == "T02":
        clinical = prediction.get("临床表现信息")
        if not isinstance(clinical, dict):
            raise ValueError(f"{model_id} {key} 缺少临床表现信息 object")
        for field in ("症状", "舌象", "脉象"):
            if not isinstance(clinical.get(field), str):
                raise ValueError(f"{model_id} {key} 的 {field} 不是字符串")
    elif task == "T03":
        if not isinstance(prediction.get("疾病"), str):
            raise ValueError(f"{model_id} {key} 的疾病不是字符串")
    elif task == "T08":
        for field in ("医家", "出处"):
            if not isinstance(prediction.get(field), str):
                raise ValueError(f"{model_id} {key} 的 {field} 不是字符串")
        if "朝代" in prediction and not isinstance(prediction["朝代"], str):
            raise ValueError(f"{model_id} {key} 的朝代字段不是字符串")
    return prediction
def load_all(evaluate_root: Path) -> Tuple[Dict[Tuple[int, str, str], Dict[str, Any]], Dict[str, Dict[Tuple[int, str, str], Dict[str, Any]]], Dict[str, Any], int]:
    gt_path = evaluate_root / "001_02_四任务输入集与Schema预检查" / "001_02_GroundTruth_仅离线评价.jsonl"
    result_dir = evaluate_root / "001_07_三任务人工格式修正与最终复核"
    report_path = result_dir / "001_07_三任务最终格式复核报告.json"

    report = read_json(report_path)
    validate_review_report(report)

    raw_gt_rows = read_jsonl(gt_path)
    gt_rows = [row for row in raw_gt_rows if str(row.get("task_code", "")).strip() in TASK_ORDER]

    if len(gt_rows) != EXPECTED_PER_MODEL:
        counts = Counter(str(row.get("task_code", "")).strip() for row in gt_rows)
        raise ValueError(f"Ground Truth 过滤 T02/T03/T08 后应为 {EXPECTED_PER_MODEL} 条，实际 {len(gt_rows)}；任务分布={dict(counts)}")

    gt_map = map_by_key(gt_rows, "Ground Truth（三任务）")
    if len(gt_map) != EXPECTED_PER_MODEL:
        raise ValueError(f"Ground Truth 唯一键应为 {EXPECTED_PER_MODEL}，实际 {len(gt_map)}")

    if dict(Counter(key[2] for key in gt_map)) != {task: EXPECTED_PER_TASK for task in TASK_ORDER}:
        raise ValueError("Ground Truth 三任务各 55 条的分布不符合预期")

    if len({key[1] for key in gt_map}) != EXPECTED_CASES:
        raise ValueError("Ground Truth 的唯一病例数不为 55")

    for case_id in {key[1] for key in gt_map}:
        case_tasks = {key[2] for key in gt_map if key[1] == case_id}
        if case_tasks != set(TASK_ORDER):
            raise ValueError(f"病例 {case_id} 的三任务覆盖不完整：{sorted(case_tasks)}")

    for key, row in gt_map.items():
        gt_obj = row.get("ground_truth")
        if not isinstance(gt_obj, dict):
            raise ValueError(f"Ground Truth {key} 缺少 object 类型 ground_truth")
        for field_label, path in TASK_FIELDS[key[2]]:
            val = get_path_value(gt_obj, path)
            if not isinstance(val, str) or not val.strip():
                raise ValueError(f"Ground Truth {key} 的评价字段 {field_label} 不是非空字符串：{val!r}")

    expected_keys = set(gt_map)
    predictions_by_model: Dict[str, Dict[Tuple[int, str, str], Dict[str, Any]]] = {}

    for model_id, _model_name, filename in MODELS:
        source_path = result_dir / filename
        rows = read_jsonl(source_path)
        model_map = map_by_key(rows, model_id)

        if len(model_map) != EXPECTED_PER_MODEL:
            raise ValueError(f"{model_id} 应为 {EXPECTED_PER_MODEL} 条，实际 {len(model_map)}")

        if dict(Counter(key[2] for key in model_map)) != {task: EXPECTED_PER_TASK for task in TASK_ORDER}:
            raise ValueError(f"{model_id} 的任务记录分布异常")

        missing = expected_keys - set(model_map)
        extra = set(model_map) - expected_keys
        if missing or extra:
            raise ValueError(f"{model_id} 与 Ground Truth 键不一致：缺失 {len(missing)} 条、额外 {len(extra)} 条")

        for key, row in model_map.items():
            if row.get("task_type") != TASK_NAMES[key[2]]:
                raise ValueError(f"{model_id} {key} 的 task_type 与 task_code 不一致")
            parse_and_validate_prediction(row, model_id, key)

        predictions_by_model[model_id] = model_map

    return gt_map, predictions_by_model, report, len(raw_gt_rows)
# 文本处理与匹配规则
def normalize_text(value: Any) -> str:
    """NFKC、标点统一、移除空白；不改变词序。"""
    if value is None:
        return ""
    text = unicodedata.normalize("NFKC", str(value)).strip()
    punctuation_map = str.maketrans({
        "，": ",", "、": ",", "﹐": ",", "；": ";", "﹔": ";", "：": ":", "。": ".", "．": ".", "﹒": ".",
    })
    text = text.translate(punctuation_map)
    text = re.sub(r"\s+", "", text)
    return text.casefold()
def normalize_field(task_code: str, field_name: str, value: Any) -> str:
    text = normalize_text(value)
    if task_code == "T08" and field_name == "出处":
        for left, right in (("《", "》"), ("〈", "〉")):
            if len(text) >= 2 and text.startswith(left) and text.endswith(right):
                text = text[1:-1]
    return text
def split_field_items(task_code: str, field_name: str, value: Any) -> List[str]:
    """T02/T03 按无序条目处理并去重；T08 人名、书名不拆分。"""
    text = normalize_field(task_code, field_name, value)
    if not text:
        return []
    if task_code == "T08":
        return [text]

    parts = ITEM_SPLIT_RE.split(text)
    result: List[str] = []
    seen = set()
    for part in (item.strip() for item in parts):
        if not part:
            continue
        key = canonical_item(task_code, field_name, part)
        if key in seen:
            continue
        seen.add(key)
        result.append(part)
    return result
def normalize_pulse_prefix(value: str) -> str:
    """去除脉象条目开头的叙述性前缀，不改变核心脉象内容。"""
    value = normalize_text(value)
    value = re.sub(r"^(?:脉(?:象)?(?:皆|则)?|皆|则)", "", value)
    return value
def canonical_item(task_code: str, field_name: str, item: str) -> str:
    """将条目规范化；症状词形规则只作用于 T02 症状字段。"""
    value = normalize_field(task_code, field_name, item)
    is_symptom = field_name in {"症状", "临床表现信息.症状"}

    if task_code == "T02" and field_name == "脉象":
        value = normalize_pulse_prefix(value)

    if task_code == "T02" and is_symptom:
        value = value.replace("嗽出稠痰", "咳出稠痰")
        value = value.replace("筋骨亦掣痛", "筋骨掣痛")
        symptom_aliases = {
            "嗽尤甚": "咳嗽",
            "咳嗽延数月之久": "咳嗽延续数月",
            "咳嗽延续数月之久": "咳嗽延续数月",
            "始初见血": "初始见血",
            "后则痰多": "后痰多",
            "酒积作疼": "酒积作痛",
        }
        value = symptom_aliases.get(value, value)

    value = USER_CONFIRMED_TERM_ALIASES.get(value, value)

    if task_code == "T03" and field_name == "疾病":
        value = DISEASE_ALIASES.get(value, value)

    return value
def count_payload_chars(text: str) -> int:
    """统计有效字符数：不计空白和 Unicode 标点。"""
    total = 0
    for char in text:
        if char.isspace():
            continue
        if unicodedata.category(char).startswith("P"):
            continue
        total += 1
    return total
def is_negated_containment(predicted_item: str, gold_item: str) -> bool:
    """防止“无咳嗽”等明显否定表达误判为覆盖。"""
    start = predicted_item.find(gold_item)
    if start < 0:
        return False
    prefix = predicted_item[:start]
    suffix = predicted_item[start + len(gold_item):]

    prefix_negated = any(prefix.endswith(negation) for negation in NEGATION_PREFIXES)
    suffix_negated = any(suffix.startswith(negation) for negation in ("未见", "没有", "阴性", "不存在", "不明显"))
    return prefix_negated or suffix_negated
@dataclass
class MatchResult:
    strict_exact: bool
    rule_match: bool
    extra_chars: int
    missing_gold: List[str]
    extra_items: List[str]
    label: str
    matched_items: int
    matched_pred_items: int
def item_core_match(task_code: str, field_name: str, gold_item: str, pred_item: str) -> bool:
    """判断预测条目是否覆盖金标准核心词项。"""
    canon_gold = canonical_item(task_code, field_name, gold_item)
    canon_pred = canonical_item(task_code, field_name, pred_item)

    if not canon_gold or not canon_pred:
        return False
    if canon_gold == canon_pred:
        return True

    is_symptom = (task_code == "T02" and field_name in {"症状", "临床表现信息.症状"})

    if is_symptom and canon_gold == "咳嗽更剧":
        has_cough = "咳嗽" in canon_pred
        has_worsening = any(term in canon_pred for term in ("加剧", "更剧", "更甚", "加重", "愈剧", "愈甚"))
        has_negated_worsening = any(term in canon_pred for term in ("未加剧", "不加剧", "未加重", "不加重", "未更剧", "不更剧"))
        if has_cough and has_worsening and not has_negated_worsening:
            return not is_negated_containment(canon_pred, "咳嗽")

    if is_symptom and canon_gold in {"痛", "呕", "咳", "喘"}:
        if canon_gold in canon_pred:
            return not is_negated_containment(canon_pred, canon_gold)

    if min(len(canon_gold), len(canon_pred)) < 2:
        return False

    if canon_gold in canon_pred:
        return not is_negated_containment(canon_pred, canon_gold)
    if canon_pred in canon_gold:
        return not is_negated_containment(canon_gold, canon_pred)

    return False
def _payload_intervals_covered(predicted_canonical: str, matched_gold_canonicals: List[str]) -> int:
    """计算预测字符串中被匹配金标准短语覆盖的有效字符数。"""
    intervals: List[Tuple[int, int]] = []
    for gold in matched_gold_canonicals:
        if not gold:
            continue
        start_at = 0
        while True:
            pos = predicted_canonical.find(gold, start_at)
            if pos < 0:
                break
            intervals.append((pos, pos + len(gold)))
            start_at = pos + 1

    if not intervals:
        return 0

    intervals.sort()
    merged: List[List[int]] = []
    for left, right in intervals:
        if not merged or left > merged[-1][1]:
            merged.append([left, right])
        else:
            merged[-1][1] = max(merged[-1][1], right)

    covered_text = "".join(predicted_canonical[left:right] for left, right in merged)
    return count_payload_chars(covered_text)
def match_field_by_rules(task_code: str, field_name: str, gold_value: Any, pred_value: Any) -> MatchResult:
    """核心词项覆盖匹配；语义向量分数不参与二元判定。"""
    gold_items = split_field_items(task_code, field_name, gold_value)
    pred_items = split_field_items(task_code, field_name, pred_value)

    if not gold_items:
        return MatchResult(False, False, 0, ["【金标准字段为空】"], pred_items, "不匹配（金标准为空）", 0, 0)
    if not pred_items:
        return MatchResult(False, False, 0, gold_items, [], "不匹配（预测字段为空）", 0, 0)

    matched_gold_by_pred: Dict[int, List[str]] = defaultdict(list)
    missing_gold: List[str] = []

    for gold_item in gold_items:
        candidates = [
            index for index, pred_item in enumerate(pred_items)
            if item_core_match(task_code, field_name, gold_item, pred_item)
        ]
        if not candidates:
            missing_gold.append(gold_item)
            continue

        canon_gold = canonical_item(task_code, field_name, gold_item)
        chosen = min(
            candidates,
            key=lambda index: (
                0 if canonical_item(task_code, field_name, pred_items[index]) == canon_gold else 1,
                abs(len(canonical_item(task_code, field_name, pred_items[index])) - len(canon_gold)),
                index,
            ),
        )
        matched_gold_by_pred[chosen].append(canon_gold)

    for pred_i, pred_item in enumerate(pred_items):
        for gold_item in gold_items:
            if item_core_match(task_code, field_name, gold_item, pred_item):
                canon_gold = canonical_item(task_code, field_name, gold_item)
                if canon_gold not in matched_gold_by_pred[pred_i]:
                    matched_gold_by_pred[pred_i].append(canon_gold)

    matched_gold_count = len(gold_items) - len(missing_gold)
    matched_pred_indices = {index for index, matched in matched_gold_by_pred.items() if matched}
    extra_items = [pred_items[index] for index in range(len(pred_items)) if index not in matched_pred_indices]

    extra_chars = 0
    used_core_tolerance = False

    for pred_i, pred_item in enumerate(pred_items):
        canon_pred = canonical_item(task_code, field_name, pred_item)
        matched_gold = matched_gold_by_pred.get(pred_i, [])
        if not matched_gold:
            extra_chars += count_payload_chars(canon_pred)
            continue
        if any(canon_pred != canon_gold for canon_gold in matched_gold):
            used_core_tolerance = True
        if any(canon_pred and canon_pred in canon_gold for canon_gold in matched_gold):
            continue
        if any(canon_pred == canon_gold for canon_gold in matched_gold):
            continue
        covered_chars = _payload_intervals_covered(canon_pred, matched_gold)
        extra_chars += max(0, count_payload_chars(canon_pred) - covered_chars)

    all_covered = not missing_gold
    rule_match = all_covered and extra_chars <= MAX_EXTRA_CHARS
    strict_exact = all_covered and not extra_items and extra_chars == 0 and not used_core_tolerance and len(gold_items) == len(pred_items)

    if rule_match:
        if strict_exact:
            label = "匹配（核心词项覆盖；无额外内容）"
        else:
            label = f"匹配（核心词项覆盖；额外 {extra_chars} 字，≤{MAX_EXTRA_CHARS}）"
    elif missing_gold:
        label = "不匹配（金标准核心词项未全部覆盖）"
    else:
        label = f"不匹配（未覆盖内容额外 {extra_chars} 字，>{MAX_EXTRA_CHARS}）"

    return MatchResult(
        strict_exact, rule_match, extra_chars, missing_gold, extra_items, label, matched_gold_count, len(matched_pred_indices)
    )
def self_test_match_rules() -> None:
    """运行用户指定的17组症状示例及否定/字数边界测试。"""
    examples = [
        ("筋骨亦掣痛,痛,呕", "冲气上攻成形，痛呕，痛后则散，筋骨掣痛"),
        ("胸闭较舒,喘咳亦减,嗽出稠痰", "咳嗽、咳喘，咳出稠痰，胸闭较舒，喘咳亦减"),
        ("筋骨亦掣痛,痛,呕", "冲气上攻成形，痛呕，痛后则散，筋骨亦掣痛"),
        ("面白质弱,左右胁痛,畏风寒,呕恶,倦动,粪溏,气促,吐血碗余,嗽尤甚", "面白质弱，劳思梦遗，吐血碗余，咳嗽，左右胁痛，畏风寒，呕恶，倦动，粪溏，气促"),
        ("咳,无痰,喉燥而微痛", "咳嗽，咳无痰，喉燥而微痛"),
        ("胸闭较舒,喘咳亦减,嗽出稠痰", "咳嗽、咳喘，咳出稠痰，胸闭较舒，喘咳亦减"),
        ("筋骨亦掣痛,痛,呕", "冲气上攻成形，痛呕，痛后则散，筋骨掣痛"),
        ("肌肉日渐消瘦,气力虚乏,咳嗽延数月之久,始初见血,后则痰多,举动维艰", "咳嗽延续数月，初始见血，后痰多，肌肉日渐消瘦，气力虚乏，举动维艰"),
        ("咳,无痰,喉燥而微痛", "咳嗽，无痰，喉燥而微痛"),
        ("遍身疼痛,潮热,颧红,咳嗽已久,咳嗽更剧", "咳嗽已久且加剧，遍身疼痛，潮热，颧红"),
        ("筋骨亦掣痛,痛,呕", "胃痛，冲气上攻成形，痛呕，痛后则散，筋骨掣痛"),
        ("面白质弱,左右胁痛,畏风寒,呕恶,倦动,粪溏,气促,吐血碗余,嗽尤甚", "咳嗽甚，面白质弱，梦遗，吐血碗余，左右胁痛，畏风寒，呕恶，倦动，粪溏气促"),
        ("咳,无痰,喉燥而微痛", "咳无痰，喉燥而微痛"),
        ("晌午即泻,腹痛,酒积作疼,所下多稠粘之物", "素有酒积作痛，晌午即泻，所下多稠粘之物，腹痛年久"),
        ("筋骨亦掣痛,痛,呕", "胃痛，冲气上攻成形，痛呕，痛后则散，筋骨亦掣痛"),
        ("咳,无痰,喉燥而微痛", "咳无痰，喉燥而微痛"),
        ("喘,吐痰,抬肩倚息", "病喘，吐痰无算，动则抬肩倚息，喘甚，枯瘠如鬼"),
    ]

    for index, (gold, predicted) in enumerate(examples, 1):
        result = match_field_by_rules("T02", "症状", gold, predicted)
        if not result.rule_match:
            raise RuntimeError(
                f"匹配规则自测失败：第 {index} 组；"
                f"缺失金标准={result.missing_gold}；"
                f"额外字符={result.extra_chars}；"
                f"标签={result.label}"
            )

    for gold, predicted in (("咳", "无咳嗽"), ("喘", "不喘")):
        result = match_field_by_rules("T02", "症状", gold, predicted)
        if result.rule_match:
            raise RuntimeError(f"否定保护自测失败：金标准={gold!r}，预测={predicted!r}")

    result = match_field_by_rules("T02", "症状", "咳嗽", "咳嗽" + "甲" * 26)
    if result.rule_match:
        raise RuntimeError("25字上限自测失败：额外26字仍被判匹配。")

    log(f"核心词覆盖规则自测 PASS：{len(examples)}/{len(examples)} 组用户示例匹配；否定保护及25字边界 PASS。")
#本地嵌入模型加载与编码
def get_device(requested: str) -> str:
    if requested != "auto":
        if requested.startswith("cuda"):
            try:
                import torch
                if not torch.cuda.is_available():
                    raise RuntimeError(f"指定了 {requested}，但 torch.cuda.is_available() 为 False")
            except ImportError as exc:
                raise RuntimeError("指定 CUDA 设备，但当前环境无法导入 torch") from exc
        return requested
    try:
        import torch
        return "cuda:0" if torch.cuda.is_available() else "cpu"
    except ImportError:
        return "cpu"
def check_model_paths() -> None:
    for spec in SCORING_MODELS:
        path = Path(spec["path"])
        if not path.is_dir():
            raise FileNotFoundError(
                f"本地语义模型目录不存在：{path}\n"
                "请检查模型路径，或在脚本 MODEL_PATHS 中修改为实际目录。"
            )
def load_sentence_transformer(model_path: Path, device: str) -> Any:
    from sentence_transformers import SentenceTransformer
    try:
        return SentenceTransformer(str(model_path), device=device, local_files_only=True)
    except TypeError:
        return SentenceTransformer(str(model_path), device=device)
def load_encoder(spec: Dict[str, Any], device: str) -> Tuple[Any, str]:
    model_path = Path(spec["path"])
    if not model_path.is_dir():
        raise FileNotFoundError(f"本地语义模型目录不存在：{model_path}")
    try:
        model = load_sentence_transformer(model_path, device)
        return model, "sentence_transformer"
    except Exception as exc:
        raise RuntimeError(
            f"加载本地语义模型失败：{spec['name']}\n"
            f"模型路径：{model_path}\n"
            "当前代码统一使用 SentenceTransformer 加载，不直接导入 text2vec 包。"
            "请确认本地模型目录包含兼容的配置文件和模型权重。\n"
            f"原始错误：{type(exc).__name__}: {exc}"
        ) from exc
def call_encode(model: Any, loader_kind: str, texts: List[str], batch_size: int) -> Any:
    attempts = [
        {"batch_size": batch_size, "show_progress_bar": True, "convert_to_numpy": True, "normalize_embeddings": False},
        {"batch_size": batch_size, "show_progress_bar": True},
        {"batch_size": batch_size},
        {},
    ]
    last_type_error: Optional[Exception] = None
    for kwargs in attempts:
        try:
            return model.encode(texts, **kwargs)
        except TypeError as exc:
            last_type_error = exc
    raise RuntimeError(f"模型 encode 接口参数不兼容：{last_type_error}")
def normalize_embedding_matrix(matrix: Any) -> Any:
    import numpy as np
    if hasattr(matrix, "detach"):
        matrix = matrix.detach().cpu().numpy()
    arr = np.asarray(matrix, dtype=np.float32)
    if arr.ndim != 2:
        raise ValueError(f"嵌入矩阵应为二维，实际 shape={arr.shape}")
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return arr / norms
def compute_orderless_similarity(gold_terms: List[str], pred_terms: List[str], vector_map: Dict[str, Any]) -> Optional[float]:
    """最大权一对一余弦相似度均值，分母为max(金标准条目数,预测条目数)。"""
    if not gold_terms or not pred_terms:
        return 0.0 if gold_terms else None

    import numpy as np
    from scipy.optimize import linear_sum_assignment

    gold_vecs = np.vstack([vector_map[item] for item in gold_terms])
    pred_vecs = np.vstack([vector_map[item] for item in pred_terms])

    similarity = np.clip(gold_vecs @ pred_vecs.T, -1.0, 1.0)
    n_gold, n_pred = similarity.shape
    size = max(n_gold, n_pred)

    square = np.zeros((size, size), dtype=np.float32)
    square[:n_gold, :n_pred] = similarity

    row_idx, col_idx = linear_sum_assignment(-square)
    matched_sum = float(square[row_idx, col_idx].sum())
    return matched_sum / size if size else None
def score_all_fields(field_records: List[Dict[str, Any]], device: str, batch_size: int) -> None:
    all_terms: set = set()
    for record in field_records:
        all_terms.update(record["gold_terms"])
        for model_id, _name, _filename in MODELS:
            all_terms.update(record["pred_terms"][model_id])

    unique_terms = sorted(term for term in all_terms if term)
    if not unique_terms:
        raise ValueError("没有可供嵌入的非空文本条目。")

    for spec in SCORING_MODELS:
        log(f"加载语义评价模型：{spec['name']} | 路径={spec['path']} | device={device}")
        model, loader_kind = load_encoder(spec, device)
        try:
            embeddings = call_encode(model, loader_kind, unique_terms, batch_size)
            embeddings = normalize_embedding_matrix(embeddings)

            if embeddings.shape[0] != len(unique_terms):
                raise ValueError(f"{spec['name']} 编码条目数不一致：{embeddings.shape[0]} != {len(unique_terms)}")

            vector_map = {term: embeddings[index] for index, term in enumerate(unique_terms)}

            for record in field_records:
                target_scores: Dict[str, Optional[float]] = {}
                for (target_model_id, _target_name, _filename) in MODELS:
                    target_scores[target_model_id] = compute_orderless_similarity(
                        record["gold_terms"], record["pred_terms"][target_model_id], vector_map
                    )
                record["semantic_scores"][spec["id"]] = target_scores

            log(f"{spec['name']} 评分完成：文本条目数={len(unique_terms)}")
        finally:
            del model
            try:
                import torch
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except Exception:
                pass
# 对照数据与指标汇总
def build_field_records(
    gt_map: Dict[Tuple[int, str, str], Dict[str, Any]],
    predictions_by_model: Dict[str, Dict[Tuple[int, str, str], Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    ordered_keys = sorted(gt_map, key=lambda key: (TASK_ORDER.index(key[2]), key[0], key[1]))
    for key in ordered_keys:
        gt_obj = gt_map[key].get("ground_truth", {})
        task_code = key[2]
        for field_label, path in TASK_FIELDS[task_code]:
            field_name = field_label.split(".")[-1]
            gold_value = get_path_value(gt_obj, path)
            if not isinstance(gold_value, str):
                raise ValueError(f"金标准字段不是字符串：{key} {field_label}")
            gold_terms = split_field_items(task_code, field_name, gold_value)
            record: Dict[str, Any] = {
                "key": key,
                "task_code": task_code,
                "task_name": TASK_NAMES[task_code],
                "field_label": field_label,
                "field_name": field_name,
                "gold_value": gold_value,
                "gold_terms": gold_terms,
                "pred_values": {},
                "pred_terms": {},
                "rule_results": {},
                "semantic_scores": {},
            }
            for model_id, _model_name, _filename in MODELS:
                prediction = predictions_by_model[model_id][key]["prediction"]
                pred_value = get_path_value(prediction, path)
                if not isinstance(pred_value, str):
                    raise ValueError(f"预测字段不是字符串：{model_id} {key} {field_label}")

                record["pred_values"][model_id] = pred_value
                record["pred_terms"][model_id] = split_field_items(task_code, field_name, pred_value)
                record["rule_results"][model_id] = match_field_by_rules(task_code, field_name, gold_value, pred_value)
            records.append(record)
    return records
def pct(numerator: float, denominator: float) -> str:
    return f"{numerator / denominator * 100:.2f}%" if denominator else "不适用"
def safe_mean(values: Iterable[Optional[float]]) -> Optional[float]:
    valid = [float(value) for value in values if value is not None]
    return sum(valid) / len(valid) if valid else None
def safe_std(values: Iterable[Optional[float]]) -> Optional[float]:
    """总体标准差（ddof=0）。"""
    valid = [float(value) for value in values if value is not None]
    if not valid:
        return None
    mean = sum(valid) / len(valid)
    variance = sum((value - mean) ** 2 for value in valid) / len(valid)
    return variance ** 0.5
def build_field_summary(field_records: List[Dict[str, Any]]) -> Tuple[List[str], List[List[Any]], List[List[int]]]:
    headers = [
        "任务编号", "任务名称", "字段", "待测模型 ID",
        "待测模型名称", "字段记录数",
        "完全一致数（辅助）", "完全一致率（辅助）",
        "核心词覆盖匹配数", "核心词覆盖匹配率",
        "覆盖金标准词项数", "预测条目数", "金标准词项数",
        "条目Precision", "条目Recall", "条目F1",
        "平均额外字符数",
        "multilingual-e5-large均值", "multilingual-e5-large标准差",
        "M3E-large均值", "M3E-large标准差",
        "text2vec均值", "text2vec标准差",
    ]

    rows: List[List[Any]] = []
    styles: List[List[int]] = []
    field_groups: List[Tuple[str, str, str]] = []

    for task in TASK_ORDER:
        for field_label, _path in TASK_FIELDS[task]:
            field_groups.append((task, TASK_NAMES[task], field_label))

    for task, task_name, field_label in field_groups:
        group = [row for row in field_records if row["task_code"] == task and row["field_label"] == field_label]

        for model_id, model_name, _filename in MODELS:
            n = len(group)
            strict_n = sum(row["rule_results"][model_id].strict_exact for row in group)
            rule_n = sum(row["rule_results"][model_id].rule_match for row in group)
            matched_n = sum(row["rule_results"][model_id].matched_items for row in group)
            matched_pred_n = sum(row["rule_results"][model_id].matched_pred_items for row in group)
            pred_n = sum(len(row["pred_terms"][model_id]) for row in group)
            gold_n = sum(len(row["gold_terms"]) for row in group)

            precision = matched_pred_n / pred_n if pred_n else 0.0
            recall = matched_n / gold_n if gold_n else 0.0
            f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
            mean_extra = safe_mean(row["rule_results"][model_id].extra_chars for row in group)

            semantic_score_lists = {
                scorer["id"]: [row["semantic_scores"].get(scorer["id"], {}).get(model_id) for row in group]
                for scorer in SCORING_MODELS
            }
            semantic_means = {key: safe_mean(values) for key, values in semantic_score_lists.items()}
            semantic_sds = {key: safe_std(values) for key, values in semantic_score_lists.items()}

            rows.append([
                task, task_name, field_label, model_id, model_name, n,
                strict_n, pct(strict_n, n), rule_n, pct(rule_n, n),
                matched_n, pred_n, gold_n, pct(precision, 1), pct(recall, 1), pct(f1, 1),
                round(mean_extra, 4) if mean_extra is not None else "",
                round(semantic_means["multilingual-e5-large"], 6) if semantic_means["multilingual-e5-large"] is not None else "",
                round(semantic_sds["multilingual-e5-large"], 6) if semantic_sds["multilingual-e5-large"] is not None else "",
                round(semantic_means["m3e-large"], 6) if semantic_means["m3e-large"] is not None else "",
                round(semantic_sds["m3e-large"], 6) if semantic_sds["m3e-large"] is not None else "",
                round(semantic_means["text2vec-large-chinese"], 6) if semantic_means["text2vec-large-chinese"] is not None else "",
                round(semantic_sds["text2vec-large-chinese"], 6) if semantic_sds["text2vec-large-chinese"] is not None else "",
            ])
            styles.append([2] * len(headers))

    return headers, rows, styles
def build_stats(field_records: List[Dict[str, Any]]) -> Dict[str, Any]:
    record_flags: Dict[Tuple[str, Tuple[int, str, str]], Dict[str, List[bool]]] = defaultdict(lambda: {"strict": [], "rule": []})

    for field in field_records:
        key = field["key"]
        for target_model_id, _name, _filename in MODELS:
            result = field["rule_results"][target_model_id]
            record_flags[(target_model_id, key)]["strict"].append(result.strict_exact)
            record_flags[(target_model_id, key)]["rule"].append(result.rule_match)

    def select_fields(task_code: Optional[str]) -> List[Dict[str, Any]]:
        return [row for row in field_records if task_code is None or row["task_code"] == task_code]

    def summarize_scope(scope_fields: List[Dict[str, Any]], model_id: str, task_code: Optional[str]) -> Dict[str, Any]:
        strict_n = sum(1 for row in scope_fields if row["rule_results"][model_id].strict_exact)
        rule_n = sum(1 for row in scope_fields if row["rule_results"][model_id].rule_match)
        extras = [row["rule_results"][model_id].extra_chars for row in scope_fields]
        keys = sorted({row["key"] for row in scope_fields})

        strict_records = 0
        rule_records = 0
        relevant_keys = [key for key in keys if task_code is None or key[2] == task_code]

        for key in relevant_keys:
            flags = record_flags[(model_id, key)]
            if flags["strict"] and all(flags["strict"]):
                strict_records += 1
            if flags["rule"] and all(flags["rule"]):
                rule_records += 1

        semantic_means: Dict[str, Optional[float]] = {}
        semantic_sds: Dict[str, Optional[float]] = {}
        for scorer in SCORING_MODELS:
            scores = [row["semantic_scores"].get(scorer["id"], {}).get(model_id) for row in scope_fields]
            semantic_means[scorer["id"]] = safe_mean(scores)
            semantic_sds[scorer["id"]] = safe_std(scores)

        matched_item_count = sum(row["rule_results"][model_id].matched_items for row in scope_fields)
        matched_pred_item_count = sum(row["rule_results"][model_id].matched_pred_items for row in scope_fields)
        predicted_item_count = sum(len(row["pred_terms"][model_id]) for row in scope_fields)
        gold_item_count = sum(len(row["gold_terms"]) for row in scope_fields)

        item_precision = matched_pred_item_count / predicted_item_count if predicted_item_count else 0.0
        item_recall = matched_item_count / gold_item_count if gold_item_count else 0.0
        item_f1 = 2 * item_precision * item_recall / (item_precision + item_recall) if item_precision + item_recall else 0.0

        return {
            "field_total": len(scope_fields),
            "strict_fields": strict_n,
            "rule_fields": rule_n,
            "strict_records": strict_records,
            "rule_records": rule_records,
            "record_total": len(relevant_keys),
            "mean_extra_chars": safe_mean(float(value) for value in extras),
            "matched_item_count": matched_item_count,
            "predicted_item_count": predicted_item_count,
            "gold_item_count": gold_item_count,
            "item_precision": item_precision,
            "item_recall": item_recall,
            "item_f1": item_f1,
            "semantic_means": semantic_means,
            "semantic_sds": semantic_sds,
        }

    summary_headers = [
        "范围", "任务编号", "任务名称", "待测模型 ID",
        "待测模型名称", "记录数", "主要字段数",
        "完全一致字段数（辅助）", "完全一致字段率（辅助）",
        "核心词覆盖字段数", "核心词覆盖字段率",
        "完全一致全字段记录数（辅助）", "完全一致全字段记录率（辅助）",
        "核心词覆盖全字段通过记录数", "核心词覆盖全字段通过率",
        "覆盖金标准词项数", "预测条目数", "金标准词项数",
        "条目Precision", "条目Recall", "条目F1",
        "平均额外字符数",
        "multilingual-e5-large均值", "multilingual-e5-large标准差",
        "M3E-large均值", "M3E-large标准差",
        "text2vec均值", "text2vec标准差",
    ]

    summary_rows: List[List[Any]] = []
    summary_styles: List[List[int]] = []

    scopes: List[Tuple[str, Optional[str]]] = [("任务", task) for task in TASK_ORDER]
    scopes.append(("整体字段微平均", None))

    for scope_name, task_code in scopes:
        scope_fields = select_fields(task_code)
        for model_id, model_name, _filename in MODELS:
            stats = summarize_scope(scope_fields, model_id, task_code)
            summary_rows.append([
                scope_name, task_code or "ALL", TASK_NAMES.get(task_code, "三任务合并"),
                model_id, model_name, stats["record_total"], stats["field_total"],
                stats["strict_fields"], pct(stats["strict_fields"], stats["field_total"]),
                stats["rule_fields"], pct(stats["rule_fields"], stats["field_total"]),
                stats["strict_records"], pct(stats["strict_records"], stats["record_total"]),
                stats["rule_records"], pct(stats["rule_records"], stats["record_total"]),
                stats["matched_item_count"], stats["predicted_item_count"], stats["gold_item_count"],
                pct(stats["item_precision"], 1), pct(stats["item_recall"], 1), pct(stats["item_f1"], 1),
                round(stats["mean_extra_chars"], 4) if stats["mean_extra_chars"] is not None else "",
                round(stats["semantic_means"]["multilingual-e5-large"], 6) if stats["semantic_means"]["multilingual-e5-large"] is not None else "",
                round(stats["semantic_sds"]["multilingual-e5-large"], 6) if stats["semantic_sds"]["multilingual-e5-large"] is not None else "",
                round(stats["semantic_means"]["m3e-large"], 6) if stats["semantic_means"]["m3e-large"] is not None else "",
                round(stats["semantic_sds"]["m3e-large"], 6) if stats["semantic_sds"]["m3e-large"] is not None else "",
                round(stats["semantic_means"]["text2vec-large-chinese"], 6) if stats["semantic_means"]["text2vec-large-chinese"] is not None else "",
                round(stats["semantic_sds"]["text2vec-large-chinese"], 6) if stats["semantic_sds"]["text2vec-large-chinese"] is not None else "",
            ])
            summary_styles.append([2] * len(summary_headers))

    macro_label = "三任务宏平均"
    for model_id, model_name, _filename in MODELS:
        task_stats = [summarize_scope(select_fields(task), model_id, task) for task in TASK_ORDER]
        semantic_macro: Dict[str, Optional[float]] = {}
        semantic_macro_sd: Dict[str, Optional[float]] = {}

        for scorer in SCORING_MODELS:
            scorer_id = scorer["id"]
            task_score_lists = [[row["semantic_scores"].get(scorer_id, {}).get(model_id) for row in select_fields(task)] for task in TASK_ORDER]
            task_means = [safe_mean(scores) for scores in task_score_lists]
            macro_mean = safe_mean(task_means)
            semantic_macro[scorer_id] = macro_mean

            if macro_mean is None:
                semantic_macro_sd[scorer_id] = None
            else:
                task_variances = []
                for scores in task_score_lists:
                    valid_scores = [float(value) for value in scores if value is not None]
                    if valid_scores:
                        task_variances.append(sum((value - macro_mean) ** 2 for value in valid_scores) / len(valid_scores))
                semantic_macro_sd[scorer_id] = (sum(task_variances) / len(task_variances)) ** 0.5 if task_variances else None

        strict_field_rate_macro = safe_mean(stats["strict_fields"] / stats["field_total"] if stats["field_total"] else None for stats in task_stats)
        rule_field_rate_macro = safe_mean(stats["rule_fields"] / stats["field_total"] if stats["field_total"] else None for stats in task_stats)
        strict_record_rate_macro = safe_mean(stats["strict_records"] / stats["record_total"] if stats["record_total"] else None for stats in task_stats)
        rule_record_rate_macro = safe_mean(stats["rule_records"] / stats["record_total"] if stats["record_total"] else None for stats in task_stats)
        mean_extra_macro = safe_mean(stats["mean_extra_chars"] for stats in task_stats)
        precision_macro = safe_mean(stats["item_precision"] for stats in task_stats)
        recall_macro = safe_mean(stats["item_recall"] for stats in task_stats)
        f1_macro = safe_mean(stats["item_f1"] for stats in task_stats)

        summary_rows.append([
            macro_label, "MACRO", "T02/T03/T08 等权", model_id, model_name, "每任务 55 条", "三任务字段率等权",
            "", pct(strict_field_rate_macro or 0.0, 1), "", pct(rule_field_rate_macro or 0.0, 1),
            "", pct(strict_record_rate_macro or 0.0, 1), "", pct(rule_record_rate_macro or 0.0, 1),
            "", "", pct(precision_macro or 0.0, 1), pct(recall_macro or 0.0, 1), pct(f1_macro or 0.0, 1),
            round(mean_extra_macro, 4) if mean_extra_macro is not None else "",
            round(semantic_macro["multilingual-e5-large"], 6) if semantic_macro["multilingual-e5-large"] is not None else "",
            round(semantic_macro_sd["multilingual-e5-large"], 6) if semantic_macro_sd["multilingual-e5-large"] is not None else "",
            round(semantic_macro["m3e-large"], 6) if semantic_macro["m3e-large"] is not None else "",
            round(semantic_macro_sd["m3e-large"], 6) if semantic_macro_sd["m3e-large"] is not None else "",
            round(semantic_macro["text2vec-large-chinese"], 6) if semantic_macro["text2vec-large-chinese"] is not None else "",
            round(semantic_macro_sd["text2vec-large-chinese"], 6) if semantic_macro_sd["text2vec-large-chinese"] is not None else "",
        ])
        summary_styles.append([5] * len(summary_headers))

    detail_headers = ["sample_order", "病例 ID", "任务编号", "任务名称", "字段", "Ground Truth（金标准）"]
    for _model_id, model_name, _filename in MODELS:
        detail_headers.extend([
            f"{model_name} 输出", f"{model_name} 完全一致（辅助）", f"{model_name} 核心词覆盖匹配判定",
            f"{model_name} 额外字符数", f"{model_name} 未匹配金标准条目", f"{model_name} 额外条目",
            f"{model_name} multilingual-e5-large相似度", f"{model_name} M3E-large相似度", f"{model_name} text2vec相似度",
        ])

    detail_rows: List[List[Any]] = []
    detail_styles: List[List[int]] = []
    detail_heights: List[int] = []

    for field in field_records:
        sample_order, case_id, task_code = field["key"]
        row: List[Any] = [sample_order, case_id, task_code, field["task_name"], field["field_label"], field["gold_value"]]
        row_styles = [2] * len(detail_headers)

        for model_index, (model_id, model_name, _filename) in enumerate(MODELS):
            result: MatchResult = field["rule_results"][model_id]
            scores = field["semantic_scores"]
            out = field["pred_values"][model_id]

            row.extend([
                out,
                "是" if result.strict_exact else "否",
                result.label,
                result.extra_chars,
                "；".join(result.missing_gold),
                "；".join(result.extra_items),
                round(scores.get("multilingual-e5-large", {}).get(model_id), 6) if scores.get("multilingual-e5-large", {}).get(model_id) is not None else "",
                round(scores.get("m3e-large", {}).get(model_id), 6) if scores.get("m3e-large", {}).get(model_id) is not None else "",
                round(scores.get("text2vec-large-chinese", {}).get(model_id), 6) if scores.get("text2vec-large-chinese", {}).get(model_id) is not None else "",
            ])

            start = 6 + model_index * 9
            row_styles[start + 1] = 2 if result.strict_exact else 5
            row_styles[start + 2] = 3 if result.rule_match else 4
            if result.extra_chars > 0:
                row_styles[start + 3] = 5

        detail_rows.append(row)
        detail_styles.append(row_styles)
        max_text_len = max((len(str(value)) for value in row[5:]), default=0)
        detail_heights.append(70 if max_text_len > 160 else 52 if max_text_len > 75 else 38)

    return {
        "summary_headers": summary_headers,
        "summary_rows": summary_rows,
        "summary_styles": summary_styles,
        "detail_headers": detail_headers,
        "detail_rows": detail_rows,
        "detail_styles": detail_styles,
        "detail_heights": detail_heights,
    }
def field_task_keys(field_records: List[Dict[str, Any]]) -> set:
    return {row["key"] for row in field_records}
def build_dynasty_rows(
    gt_map: Dict[Tuple[int, str, str], Dict[str, Any]],
    predictions_by_model: Dict[str, Dict[Tuple[int, str, str], Dict[str, Any]]],
) -> Tuple[List[str], List[List[Any]], List[List[int]]]:
    headers = ["sample_order", "病例 ID", "Ground Truth 朝代", "金标准是否标注", "待测模型 ID", "待测模型名称", "模型输出朝代", "计分状态"]
    rows: List[List[Any]] = []
    styles: List[List[int]] = []
    t08_keys = sorted((key for key in gt_map if key[2] == "T08"), key=lambda key: (key[0], key[1]))
    for key in t08_keys:
        gt_obj = gt_map[key].get("ground_truth", {})
        gt_dynasty = gt_obj.get("朝代")
        gt_marked = isinstance(gt_dynasty, str) and bool(gt_dynasty.strip())
        gt_text = gt_dynasty.strip() if gt_marked else "金标准未标注（可选字段）"

        for model_id, model_name, _filename in MODELS:
            pred = predictions_by_model[model_id][key].get("prediction", {})
            pred_dynasty = pred.get("朝代")
            pred_text = pred_dynasty.strip() if (isinstance(pred_dynasty, str) and pred_dynasty.strip()) else "未输出"

            rows.append([key[0], key[1], gt_text, "是" if gt_marked else "否", model_id, model_name, pred_text, "不计分（可选字段）"])
            styles.append([2, 2, 2, 2, 2, 2, 2, 5])

    return headers, rows, styles
# Excel生成器
def excel_col(number: int) -> str:
    result = ""
    while number:
        number, remainder = divmod(number - 1, 26)
        result = chr(65 + remainder) + result
    return result
def xml_safe_text(value: Any) -> str:
    text = str(value)
    return "".join(ch for ch in text if (ch in "\t\n\r" or (ord(ch) >= 0x20 and not (0xD800 <= ord(ch) <= 0xDFFF))))
def make_cell(ref: str, value: Any, style_id: int) -> str:
    if value is None or value == "":
        return f'<c r="{ref}" s="{style_id}" t="inlineStr"><is><t></t></is></c>'
    if isinstance(value, bool):
        return f'<c r="{ref}" s="{style_id}" t="b"><v>{1 if value else 0}</v></c>'
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'<c r="{ref}" s="{style_id}" t="n"><v>{value}</v></c>'

    text = xml_safe_text(value)
    if len(text) > 32000:
        text = text[:31950] + "…【Excel 单元格截断；源 JSONL 未修改】"
    preserve = ' xml:space="preserve"' if (text != text.strip() or "\n" in text or "\r" in text) else ""
    return f'<c r="{ref}" s="{style_id}" t="inlineStr"><is><t{preserve}>{escape(text)}</t></is></c>'
def worksheet_xml(
    headers: List[str],
    rows: List[List[Any]],
    widths: List[int],
    cell_styles: Optional[List[List[int]]] = None,
    row_heights: Optional[List[int]] = None,
    freeze_cols: int = 0,
    add_filter: bool = True,
) -> str:
    col_count = len(headers)
    row_count = len(rows) + 1
    last_cell = f"{excel_col(col_count)}{row_count}"
    pane = f'<pane xSplit="{freeze_cols}" ySplit="1" topLeftCell="{excel_col(freeze_cols + 1)}2" activePane="bottomRight" state="frozen"/>' if freeze_cols else '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
    parts = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">',
        f'<dimension ref="A1:{last_cell}"/>',
        f'<sheetViews><sheetView workbookViewId="0">{pane}</sheetView></sheetViews>',
        '<sheetFormatPr defaultRowHeight="36"/><cols>',
    ]
    for index, width in enumerate(widths, start=1):
        parts.append(f'<col min="{index}" max="{index}" width="{int(width)}" customWidth="1"/>')
    if len(widths) < col_count:
        parts.append(f'<col min="{len(widths) + 1}" max="{col_count}" width="18" customWidth="1"/>')
    parts.append("</cols><sheetData>")
    header_cells = "".join(make_cell(f"{excel_col(col)}1", headers[col - 1], 1) for col in range(1, col_count + 1))
    parts.append(f'<row r="1" ht="42" customHeight="1">{header_cells}</row>')
    for row_no, row in enumerate(rows, start=2):
        style_row = cell_styles[row_no - 2] if cell_styles and row_no - 2 < len(cell_styles) else []
        cells = []
        for col in range(1, col_count + 1):
            style_id = style_row[col - 1] if col - 1 < len(style_row) else 2
            value = row[col - 1] if col - 1 < len(row) else ""
            cells.append(make_cell(f"{excel_col(col)}{row_no}", value, style_id))
        height = row_heights[row_no - 2] if row_heights and row_no - 2 < len(row_heights) else 38
        parts.append(f'<row r="{row_no}" ht="{height}" customHeight="1">{"".join(cells)}</row>')
    parts.append("</sheetData>")
    if add_filter and rows:
        parts.append(f'<autoFilter ref="A1:{last_cell}"/>')
    parts.append("</worksheet>")
    return "".join(parts)
def write_xlsx(path: Path, sheets: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content_overrides = "".join(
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
    sheet_tags = "".join(f'<sheet name="{escape(sheet["name"][:31])}" sheetId="{i}" r:id="rId{i}"/>' for i, sheet in enumerate(sheets, start=1))
    workbook_xml = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>{sheet_tags}</sheets><calcPr calcId="191029"/></workbook>'
    workbook_rels = "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(sheets) + 1))
    workbook_rels += f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
    workbook_rels = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{workbook_rels}</Relationships>'
    styles_xml = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
  <fonts count="3">
    <font><sz val="10"/><name val="等线"/><family val="2"/></font>
    <font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="等线"/><family val="2"/></font>
    <font><b/><sz val="10"/><color rgb="FF1F1F1F"/><name val="等线"/><family val="2"/></font>
  </fonts>
  <fills count="6">
    <fill><patternFill patternType="none"/></fill>
    <fill><patternFill patternType="gray125"/></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FF1F4E78"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFE2F0D9"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFCE4D6"/><bgColor indexed="64"/></patternFill></fill>
    <fill><patternFill patternType="solid"><fgColor rgb="FFFFF2CC"/><bgColor indexed="64"/></patternFill></fill>
  </fills>
  <borders count="2">
    <border><left/><right/><top/><bottom/><diagonal/></border>
    <border>
      <left style="thin"><color rgb="FFD9E2F3"/></left>
      <right style="thin"><color rgb="FFD9E2F3"/></right>
      <top style="thin"><color rgb="FFD9E2F3"/></top>
      <bottom style="thin"><color rgb="FFD9E2F3"/></bottom>
      <diagonal/>
    </border>
  </borders>
  <cellStyleXfs count="1">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>
  </cellStyleXfs>
  <cellXfs count="6">
    <xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
    <xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyAlignment="1"><alignment vertical="center" wrapText="1" horizontal="center"/></xf>
    <xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>
    <xf numFmtId="0" fontId="2" fillId="3" borderId="1" xfId="0" applyAlignment="1"><alignment vertical="center" wrapText="1" horizontal="center"/></xf>
    <xf numFmtId="0" fontId="2" fillId="4" borderId="1" xfId="0" applyAlignment="1"><alignment vertical="center" wrapText="1" horizontal="center"/></xf>
    <xf numFmtId="0" fontId="2" fillId="5" borderId="1" xfId="0" applyAlignment="1"><alignment vertical="center" wrapText="1" horizontal="center"/></xf>
  </cellXfs>
  <cellStyles count="1">
    <cellStyle name="Normal" xfId="0" builtinId="0"/>
  </cellStyles>
</styleSheet>'''
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", root_rels)
        archive.writestr("xl/workbook.xml", workbook_xml)
        archive.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        archive.writestr("xl/styles.xml", styles_xml)

        for index, sheet in enumerate(sheets, start=1):
            archive.writestr(
                f"xl/worksheets/sheet{index}.xml",
                worksheet_xml(
                    sheet["headers"], sheet["rows"], sheet["widths"],
                    sheet.get("cell_styles"), sheet.get("row_heights"),
                    sheet.get("freeze_cols", 0), sheet.get("add_filter", True),
                ),
            )
    tmp_path.replace(path)
def build_instruction_rows(evaluate_root: Path) -> Tuple[List[str], List[List[Any]], List[List[int]], List[int]]:
    rows = [
        ["工作簿用途", "对T02/T03/T08的金标准与四模型输出进行字段级规则匹配和本地语义相似度评价。"],
        ["数据范围", "55则病例；T02、T03、T08各55条；每模型165条；四模型共660条模型输出。"],
        ["Ground Truth", str(evaluate_root / "001_02_四任务输入集与Schema预检查" / "001_02_GroundTruth_仅离线评价.jsonl")],
        ["模型输出", str(evaluate_root / "001_07_三任务人工格式修正与最终复核")],
        ["评价模型1", f"multilingual-e5-large：{MODEL_PATHS['multilingual-e5-large']}"],
        ["评价模型2", f"M3E-large：{MODEL_PATHS['m3e-large']}"],
        ["评价模型3", f"text2vec-large-chinese：{MODEL_PATHS['text2vec-large-chinese']}"],
        [
            "核心词项覆盖匹配",
            "主要匹配标准不是严格逐字一致。先对金标准和预测中的重复词项去重；"
            "每个唯一金标准词项只需被覆盖一次。允许核心词项出现在带修饰语/上下文的表达中，"
            "也允许一个组合表达覆盖多个金标准词项；本批明确涉及的单字症状“咳、喘、痛、呕”"
            "允许按上下文覆盖，其他短于2个字符的子串不按一般包含规则认定。",
        ],
        ["完全一致辅助统计", "完全一致仅作为辅助信息，不决定最终匹配。最终二元结果以全部唯一金标准词项被覆盖且未覆盖的额外有效字符数不超过25为准。"],
        ["脉象前缀规则", "T02脉象条目开头的“脉、脉皆、脉则、脉象、皆、则”等叙述性前缀会在规则匹配时忽略，例如“脉皆细濡而滑”与“细濡而滑”视为核心脉象一致。"],
        ["确认的等价写法", "“肝胃病”与“肝胃气痛”按用户确认的等价映射处理；T02症状字段另对本批明确给出的词形差异进行局部归一，如“嗽尤甚/咳嗽”“嗽出稠痰/咳出稠痰”“酒积作疼/酒积作痛”等；不据此泛化认定其他医学术语同义。"],
        ["核心词覆盖与25字容差规则", "先要求所有去重后的金标准核心词项均被覆盖，再计算预测中未被这些核心词项覆盖的额外有效字符数；不计空白和标点。额外字符数≤25为核心词覆盖匹配，>25为不匹配。额外条目仍逐条显示。"],
        ["否定表达保护", "T02中若核心词出现在明显否定表达中，不把它当作覆盖，例如“无咳嗽”。"],
        ["疾病规则", "T03使用明确词形映射（胃痛/胃脘痛/脘痛）；并允许至少2个字符的核心疾病名称被含修饰语的表达覆盖；不使用向量分数直接判定匹配。"],
        ["T08出处规则", "只忽略完整书名外围的《》或〈〉。朝代为可选信息，只展示，不计分。"],
        ["语义分数定义", "三个嵌入模型分别对字段内条目编码并归一化，计算两两余弦相似度，再以最大权一对一分配求和，除以max(金标准条目数,预测条目数)；各模型独立报告，不把不同模型的原始分数直接平均。"],
        ["如何解释语义分数", "语义分数是连续辅助指标，不是医学正确率；本程序不设置未经验证的相似度通过阈值，也不把相似度用于改变规则匹配结果。"],
        ["三模型汇总", "multilingual-e5-large、M3E-large、text2vec-large-chinese独立计算和报告；不对三个模型的原始相似度分数求平均。"],
        ["均值与标准差", "按字段级无序语义分数汇总；均值和总体标准差均按当前样本分数计算（标准差ddof=0）。宏平均行先对任务均值等权平均，其标准差按任务等权加权计算。"],
        ["跨任务汇总", "整体字段微平均按全部主要字段汇总；三任务宏平均先分别计算T02/T03/T08，再对三个任务等权平均，二者含义不同。"],
        ["运行约束", "本地模型离线推理；不调用外部API；不修改001_05/001_07输入；不人工修改预测值。"],
        ["输出约束", "仅生成本Excel工作簿，不额外写出CSV、JSON或日志文件。"],
        ["数据目录提示", "如果在Linux运行，请使用--evaluate-root指定实际evaulate_data路径；本脚本不猜测未提供的Linux数据目录。"],
    ]
    return ["项目", "规则与说明"], rows, [[5, 2] for _ in rows], [45 if len(str(row[1])) > 100 else 34 for row in rows]
# 主程序
def run() -> int:
    parser = argparse.ArgumentParser(description="001_09三任务四模型语义相似度评价（本地离线）")
    parser.add_argument("--evaluate-root", default=os.environ.get("XAMCO_EVALUATE_ROOT", DEFAULT_EVALUATE_ROOT), help="evaulate_data根目录；Linux执行时请显式传入实际路径")
    parser.add_argument("--device", default="auto", help="auto、cpu、cuda或cuda:0等；默认自动选择")
    parser.add_argument("--batch-size", type=int, default=32, help="嵌入批大小；显存不足可调小，如8或16")
    args = parser.parse_args()
    self_test_match_rules()
    if args.batch_size < 1:
        raise ValueError("batch-size必须>=1")
    evaluate_root = Path(args.evaluate_root).expanduser()
    if not evaluate_root.is_dir():
        raise FileNotFoundError(f"评价数据根目录不存在：{evaluate_root}\n请将--evaluate-root设置为实际evaulate_data文件夹路径。")
    check_model_paths()
    device = get_device(args.device)
    log("001_09三任务四模型语义相似度评价启动（只读输入；不调用API；只输出一个Excel）")
    log(f"数据根目录：{evaluate_root}")
    log(f"设备：{device}；批大小：{args.batch_size}")
    gt_map, predictions_by_model, report, raw_gt_count = load_all(evaluate_root)
    log(f"Ground Truth源记录：{raw_gt_count}；三任务记录：{len(gt_map)}；001_07报告：PASS")
    field_records = build_field_records(gt_map, predictions_by_model)
    expected_scored_fields = EXPECTED_CASES * sum(len(TASK_FIELDS[task]) for task in TASK_ORDER)
    if len(field_records) != expected_scored_fields:
        raise ValueError(f"主要字段对照行数应为{expected_scored_fields}，实际{len(field_records)}")
    log(f"主要评价字段记录：{len(field_records)}；每个待测模型需要评价{EXPECTED_PER_MODEL}条任务记录。")
    score_all_fields(field_records, device=device, batch_size=args.batch_size)
    stats_package = build_stats(field_records)
    field_summary_headers, field_summary_rows, field_summary_styles = build_field_summary(field_records)
    dynasty_headers, dynasty_rows, dynasty_styles = build_dynasty_rows(gt_map, predictions_by_model)
    summary_widths = [18, 12, 27, 23, 23, 14, 16, 16, 16, 19, 18, 20, 17, 23, 18, 14, 14, 14, 16, 14, 14, 16, 16, 16, 16, 16, 23, 20]
    field_summary_widths = [12, 25, 31, 24, 24, 14, 14, 15, 17, 17, 14, 14, 14, 15, 15, 14, 16, 16, 16, 16, 16, 23, 20]
    detail_widths = [12, 16, 12, 24, 31, 42]
    for _ in MODELS:
        detail_widths.extend([42, 14, 28, 15, 30, 30, 20, 18, 24])
    instruction_headers, instruction_rows, instruction_styles, instruction_heights = build_instruction_rows(evaluate_root)
    sheets = [
        {"name": "先看这里", "headers": instruction_headers, "rows": instruction_rows, "widths": [25, 120], "cell_styles": instruction_styles, "row_heights": instruction_heights, "freeze_cols": 1, "add_filter": False},
        {"name": "三任务汇总", "headers": stats_package["summary_headers"], "rows": stats_package["summary_rows"], "widths": summary_widths, "cell_styles": stats_package["summary_styles"], "row_heights": [40] * len(stats_package["summary_rows"]), "freeze_cols": 5, "add_filter": True},
        {"name": "字段级汇总", "headers": field_summary_headers, "rows": field_summary_rows, "widths": field_summary_widths, "cell_styles": field_summary_styles, "row_heights": [36] * len(field_summary_rows), "freeze_cols": 3, "add_filter": True},
        {"name": "金标准逐字段对照", "headers": stats_package["detail_headers"], "rows": stats_package["detail_rows"], "widths": detail_widths, "cell_styles": stats_package["detail_styles"], "row_heights": stats_package["detail_heights"], "freeze_cols": 6, "add_filter": True},
        {"name": "T08朝代可选展示", "headers": dynasty_headers, "rows": dynasty_rows, "widths": [12, 16, 34, 18, 24, 24, 36, 22], "cell_styles": dynasty_styles, "row_heights": [36] * len(dynasty_rows), "freeze_cols": 2, "add_filter": True},
    ]
    output_dir = evaluate_root / "001_09_三任务四模型语义相似度评价"
    output_file = output_dir / "001_09_三任务四模型语义相似度评价.xlsx"
    write_xlsx(output_file, sheets)

    with zipfile.ZipFile(output_file, "r") as archive:
        bad_member = archive.testzip()
        if bad_member:
            raise ValueError(f"Excel ZIP结构损坏：{bad_member}")
        ET.fromstring(archive.read("xl/workbook.xml"))
        worksheet_files = [name for name in archive.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name)]
        if len(worksheet_files) != len(sheets):
            raise ValueError("Excel工作表XML数量与预期不一致。")
    log("Excel结构自检PASS。")
    log(f"完成：{output_file}")
    return 0
def main() -> int:
    try:
        return run()
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        traceback.print_exc()
        return 1
if __name__ == "__main__":
    raise SystemExit(main())
'''
(HD) tengzhaohang@amax:~/HQD/demo/build_data/XAMCO_Instruction_Dataset/evaulate_data$ python "001_09_三任务四模型语义相似度评价_模型路径修正版.py"   --evaluate-root "/home/tengzhaohang/HQD/demo/build_data/XAMCO_Instruction_Dataset/evaulate_data"   --device auto   --batch-size 8
[2026-10-13T20:13:24+08:00] 核心词覆盖规则自测 PASS：17/17 组用户示例匹配；否定保护及25字边界 PASS。
[2026-10-13T20:13:25+08:00] 001_09三任务四模型语义相似度评价启动（只读输入；不调用API；只输出一个Excel）
[2026-10-13T20:13:25+08:00] 数据根目录：/home/tengzhaohang/HQD/demo/build_data/XAMCO_Instruction_Dataset/evaulate_data
[2026-10-13T20:13:25+08:00] 设备：cuda:0；批大小：8
[2026-10-13T20:13:25+08:00] Ground Truth源记录：220；三任务记录：165；001_07报告：PASS
[2026-10-13T20:13:25+08:00] 主要评价字段记录：330；每个待测模型需要评价165条任务记录。
[2026-10-13T20:13:25+08:00] 加载语义评价模型：multilingual-e5-large | 路径=/home/tengzhaohang/HQD/model/multilingual-e5-large | device=cuda:0
Loading weights: 100%|███████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 391/391 [00:00<00:00, 5945.31it/s]
Batches: 100%|███████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 53/53 [00:00<00:00, 67.77it/s]
[2026-10-13T20:13:32+08:00] multilingual-e5-large 评分完成：文本条目数=424
[2026-10-13T20:13:32+08:00] 加载语义评价模型：M3E-large | 路径=/home/tengzhaohang/HQD/model/M3E-large | device=cuda:0
Loading weights: 100%|██████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 391/391 [00:00<00:00, 28852.44it/s]
Batches: 100%|███████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 53/53 [00:00<00:00, 98.59it/s]
[2026-10-13T20:13:33+08:00] M3E-large 评分完成：文本条目数=424
[2026-10-13T20:13:33+08:00] 加载语义评价模型：text2vec-large-chinese | 路径=/home/tengzhaohang/HQD/model/text2vec-large-chinese-main | device=cuda:0
Loading weights: 100%|███████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 391/391 [00:00<00:00, 5277.89it/s]
Batches: 100%|██████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 53/53 [00:00<00:00, 109.47it/s]
[2026-10-13T20:13:34+08:00] text2vec-large-chinese 评分完成：文本条目数=424
[2026-10-13T20:13:34+08:00] Excel结构自检PASS。
[2026-10-13T20:13:34+08:00] 主要字段对照：330行；T08朝代展示：220行。
[2026-10-13T20:13:34+08:00] 四模型输出：660条；评价模型：3个。
[2026-10-13T20:13:34+08:00] 完成：/home/tengzhaohang/HQD/demo/build_data/XAMCO_Instruction_Dataset/evaulate_data/001_09_三任务四模型语义相似度评价/001_09_三任务四模型语义相似度评价.xlsx
'''