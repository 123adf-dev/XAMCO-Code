"""
用途：
1. 从 008 工作簿的“评价模型评分对齐”读取逐条语义相似度；
2. 按“大语言模型 × 评价 Embedding 模型”重新计算 Mean、Median、Min、Max；
3. 对每个大语言模型，将三个评价模型各自的 Mean / Median / Min / Max 分别取算术平均；
4. 计算第二张表中的 Average semantic similarity score（即三个评价模型均值的算术平均）；
5. 将重新计算结果与原工作簿“LLM条件汇总”及用户提供的两张表格数值进行核验；
6. 输出独立核验工作簿，不覆盖原始 008 文件。

默认输入：
H:\\LAB\\out-data\\out(病因病机填补)\\完全备份\\008_三评价Embedding模型一致性分析\\008_三评价Embedding模型一致性分析结果.xlsx

依赖：pandas、openpyxl、scipy
运行：python 009_三评价模型统计指标核验.py
也可以指定输入文件：
python 009_三评价模型统计指标核验.py --input "完整的008工作簿路径.xlsx"
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime
from typing import Dict, List, Tuple

import pandas as pd
DEFAULT_WORKBOOK_PATH = r"H:\LAB\out-data\out(病因病机填补)\完全备份\008_三评价Embedding模型一致性分析\008_三评价Embedding模型一致性分析结果.xlsx"

ALIGNED_SHEET = "评价模型评分对齐"
SUMMARY_SHEET = "LLM条件汇总"

# 依照用户表格的显示顺序，保留 E5、m3e、text2vec。
EVALUATORS = [
    "multilingual-e5-large",
    "m3e-large",
    "text2vec-large-chinese",
]

# 原始 008 的“LLM条件汇总”表中列的顺序。
SUMMARY_EVALUATORS = [
    "multilingual-e5-large",
    "text2vec-large-chinese",
    "m3e-large",
]

MODEL_DISPLAY = {
    "deepseek-v4-pro": "DeepSeek-V4-Pro",
    "gemini-3.8-flash": "Gemini 3.8 Flash",
    "glm-5.3-flash": "GLM-5.3-Flash",
    "gpt-5.5": "GPT-5.5",
    "qwen3.8-max": "Qwen3.8-Max",
}

EXPECTED_MODELS = list(MODEL_DISPLAY.keys())
EXPECTED_PER_MODEL_N = 187
EXPECTED_RETRIEVER = "Qwen3-Embedding-8B"

# 下列数值是用户消息中两张待核验表格的四位小数抄录值。
# 它们仅用于核验展示表格，不参与统计量的计算。
PUBLISHED_TABLE_VALUES = {
    "deepseek-v4-pro": {
        "multilingual-e5-large": 0.9167,
        "m3e-large": 0.5641,
        "text2vec-large-chinese": 0.5382,
        "Mean": 0.6730,
        "Median": 0.6845,
        "Min": 0.3507,
        "Max": 0.9133,
        "Average semantic similarity score": 0.6730,
    },
    "gemini-3.8-flash": {
        "multilingual-e5-large": 0.9285,
        "m3e-large": 0.5993,
        "text2vec-large-chinese": 0.5309,
        "Mean": 0.6862,
        "Median": 0.7005,
        "Min": 0.3644,
        "Max": 0.9491,
        "Average semantic similarity score": 0.6862,
    },
    "glm-5.3-flash": {
        "multilingual-e5-large": 0.9031,
        "m3e-large": 0.5665,
        "text2vec-large-chinese": 0.5409,
        "Mean": 0.6701,
        "Median": 0.6786,
        "Min": 0.3216,
        "Max": 0.9103,
        "Average semantic similarity score": 0.6701,
    },
    "gpt-5.5": {
        "multilingual-e5-large": 0.9015,
        "m3e-large": 0.5542,
        "text2vec-large-chinese": 0.5389,
        "Mean": 0.6649,
        "Median": 0.6799,
        "Min": 0.3262,
        "Max": 0.8974,
        "Average semantic similarity score": 0.6649,
    },
    "qwen3.8-max": {
        "multilingual-e5-large": 0.9169,
        "m3e-large": 0.5801,
        "text2vec-large-chinese": 0.5469,
        "Mean": 0.6813,
        "Median": 0.6903,
        "Min": 0.3441,
        "Max": 0.9256,
        "Average semantic similarity score": 0.6813,
    },
}

# 对四位小数展示值进行核验时，允许正常四舍五入造成的最大误差。
ROUNDED_VALUE_TOLERANCE = 0.0000501
# 对工作簿内部完整精度的均值进行核验时使用更严格的容差。
FULL_PRECISION_TOLERANCE = 1e-8


def normalize_text_series(series: pd.Series) -> pd.Series:
    return series.astype("string").str.strip()


def standardize_model_name(value: object) -> str:
    return str(value).strip().lower()


def require_columns(df: pd.DataFrame, required: List[str], sheet_name: str) -> None:
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(
            f"工作表“{sheet_name}”缺少必要字段：{missing}\n"
            f"当前字段：{list(df.columns)}"
        )


def read_input(path: str) -> Tuple[pd.DataFrame, pd.DataFrame]:
    if not os.path.isfile(path):
        raise FileNotFoundError(
            f"未找到输入工作簿：{path}\n"
            "请确认文件路径正确；也可以运行时通过 --input 指定实际路径。"
        )

    xls = pd.ExcelFile(path)
    if ALIGNED_SHEET not in xls.sheet_names:
        raise ValueError(
            f"输入工作簿中没有“{ALIGNED_SHEET}”工作表。"
            f"现有工作表：{xls.sheet_names}"
        )
    if SUMMARY_SHEET not in xls.sheet_names:
        raise ValueError(
            f"输入工作簿中没有“{SUMMARY_SHEET}”工作表。"
            f"现有工作表：{xls.sheet_names}"
        )

    aligned = pd.read_excel(path, sheet_name=ALIGNED_SHEET)
    summary = pd.read_excel(path, sheet_name=SUMMARY_SHEET)
    return aligned, summary


def calculate_statistics(aligned: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    required = ["模型", "检索Embedding模型", "目标ID"] + EVALUATORS
    require_columns(aligned, required, ALIGNED_SHEET)

    data = aligned.copy()
    data["模型"] = normalize_text_series(data["模型"]).str.lower()
    data["检索Embedding模型"] = normalize_text_series(data["检索Embedding模型"])

    # 评分列必须可以转换为数值，不能静默丢弃非数值内容。
    for col in EVALUATORS:
        before_nonblank = data[col].notna().sum()
        data[col] = pd.to_numeric(data[col], errors="coerce")
        after_nonblank = data[col].notna().sum()
        if after_nonblank != before_nonblank:
            raise ValueError(
                f"评分列“{col}”存在非数值内容；请先检查原始对齐表，脚本已停止以避免静默漏算。"
            )
        if data[col].isna().any():
            raise ValueError(
                f"评分列“{col}”存在空值，共 {int(data[col].isna().sum())} 条；"
                "请检查对齐表后再计算。"
            )

    if data["模型"].isna().any() or data["检索Embedding模型"].isna().any():
        raise ValueError("“模型”或“检索Embedding模型”字段存在空值。")

    # 当前实验限定一个检索模型，因此“模型 + 检索模型 + 目标ID”不应重复。
    duplicate_mask = data.duplicated(
        subset=["模型", "检索Embedding模型", "目标ID"], keep=False
    )
    duplicate_count = int(duplicate_mask.sum())

    # 逐个 LLM × 评价模型计算描述性统计量。
    stat_rows: List[dict] = []
    for (model, retriever), group in data.groupby(
        ["模型", "检索Embedding模型"], sort=False, dropna=False
    ):
        for evaluator in EVALUATORS:
            scores = group[evaluator].dropna()
            stat_rows.append(
                {
                    "模型": model,
                    "模型显示名": MODEL_DISPLAY.get(model, model),
                    "检索Embedding模型": retriever,
                    "评价Embedding模型": evaluator,
                    "样本量": int(scores.shape[0]),
                    "Mean": float(scores.mean()),
                    "Median": float(scores.median()),
                    "Min": float(scores.min()),
                    "Max": float(scores.max()),
                }
            )
    stats = pd.DataFrame(stat_rows)

    # 将三个评价模型的分数均值转成宽表，列顺序和用户的表格一致。
    means = stats.pivot(
        index="模型", columns="评价Embedding模型", values="Mean"
    ).reset_index()
    means.columns.name = None
    for evaluator in EVALUATORS:
        if evaluator not in means.columns:
            raise ValueError(f"统计结果中缺少评价模型列：{evaluator}")

    # 对每个评价模型先分别计算统计量，再对三个评价模型的同一统计量取平均。
    averaged_stats = (
        stats.groupby("模型", sort=False)[["Mean", "Median", "Min", "Max"]]
        .mean()
        .reset_index()
    )
    averaged_stats = averaged_stats.rename(
        columns={
            "Mean": "Mean（三评价模型均值的平均）",
            "Median": "Median（三评价模型中位数的平均）",
            "Min": "Min（三评价模型最小值的平均）",
            "Max": "Max（三评价模型最大值的平均）",
        }
    )

    table1 = means.merge(averaged_stats, on="模型", how="left", validate="one_to_one")
    table1.insert(
        1,
        "模型显示名",
        table1["模型"].map(MODEL_DISPLAY).fillna(table1["模型"]),
    )

    # 第二张表的总分：三个评价模型各自 Mean 的算术平均。
    # 因为每个评价模型均评估相同的 187 条记录，该值也等于三个均值的平均。
    table2 = means.copy()
    table2["Average semantic similarity score"] = table2[EVALUATORS].mean(axis=1)
    table2.insert(
        1,
        "模型显示名",
        table2["模型"].map(MODEL_DISPLAY).fillna(table2["模型"]),
    )

    # 为便于审计，保留对齐质量检查信息。
    data.attrs["duplicate_key_rows"] = duplicate_count
    data.attrs["total_rows"] = len(data)
    data.attrs["model_counts"] = data.groupby("模型").size().to_dict()
    data.attrs["retrievers"] = sorted(data["检索Embedding模型"].dropna().unique().tolist())

    return stats, table1, table2


def compare_published_tables(table1: pd.DataFrame, table2: pd.DataFrame) -> pd.DataFrame:
    t1 = table1.set_index("模型")
    t2 = table2.set_index("模型")
    checks: List[dict] = []

    for model, expected in PUBLISHED_TABLE_VALUES.items():
        if model not in t1.index or model not in t2.index:
            checks.append(
                {
                    "表格": "两张表",
                    "模型": model,
                    "模型显示名": MODEL_DISPLAY.get(model, model),
                    "指标": "模型存在性",
                    "表中数值": "应存在",
                    "重算数值": "未找到",
                    "绝对差": None,
                    "核验结果": "不通过",
                    "说明": "原始评分表中未找到该模型。",
                }
            )
            continue

        # 表 1：三个评价模型的 Mean + 三评价模型统计量的平均值。
        table1_checks = {
            "multilingual-e5-large": float(t1.loc[model, "multilingual-e5-large"]),
            "m3e-large": float(t1.loc[model, "m3e-large"]),
            "text2vec-large-chinese": float(t1.loc[model, "text2vec-large-chinese"]),
            "Mean": float(t1.loc[model, "Mean（三评价模型均值的平均）"]),
            "Median": float(t1.loc[model, "Median（三评价模型中位数的平均）"]),
            "Min": float(t1.loc[model, "Min（三评价模型最小值的平均）"]),
            "Max": float(t1.loc[model, "Max（三评价模型最大值的平均）"]),
        }
        for metric, actual in table1_checks.items():
            expected_value = float(expected[metric])
            diff = abs(actual - expected_value)
            checks.append(
                {
                    "表格": "表1：Averaged Descriptive statistics",
                    "模型": model,
                    "模型显示名": MODEL_DISPLAY.get(model, model),
                    "指标": metric,
                    "表中数值": expected_value,
                    "重算数值": actual,
                    "绝对差": diff,
                    "核验结果": "通过" if diff <= ROUNDED_VALUE_TOLERANCE else "不通过",
                    "说明": "按原表四位小数核验；Median/Min/Max 是三个评价模型对应统计量的平均，不是合并全部分数后的统计量。"
                    if metric in {"Median", "Min", "Max"}
                    else "按原表四位小数核验。",
                }
            )

        # 表 2：三个评价模型的均值 + 三个均值的算术平均。
        table2_checks = {
            "multilingual-e5-large": float(t2.loc[model, "multilingual-e5-large"]),
            "m3e-large": float(t2.loc[model, "m3e-large"]),
            "text2vec-large-chinese": float(t2.loc[model, "text2vec-large-chinese"]),
            "Average semantic similarity score": float(
                t2.loc[model, "Average semantic similarity score"]
            ),
        }
        for metric, actual in table2_checks.items():
            expected_value = float(expected[metric])
            diff = abs(actual - expected_value)
            checks.append(
                {
                    "表格": "表2：Average semantic similarity score",
                    "模型": model,
                    "模型显示名": MODEL_DISPLAY.get(model, model),
                    "指标": metric,
                    "表中数值": expected_value,
                    "重算数值": actual,
                    "绝对差": diff,
                    "核验结果": "通过" if diff <= ROUNDED_VALUE_TOLERANCE else "不通过",
                    "说明": "按原表四位小数核验；总分应等于三个评价模型均值的算术平均。",
                }
            )

    return pd.DataFrame(checks)


def compare_existing_summary(summary: pd.DataFrame, table2: pd.DataFrame) -> pd.DataFrame:
    required = ["模型", "检索Embedding模型"] + SUMMARY_EVALUATORS
    require_columns(summary, required, SUMMARY_SHEET)

    existing = summary.copy()
    existing["模型"] = normalize_text_series(existing["模型"]).str.lower()
    existing["检索Embedding模型"] = normalize_text_series(existing["检索Embedding模型"])
    if existing.duplicated(["模型", "检索Embedding模型"]).any():
        dupes = existing.loc[
            existing.duplicated(["模型", "检索Embedding模型"], keep=False),
            ["模型", "检索Embedding模型"],
        ]
        raise ValueError(f"“LLM条件汇总”存在重复分组行：\n{dupes.to_string(index=False)}")

    recomputed = table2[["模型", "模型显示名"] + SUMMARY_EVALUATORS].copy()
    merged = existing.merge(
        recomputed,
        on="模型",
        how="outer",
        suffixes=("_原表", "_重算"),
        indicator=True,
    )

    rows: List[dict] = []
    for _, row in merged.iterrows():
        model = row["模型"]
        retriever = row.get("检索Embedding模型", "")
        if row["_merge"] != "both":
            rows.append(
                {
                    "模型": model,
                    "模型显示名": MODEL_DISPLAY.get(model, model),
                    "检索Embedding模型": retriever,
                    "评价Embedding模型": "—",
                    "原表均值": None,
                    "重算均值": None,
                    "绝对差": None,
                    "核验结果": "不通过",
                    "说明": f"原表与重算表无法一一匹配：{row['_merge']}。",
                }
            )
            continue

        for evaluator in SUMMARY_EVALUATORS:
            old = pd.to_numeric(pd.Series([row.get(evaluator + "_原表")]), errors="coerce").iloc[0]
            new = pd.to_numeric(pd.Series([row.get(evaluator + "_重算")]), errors="coerce").iloc[0]
            if pd.isna(old) or pd.isna(new):
                diff = None
                status = "不通过"
            else:
                diff = abs(float(old) - float(new))
                status = "通过" if diff <= FULL_PRECISION_TOLERANCE else "不通过"
            rows.append(
                {
                    "模型": model,
                    "模型显示名": MODEL_DISPLAY.get(model, model),
                    "检索Embedding模型": retriever,
                    "评价Embedding模型": evaluator,
                    "原表均值": old,
                    "重算均值": new,
                    "绝对差": diff,
                    "核验结果": status,
                    "说明": "将 008 的 LLM条件汇总原值与逐条评分重新计算的均值比较。",
                }
            )

    return pd.DataFrame(rows)


def build_overview(
    aligned: pd.DataFrame,
    stats: pd.DataFrame,
    table_check: pd.DataFrame,
    summary_check: pd.DataFrame,
) -> pd.DataFrame:
    model_counts = aligned.copy()
    model_counts["模型"] = normalize_text_series(model_counts["模型"]).str.lower()
    model_counts["检索Embedding模型"] = normalize_text_series(model_counts["检索Embedding模型"])

    overview_rows: List[dict] = []
    overview_rows.append({"核验项目": "评价模型评分对齐记录数", "结果": len(aligned), "状态": "通过" if len(aligned) == 935 else "提示", "判定依据": "预期 5 个大语言模型 × 每模型 187 条 = 935 条。"})
    overview_rows.append({"核验项目": "模型种类数", "结果": model_counts["模型"].nunique(), "状态": "通过" if model_counts["模型"].nunique() == 5 else "提示", "判定依据": "预期 5 个大语言模型。"})

    counts = model_counts.groupby("模型").size().to_dict()
    for model in EXPECTED_MODELS:
        count = int(counts.get(model, 0))
        overview_rows.append({"核验项目": f"{MODEL_DISPLAY.get(model, model)}样本数", "结果": count, "状态": "通过" if count == EXPECTED_PER_MODEL_N else "不通过", "判定依据": f"预期每个模型 {EXPECTED_PER_MODEL_N} 条评分记录。"})

    retrievers = sorted(model_counts["检索Embedding模型"].dropna().unique().tolist())
    overview_rows.append({"核验项目": "检索Embedding模型", "结果": "; ".join(retrievers), "状态": "通过" if retrievers == [EXPECTED_RETRIEVER] else "提示", "判定依据": f"预期固定为 {EXPECTED_RETRIEVER}。"})

    duplicate_count = int(model_counts.duplicated(["模型", "检索Embedding模型", "目标ID"], keep=False).sum())
    overview_rows.append({"核验项目": "模型×检索模型×目标ID重复记录数", "结果": duplicate_count, "状态": "通过" if duplicate_count == 0 else "不通过", "判定依据": "同一模型、同一检索模型和同一目标ID应至多出现一次。"})

    table_pass = int((table_check["核验结果"] == "通过").sum())
    table_fail = int((table_check["核验结果"] != "通过").sum())
    overview_rows.append({"核验项目": "用户提供两张表的数值核验", "结果": f"通过 {table_pass} 项；未通过/缺失 {table_fail} 项", "状态": "通过" if table_fail == 0 else "不通过", "判定依据": f"以四位小数展示值核验，容差 ±{ROUNDED_VALUE_TOLERANCE:.7f}。"})

    summary_fail = int((summary_check["核验结果"] != "通过").sum())
    overview_rows.append({"核验项目": "008原有LLM条件汇总核验", "结果": f"{len(summary_check) - summary_fail}/{len(summary_check)} 项通过", "状态": "通过" if summary_fail == 0 else "不通过", "判定依据": f"与逐条评分计算的均值比较，绝对差容差 {FULL_PRECISION_TOLERANCE:g}。"})

    overview_rows.append({"核验项目": "统计口径说明", "结果": "见说明", "状态": "说明", "判定依据": "表1 Mean/Median/Min/Max 分别是三个评价模型同名统计量的算术平均；其中 Median/Min/Max 不等于将三个评价模型的所有分数合并后再计算所得的统计量。"})
    overview_rows.append({"核验项目": "表2总分与表1 Mean 的关系", "结果": "理论上应相同", "状态": "说明", "判定依据": "Average semantic similarity score = 三个评价模型的 Mean 的算术平均，因此应与表1的 Mean 一致（显示四位小数时相同）。"})

    return pd.DataFrame(overview_rows)


def style_report(writer: pd.ExcelWriter) -> None:
    """对输出工作簿做基础格式设置。"""
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    for ws in writer.book.worksheets:
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="23415A")
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws.row_dimensions[1].height = 32
        for col_cells in ws.columns:
            max_len = 0
            col_idx = col_cells[0].column
            for cell in col_cells[: min(len(col_cells), 200)]:
                value = "" if cell.value is None else str(cell.value)
                max_len = max(max_len, min(len(value), 55))
                if cell.row > 1:
                    cell.alignment = Alignment(vertical="top", wrap_text=True)
            ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 2, 12), 42)

        # 统计值和差值保留足够精度，方便复核。
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                if isinstance(cell.value, float):
                    cell.number_format = "0.000000000"

        # 只对“核验结果/状态”中的失败标记做醒目提示。
        header_map = {cell.value: cell.column for cell in ws[1]}
        for status_header in ("核验结果", "状态"):
            if status_header in header_map:
                col_idx = header_map[status_header]
                for row_idx in range(2, ws.max_row + 1):
                    cell = ws.cell(row_idx, col_idx)
                    if str(cell.value) == "不通过":
                        cell.fill = PatternFill("solid", fgColor="F4CCCC")
                    elif str(cell.value) == "通过":
                        cell.fill = PatternFill("solid", fgColor="D9EAD3")


def main() -> int:
    parser = argparse.ArgumentParser(description="核验 008 三评价 Embedding 模型的描述性统计指标。")
    parser.add_argument("--input", default=DEFAULT_WORKBOOK_PATH, help="008 结果工作簿路径")
    parser.add_argument("--output-dir", default=None, help="核验结果输出目录；默认在输入文件旁创建子目录")
    args = parser.parse_args()

    input_path = os.path.abspath(args.input)
    input_parent = os.path.dirname(input_path)
    # 默认把 009 核验目录放在“008_...”目录的同级，避免写入原 008 目录内部。
    default_parent = os.path.dirname(input_parent) if os.path.basename(input_parent).startswith("008_") else input_parent
    output_dir = args.output_dir or os.path.join(
        default_parent, "009_三评价模型统计指标核验"
    )
    output_dir = os.path.abspath(output_dir)
    os.makedirs(output_dir, exist_ok=True)
    output_path = os.path.join(output_dir, "009_三评价模型统计指标核验结果.xlsx")
    print("009 三评价模型统计指标核验")
    print("输入文件：", input_path)
    print("输出文件：", output_path)

    aligned, existing_summary = read_input(input_path)
    stats, table1, table2 = calculate_statistics(aligned)

    table_check = compare_published_tables(table1, table2)
    summary_check = compare_existing_summary(existing_summary, table2)
    overview = build_overview(aligned, stats, table_check, summary_check)

    # 按用户表格格式组织显示列，避免模型/评价器顺序混淆。
    table1_output = table1.copy()
    table1_output = table1_output.rename(
        columns={
            "Mean（三评价模型均值的平均）": "Mean（三个评价模型Mean的平均）",
            "Median（三评价模型中位数的平均）": "Median（三个评价模型Median的平均）",
            "Min（三评价模型最小值的平均）": "Min（三个评价模型Min的平均）",
            "Max（三评价模型最大值的平均）": "Max（三个评价模型Max的平均）",
        }
    )

    table2_output = table2.copy().rename(
        columns={
            "Average semantic similarity score": "Average semantic similarity score"
        }
    )

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        overview.to_excel(writer, sheet_name="核验概览", index=False)
        stats.to_excel(writer, sheet_name="逐模型逐评价器统计", index=False)
        table1_output.to_excel(writer, sheet_name="表1描述统计重算", index=False)
        table2_output.to_excel(writer, sheet_name="表2平均得分重算", index=False)
        table_check.to_excel(writer, sheet_name="两张表数值核验", index=False)
        summary_check.to_excel(writer, sheet_name="核验LLM条件汇总", index=False)
        style_report(writer)

    print("\n[表1：描述统计重算]")
    display_cols = [
        "模型显示名",
        "Mean（三个评价模型Mean的平均）",
        "Median（三个评价模型Median的平均）",
        "Min（三个评价模型Min的平均）",
        "Max（三个评价模型Max的平均）",
    ]
    print(table1_output[display_cols].round(4).to_string(index=False))

    print("\n[表2：平均语义相似度得分重算]")
    print(table2_output[["模型显示名"] + EVALUATORS + ["Average semantic similarity score"]].round(4).to_string(index=False))

    print("\n[核验结论摘要]")
    print(overview[["核验项目", "结果", "状态"]].to_string(index=False))
    print("\n已输出核验工作簿：", output_path)
    print("注意：本脚本验证用户表格数值时，按表格展示的四位小数设置舍入容差。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"\n[核验失败] {type(exc).__name__}: {exc}", file=sys.stderr)
        raise
'''
==============================================================================
009 三评价模型统计指标核验
输入文件： H:\LAB\out-data\out(病因病机填补)\完全备份\008_三评价Embedding模型一致性分析\008_三评价Embedding模型一致性分析结果.xlsx
输出文件： H:\LAB\out-data\out(病因病机填补)\完全备份\009_三评价模型统计指标核验\009_三评价模型统计指标核验结果.xlsx
==============================================================================

[表1：描述统计重算]
           模型显示名  Mean（三个评价模型Mean的平均）  Median（三个评价模型Median的平均）  Min（三个评价模型Min的平均）  Max（三个评价模型Max的平均）
 DeepSeek-V4-Pro               0.6730                   0.6845             0.3507             0.9133
Gemini 3.8 Flash               0.6862                   0.7005             0.3644             0.9491
   GLM-5.3-Flash               0.6701                   0.6786             0.3216             0.9103
         GPT-5.5               0.6649                   0.6799             0.3262             0.8974
     Qwen3.8-Max               0.6813                   0.6903             0.3441             0.9256

[表2：平均语义相似度得分重算]
           模型显示名  multilingual-e5-large  m3e-large  text2vec-large-chinese  Average semantic similarity score
 DeepSeek-V4-Pro                 0.9167     0.5641                  0.5382                             0.6730
Gemini 3.8 Flash                 0.9285     0.5993                  0.5309                             0.6862
   GLM-5.3-Flash                 0.9031     0.5665                  0.5409                             0.6701
         GPT-5.5                 0.9015     0.5542                  0.5389                             0.6649
     Qwen3.8-Max                 0.9169     0.5801                  0.5469                             0.6813

[核验结论摘要]
               核验项目                 结果 状态
        评价模型评分对齐记录数                935 通过
              模型种类数                  5 通过
 DeepSeek-V4-Pro样本数                187 通过
Gemini 3.8 Flash样本数                187 通过
   GLM-5.3-Flash样本数                187 通过
         GPT-5.5样本数                187 通过
     Qwen3.8-Max样本数                187 通过
      检索Embedding模型 Qwen3-Embedding-8B 通过
  模型×检索模型×目标ID重复记录数                  0 通过
       用户提供两张表的数值核验 通过 55 项；未通过/缺失 0 项 通过
     008原有LLM条件汇总核验          15/15 项通过 通过
             统计口径说明                见说明 说明
   表2总分与表1 Mean 的关系             理论上应相同 说明

已输出核验工作簿： H:\LAB\out-data\out(病因病机填补)\完全备份\009_三评价模型统计指标核验\009_三评价模型统计指标核验结果.xlsx
注意：本脚本验证用户表格数值时，按表格展示的四位小数设置舍入容差。

进程已结束,退出代码0

'''