"""
001_05 三任务四模型正式推理：55则病例 × T02/T03/T08，共165条/模型。
本脚本只在 Linux 服务器执行真实模型 API 调用；每次运行一个模型。
当前正式任务仅包含：
- T02：临床表现信息抽取
- T03：疾病识别
- T08：医案溯源识别
兼容现有 001_02 四任务版 API-safe 输入：预检查时只保留上述三项任务，
自动生成三任务输入 JSONL 和三任务正式 Schema。被筛除的其他任务不会发送给模型。
本脚本不读取 Ground Truth 文件。
生成参数沿用固定配置：temperature=0、top_p=1、max_tokens=2048；REQUEST_TIMEOUT、MAX_RETRIES、重试等待和请求间隔等运行参数均保持原值。四个模型均不显式传入 reasoning/thinking 参数，使用各自默认的思考模式。格式规则额外禁止输出 Markdown 装饰符号（例如星号、井号、反引号）；JSON 本身所需的语法符号不在此限。
运行前将原有 001_02 的以下两个文件复制到服务器对应路径：
1. 001_02_四任务待推理输入_不含GroundTruth.jsonl
2. 001_02_四任务正式输出Schema.json
建议先执行 --preflight-only（不调用 API），检查通过后再显式执行 --run-api。
API 密钥请通过 AMAX_API_KEY 环境变量或 --api-key 参数传入，不要写入脚本。
"""
from __future__ import annotations
import argparse
import json
import logging
import os
import random
import re
import shutil
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple
from openai import OpenAI
# 1. 固定路径与实验配置（Linux 服务器：全部使用完整绝对路径）
CODE_FILE = Path(
    "/home/tengzhaohang/HQD/demo/build_data/XAMCO_Instruction_Dataset/"
    "evaulate_data/001_05_三任务四模型正式推理_默认思考模式_空响应诊断版.py"
)
SOURCE_INPUT_FILE = Path(
    "/home/tengzhaohang/HQD/out_data/out(build_data)/XAMCO_Instruction_Dataset/"
    "evaulate_data/001_02_四任务输入集与Schema预检查/"
    "001_02_四任务待推理输入_不含GroundTruth.jsonl"
)
SOURCE_SCHEMA_FILE = Path(
    "/home/tengzhaohang/HQD/out_data/out(build_data)/XAMCO_Instruction_Dataset/"
    "evaulate_data/001_02_四任务输入集与Schema预检查/"
    "001_02_四任务正式输出Schema.json"
)
OUTPUT_DIR = Path(
    "/home/tengzhaohang/HQD/out_data/out(build_data)/XAMCO_Instruction_Dataset/"
    "evaulate_data/001_05_三任务四模型正式推理"
)
EFFECTIVE_INPUT_FILE = OUTPUT_DIR / "001_05_三任务待推理输入_不含GroundTruth.jsonl"
EFFECTIVE_SCHEMA_FILE = OUTPUT_DIR / "001_05_三任务正式输出Schema.json"
BASE_URL = "https://ai.amaxsmp.com/v1"
SUPPORTED_MODELS = {
    "gpt-5.5": "GPT-5.5",
    "deepseek-v4-pro": "DeepSeek-V4-Pro",
    "qwen3.8-max": "Qwen3.8-Max",
    "gemini-3.8-flash": "Gemini3.8-Flash",
}
# 此 System Prompt 按用户提供的版本原样保留。
SYSTEM_PROMPT = (
    "你是一名中医古籍医案分析专家，面向新安医学古籍医案开展医学信息识别、抽取、归纳与结构化处理。"
    "请严格遵循用户提供的任务指令，依据输入的医案信息完成相应任务；对于输入中已有的医学事实，"
    "应准确识别和表达，不虚构或随意补充输入中没有依据的信息，并按照任务要求的格式输出结果。"
)
# 固定生成参数：保留原实验设定，不随思考模式调整。
TEMPERATURE = 0
TOP_P = 1
MAX_TOKENS = 4096
# 请求可靠性/运行控制参数：保持原实验设定。
REQUEST_TIMEOUT = 900.0
MAX_RETRIES = 5  # API瞬时异常最多重试5次；不包含格式修复调用。
RETRY_BASE_SECONDS = 15.0
RETRY_MAX_SECONDS = 180.0
RETRY_JITTER_SECONDS = 5.0
REQUEST_INTERVAL_SECONDS = 1.0
EXPECTED_CASES = 55
TASK_ORDER = ["T02", "T03", "T08"]
TASK_NAMES = {
    "T02": "临床表现信息抽取",
    "T03": "疾病识别",
    "T08": "医案溯源识别",
}
TASK_TYPE_TO_CODE = {name: code for code, name in TASK_NAMES.items()}
TARGET_RECORD_COUNT = EXPECTED_CASES * len(TASK_ORDER)
LOGGER = logging.getLogger("001_05_three_task_formal_inference")
def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="milliseconds")
def json_dump(value: Any, *, pretty: bool = False) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2 if pretty else None)
def sanitize_model_filename(model_id: str) -> str:
    """将模型 ID 转换为安全、稳定的文件名片段。"""
    safe_name = re.sub(r"[^0-9A-Za-z._-]+", "_", str(model_id).strip())
    return safe_name.strip("._-") or "model"
def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"JSONL 第 {line_number} 行无法解析：{exc}") from exc
            if not isinstance(row, dict):
                raise ValueError(f"JSONL 第 {line_number} 行不是 JSON object。")
            rows.append(row)
    return rows
def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
def write_jsonl(path: Path, rows: Sequence[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    with temp_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        handle.flush()
        try:
            os.fsync(handle.fileno())
        except OSError:
            pass
    temp_path.replace(path)
def append_jsonl(path: Path, row: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        handle.flush()
        try:
            os.fsync(handle.fileno())
        except OSError:
            pass
def setup_logger(preflight_only: bool = False) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    run_tag = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_prefix = "001_05_三任务_服务器预检查" if preflight_only else "001_05_三任务_运行"
    log_path = OUTPUT_DIR / f"{log_prefix}_运行日志_{run_tag}.log"
    for handler in list(LOGGER.handlers):
        LOGGER.removeHandler(handler)
        try:
            handler.close()
        except Exception:
            pass
    LOGGER.setLevel(logging.INFO)
    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(message)s", "%Y-%m-%d %H:%M:%S")
    stream = logging.StreamHandler(sys.stdout)
    stream.setFormatter(formatter)
    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setFormatter(formatter)
    LOGGER.addHandler(stream)
    LOGGER.addHandler(file_handler)
    LOGGER.propagate = False
    return log_path
def validate_api_safe_rows(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """只校验将要发送给 API 的三任务输入；不打开或读取 Ground Truth 文件。"""
    if len(rows) != TARGET_RECORD_COUNT:
        raise ValueError(
            f"三任务 API-safe 输入应为 {TARGET_RECORD_COUNT} 条，实际 {len(rows)} 条。"
        )
    allowed_keys = {
        "sample_order", "id", "task_code", "task_type", "instruction", "input", "source_record_index"
    }
    seen_pairs = set()
    per_case: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    task_counts: Counter = Counter()
    sample_order_to_id: Dict[int, str] = {}
    for idx, row in enumerate(rows, start=1):
        actual_keys = set(row.keys())
        if actual_keys != allowed_keys:
            missing = sorted(allowed_keys - actual_keys)
            extra = sorted(actual_keys - allowed_keys)
            raise ValueError(
                f"三任务 API-safe 输入第 {idx} 条字段白名单不匹配：missing={missing}, extra={extra}。"
            )
        case_id = str(row.get("id", "")).strip()
        task_code = str(row.get("task_code", "")).strip()
        task_type = str(row.get("task_type", "")).strip()
        if not case_id:
            raise ValueError(f"三任务 API-safe 输入第 {idx} 条病例 ID 为空。")
        if task_code not in TASK_NAMES or TASK_NAMES[task_code] != task_type:
            raise ValueError(
                f"三任务 API-safe 输入第 {idx} 条任务映射异常：{task_code=}，{task_type=}。"
            )
        if not isinstance(row.get("instruction"), str) or not row["instruction"].strip():
            raise ValueError(f"三任务 API-safe 输入第 {idx} 条 instruction 不是非空字符串。")
        if "input" not in row:
            raise ValueError(f"三任务 API-safe 输入第 {idx} 条缺少 input。")
        if isinstance(row.get("sample_order"), bool) or not isinstance(row.get("sample_order"), int):
            raise ValueError(f"三任务 API-safe 输入第 {idx} 条 sample_order 必须为整数。")
        pair = (case_id, task_code)
        if pair in seen_pairs:
            raise ValueError(f"三任务 API-safe 输入存在重复病例-任务组合：{pair}。")
        seen_pairs.add(pair)
        per_case[case_id].append(row)
        task_counts[task_code] += 1
        order = row["sample_order"]
        prior_id = sample_order_to_id.setdefault(order, case_id)
        if prior_id != case_id:
            raise ValueError(
                f"sample_order={order} 对应多个病例 ID：{prior_id!r} / {case_id!r}。"
            )
    if len(per_case) != EXPECTED_CASES:
        raise ValueError(f"三任务输入应有 {EXPECTED_CASES} 个唯一病例，实际 {len(per_case)} 个。")
    for task_code in TASK_ORDER:
        if task_counts[task_code] != EXPECTED_CASES:
            raise ValueError(
                f"{task_code} 数量应为 {EXPECTED_CASES}，实际 {task_counts[task_code]}。"
            )
    for case_id, case_rows in per_case.items():
        codes = [row["task_code"] for row in case_rows]
        if set(codes) != set(TASK_ORDER) or len(codes) != len(TASK_ORDER):
            raise ValueError(f"病例 {case_id} 未恰好包含三个目标任务：{codes}。")
    return {
        "record_count": len(rows),
        "unique_case_count": len(per_case),
        "task_counts": {task_code: task_counts[task_code] for task_code in TASK_ORDER},
        "api_safe_top_level_fields": sorted(allowed_keys),
        "ground_truth_fields_in_api_records": False,
    }
def validate_schema_contract(schema_doc: Dict[str, Any]) -> Dict[str, Any]:
    tasks = schema_doc.get("tasks")
    if not isinstance(tasks, dict):
        raise ValueError("正式 Schema 文件缺少 tasks 对象。")
    if set(tasks) != set(TASK_ORDER):
        raise ValueError(
            f"三任务正式 Schema 必须且只能包含 {TASK_ORDER}；实际包含 {list(tasks)}。"
        )
    for task_code in TASK_ORDER:
        if not isinstance(tasks.get(task_code), dict):
            raise ValueError(f"正式 Schema 缺少 {task_code}。")
    # 核验冻结的三任务结构契约，避免误用错误版本的 Schema。
    expected_top_fields = {
        "T02": ["临床表现信息"],
        "T03": ["疾病"],
    }
    for task_code, expected_fields in expected_top_fields.items():
        actual_fields = list(tasks[task_code].get("properties", {}).keys())
        if actual_fields != expected_fields:
            raise ValueError(
                f"Schema {task_code} 顶层字段或顺序异常：实际={actual_fields}，预期={expected_fields}。"
            )
        if tasks[task_code].get("additionalProperties") is not False:
            raise ValueError(f"Schema {task_code} 必须设置 additionalProperties=false。")
    clinical_fields = ["症状", "舌象", "脉象"]
    t02_clinical = list(tasks["T02"]["properties"]["临床表现信息"].get("properties", {}).keys())
    if t02_clinical != clinical_fields:
        raise ValueError(
            f"Schema 临床表现信息内部字段异常：T02={t02_clinical}；预期={clinical_fields}。"
        )
    t08_branches = tasks["T08"].get("oneOf", [])
    t08_key_sets = [list(branch.get("properties", {}).keys()) for branch in t08_branches]
    if t08_key_sets != [["医家", "出处"], ["医家", "出处", "朝代"]]:
        raise ValueError(
            "Schema T08 必须只允许两种字段结构：医家+出处，或医家+出处+朝代；"
            f"实际={t08_key_sets}。"
        )
    if any(branch.get("additionalProperties") is not False for branch in t08_branches):
        raise ValueError("Schema T08 的两个分支均必须设置 additionalProperties=false。")
    expected_required = {
        "T02": ["临床表现信息"],
        "T03": ["疾病"],
    }
    for task_code, expected_fields in expected_required.items():
        if tasks[task_code].get("required") != expected_fields:
            raise ValueError(f"Schema {task_code} 的 required 与冻结契约不一致。")
    if tasks["T02"]["properties"]["临床表现信息"].get("additionalProperties") is not False:
        raise ValueError("T02 的临床表现信息必须设置 additionalProperties=false。")
    if tasks["T02"]["properties"]["临床表现信息"].get("required") != clinical_fields:
        raise ValueError("Schema T02 的临床表现信息 required 不正确。")
    return tasks
FORBIDDEN_MARKDOWN_MARKERS = ("**", "*", "#", "`", "•")
def leaf_string_errors(value: Any, prefix: str = "") -> List[str]:
    """校验叶子字段类型、非空性，并禁止输出 Markdown 装饰符号。"""
    errors: List[str] = []
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = f"{prefix}.{key}" if prefix else str(key)
            errors.extend(leaf_string_errors(child, child_path))
    elif isinstance(value, list):
        errors.append(f"{prefix}: 不允许数组类型。")
    elif not isinstance(value, str):
        errors.append(f"{prefix}: 叶子字段必须是字符串，实际为 {type(value).__name__}。")
    elif not value.strip():
        errors.append(f"{prefix}: 叶子字符串不能为空。")
    else:
        found = [marker for marker in FORBIDDEN_MARKDOWN_MARKERS if marker in value]
        if found:
            errors.append(
                f"{prefix}: 字段值含禁止的 Markdown 装饰符号 {found}；请删除装饰符号，仅保留正常文本。"
            )
    return errors
def expected_order(task_code: str, keys: Sequence[str], schema_tasks: Dict[str, Any]) -> List[str]:
    task_schema = schema_tasks[task_code]
    if task_code == "T08":
        for branch in task_schema.get("oneOf", []):
            order = branch.get("x-field-order", [])
            if list(keys) == order:
                return order
        return []
    return task_schema.get("x-field-order", [])
def validate_prediction(
    task_code: str,
    prediction: Any,
    input_text: str,
    schema_tasks: Dict[str, Any],
) -> Tuple[List[str], Any, bool]:
    """对正式 Schema 作运行时严格校验，并保持冻结字段顺序。"""
    errors: List[str] = []
    if not isinstance(prediction, dict):
        return ["顶层必须是 JSON object。"], None, False
    original_keys = list(prediction.keys())
    normalized: Dict[str, Any]
    field_order_ok = True
    if task_code == "T02":
        required = ["临床表现信息"]
        if original_keys != required:
            errors.append(f"顶层字段及顺序必须恰好为 {required}；实际为 {original_keys}。")
        clinical = prediction.get("临床表现信息")
        if not isinstance(clinical, dict):
            errors.append("临床表现信息必须是 JSON object。")
            normalized = {"临床表现信息": clinical}
        else:
            inner = ["症状", "舌象", "脉象"]
            if set(clinical.keys()) != set(inner):
                errors.append(
                    f"临床表现信息内部字段必须恰好为 {inner}；实际为 {list(clinical.keys())}。"
                )
            if list(clinical.keys()) != inner:
                field_order_ok = False
                errors.append(f"临床表现信息内部字段顺序必须为 {inner}。")
            normalized = {"临床表现信息": {key: clinical[key] for key in inner if key in clinical}}
    elif task_code == "T03":
        required = ["疾病"]
        if original_keys != required:
            errors.append(f"顶层字段及顺序必须恰好为 {required}；实际为 {original_keys}。")
        disease = prediction.get("疾病")
        if isinstance(disease, str):
            if "，" in disease:
                errors.append("多个疾病名称必须使用英文半角逗号 ','，不能使用中文逗号 '，'。")
            if re.search(r"\s,|,\s", disease):
                errors.append("疾病名称之间的英文逗号前后不得有空格。")
        normalized = {"疾病": disease}
    else:  # T08：严格只允许两种键集合，朝代为条件字段。
        allowed_orders = [["医家", "出处"], ["医家", "出处", "朝代"]]
        if original_keys not in allowed_orders:
            errors.append(
                f"T08 字段集合及顺序必须恰好为 {allowed_orders[0]} 或 {allowed_orders[1]}；实际为 {original_keys}。"
            )
        if "朝代" in prediction:
            dynasty = prediction.get("朝代")
            if not isinstance(dynasty, str) or not dynasty.strip():
                errors.append("朝代字段存在时必须为非空字符串。")
        # 当前阶段只校验格式，不评价朝代内容是否正确。
        required_order = allowed_orders[1] if "朝代" in prediction else allowed_orders[0]
        if original_keys != required_order:
            field_order_ok = False
            errors.append(f"T08 字段顺序应为 {required_order}。")
        normalized = {key: prediction[key] for key in required_order if key in prediction}
    errors.extend(leaf_string_errors(normalized))
    return errors, normalized, field_order_ok
def task_format_guidance(task_code: str) -> str:
    templates = {
        "T02": '{"临床表现信息":{"症状":"字符串或未记录","舌象":"字符串或未记录","脉象":"字符串或未记录"}}',
        "T03": '{"疾病":"单个字符串；多个疾病名称以英文逗号分隔且不加空格；无依据时为未记录"}',
        "T08": '无明确朝代依据时：{"医家":"字符串或未记录","出处":"字符串或未记录"}；仅当当前输入明确且可靠地提供朝代时：{"医家":"字符串或未记录","出处":"字符串或未记录","朝代":"输入中明确记载的朝代"}',
    }
    return (
        "\n\n【本任务冻结输出格式要求】\n"
        "只输出一个 JSON object，不得输出 Markdown 代码围栏、解释文字或其他内容。\n"
        "禁止在输出及任何字段值中使用 Markdown 装饰符号，例如星号（*、**）、井号（#）、反引号（`）或项目符号（•）；JSON 语法必需的括号、双引号、冒号和逗号除外。\n"
        "字段名称、字段层级、字段集合和字段顺序必须与模板一致；所有叶子字段都是非空字符串。\n"
        "输入中未记载或无法可靠确认的普通必需字段填写“未记录”，禁止使用 null、空字符串或数组。\n"
        "以下模板中的说明文字仅用于说明类型，不是要原样输出的答案值；请替换为从当前输入提取的信息。\n"
        f"本任务模板：{templates[task_code]}\n"
        + ("T03 的多个疾病名称必须用英文半角逗号分隔，逗号前后不加空格。\n" if task_code == "T03" else "")
        + (
            "T08 的朝代只能依据当前任务输入中明确且可靠的信息输出；不得仅凭医家姓名、出处或模型常识猜测。朝代无明确依据时必须省略该字段。\n"
            if task_code == "T08"
            else ""
        )
    )
def clean_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    return str(value).strip()
def json_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    return json_dump(value, pretty=True)
def build_user_prompt(row: Dict[str, Any]) -> str:
    # 只使用原始 instruction + 原始 input + 冻结的格式要求；不使用 GT。
    return f"{row['instruction'].strip()}\n\n{json_text(row['input'])}{task_format_guidance(row['task_code'])}".strip()
def get_status_code(exc: Exception) -> Optional[int]:
    value = getattr(exc, "status_code", None)
    return value if isinstance(value, int) else None
class EmptyContentDiagnosticError(RuntimeError):
    """API 返回了响应对象但最终 content 为空；用于单次诊断，避免盲目重复请求。"""
def is_retryable(exc: Exception) -> bool:
    """诊断版中，空 content 只记录一次元数据，不对同一响应盲目重试。"""
    if isinstance(exc, EmptyContentDiagnosticError):
        return False
    status = get_status_code(exc)
    if status in {408, 409, 429, 500, 502, 503, 504} or (status is not None and status >= 500):
        return True
    message = str(exc).lower()
    if "message.content" in message and any(
        marker in message for marker in ("empty", "为空", "不是字符串")
    ):
        return True
    return any(
        term in message
        for term in (
            "timeout", "timed out", "connection error", "connection reset",
            "temporarily unavailable", "rate limit", "upstream_error", "gateway",
            "502", "503", "504", "no choices",
        )
    )
def retry_delay(exc: Exception, attempt: int) -> float:
    status = get_status_code(exc)
    multiplier = 1.5 if status == 429 else 1.0
    delay = min(RETRY_BASE_SECONDS * multiplier * (2 ** (attempt - 1)), RETRY_MAX_SECONDS)
    return round(delay + random.uniform(0, RETRY_JITTER_SECONDS), 2)
def api_request(
    client: OpenAI,
    model_id: str,
    messages: List[Dict[str, str]],
    counter: Dict[str, int],
) -> Dict[str, Any]:
    """API 请求层：保留生成参数及默认思考模式；空 content 时记录诊断元数据且不盲目重复请求。"""
    last_exc: Optional[Exception] = None
    for attempt in range(1, MAX_RETRIES + 2):
        counter["api_requests"] += 1
        try:
            # 固定生成参数保持不变；reasoning/thinking 参数不显式传入，采用模型默认思考模式。
            response = client.chat.completions.create(
                model=model_id,
                messages=messages,
                temperature=TEMPERATURE,
                top_p=TOP_P,
                max_tokens=MAX_TOKENS,
            )
            choices = getattr(response, "choices", None)
            if not choices:
                raise RuntimeError("API 返回中没有 choices。")
            message = choices[0].message
            content = getattr(message, "content", None)
            usage = getattr(response, "usage", None)
            finish_reason = getattr(choices[0], "finish_reason", None)
            reasoning_content = getattr(message, "reasoning_content", None)
            if not isinstance(content, str) or not content.strip():
                diagnostic = {
                    "response_id": getattr(response, "id", None),
                    "finish_reason": finish_reason,
                    "prompt_tokens": getattr(usage, "prompt_tokens", None) if usage is not None else None,
                    "completion_tokens": getattr(usage, "completion_tokens", None) if usage is not None else None,
                    "total_tokens": getattr(usage, "total_tokens", None) if usage is not None else None,
                    "reasoning_content_present": isinstance(reasoning_content, str) and bool(reasoning_content.strip()),
                    "reasoning_content_chars": len(reasoning_content) if isinstance(reasoning_content, str) else None,
                    "content_type": type(content).__name__,
                    "content_empty": not (isinstance(content, str) and bool(content.strip())),
                }
                diagnostic_text = json_dump(diagnostic)
                LOGGER.error("API 空 content 诊断信息（不记录思考文本本身）：%s", diagnostic_text)
                raise EmptyContentDiagnosticError(
                    "API 返回成功，但 message.content 为空或不是字符串；诊断元数据=" + diagnostic_text
                )
            return {
                "content": content,
                "response_id": getattr(response, "id", None),
                "finish_reason": finish_reason,
                "usage": {
                    "prompt_tokens": getattr(usage, "prompt_tokens", None) if usage is not None else None,
                    "completion_tokens": getattr(usage, "completion_tokens", None) if usage is not None else None,
                    "total_tokens": getattr(usage, "total_tokens", None) if usage is not None else None,
                },
                "request_attempt": attempt,
            }
        except Exception as exc:
            last_exc = exc
            retryable = is_retryable(exc)
            LOGGER.warning(
                "API 请求异常 | model=%s | attempt=%d/%d | retryable=%s | status=%s | %s",
                model_id, attempt, MAX_RETRIES + 1, retryable, get_status_code(exc), exc,
            )
            if not retryable or attempt >= MAX_RETRIES + 1:
                break
            delay = retry_delay(exc, attempt)
            LOGGER.info("瞬时错误重试等待 %.2f 秒。", delay)
            time.sleep(delay)
    raise RuntimeError(
        f"API 请求在重试后仍失败：{type(last_exc).__name__ if last_exc else 'UnknownError'}: {last_exc}"
    ) from last_exc
def parse_json_object(content: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as exc:
        return None, f"响应不是严格 JSON：{exc.msg}（第 {exc.lineno} 行，第 {exc.colno} 列）。"
    if not isinstance(parsed, dict):
        return None, "JSON 顶层不是 object。"
    return parsed, None
def create_client(api_key: str) -> OpenAI:
    return OpenAI(api_key=api_key, base_url=BASE_URL, timeout=REQUEST_TIMEOUT, max_retries=0)
def make_task_result(row: Dict[str, Any], model_id: str, case_id: str) -> Dict[str, Any]:
    return {
        "stage": "001_05_三任务四模型正式推理",
        "case_id": case_id,
        "sample_order": row["sample_order"],
        "task_code": row["task_code"],
        "task_type": row["task_type"],
        "model": model_id,
        "model_display_name": SUPPORTED_MODELS[model_id],
        "status": "failed",
        "format_valid": False,
        "validation_errors": [],
        "api_request_count": 0,
        "format_repair_used": False,
        "initial_raw_response": None,
        "repair_raw_response": None,
        "initial_response_metadata": None,
        "repair_response_metadata": None,
        "prediction": None,
        "prediction_json": None,
        "response_id": None,
        "finish_reason": None,
        "usage": {},
        "elapsed_seconds": None,
        "started_at": now_iso(),
        "finished_at": None,
        "error": None,
    }
def run_one_task(
    client: OpenAI,
    model_id: str,
    row: Dict[str, Any],
    case_id: str,
    schema_tasks: Dict[str, Any],
) -> Dict[str, Any]:
    result = make_task_result(row, model_id, case_id)
    task_code = row["task_code"]
    input_text = json_text(row["input"])
    user_prompt = build_user_prompt(row)
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]
    counter = {"api_requests": 0}
    start = time.perf_counter()
    raw_initial = None
    raw_repair = None
    last_metadata: Dict[str, Any] = {}
    try:
        response = api_request(client, model_id, messages, counter)
        raw_initial = response["content"]
        last_metadata = response
        result["initial_response_metadata"] = {
            "response_id": response.get("response_id"),
            "finish_reason": response.get("finish_reason"),
            "usage": response.get("usage", {}),
            "request_attempt": response.get("request_attempt"),
        }
        parsed, parse_error = parse_json_object(raw_initial)
        errors: List[str] = [parse_error] if parse_error else []
        if parsed is not None and not errors:
            errors, normalized, _ = validate_prediction(task_code, parsed, input_text, schema_tasks)
        else:
            normalized = None
        if errors:
            result["format_repair_used"] = True
            repair_instruction = (
                "上一次响应未通过严格格式校验。请根据下面的校验错误修复输出。"
                "保留原有医学事实，不要新增无依据内容；不要输出解释、Markdown 装饰符号或代码围栏，只输出一个符合指定模板的 JSON object。\n"
                f"校验错误：{json_dump(errors)}\n"
                f"上一次原始响应：\n{raw_initial}"
            )
            repair_messages = messages + [
                {"role": "assistant", "content": raw_initial},
                {"role": "user", "content": repair_instruction},
            ]
            try:
                repair_response = api_request(client, model_id, repair_messages, counter)
                raw_repair = repair_response["content"]
                last_metadata = repair_response
                result["repair_response_metadata"] = {
                    "response_id": repair_response.get("response_id"),
                    "finish_reason": repair_response.get("finish_reason"),
                    "usage": repair_response.get("usage", {}),
                    "request_attempt": repair_response.get("request_attempt"),
                }
                parsed_repair, parse_error_repair = parse_json_object(raw_repair)
                repair_errors: List[str] = [parse_error_repair] if parse_error_repair else []
                if parsed_repair is not None and not repair_errors:
                    repair_errors, normalized, _ = validate_prediction(
                        task_code, parsed_repair, input_text, schema_tasks
                    )
                else:
                    normalized = None
                if repair_errors:
                    errors = [f"首次响应：{error}" for error in errors] + [
                        f"格式修复后：{error}" for error in repair_errors
                    ]
                    normalized = None
                else:
                    errors = []
                    result["status"] = "pass_after_format_repair"
            except Exception as repair_exc:
                errors = [f"首次响应格式不合格：{error}" for error in errors]
                errors.append(f"格式修复 API 调用失败：{type(repair_exc).__name__}: {repair_exc}")
                normalized = None
        else:
            result["status"] = "pass"
        result["format_valid"] = not errors
        result["validation_errors"] = errors
        result["initial_raw_response"] = raw_initial
        result["repair_raw_response"] = raw_repair
        result["prediction"] = normalized if not errors else None
        result["prediction_json"] = json_dump(normalized) if not errors else None
        result["response_id"] = last_metadata.get("response_id")
        result["finish_reason"] = last_metadata.get("finish_reason")
        result["usage"] = last_metadata.get("usage", {})
        result["api_request_count"] = counter["api_requests"]
    except Exception as exc:
        result["status"] = "api_failed"
        result["error"] = f"{type(exc).__name__}: {exc}"
        result["initial_raw_response"] = raw_initial
        result["repair_raw_response"] = raw_repair
        result["validation_errors"] = result["validation_errors"] + [result["error"]]
        result["api_request_count"] = counter["api_requests"]
    finally:
        result["elapsed_seconds"] = round(time.perf_counter() - start, 3)
        result["finished_at"] = now_iso()
    return result
def prepare_three_task_inputs() -> Tuple[List[Dict[str, Any]], Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    """读取 API-safe 输入，筛出当前三任务，并生成新的三任务输入和 Schema 文件。"""
    missing = [str(path) for path in (SOURCE_INPUT_FILE, SOURCE_SCHEMA_FILE) if not path.is_file()]
    if missing:
        raise FileNotFoundError(
            "服务器上缺少 001_02 冻结文件。请复制原始 API-safe 输入与 Schema；"
            "不要复制或放入 Ground Truth 文件。\n" + "\n".join(missing)
        )
    source_rows = read_jsonl(SOURCE_INPUT_FILE)
    source_counts = Counter(str(row.get("task_code", "")).strip() for row in source_rows)
    rows = [row for row in source_rows if str(row.get("task_code", "")).strip() in TASK_ORDER]
    excluded_rows = [row for row in source_rows if str(row.get("task_code", "")).strip() not in TASK_ORDER]

    if len(source_rows) not in {TARGET_RECORD_COUNT, EXPECTED_CASES * 4}:
        raise ValueError(
            f"源 API-safe 输入记录数应为 {TARGET_RECORD_COUNT}（三任务）或 "
            f"{EXPECTED_CASES * 4}（旧四任务源文件），实际 {len(source_rows)}。"
        )
    if len(rows) != TARGET_RECORD_COUNT:
        raise ValueError(
            f"筛选后应有 {TARGET_RECORD_COUNT} 条三任务记录，实际 {len(rows)}；"
            f"源任务计数={dict(source_counts)}。"
        )
    if len(source_rows) == EXPECTED_CASES * 4 and len(excluded_rows) != EXPECTED_CASES:
        raise ValueError(
            f"旧版源输入中目标任务之外的记录应为 {EXPECTED_CASES} 条，实际 {len(excluded_rows)}；"
            f"源任务计数={dict(source_counts)}。"
        )
    summary = validate_api_safe_rows(rows)
    order_to_id: Dict[int, str] = {}
    for row in rows:
        sample_order = row["sample_order"]
        case_id = row["id"]
        if sample_order in order_to_id and order_to_id[sample_order] != case_id:
            raise ValueError(f"sample_order={sample_order} 对应多个病例 ID。")
        order_to_id[sample_order] = case_id
    if sorted(order_to_id) != list(range(1, EXPECTED_CASES + 1)):
        raise ValueError(
            f"sample_order 应连续为 1..{EXPECTED_CASES}，实际为 {sorted(order_to_id)}。"
        )
    task_rank = {code: idx for idx, code in enumerate(TASK_ORDER)}
    rows = sorted(rows, key=lambda row: (row["sample_order"], task_rank[row["task_code"]]))

    with SOURCE_SCHEMA_FILE.open("r", encoding="utf-8-sig") as handle:
        source_schema_doc = json.load(handle)
    if not isinstance(source_schema_doc.get("tasks"), dict):
        raise ValueError("源 Schema 文件缺少 tasks 对象。")
    filtered_schema_doc = dict(source_schema_doc)
    filtered_schema_doc["tasks"] = {
        code: source_schema_doc["tasks"][code]
        for code in TASK_ORDER
        if code in source_schema_doc["tasks"]
    }
    if isinstance(filtered_schema_doc.get("task_order"), list):
        filtered_schema_doc["task_order"] = [
            code for code in filtered_schema_doc["task_order"] if code in TASK_ORDER
        ]
    schema_tasks = validate_schema_contract(filtered_schema_doc)

    # 将本次真正使用的输入与 Schema 固化到新目录，便于溯源和复现实验。
    write_jsonl(EFFECTIVE_INPUT_FILE, rows)
    write_json(EFFECTIVE_SCHEMA_FILE, filtered_schema_doc)

    summary.update(
        {
            "source_input_path": str(SOURCE_INPUT_FILE),
            "source_record_count": len(source_rows),
            "source_task_counts": dict(source_counts),
            "excluded_non_target_record_count": len(excluded_rows),
            "effective_input_path": str(EFFECTIVE_INPUT_FILE),
            "effective_schema_path": str(EFFECTIVE_SCHEMA_FILE),
            "excluded_records_sent_to_api": 0,
        }
    )
    return rows, filtered_schema_doc, schema_tasks, summary
def output_paths(model_id: str) -> Dict[str, Path]:
    safe_model = sanitize_model_filename(model_id)
    return {
        "raw": OUTPUT_DIR / f"001_05_{safe_model}_原始推理结果.jsonl",
        "normalized": OUTPUT_DIR / f"001_05_{safe_model}_规范化结果.jsonl",
        "report": OUTPUT_DIR / f"001_05_{safe_model}_正式推理汇总.json",
        "config": OUTPUT_DIR / f"001_05_{safe_model}_实验配置.json",
    }
def archive_existing_outputs(model_id: str, force: bool) -> None:
    paths = output_paths(model_id)
    existing = [path for path in paths.values() if path.exists()]
    if existing and not force:
        # 默认断点续跑，不覆盖；raw 结果存在时由后续逻辑读取并续跑。
        # normalized/report/config 可安全重建，但原始 JSONL 不可直接清空。
        non_raw = [path for path in existing if path != paths["raw"]]
        if non_raw:
            backup_tag = datetime.now().strftime("%Y%m%d_%H%M%S")
            for path in non_raw:
                backup = path.with_name(f"{path.stem}_旧汇总_{backup_tag}{path.suffix}")
                shutil.move(str(path), str(backup))
    elif existing and force:
        backup_tag = datetime.now().strftime("%Y%m%d_%H%M%S")
        for path in existing:
            backup = path.with_name(f"{path.stem}_旧结果_{backup_tag}{path.suffix}")
            shutil.move(str(path), str(backup))
def read_latest_results(
    path: Path,
    model_id: str,
    expected_keys: set,
) -> Dict[Tuple[str, str], Dict[str, Any]]:
    """读取 JSONL；同一病例-任务的最新记录作为断点续跑状态。"""
    latest: Dict[Tuple[str, str], Dict[str, Any]] = {}
    if not path.exists():
        return latest
    with path.open("r", encoding="utf-8-sig") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"已有原始 JSONL 第 {line_number} 行损坏；为防止跳过结果，请先备份并人工检查：{exc}"
                ) from exc
            if not isinstance(item, dict):
                raise ValueError(f"已有原始 JSONL 第 {line_number} 行不是 JSON object。")
            if item.get("model") != model_id:
                raise ValueError(
                    f"已有结果模型不匹配：第 {line_number} 行 model={item.get('model')!r}，当前={model_id!r}。"
                )
            key = (str(item.get("case_id", "")), str(item.get("task_code", "")))
            if key not in expected_keys:
                raise ValueError(
                    f"已有原始结果包含不属于当前三任务冻结输入的病例-任务组合：{key}。"
                    "如确定是旧实验文件，请先备份后使用 --force。"
                )
            latest[key] = item
    return latest
def normalized_row(result: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "sample_order": result.get("sample_order"),
        "id": result.get("case_id"),
        "task_code": result.get("task_code"),
        "task_type": result.get("task_type"),
        "model": result.get("model"),
        "status": result.get("status"),
        "format_valid": result.get("format_valid"),
        "prediction": result.get("prediction"),
        "prediction_json": result.get("prediction_json"),
        "validation_errors": result.get("validation_errors", []),
    }
def rewrite_normalized_file(
    path: Path,
    rows: Sequence[Dict[str, Any]],
    latest: Dict[Tuple[str, str], Dict[str, Any]],
) -> None:
    """按冻结输入顺序写出规范化记录，临时文件成功后原子替换。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(path.suffix + ".tmp")
    with temp_path.open("w", encoding="utf-8") as handle:
        for row in rows:
            item = latest.get((row["id"], row["task_code"]))
            if item is None:
                continue
            handle.write(json.dumps(normalized_row(item), ensure_ascii=False) + "\n")
        handle.flush()
        try:
            os.fsync(handle.fileno())
        except OSError:
            pass
    temp_path.replace(path)
def summarize_model_run(
    model_id: str,
    rows: Sequence[Dict[str, Any]],
    latest: Dict[Tuple[str, str], Dict[str, Any]],
    paths: Dict[str, Path],
    log_path: Path,
    run_started_at: str,
    run_request_count: int,
    skipped_count: int,
) -> Dict[str, Any]:
    ordered_results = [
        latest[(row["id"], row["task_code"])]
        for row in rows
        if (row["id"], row["task_code"]) in latest
    ]
    valid_results = [
        item for item in ordered_results
        if item.get("format_valid") is True and item.get("status") in {"pass", "pass_after_format_repair"}
    ]
    pass_count = len(valid_results)
    fail_count = len(ordered_results) - pass_count
    task_summary = {}
    for task_code in TASK_ORDER:
        task_items = [item for item in ordered_results if item.get("task_code") == task_code]
        task_summary[task_code] = {
            "task_type": TASK_NAMES[task_code],
            "target_count": EXPECTED_CASES,
            "recorded_count": len(task_items),
            "format_pass_count": sum(
                1 for item in task_items
                if item.get("format_valid") is True
                and item.get("status") in {"pass", "pass_after_format_repair"}
            ),
            "format_fail_count": sum(
                1 for item in task_items
                if not (
                    item.get("format_valid") is True
                    and item.get("status") in {"pass", "pass_after_format_repair"}
                )
            ),
        }
    return {
        "stage": "001_05_三任务四模型正式推理",
        "created_at": now_iso(),
        "run_started_at": run_started_at,
        "model": model_id,
        "model_display_name": SUPPORTED_MODELS[model_id],
        "base_url": BASE_URL,
        "source_input_path": str(SOURCE_INPUT_FILE),
        "input_path": str(EFFECTIVE_INPUT_FILE),
        "source_schema_path": str(SOURCE_SCHEMA_FILE),
        "schema_path": str(EFFECTIVE_SCHEMA_FILE),
        "target_unique_cases": EXPECTED_CASES,
        "task_order": TASK_ORDER,
        "task_target_count_each": EXPECTED_CASES,
        "target_record_count": TARGET_RECORD_COUNT,
        "latest_recorded_count": len(ordered_results),
        "format_pass_count": pass_count,
        "format_fail_count": fail_count,
        "pending_count": TARGET_RECORD_COUNT - len(ordered_results),
        "skipped_existing_valid_count_this_run": skipped_count,
        "new_api_request_attempt_count_this_run": run_request_count,
        "latest_records_recorded_request_attempt_count_sum": sum(
            int(item.get("api_request_count", 0)) for item in ordered_results
        ),
        "ground_truth_loaded": False,
        "evaluation_scope": "本阶段只评价输出格式合规性，不根据 Ground Truth 判定医学内容对错。",
        "generation_configuration": {
            "policy": "固定使用 temperature=0、top_p=1、max_tokens=2048；思考模式不显式指定，使用各模型/API默认值。",
            "temperature": TEMPERATURE,
            "top_p": TOP_P,
            "max_tokens": MAX_TOKENS,
            "explicit_reasoning_or_thinking_parameters": False,
        },
        "task_summary": task_summary,
        "parameters": {
            "temperature": TEMPERATURE,
            "top_p": TOP_P,
            "max_tokens": MAX_TOKENS,
            "request_timeout_seconds": REQUEST_TIMEOUT,
            "max_retries_per_api_request": MAX_RETRIES,
            "format_repair_max_requests_per_task": 1,
            "request_interval_seconds": REQUEST_INTERVAL_SECONDS,
        },
        "output_files": {
            "effective_input_jsonl": str(EFFECTIVE_INPUT_FILE),
            "effective_schema_json": str(EFFECTIVE_SCHEMA_FILE),
            "raw_results_jsonl": str(paths["raw"]),
            "normalized_results_jsonl": str(paths["normalized"]),
            "summary_report_json": str(paths["report"]),
            "experiment_config_json": str(paths["config"]),
            "run_log": str(log_path),
        },
        "decision": (
            f"该模型 {TARGET_RECORD_COUNT}/{TARGET_RECORD_COUNT} 条均通过格式校验；可纳入后续离线评价。"
            if len(ordered_results) == TARGET_RECORD_COUNT and pass_count == TARGET_RECORD_COUNT
            else "仍有未完成或格式未通过记录；请检查汇总与原始响应，修复脚本/提示规则后使用断点续跑，不要手工改写模型答案。"
        ),
    }
def main() -> None:
    parser = argparse.ArgumentParser(
        description=f"001_05：四模型正式推理，每次运行一个模型，{TARGET_RECORD_COUNT}条目标记录。"
    )
    parser.add_argument(
        "--model", required=True, choices=sorted(SUPPORTED_MODELS),
        help="当前进程只运行一个模型；四个模型分别运行。",
    )
    parser.add_argument(
        "--preflight-only", action="store_true",
        help="只预检查输入/Schema/已有结果，不调用 API。",
    )
    parser.add_argument(
        "--run-api", action="store_true",
        help="明确授权后正式调用 API，目标为当前模型165条记录。",
    )
    parser.add_argument("--api-key", default="", help="可选；也可设置 AMAX_API_KEY 环境变量。")
    parser.add_argument(
        "--force", action="store_true",
        help="把当前模型已有结果按时间戳备份后，从头重跑。",
    )
    args = parser.parse_args()
    if args.preflight_only == args.run_api:
        parser.error("请且仅选择一种模式：--preflight-only（不调用API）或 --run-api（真实调用API）。")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    log_path = setup_logger(preflight_only=args.preflight_only)
    LOGGER.info("=" * 76)
    LOGGER.info("001_05 三任务四模型正式推理启动。")
    LOGGER.info("代码文件：%s", CODE_FILE)
    LOGGER.info("源 API-safe 输入：%s", SOURCE_INPUT_FILE)
    LOGGER.info("源正式 Schema：%s", SOURCE_SCHEMA_FILE)
    LOGGER.info("输出目录：%s", OUTPUT_DIR)
    LOGGER.info("模型：%s (%s)", SUPPORTED_MODELS[args.model], args.model)
    LOGGER.info("API入口：%s", BASE_URL)
    LOGGER.info("System Prompt：使用用户冻结版本")
    LOGGER.info("固定生成参数：temperature=%s | top_p=%s | max_tokens=%s", TEMPERATURE, TOP_P, MAX_TOKENS)
    LOGGER.info("思考模式：不显式传入模型专属参数，使用各模型/API默认设置。")
    LOGGER.info("诊断模式：若 API 响应 content 为空，将记录 finish_reason、token 用量及 reasoning_content 是否存在；该空响应只请求一次，不自动重复消耗。")
    LOGGER.info("固定任务：T02/T03/T08；55病例×3任务=%d条/模型。", TARGET_RECORD_COUNT)
    LOGGER.info("Ground Truth 文件不会被打开或读取；本阶段只校验格式，不评价医学内容。")
    try:
        rows, schema_doc, schema_tasks, summary = prepare_three_task_inputs()
        LOGGER.info(
            "三任务输入检查 PASS：源输入%d条，筛选后%d条，排除非目标任务%d条；病例数=%d；任务计数=%s",
            summary["source_record_count"], summary["record_count"],
            summary["excluded_non_target_record_count"], summary["unique_case_count"],
            summary["task_counts"],
        )
        LOGGER.info("生成的三任务 API-safe 输入：%s", EFFECTIVE_INPUT_FILE)
        LOGGER.info("生成的三任务正式 Schema：%s", EFFECTIVE_SCHEMA_FILE)
        LOGGER.info("Schema 契约检查 PASS：T02/T03/T08字段结构、字段顺序及类型规则已核验。")
        LOGGER.info(
            "首条记录：sample_order=%s | id=%s | task=%s；末条记录：sample_order=%s | id=%s | task=%s",
            rows[0]["sample_order"], rows[0]["id"], rows[0]["task_code"],
            rows[-1]["sample_order"], rows[-1]["id"], rows[-1]["task_code"],
        )
        paths = output_paths(args.model)
        expected_keys = {(row["id"], row["task_code"]) for row in rows}
        latest = (
            read_latest_results(paths["raw"], args.model, expected_keys)
            if paths["raw"].exists() and not args.force
            else {}
        )
        latest_valid_count = sum(
            1 for item in latest.values()
            if item.get("format_valid") is True
            and item.get("status") in {"pass", "pass_after_format_repair"}
        )
        LOGGER.info("当前模型已有记录：%d条；其中已通过格式校验：%d条。", len(latest), latest_valid_count)
        if args.preflight_only:
            report = {
                "stage": "001_05_三任务四模型正式推理",
                "mode": "preflight_only",
                "api_called": False,
                "created_at": now_iso(),
                "model": args.model,
                "api_safe_validation": summary,
                "schema_path": str(EFFECTIVE_SCHEMA_FILE),
                "target_count_for_model": TARGET_RECORD_COUNT,
                "existing_raw_result_count": len(latest),
                "existing_valid_count": latest_valid_count,
                "ground_truth_loaded": False,
                "generation_configuration": {
                    "policy": "固定使用 temperature=0、top_p=1、max_tokens=2048；思考模式不显式指定，使用各模型/API默认值。",
                    "temperature": TEMPERATURE,
                    "top_p": TOP_P,
                    "max_tokens": MAX_TOKENS,
                    "explicit_reasoning_or_thinking_parameters": False,
                },
                "next_step": f"预检查通过后，使用 --model {args.model} --run-api 运行此模型正式推理。",
            }
            report_path = OUTPUT_DIR / f"001_05_{sanitize_model_filename(args.model)}_服务器预检查报告.json"
            write_json(report_path, report)
            LOGGER.info("服务器预检查报告：%s", report_path)
            LOGGER.info("预检查完成：未调用 API。")
            return
        api_key = (args.api_key or os.getenv("AMAX_API_KEY", "")).strip()
        if not api_key:
            raise RuntimeError(
                "未提供 Amax API Key。请设置 AMAX_API_KEY 环境变量，或使用 --api-key 传入；"
                "不要把真实密钥写入脚本。"
            )
        archive_existing_outputs(args.model, args.force)
        latest = (
            {}
            if args.force
            else (read_latest_results(paths["raw"], args.model, expected_keys) if paths["raw"].exists() else {})
        )
        client = create_client(api_key)
        run_started_at = now_iso()
        run_request_count = 0
        skipped_count = 0
        run_target_count = sum(
            1 for row in rows
            if not (
                latest.get((row["id"], row["task_code"]), {}).get("format_valid") is True
                and latest.get((row["id"], row["task_code"]), {}).get("status")
                in {"pass", "pass_after_format_repair"}
            )
        )
        LOGGER.info(
            "本次目标：最多处理%d条；已通过格式校验的历史结果自动跳过；默认断点续跑，不覆盖原始 JSONL。",
            run_target_count,
        )
        for index, row in enumerate(rows, start=1):
            key = (row["id"], row["task_code"])
            old = latest.get(key)
            if (
                old
                and old.get("format_valid") is True
                and old.get("status") in {"pass", "pass_after_format_repair"}
                and not args.force
            ):
                skipped_count += 1
                if skipped_count % 20 == 0 or skipped_count == 1:
                    LOGGER.info(
                        "跳过已有有效结果 %d | %d/%d | task=%s | id=%s",
                        skipped_count, index, TARGET_RECORD_COUNT, row["task_code"], row["id"],
                    )
                continue
            LOGGER.info(
                "任务开始 [%d/%d] | sample_order=%d | task=%s | id=%s",
                index, TARGET_RECORD_COUNT, row["sample_order"], row["task_code"], row["id"],
            )
            result = run_one_task(client, args.model, row, row["id"], schema_tasks)
            # 计入本次所有网络请求尝试（含异常重试、格式修复请求及其内部重试）。
            run_request_count += int(result.get("api_request_count", 0))
            append_jsonl(paths["raw"], result)
            latest[key] = result
            rewrite_normalized_file(paths["normalized"], rows, latest)
            if (
                result.get("format_valid") is True
                and result.get("status") in {"pass", "pass_after_format_repair"}
            ):
                LOGGER.info(
                    "任务结束 [%d/%d] PASS | task=%s | id=%s | status=%s | 请求尝试=%d | %.3fs",
                    index, TARGET_RECORD_COUNT, row["task_code"], row["id"], result["status"],
                    result.get("api_request_count", 0), result.get("elapsed_seconds") or 0,
                )
            else:
                LOGGER.error(
                    "任务结束 [%d/%d] FAIL | task=%s | id=%s | status=%s | 请求尝试=%d | 错误=%s",
                    index, TARGET_RECORD_COUNT, row["task_code"], row["id"], result.get("status"),
                    result.get("api_request_count", 0), result.get("validation_errors") or result.get("error"),
                )
            if REQUEST_INTERVAL_SECONDS > 0:
                time.sleep(REQUEST_INTERVAL_SECONDS)
        # 结尾按冻结输入顺序规范化写出，包含已失败记录，便于追踪，不修改医学内容。
        rewrite_normalized_file(paths["normalized"], rows, latest)
        report = summarize_model_run(
            args.model, rows, latest, paths, log_path, run_started_at, run_request_count, skipped_count
        )
        write_json(paths["report"], report)
        write_json(
            paths["config"],
            {
                "stage": "001_05_三任务四模型正式推理",
                "created_at": now_iso(),
                "model": args.model,
                "model_display_name": SUPPORTED_MODELS[args.model],
                "base_url": BASE_URL,
                "source_api_input_file": str(SOURCE_INPUT_FILE),
                "effective_api_input_file": str(EFFECTIVE_INPUT_FILE),
                "source_schema_file": str(SOURCE_SCHEMA_FILE),
                "effective_schema_file": str(EFFECTIVE_SCHEMA_FILE),
                "input_protocol": "统一 System Prompt + 001 原始 instruction + 001 原始 input + 当前任务冻结输出格式要求",
                "ground_truth_policy": "本脚本从未读取 Ground Truth 文件；只用于之后的离线评价",
                "format_policy": "只检查 JSON 与冻结输出格式，不把医学内容与 Ground Truth 的差异作为格式错误；字段值不得包含 Markdown 装饰符号（*、#、反引号、项目符号）",
                "case_count": EXPECTED_CASES,
                "tasks": TASK_ORDER,
                "records_per_model": TARGET_RECORD_COUNT,
                "generation_configuration": {
                    "policy": "固定生成参数；不显式覆盖模型思考模式，使用各模型/API默认值。",
                    "temperature": TEMPERATURE,
                    "top_p": TOP_P,
                    "max_tokens": MAX_TOKENS,
                    "temperature_sent": True,
                    "top_p_sent": True,
                    "max_tokens_sent": True,
                    "reasoning_or_thinking_parameters_sent": False,
                },
                "request_timeout_seconds": REQUEST_TIMEOUT,
                "max_retries_per_api_request": MAX_RETRIES,
                "format_repair_max_requests_per_task": 1,
                "request_interval_seconds": REQUEST_INTERVAL_SECONDS,
                "api_key_written_to_config": False,
            },
        )
        LOGGER.info("=" * 76)
        LOGGER.info(
            "001_05 当前模型推理结束 | model=%s | 记录=%d/%d | 格式PASS=%d | 格式FAIL=%d | 待完成=%d",
            args.model, report["latest_recorded_count"], TARGET_RECORD_COUNT,
            report["format_pass_count"], report["format_fail_count"], report["pending_count"],
        )
        LOGGER.info(
            "本次新增 API 请求尝试次数（含网络重试/格式修复）=%d；本次跳过已有有效结果=%d。",
            run_request_count, skipped_count,
        )
        LOGGER.info("原始结果：%s", paths["raw"])
        LOGGER.info("规范化结果：%s", paths["normalized"])
        LOGGER.info("正式推理汇总：%s", paths["report"])
        LOGGER.info("实验配置：%s", paths["config"])
        LOGGER.info("运行日志：%s", log_path)
        LOGGER.info("结论：%s", report["decision"])
        LOGGER.info("=" * 76)
    except Exception as exc:
        LOGGER.exception("001_05 执行失败：%s", exc)
        raise
if __name__ == "__main__":
    main()
