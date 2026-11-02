import os
import re
import json
import time
import argparse
import pandas as pd
from openai import OpenAI
# 基本配置
TARGET_COL = "证候"
MODEL_NAME = "deepseek-v4-pro"
API_BASE_URL = "https://api.deepseek.com/v1"

MAIN_SHEET_NAME = "证候1"
TERM_SHEET_NAME = "证候术语表"

TERM_COL = "术语"

AVAILABLE_INPUT_COLUMNS = [
    "原始医案",
    "症状",
    "舌象",
    "脉象",
    "疾病",
    "结构化实体",
]

MISSING_STRINGS = {"", "null", "none", "nan", "nat", "缺失", "空", "未知", "未详", "无"}
SYSTEM_PROMPT = """
你是一名资深中医文本辅助整理助手。
你的任务是：根据给定病例信息，对空缺字段“证候”进行补全。

本任务有一个严格要求：
你只能从提供的“证候术语列表”中选择一个标准术语作为答案。
不允许自行创造新术语，不允许输出列表之外的内容。

规则：
1. 只能依据输入中的病例信息判断，不得臆造。
2. 优先参考：症状、舌象、脉象、疾病、结构化实体、原始医案。
3. 若信息不足或矛盾，返回空字符串。
4. 只输出一个结果。
5. 输出必须是严格 JSON，不要解释，不要代码块。

输出格式：
{
  "filled_zhenghou": "标准术语"
}
""".strip()
# 工具函数
def is_missing(value):
    if pd.isna(value):
        return True
    return str(value).strip().lower() in MISSING_STRINGS


def clean_text(value):
    if pd.isna(value):
        return ""
    return re.sub(r"\s+", " ", str(value).strip())


def extract_json(text):
    if not text:
        return {"filled_zhenghou": ""}

    text = text.strip()
    text = re.sub(r"^```json\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^```\s*", "", text)
    text = re.sub(r"\s*```$", "", text)

    try:
        return json.loads(text)
    except Exception:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if match:
            return json.loads(match.group(0))

    return {"filled_zhenghou": ""}
def init_deepseek_client():
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        raise ValueError("未找到 DEEPSEEK_API_KEY")

    return OpenAI(
        api_key=api_key,
        base_url=API_BASE_URL,
        timeout=60.0,
    )
# 术语表（无别名版本）
def load_term_table(term_df):
    if TERM_COL not in term_df.columns:
        raise ValueError("术语表缺少‘术语’列")

    standard_terms = []

    for _, row in term_df.iterrows():
        term = clean_text(row.get(TERM_COL, ""))
        if term:
            standard_terms.append(term)

    return list(dict.fromkeys(standard_terms))


def build_term_prompt(standard_terms):
    return "\n".join([f"- {t}" for t in standard_terms])


def validate_term_output(text, standard_term_set):
    text = clean_text(text)
    return text if text in standard_term_set else ""
# Prompt 构建
def build_user_prompt(row, columns):
    fields = []

    for col in columns:
        if col in row.index and not is_missing(row[col]):
            fields.append(f"{col}: {clean_text(row[col])}")

    fields_text = "\n".join(fields) if fields else "无可用字段"

    return f"请根据以下病例信息补全“{TARGET_COL}”：\n\n{fields_text}"
# LLM 调用
def call_deepseek_llm(client, user_prompt, term_prompt, standard_term_set):
    full_prompt = f"""
{SYSTEM_PROMPT}

以下是可选“证候术语列表”：
{term_prompt}

待处理病例：
{user_prompt}

请只输出 JSON。
""".strip()

    try:
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": full_prompt}
            ],
            stream=False,
            extra_body={"thinking": {"type": "disabled"}}
        )

        raw = response.choices[0].message.content or ""
        data = extract_json(raw)

        filled = data.get("filled_zhenghou", "")
        return validate_term_output(filled, standard_term_set)

    except Exception as e:
        print("调用失败:", e)
        return ""
#主流程
def process_fill(df, indices, columns, client, term_prompt, standard_term_set, sleep_seconds=0.2):
    df["证候_模型填补"] = ""

    for idx in indices:
        row = df.loc[idx]

        user_prompt = build_user_prompt(row, columns)
        result = call_deepseek_llm(client, user_prompt, term_prompt, standard_term_set)

        df.loc[idx, "证候_模型填补"] = result

        print(f"{idx} -> {result if result else '未填补'}")

        time.sleep(sleep_seconds)

    return df
def build_final_columns(df):
    df["证候_原始是否缺失"] = df[TARGET_COL].apply(lambda x: "是" if is_missing(x) else "否")
    df["证候_最终值"] = df[TARGET_COL].astype("string")

    for idx, row in df.iterrows():
        if is_missing(row[TARGET_COL]):
            df.loc[idx, "证候_最终值"] = clean_text(row.get("证候_模型填补", ""))
    return df
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_file", required=True)
    parser.add_argument("--main_sheet", default=MAIN_SHEET_NAME)
    parser.add_argument("--term_sheet", default=TERM_SHEET_NAME)
    parser.add_argument("--output_dir", required=True)
    parser.add_argument("--max_rows", type=int, default=None)
    parser.add_argument("--sleep_seconds", type=float, default=0.2)
    args = parser.parse_args()
    os.makedirs(args.output_dir, exist_ok=True)
    output_file = os.path.join(
        args.output_dir,
        "DeepSeek-V4-Pro_有专业术语_无别名_证候.xlsx"
    )

    print("初始化 DeepSeek ...")
    client = init_deepseek_client()

    df = pd.read_excel(args.input_file, sheet_name=args.main_sheet)
    term_df = pd.read_excel(args.input_file, sheet_name=args.term_sheet)

    standard_terms = load_term_table(term_df)
    standard_term_set = set(standard_terms)
    term_prompt = build_term_prompt(standard_terms)

    missing_indices = [i for i, v in df[TARGET_COL].items() if is_missing(v)]

    if args.max_rows:
        missing_indices = missing_indices[:args.max_rows]

    print("缺失数量:", len(missing_indices))
    print("术语数量:", len(standard_terms))

    if missing_indices:
        df = process_fill(
            df,
            missing_indices,
            AVAILABLE_INPUT_COLUMNS,
            client,
            term_prompt,
            standard_term_set,
            args.sleep_seconds
        )

    df = build_final_columns(df)
    df.to_excel(output_file, index=False)
    print("完成:", output_file)
if __name__ == "__main__":
    main()