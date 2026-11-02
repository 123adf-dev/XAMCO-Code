# -*- coding: utf-8 -*-
"""
Project: TCM Treatment Principle & Method Inference (SCI-Grade Multi-Label Imputation)
Path: /home/tengzhaohang/HQD/demo/模型填补/治则治法/有专业术语-无别名/有专业术语-无别名-ChatGPT-5.4.py
Version: Multi-Label Mode (Enforced Constraint <= 2 Words, NO Alias Mapping, Enforced responses.create Protocol)
"""

import os
import re
import json
import time
import argparse
import pandas as pd
from openai import OpenAI
# 1. 全局配置
MODEL_NAME = "gpt-5.4"  # 绝对锁死消融变量，全程保持纯净
MAIN_SHEET_NAME = "治法1"
TERM_SHEET_NAME = "治法术语表"
AVAILABLE_INPUT_COLUMNS = [
    "原始医案",
    "症状",
    "舌象",
    "脉象",
    "疾病",
    "结构化实体",
]

MISSING_STRINGS = {"", "null", "none", "nan", "nat", "缺失", "空", "未知", "未详", "无", "error_json"}

# 2. SYSTEM_PROMPT
SYSTEM_PROMPT = """
你是一名资深中医文本辅助整理助手。
你的任务是：根据给定病例信息，对空缺字段“治则”与“治法”进行联合补全。

本任务有两个极其严格的空间域约束（Label Domain Constraints）：
1. 【治则】字段：必须且只能从提供的“候选【治则】列表”中选择。
2. 【治法】字段：必须且只能从提供的“候选【治法】列表”中选择。

临床复合输出规则（多法并用约束）：
1. 允许根据病例复杂程度输出复合结果。每个字段可包含 1 至 2 个术语。
2. 绝对不允许超过 2 个术语。如果最匹配的术语有多个，请按临床重要性降序排列，最多保留 2 个。
3. 多个术语之间必须严格使用顿号（、）进行拼接隔开，例如：“标本兼治、祛邪扶正” 或 “降逆平喘、化痰止咳”。
4. 绝对不允许将治法术语填入治则字段，也绝对不允许将治则术语填入治法字段。

规则：
1. 只能依据输入中的病例信息判断，不得臆造。
2. 最终输出必须是给定候选列表中的标准术语，不得有任何形式的文字变形、别名、俗称或缩写。
3. 若信息严重不足或存在明显矛盾无法支持明确判断时，对应字段返回空字符串 ""。
4. 输出必须是严格 JSON，不要输出解释，不要加代码块。

输出格式：
{{
  "治则": "术语1、术语2",
  "治法": "术语1、术语2"
}}
""".strip()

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
# 3. 基础工具函数与映射对齐矩阵引擎（无别名版：彻底斩断别名加载）

def is_missing(value):
    if pd.isna(value):
        return True
    return str(value).strip().lower() in MISSING_STRINGS
def clean_text(value):
    if pd.isna(value):
        return ""
    text = str(value).strip()
    text = re.sub(r"\s+", " ", text)
    return text
def normalize_text(text):
    text = clean_text(text).lower()
    text = re.sub(r"[，,。；;：:、\s\-\_/\\（）()【】\[\]《》<>“”\"'‘’]+", "", text)
    return text
def extract_json(text):
    if not text:
        return {"治则": "", "治法": ""}
    text = text.strip()
    text = re.sub(r"^```json\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^```\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except Exception:
        pass
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except:
            pass
    return {"治则": "", "治法": ""}
def init_openai_client():
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise ValueError("未找到 API_KEY (DEEPSEEK_API_KEY / OPENAI_API_KEY)")

    base_url = os.environ.get("OPENAI_BASE_URL", "[https://ai.amaxsmp.com/v1](https://ai.amaxsmp.com/v1)")
    return OpenAI(api_key=api_key, base_url=base_url, timeout=120.0)
def load_term_table(term_df):
    """
    消融机制控制：有术语-无别名加载
    只提取第二列“治法名称”的标准词，彻底不加载任何别名列。
    """
    principles = []
    methods = []
    term_col_idx = 1  # 锁定第二列“治法名称”为标准词

    for idx, row in term_df.iterrows():
        main = clean_text(row.iloc[term_col_idx])
        if not main:
            continue

        if idx <= 34:
            principles.append(main)
        else:
            methods.append(main)

    return sorted(list(set(principles))), sorted(list(set(methods)))
def postprocess_term_output(raw_text, standard_list):
    """
    消融机制控制：无别名后处理
    直接拿原词在标准池中进行校验，模型若输出别名将直接因为无法命中而被过滤抛弃。
    """
    if not raw_text:
        return ""
    raw_tokens = re.split(r"[、，,；;]", raw_text)
    processed = []
    for t in raw_tokens:
        token = clean_text(t)
        if not token:
            continue

        if token in standard_list:
            processed.append(token)

    processed = list(dict.fromkeys(processed))
    return "、".join(processed[:2])
# 4. LLM 调用层（升级为标准新中转站专用的 responses.create 协议）
def call_openai_llm(client, full_input):
    try:
        #彻底丢弃 client.chat.completions，无缝切换responses 协议
        response = client.responses.create(
            model=MODEL_NAME,
            input=full_input,
        )
        raw_text = response.output_text or ""
        print(f" [🔬 物理路由审计] 逻辑请求模型: {MODEL_NAME} | 协议通道: responses.create")
        return raw_text
    except Exception as e:
        print(f"\n[API Error]: {e}")
        return ""
def build_user_prompt(row, p_prompt, m_prompt):
    disease = clean_text(row.get("疾病"))
    symptom = clean_text(row.get("症状"))
    pulse = clean_text(row.get("脉象"))
    tongue = clean_text(row.get("舌象"))
    entity = clean_text(row.get("结构化实体"))
    case = clean_text(row.get("原始医案"))

    return USER_PROMPT_TEMPLATE.format(
        disease=disease, symptom=symptom, pulse=pulse,
        tongue=tongue, entity=entity, case=case,
        principles=p_prompt, methods=m_prompt
    )
# 5. 主控制流程
def main():
    parser = argparse.ArgumentParser(description="参考术语表，使用新中转协议进行无别名消融填补")
    parser.add_argument("--input_file", required=True, help="输入 Excel 文件路径")
    parser.add_argument("--main_sheet", default=MAIN_SHEET_NAME, help="主表名称")
    parser.add_argument("--term_sheet", default=TERM_SHEET_NAME, help="术语表名称")
    parser.add_argument("--output_dir", required=True, help="输出目录")
    parser.add_argument("--max_rows", type=int, default=None, help="最多处理多少条记录")
    parser.add_argument("--sleep_seconds", type=float, default=0.2, help="请求间隔秒数")
    args = parser.parse_args()
    os.makedirs(args.output_dir, exist_ok=True)
    output_file = os.path.join(args.output_dir, "ChatGPT-5.4_有专业术语_无别名_治则治法.xlsx")
    print("开始初始化 OpenAI 客户端...")
    client = init_openai_client()
    print("OpenAI 客户端初始化完成。")

    df = pd.read_excel(args.input_file, sheet_name=args.main_sheet)
    term_df = pd.read_excel(args.input_file, sheet_name=args.term_sheet)

    df.columns = [str(c).strip() for c in df.columns]
    term_df.columns = [str(c).strip() for c in term_df.columns]

    #消融控制：只接收标准词列表，不加载任何别名列
    principles, methods = load_term_table(term_df)

    p_prompt = "\n".join([f"- {t}" for t in principles])
    m_prompt = "\n".join([f"- {t}" for t in methods])

    print(f"[📊 空间审计] 治则池大小: {len(principles)} 词 | 治法池大小: {len(methods)} 词 (已彻底关闭别名检索)")

    missing_indices = []
    for idx, row in df.iterrows():
        if clean_text(row.get("治则")) == "" or clean_text(row.get("治法")) == "":
            missing_indices.append(idx)

    if args.max_rows is not None:
        missing_indices = missing_indices[:args.max_rows]

    total_missing = len(missing_indices)
    print(f"检测到缺失记录数：{total_missing} | 调用模型：{MODEL_NAME}")

    results_z = list(df["治则"].apply(clean_text))
    results_f = list(df["治法"].apply(clean_text))

    for i, idx in enumerate(missing_indices):
        row = df.loc[idx]
        user_prompt = build_user_prompt(row, p_prompt, m_prompt)

        # 完美拼接长 Prompt 扁平报文注入包裹，穿透长文本大包
        full_input = f"""
{SYSTEM_PROMPT}

以下是“候选【治则】术语列表”：
{p_prompt}

以下是“候选【治法】术语列表”：
{m_prompt}

以下是当前待处理样本：
{user_prompt}

再次强调：请只输出严格 JSON，不要输出任何额外说明。
""".strip()
        raw_out = call_openai_llm(client=client, full_input=full_input)
        data = extract_json(raw_out)
        if not raw_out or (data.get("治则") == "" and data.get("治法") == ""):
            z, f = "ERROR_JSON", "ERROR_JSON"
        else:
            raw_z = clean_text(data.get("治则", ""))
            raw_f = clean_text(data.get("治法", ""))
            # 消融控制：直接使用无别名过滤函数
            z = postprocess_term_output(raw_z, principles)
            f = postprocess_term_output(raw_f, methods)
        results_z[df.index.get_loc(idx)] = z
        results_f[df.index.get_loc(idx)] = f
        print(f"[{i + 1}/{total_missing}] (RowIndex: {idx}) -> 治则: {z} | 治法: {f}")
        time.sleep(args.sleep_seconds)
    df["治则_模型"] = results_z
    df["治法_模型"] = results_f
    keep_cols = ["疾病", "症状", "治则", "治法", "脉象", "舌象", "结构化实体", "原始医案", "治则_模型", "治法_模型"]
    final_df = df[[c for c in keep_cols if c in df.columns]].copy()
    final_df.to_excel(output_file, index=False)
    print(f"\n结果已保存：{output_file}\n处理完成。")
if __name__ == "__main__":
    main()