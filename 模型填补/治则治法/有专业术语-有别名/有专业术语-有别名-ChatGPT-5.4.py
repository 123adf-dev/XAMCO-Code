# -*- coding: utf-8 -*-
"""
Project: TCM Treatment Principle & Method Inference (SCI-Grade Multi-Label Imputation)
Path: /home/tengzhaohang/HQD/demo/模型填补/治则治法/有专业术语-有别名/有专业术语-有别名-ChatGPT-5.4.py
Version: Multi-Label Mode (Enforced Constraint <= 2 Words, New Gateway responses.create Protocol)
"""

import os
import re
import json
import time
import argparse
import pandas as pd
from openai import OpenAI

# 1. 全局配置与消融对照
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
2. 可参考术语表中的“别名”来帮助理解，但最终输出必须是标准术语。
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
# 3. 基础工具函数与映射对齐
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
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        raise ValueError("未找到 API_KEY (OPENAI_API_KEY / DEEPSEEK_API_KEY)")

    base_url = os.environ.get("OPENAI_BASE_URL", "[https://jeniya.cn/v1](https://jeniya.cn/v1)")
    return OpenAI(api_key=api_key, base_url=base_url, timeout=120.0)
def load_term_table(term_df):
    """
    100% 对齐物理行隔离（idx <= 34 为治则，余下为治法）与正则别名抓取
    """
    principles = []
    methods = []
    alias_map = {}
    term_col_idx = 1
    alias_pattern = re.compile(r"^治法\d+$")

    for idx, row in term_df.iterrows():
        main = clean_text(row.iloc[term_col_idx])
        if not main:
            continue

        if idx <= 34:
            principles.append(main)
        else:
            methods.append(main)

        alias_map[normalize_text(main)] = main

        for col in term_df.columns:
            if alias_pattern.match(str(col).strip()):
                alias = clean_text(row[col])
                if alias:
                    alias_map[normalize_text(alias)] = main

    return sorted(list(set(principles))), sorted(list(set(methods))), alias_map
def postprocess_term_output(raw_text, standard_list, alias_map):
    if not raw_text:
        return ""
    raw_tokens = re.split(r"[、，,；;]", raw_text)
    processed = []
    for t in raw_tokens:
        token = clean_text(t)
        if not token:
            continue
        norm = normalize_text(token)
        if norm in alias_map:
            final_token = alias_map[norm]
        else:
            final_token = token

        if final_token in standard_list:
            processed.append(final_token)

    processed = list(dict.fromkeys(processed))
    return "、".join(processed[:2])
# 4. LLM 调用层
def call_openai_llm(client, user_prompt):
    try:
        response = client.responses.create(
            model=MODEL_NAME,
            input=user_prompt,
        )
        raw_text = response.output_text or ""
        print(f" [🔬 物理路由审计] 逻辑请求模型: {MODEL_NAME} | 协议通道: responses.create")
        return raw_text
    except Exception as e:
        print("调用失败：", str(e))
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
def main():
    parser = argparse.ArgumentParser(description="参考术语表，使用新中转协议填补治则治法")
    parser.add_argument("--input_file", required=True, help="输入 Excel 文件路径")
    parser.add_argument("--main_sheet", default=MAIN_SHEET_NAME, help="主表名称")
    parser.add_argument("--term_sheet", default=TERM_SHEET_NAME, help="术语表名称")
    parser.add_argument("--output_dir", required=True, help="输出目录")
    parser.add_argument("--max_rows", type=int, default=None, help="最多处理多少条记录")
    parser.add_argument("--sleep_seconds", type=float, default=0.2, help="请求间隔秒数")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)
    output_file = os.path.join(args.output_dir, "ChatGPT-5.4_有专业术语_有别名_治则治法.xlsx")

    print("开始初始化 OpenAI 客户端...")
    client = init_openai_client()
    print("OpenAI 客户端初始化完成。")

    df = pd.read_excel(args.input_file, sheet_name=args.main_sheet)
    term_df = pd.read_excel(args.input_file, sheet_name=args.term_sheet)

    df.columns = [str(c).strip() for c in df.columns]
    term_df.columns = [str(c).strip() for c in term_df.columns]

    principles, methods, alias_map = load_term_table(term_df)

    # 完美收拢：直接原地高效构建文本 Prompt 空间，防止未定义错误
    p_prompt = "\n".join([f"- {t}" for t in principles])
    m_prompt = "\n".join([f"- {t}" for t in methods])

    print(f"[📊 空间审计] 治则池大小: {len(principles)} 词 | 治法池大小: {len(methods)} 词")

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
        # 精准传参：将 p_prompt 和 m_prompt 完美代入模板
        user_prompt = build_user_prompt(row, p_prompt, m_prompt)

        # 构建发送给大模型的完整输入包裹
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
        raw_out = call_openai_llm(client=client, user_prompt=full_input)
        data = extract_json(raw_out)

        if not raw_out or (data.get("治则") == "" and data.get("治法") == ""):
            z, f = "ERROR_JSON", "ERROR_JSON"
        else:
            raw_z = clean_text(data.get("治则", ""))
            raw_f = clean_text(data.get("治法", ""))
            z = postprocess_term_output(raw_z, principles, alias_map)
            f = postprocess_term_output(raw_f, methods, alias_map)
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