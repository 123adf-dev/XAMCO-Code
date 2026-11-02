# -*- coding: utf-8 -*-
"""
Project: TCM Treatment Principle & Method Inference (SCI-Grade Multi-Label Imputation)
Path: H:\\HQD\\demo\\模型填补\\治则治法\\有专业术语-有别名\\有专业术语-有别名-DeepSeek-V4-Pro.py
Version: Multi-Label Mode (Enforced Constraint <= 2 Words, Divided by 顿号)
"""

import os
import re
import json
import time
import pandas as pd
from openai import OpenAI
# 1. 全局环境与路径配置

client = OpenAI(
    api_key=os.getenv("DEEPSEEK_API_KEY"),
    base_url="https://api.deepseek.com/v1"
)
MODEL_NAME = "deepseek-v4-pro"

INPUT_FILE = "/home/tengzhaohang/HQD/pri_data/治则治法.xlsx"
OUTPUT_FILE = (
    "/home/tengzhaohang/HQD/out_data/治则治法/DeepSeek-V4-Pro/"
    "DeepSeek-V4-Pro_有专业术语_有别名_治则治法.xlsx"
)
MAIN_SHEET = 0  # 第一个子表 "治法1"
TERM_SHEET = 1  # 第二个子表 "治法术语表"
# 2. SYSTEM_PROMPT（严格限制上限为 2 个）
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
4. 可参考各自术语域中的“别名”用于语义理解，但最终必须映射回对应域的标准术语。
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
疾病: {disease}
症状: {symptom}
脉象: {pulse}
舌象: {tongue}
结构化实体: {entity}
原始医案: {case}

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
# 4. 核心工具函数与术语区间解析引擎
def clean(x):
    if pd.isna(x):
        return ""
    return str(x).strip()


def safe_json(text):
    if not text:
        return None
    try:
        return json.loads(text)
    except:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            try:
                return json.loads(m.group())
            except:
                return None
    return None
def load_terms_isolated(df_term):
    """
    边界精准分离：
    Excel 第 2 行至第 36 行（对应 Python idx 0-34）为标准治则空间
    Excel 第 37 行及以后（对应 Python idx >= 35）为标准治法空间
    """
    principles = set()
    methods = set()
    alias_map = {}

    term_col_idx = 1  # “治法名称”所在的第二列

    for idx, row in df_term.iterrows():
        main = clean(row.iloc[term_col_idx])
        if not main:
            continue

        if idx <= 34:
            principles.add(main)
        else:
            methods.add(main)

        for col in df_term.columns:
            col_str = str(col).strip()
            if "治法" in col_str and col_str != "治法名称":
                alias = clean(row[col])
                if alias and alias != main:
                    alias_map[alias] = main

    return sorted(list(principles)), sorted(list(methods)), alias_map
# 5. LLM 调用与双标签复合后处理纠偏逻辑

def call_llm(prompt):
    try:
        resp = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt}
            ],
            temperature=0.0
        )
        return resp.choices[0].message.content
    except Exception as e:
        print(f"\n[API Error]: {e}")
        return None
def process_multi_labels(raw_text, standard_list, alias_map):
    """
     核心后处理：强行限制上限为 2 个
    """
    if not raw_text:
        return ""
    # 兼容处理各种可能出现的切分符
    raw_tokens = re.split(r"[、，,；;]", raw_text)
    processed_tokens = []

    for t in raw_tokens:
        token = clean(t)
        if not token:
            continue

        # 别名回映射
        final_token = alias_map.get(token, token)

        # 越界惩罚校验
        if final_token not in standard_list and final_token != "":
            final_token = f"[OUT_OF_SPACE] {final_token}"

        processed_tokens.append(final_token)

    #  严格科研约束：这里强制修改为 [:2]，多余的结果直接截断，只保留前 2 个核心结果
    valid_tokens = processed_tokens[:2]

    return "、".join(valid_tokens)
def predict(row, principles_list, methods_list, alias_map):
    principles_text = "\n".join([f"- {t}" for t in principles_list])
    methods_text = "\n".join([f"- {t}" for t in methods_list])

    prompt = USER_PROMPT_TEMPLATE.format(
        disease=clean(row.get("疾病")),
        symptom=clean(row.get("症状")),
        pulse=clean(row.get("脉象")),
        tongue=clean(row.get("舌象")),
        entity=clean(row.get("结构化实体")),
        case=clean(row.get("原始医案")),
        principles=principles_text,
        methods=methods_text
    )

    out = call_llm(prompt)
    js = safe_json(out)

    if not js:
        return "ERROR_JSON", "ERROR_JSON"
    raw_z = clean(js.get("治则", ""))
    raw_f = clean(js.get("治法", ""))

    final_z = process_multi_labels(raw_z, principles_list, alias_map)
    final_f = process_multi_labels(raw_f, methods_list, alias_map)

    return final_z, final_f
# 6. 主控制流程
def run():
    print("====== [Step 1] Loading Data & Range-Isolated Knowledge Base ======")
    df_main = pd.read_excel(INPUT_FILE, sheet_name=MAIN_SHEET)
    df_term = pd.read_excel(INPUT_FILE, sheet_name=TERM_SHEET)

    df_main.columns = [str(c).strip() for c in df_main.columns]
    df_term.columns = [str(c).strip() for c in df_term.columns]

    if "原始医案" in df_main.columns and "症状" in df_main.columns:
        df_main = df_main[df_main["原始医案"].notna() | df_main["症状"].notna()].copy()
    else:
        df_main = df_main.dropna(how="all").copy()

    total_rows = len(df_main)
    principles_list, methods_list, alias_map = load_terms_isolated(df_term)

    print(f"[📊 空间审计] 治则池大小: {len(principles_list)} 词 | 治法池大小: {len(methods_list)} 词")

    if "治则" not in df_main.columns or "治法" not in df_main.columns:
        print(f"\n❌ [ERROR] 在子表中未找到 '治则' 或 '治法' 列！")
        return

    # 构建缺失控制流检索机制
    missing_indices = []
    for idx, row in df_main.iterrows():
        if clean(row.get("治则")) == "" or clean(row.get("治法")) == "":
            missing_indices.append(idx)

    total_missing = len(missing_indices)
    print(f"Dataset Matrix Loaded. Total Rows: {total_rows} | Target Imputation Rows (Missing Only): {total_missing}")

    results_z = list(df_main["治则"].apply(clean))
    results_f = list(df_main["治法"].apply(clean))

    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

    print("\n====== [Step 2] Executing Multi-Label Isolated Imputation (Max 2) ======")

    for i, idx in enumerate(missing_indices):
        row = df_main.loc[idx]

        z, f = predict(row, principles_list, methods_list, alias_map)

        results_z[df_main.index.get_loc(idx)] = z
        results_f[df_main.index.get_loc(idx)] = f

        print(f"[{i + 1}/{total_missing}] (RowIndex: {idx}) -> 治则: {z} | 治法: {f}")
        time.sleep(0.1)

    df_main["治则_模型"] = results_z
    df_main["治法_模型"] = results_f

    # 极简专属保存与过滤
    keep_cols = ["疾病", "症状", "治则", "治法", "脉象", "舌象", "结构化实体", "原始医案", "治则_模型", "治法_模型"]

    final_df = df_main[[c for c in keep_cols if c in df_main.columns]].copy()
    final_df.to_excel(OUTPUT_FILE, index=False)

    print(f"结果已保存：{OUTPUT_FILE}")
# 7. 脚本执行入口

if __name__ == "__main__":
    run()