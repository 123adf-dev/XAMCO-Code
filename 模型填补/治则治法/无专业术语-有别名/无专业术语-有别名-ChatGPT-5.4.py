# -*- coding: utf-8 -*-
"""
Project: TCM Treatment Principle & Method Inference (SCI-Grade Open Generation)
Path: H:\\HQD\\demo\\模型填补\\治则治法\\无专业术语-有别名\\无专业术语-有别名-ChatGPT-5.4.py
Version: Ablation Mode (NO Professional Terms, WITH Alias Reasoning, Max 2)
"""

import os
import re
import json
import time
import pandas as pd
from openai import OpenAI

# 1. 全局环境与路径配置
client = OpenAI(
    api_key=os.getenv("DEEPSEEK_API_KEY"),  # 依然复用统一的 API 密钥环境变量
    base_url="https://ai.amaxsmp.com/v1"    # 新中转站的 Base URL
)

MODEL_NAME = "gpt-5.4"

INPUT_FILE = "/home/tengzhaohang/HQD/pri_data/治则治法.xlsx"
OUTPUT_FILE = (
    "/home/tengzhaohang/HQD/out_data/治则治法/ChatGPT-5.4/"
    "ChatGPT-5.4_无专业术语_有别名_治则治法.xlsx"
)

MAIN_SHEET = 0  # 第一个子表 "治法1"

# 统一的标准缺失值定义集合
MISSING_VALUES = {"", "nan", "null", "none", "空", "未详", "未知", "缺失"}

# 2. SYSTEM_PROMPT（无专业术语-有别名版：开放生成，显式引导别名思考）
SYSTEM_PROMPT = """
你是一名资深中医临床诊疗文本辅助整理助手。

你的任务是：
根据给定的多源临床病例信息，对空缺字段“治则”与“治法”进行联合补全。

别名与语义映射规则（有别名约束）：
1. 在推导过程中，你可以广泛联想、参考相关中医术语的临床别名、俗称、异名或学派习惯称谓（例如：将“活血化瘀”联想至“化瘀通络”、“理血通脉”；将“宣肺平喘”联想至“清肺止咳”等）。
2. 在理解多维别名的基础上，请最终将其映射、转化为最规范、最符合现代中医临床教材的学术标准术语进行输出。

临床复合输出与格式规则：
1. 请结合你的中医临床知识与别名转化能力，直接生成最适合该病例的规范治则与治法。
2. 每个字段允许输出复合结果，可包含 1 至 2 个术语。
3. 绝对不允许超过 2 个术语。如果判断有多个结果，请按临床重要性降序排列，最多保留 2 个。
4. 多个术语之间必须严格使用顿号（、）进行拼接隔开，例如：“标本兼治、祛邪扶正” 或 “降逆平喘、化痰止咳”。
5. “治则”决定 Gadget（治法），两者必须在临床逻辑上保持高度的因果一致性。
6. 若临床信息严重不足或存在明显矛盾无法支持明确判断时，对应字段返回空字符串 ""。
7. 输出必须为严格 JSON，不得包含解释或 Markdown 代码块。

输出格式：
{{
  "治则": "规范术语1、规范术语2",
  "治法": "规范术语1、规范术语2"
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

要求：
1. 充分考虑临床症状与各种中医术语别名的映射关系，直接生成最匹配、规范的中医标准治则与治法。
2. 每个属性最多允许填入 2 个填补结果，彼此之间用顿号（、）连接。
3. 输出严格的 JSON，不要包含任何多余文字。

输出：
"""
# 4. 核心工具函数
def clean(x):
    if pd.isna(x):
        return ""
    return str(x).strip()


def is_missing(value):
    if pd.isna(value):
        return True
    return str(value).strip().lower() in MISSING_VALUES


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


# 5. LLM 调用
def call_llm(prompt):
    try:
        resp = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt}
            ],
            temperature=0.0  # 严格限制随机性，关闭思考模式
        )
        # 物理路由指纹审计行：利用 response.model 验证实际运行的物理后端
        print(f" [🔬 物理路由审计] 逻辑请求模型: {MODEL_NAME} | 实际物理运行后端: {resp.model}")
        return resp.choices[0].message.content
    except Exception as e:
        print(f"\n[API Error]: {e}")
        return None


def process_multi_labels_open(raw_text):
    """
    开放生成模式后处理：对模型生成的文本进行顿号清洗，强制控制上限为 2 个
    """
    if not raw_text:
        return ""

    raw_tokens = re.split(r"[、，,；;]", raw_text)
    valid_tokens = []

    for t in raw_tokens:
        token = clean(t)
        if token:
            valid_tokens.append(token)

    # 去重并卡死上限截断前 2 个结果
    unique_tokens = list(dict.fromkeys(valid_tokens))
    return "、".join(unique_tokens[:2])


def predict(row):
    prompt = USER_PROMPT_TEMPLATE.format(
        disease=clean(row.get("疾病")),
        symptom=clean(row.get("症状")),
        pulse=clean(row.get("脉象")),
        tongue=clean(row.get("舌象")),
        entity=clean(row.get("结构化实体")),
        case=clean(row.get("原始医案"))
    )

    out = call_llm(prompt)
    js = safe_json(out)

    if not js:
        return "ERROR_JSON", "ERROR_JSON"

    raw_z = clean(js.get("治则", ""))
    raw_f = clean(js.get("治法", ""))

    # 开放模式下，直接执行去空、去重并强制限制最大数 <= 2
    final_z = process_multi_labels_open(raw_z)
    final_f = process_multi_labels_open(raw_f)

    return final_z, final_f

# 6. 主控制流程
def run():
    print("====== [Step 1] Loading Data ======")
    df_main = pd.read_excel(INPUT_FILE, sheet_name=MAIN_SHEET)
    df_main.columns = [str(c).strip() for c in df_main.columns]

    if "原始医案" in df_main.columns and "症状" in df_main.columns:
        df_main = df_main[df_main["原始医案"].notna() | df_main["症状"].notna()].copy()
    else:
        df_main = df_main.dropna(how="all").copy()

    total_rows = len(df_main)

    if "治则" not in df_main.columns or "治法" not in df_main.columns:
        print(f"\n❌ [ERROR] 在子表中未找到 '治则' 或 '治法' 列！")
        return

    # 使用严格缺失值判定抓取精确控制流索引
    missing_indices = []
    for idx, row in df_main.iterrows():
        if is_missing(row.get("治则")) or is_missing(row.get("治法")):
            missing_indices.append(idx)

    total_missing = len(missing_indices)
    print(f"Dataset Matrix Loaded. Total Rows: {total_rows} | Target Imputation Rows (Missing Only): {total_missing}")

    results_z = list(df_main["治则"].apply(clean))
    results_f = list(df_main["治法"].apply(clean))

    os.makedirs(os.path.dirname(OUTPUT_FILE), exist_ok=True)

    print("\n====== [Step 2] Executing Open Multi-Label Imputation (Max 2) ======")

    for i, idx in enumerate(missing_indices):
        row = df_main.loc[idx]

        z, f = predict(row)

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