import os
import re
import json
import time
import argparse
import pandas as pd
from openai import OpenAI
TARGET_COL = "证候"
MODEL_NAME = "deepseek-v4-pro"
API_BASE_URL = "https://api.deepseek.com/v1"
MAIN_SHEET_NAME = "证候1"
TERM_SHEET_NAME = "证候术语表"  # 仅作参考，不强制
ALIAS_COLS = ["别名1", "别名2", "别名3", "别名4", "别名5"]
AVAILABLE_INPUT_COLUMNS = [
    "原始医案",
    "症状",
    "舌象",
    "脉象",
    "疾病",
    "结构化实体",
]

MISSING_STRINGS = {"", "null", "none", "nan", "nat", "缺失", "空", "未知", "未详", "无"}

# V2：无专业术语 + 有别名
SYSTEM_PROMPT = """
你是一名资深中医文本辅助整理助手。
你的任务是：根据给定病例信息，对空缺字段“证候”进行补全。

本任务允许自由生成证候名称，但可以参考提供的“证候术语表”中的别名来帮助理解。

规则：
1. 只能依据输入中的病例信息判断，不得凭空臆造。
2. 优先参考：症状、舌象、脉象、疾病、结构化实体、原始医案。
3. 可参考术语表中的“别名”来辅助语义理解，但不作为输出约束。
4. 若信息不足或冲突严重，请返回空字符串。
5. 输出一个最合适、最简洁的中文证候名称。
6. 输出必须是严格 JSON，不要解释，不要代码块。

输出格式：
{
  "filled_zhenghou": "证候名称"
}
""".strip()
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


def load_alias_table(term_df):
    alias_map = {}
    for _, row in term_df.iterrows():
        term = clean_text(row.get("术语", ""))
        if not term:
            continue
        for alias_col in ALIAS_COLS:
            if alias_col in term_df.columns:
                alias = clean_text(row.get(alias_col, ""))
                if alias:
                    alias_map[alias] = term
    return alias_map
def build_user_prompt(row, columns, alias_map=None):
    fields = []
    for col in columns:
        if col in row.index and not is_missing(row[col]):
            fields.append(f"{col}: {clean_text(row[col])}")

    fields_text = "\n".join(fields) if fields else "无可用字段"

    alias_text = ""
    if alias_map:
        alias_entries = [f"{k} -> {v}" for k, v in alias_map.items()]
        alias_text = "\n参考别名映射:\n" + "\n".join(alias_entries)

    return f"请根据以下病例信息补全“{TARGET_COL}”：\n\n{fields_text}{alias_text}"


def call_deepseek_llm(client, user_prompt):
    try:
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt}
            ],
            stream=False,
            extra_body={"thinking": {"type": "disabled"}}
        )
        raw_text = response.choices[0].message.content or ""
        data = extract_json(raw_text)
        return clean_text(data.get("filled_zhenghou", ""))

    except Exception as e:
        print("调用失败：", str(e))
        return ""
def process_fill(df, indices, columns, client, alias_map=None, sleep_seconds=0.2):
    df["证候_模型填补"] = pd.Series("", index=df.index, dtype="string")

    for idx in indices:
        row = df.loc[idx]
        user_prompt = build_user_prompt(row, columns, alias_map)

        filled = call_deepseek_llm(client, user_prompt)

        df.loc[idx, "证候_模型填补"] = filled

        if filled:
            print(f"第 {idx} 行 -> 填补结果：{filled}")
        else:
            print(f"第 {idx} 行 -> 未填补")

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
    parser = argparse.ArgumentParser(description="DeepSeek-V4-Pro 无术语约束 + 别名提示填补证候")
    parser.add_argument("--input_file", required=True, help="输入 Excel 文件路径")
    parser.add_argument("--main_sheet", default=MAIN_SHEET_NAME)
    parser.add_argument("--term_sheet", default=TERM_SHEET_NAME)
    parser.add_argument("--output_dir", required=True)
    parser.add_argument("--max_rows", type=int, default=None)
    parser.add_argument("--sleep_seconds", type=float, default=0.2)

    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    output_file = os.path.join(
        args.output_dir,
        "DeepSeek-V4-Pro_无专业术语_有别名_证候.xlsx"
    )
    print("初始化 DeepSeek 客户端...")
    client = init_deepseek_client()

    df = pd.read_excel(args.input_file, sheet_name=args.main_sheet)
    term_df = pd.read_excel(args.input_file, sheet_name=args.term_sheet)

    alias_map = load_alias_table(term_df)

    missing_indices = [idx for idx, v in df[TARGET_COL].items() if is_missing(v)]
    if args.max_rows:
        missing_indices = missing_indices[:args.max_rows]

    print(f"缺失样本数：{len(missing_indices)}")
    print(f"使用模型：{MODEL_NAME}")
    if missing_indices:
        df = process_fill(
            df,
            missing_indices,
            AVAILABLE_INPUT_COLUMNS,
            client,
            alias_map,
            args.sleep_seconds
        )
    else:
        print("无缺失值，直接输出。")
    df = build_final_columns(df)
    keep_cols = [
        "疾病", "症状", "脉象", "证候", "舌象",
        "结构化实体", "原始医案",
        "证候_原始是否缺失", "证候_模型填补", "证候_最终值"
    ]
    final_df = df[[c for c in keep_cols if c in df.columns]].copy()
    final_df.to_excel(output_file, index=False)
    print(f"结果已保存：{output_file}")
if __name__ == "__main__":
    main()