# -*- coding: utf-8 -*-
"""
Project: TCM Treatment Principle & Method Inference (SCI-Grade Multi-Label Imputation)
Path: /home/tengzhaohang/HQD/demo/模型填补/治则治法/有专业术语-无别名/有专业术语-无别名-DeepSeek-V4-Pro.py
Version: Strict Ablation Group (NO Alias Layer, Drop OOV, Dynamic Domain Isolation, Max 2)
"""

import os
import re
import json
import time
import argparse
import pandas as pd
from openai import OpenAI
# 1. 全局配置与静态常量
MODEL_NAME = "deepseek-v4-pro"
API_BASE_URL = "https://api.deepseek.com/v1"
# 固定的证据链特征输入列
AVAILABLE_INPUT_COLUMNS = [
    "疾病",
    "症状",
    "脉象",
    "舌象",
    "结构化实体",
    "原始医案"
]
# 统一的标准缺失值定义集合
MISSING_VALUES = {"", "nan", "null", "none", "空", "未详", "未知", "缺失"}
# 2. SYSTEM_PROMPT（消融对照版：严格封闭字面对齐，不提供别名参考）

SYSTEM_PROMPT = """
你是一名资深中医临床诊疗文本辅助整理助手。

你的任务是：
根据给定的多源临床病例信息，对空缺字段“治则”与“治法”进行联合补全。

本任务有两个极其严格的空间域约束（Label Domain Constraints）：
1. 【治则】字段：必须且只能从提供的“候选【治则】列表”中选择。
2. 【治法】字段：必须且只能从提供的“候选【治法】列表”中选择。

临床复合输出规则（多法并用约束）：
1. 允许根据病例复杂程度输出复合结果。每个字段可包含 1 至 2 个术语。
2. 绝对不允许超过 2 个术语。如果最匹配的术语有多个，请按临床重要性降序排列，最多保留 2 个。
3. 多个术语之间必须严格使用顿号（、）进行拼接隔开，例如：“标本兼治、祛邪扶正” 或 “降逆平喘、化痰止咳”。
4. 绝对不允许将治法术语填入治则字段，也绝对不允许将治则术语填入治法字段。

规则：
1. 只能依据输入中的病例信息进行严谨推理，不得主观臆造或过度推导。
2. 不得进行不确定性猜测或基于常识补全。
3. 证据链参考优先级：症状、舌象、脉象、疾病、结构化实体、原始医案。
4. 必须严格、精准地输出与候选列表中字面量完全一致的标准术语。
5. 若临床信息严重不足或存在明显矛盾无法支持明确判断时，对应字段返回空字符串 ""。
6. 输出必须为严格 JSON，不得包含解释或 Markdown 代码块。

输出格式：
{{
  "治则": "术语1、术语2",
  "治法": "术语1、术语2"
}}
""".strip()


# 3. USER_PROMPT_TEMPLATE

USER_PROMPT_TEMPLATE = """
请根据以下病例信息补全“治则”和“治法”：

【病例信息】
{fields_text}

【候选【治则】术语列表】（“治则”字段只能在此空间内选择，最多选2个，顿号隔开）
{principles}

【候选【治法】术语列表】（“治法”字段只能在此空间内选择，最多选2个，顿号隔开）
{methods}

要求：
1. 治则必须来自“候选【治则】术语列表”，治法必须来自“候选【治法】术语列表”。
2. 每个属性最多允许填入 2 个最匹配的标准术语，彼此之间用顿号（、）连接。
3. 输出严格的 JSON，不要包含任何多余文字。

输出：
"""
# 4. 核心工具函数与无别名动态隔离解析引擎

def clean_text(value):
    if pd.isna(value):
        return ""
    return re.sub(r"\s+", " ", str(value).strip())


def is_missing(value):
    if pd.isna(value):
        return True
    return str(value).strip().lower() in MISSING_VALUES


def extract_json(text):
    if not text:
        return {"治则": "", "治法": ""}
    try:
        return json.loads(text)
    except:
        match = re.search(r"\{.*\}", text, re.S)
        if match:
            try:
                return json.loads(match.group(0))
            except:
                return {"治则": "", "治法": ""}
    return {"治则": "", "治法": ""}


def load_terms_dynamic_no_alias(df_term):
    """
    消融对照核心：
    1. 动态判断列特征进行物理隔离，抛弃危险的硬编码行号
    2. 彻底移除别名（治法1-治法5）的加载逻辑，不向后传递别名字典(alias_map)
    """
    principles = set()
    methods = set()

    has_category_col = any("类别" in str(c) or "类型" in str(c) for c in df_term.columns)
    term_col_idx = 1  # 精准锁定第二列“治法名称”

    for idx, row in df_term.iterrows():
        main = clean_text(row.iloc[term_col_idx])
        if not main:
            continue

        if has_category_col:
            cat_col = [c for c in df_term.columns if "类别" in str(c) or "类型" in str(c)][0]
            category = clean_text(row[cat_col])
            if "治则" in category:
                principles.add(main)
            else:
                methods.add(main)
        else:
            # 降级兜底方案：若无显示类别列，基于前35行（idx <= 34）物理切分
            if idx <= 34:
                principles.add(main)
            else:
                methods.add(main)

    return sorted(list(principles)), sorted(list(methods))
# 5. LLM 调用与零污染复合多标签后处理

def call_deepseek_llm(client, user_prompt, principles_list, methods_list):
    principles_text = "\n".join([f"- {t}" for t in principles_list])
    methods_text = "\n".join([f"- {t}" for t in methods_list])

    full_prompt = USER_PROMPT_TEMPLATE.format(
        fields_text=user_prompt,
        principles=principles_text,
        methods=methods_text
    )

    try:
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": full_prompt}
            ],
            temperature=0.0
        )
        raw = response.choices[0].message.content or ""
        data = extract_json(raw)

        raw_z = clean_text(data.get("治则", ""))
        raw_f = clean_text(data.get("治法", ""))

        final_z = process_multi_labels(raw_z, principles_list)
        final_f = process_multi_labels(raw_f, methods_list)

        return final_z, final_f
    except Exception as e:
        print("调用失败:", e)
        return "", ""
def process_multi_labels(raw_text, standard_list):
    """
    零污染直接丢弃机制：不在标准列表（第二列）中的词语（包括任何别名、幻觉词）直接过滤不予显示
    """
    if not raw_text:
        return ""
    raw_tokens = re.split(r"[、，,；;]", raw_text)
    valid_tokens = []

    for t in raw_tokens:
        token = clean_text(t)
        if not token:
            continue
        # 严格字面量命中校验，别名在此处无法命中，会被直接丢弃
        if token in standard_list:
            valid_tokens.append(token)
    # 去重并强行限制最大截断数 <= 2
    unique_tokens = list(dict.fromkeys(valid_tokens))
    return "、".join(unique_tokens[:2])
def build_user_prompt(row, columns):
    fields = []
    for col in columns:
        if col in row.index and not is_missing(row[col]):
            fields.append(f"{col}: {clean_text(row[col])}")
    return "\n".join(fields) if fields else "无可用字段"
# 6. 主控制流程
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_file", required=True)
    parser.add_argument("--main_sheet", type=int, default=0)
    parser.add_argument("--term_sheet", type=int, default=1)
    parser.add_argument("--output_dir", required=True)
    parser.add_argument("--max_rows", type=int, default=None)
    parser.add_argument("--sleep_seconds", type=float, default=0.1)

    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)
    output_file = os.path.join(args.output_dir, "DeepSeek-V4-Pro_有专业术语_无别名_治则治法.xlsx")

    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        raise ValueError("未找到 DEEPSEEK_API_KEY 环境配置")
    client = OpenAI(api_key=api_key, base_url=API_BASE_URL)

    df_main = pd.read_excel(args.input_file, sheet_name=args.main_sheet)
    df_term = pd.read_excel(args.input_file, sheet_name=args.term_sheet)

    df_main.columns = [str(c).strip() for c in df_main.columns]
    df_term.columns = [str(c).strip() for c in df_term.columns]

    if "原始医案" in df_main.columns and "症状" in df_main.columns:
        df_main = df_main[df_main["原始医案"].notna() | df_main["症状"].notna()].copy()
    else:
        df_main = df_main.dropna(how="all").copy()

    principles_list, methods_list = load_terms_dynamic_no_alias(df_term)
    print(f"治则池维度: {len(principles_list)} | 治法池维度: {len(methods_list)}")

    # 严格确实判定控制流
    missing_indices = []
    for idx, row in df_main.iterrows():
        if is_missing(row.get("治则")) or is_missing(row.get("治法")):
            missing_indices.append(idx)

    if args.max_rows:
        missing_indices = missing_indices[:args.max_rows]
    total_missing = len(missing_indices)
    print(f"标准缺失目标统计（Missing Only）: {total_missing} 行")
    results_z = list(df_main["治则"].apply(clean_text))
    results_f = list(df_main["治法"].apply(clean_text))
    print("\n====== 执行严格多标签无别名隔离填补 ======")
    for i, idx in enumerate(missing_indices):
        row = df_main.loc[idx]
        user_prompt = build_user_prompt(row, AVAILABLE_INPUT_COLUMNS)

        z, f = call_deepseek_llm(client, user_prompt, principles_list, methods_list)

        results_z[df_main.index.get_loc(idx)] = z
        results_f[df_main.index.get_loc(idx)] = f

        print(f"[{i + 1}/{total_missing}] (RowIndex: {idx}) -> 治则: {z} | 治法: {f}")
        time.sleep(args.sleep_seconds)
    df_main["治则_模型"] = results_z
    df_main["治法_模型"] = results_f
    # 自定义过滤干净保存
    keep_cols = ["疾病", "症状", "治则", "治法", "脉象", "舌象", "结构化实体", "原始医案", "治则_模型", "治法_模型"]
    final_df = df_main[[c for c in keep_cols if c in df_main.columns]].copy()
    final_df.to_excel(output_file, index=False)
    print(f"结果已保存：{output_file}")
if __name__ == "__main__":
    main()