'''无专业术语-无别名'''
# deepseek_free_fill.py
"""
使用 DeepSeek-V4-Pro 模型（无术语表约束）自由填补证候字段
强制禁用思考模式，逻辑与 GPT 版本完全一致
环境变量：DEEPSEEK_API_KEY
依赖：pip install openai pandas openpyxl
"""
import os
import re
import json
import time
import argparse
import pandas as pd
from openai import OpenAI

TARGET_COL = "证候"
MODEL_NAME = "deepseek-v4-pro"          # 官方接受的名称
API_BASE_URL = "https://api.deepseek.com/v1"

AVAILABLE_INPUT_COLUMNS = [
    "原始医案", "症状", "舌象", "脉象", "疾病", "结构化实体"
]

MISSING_STRINGS = {"", "null", "none", "nan", "nat", "缺失", "空", "未知", "未详", "无"}

SYSTEM_PROMPT = """
你是一名资深中医文本辅助整理助手。
你的任务是：根据给定病例信息，对空缺字段“证候”进行补全。

请您严格按照下列要求，进行正确严谨填补：
1. 只能依据输入中的病例信息判断，不得臆造。
2. 优先参考：症状、舌象、脉象、疾病、结构化实体、原始医案。
3. 若信息不足，或信息之间存在明显矛盾，无法支持明确判断时，请返回空字符串。
4. 若可以判断，只返回一个最合适、最简洁、最规范的中文证候名称。
5. 输出必须是严格 JSON，不要输出解释，不要加代码块。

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
        pass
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
def call_deepseek_llm(client, user_prompt):
    full_prompt = f"""
{SYSTEM_PROMPT}

以下是当前待处理样本：

{user_prompt}

请只输出严格 JSON，不要输出任何额外说明。
""".strip()

    try:
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": full_prompt}
            ],
            stream=False,
            extra_body={"thinking": {"type": "disabled"}}   # 禁用思考模式
        )
        raw_text = response.choices[0].message.content or ""
        data = extract_json(raw_text)
        return clean_text(data.get("filled_zhenghou", ""))
    except Exception as e:
        print("调用失败：", str(e))
        return ""


def build_user_prompt(row, columns):
    fields = []
    for col in columns:
        if col in row.index and not is_missing(row[col]):
            fields.append(f"{col}: {clean_text(row[col])}")
    fields_text = "\n".join(fields) if fields else "无可用字段"
    return f"请根据以下病例信息补全“{TARGET_COL}”：\n\n{fields_text}"


def process_fill(df, indices, columns, client, sleep_seconds=0.2):
    df["证候_模型填补"] = pd.Series("", index=df.index, dtype="string")

    for idx in indices:
        row = df.loc[idx]
        user_prompt = build_user_prompt(row, columns)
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
    parser = argparse.ArgumentParser(description="使用 DeepSeek-V4-Pro（无术语表）填补证候，禁用思考模式")
    parser.add_argument("--input_file", required=True, help="输入 Excel 文件路径")
    parser.add_argument("--sheet_name", default="证候1", help="工作表名")
    parser.add_argument("--output_dir", required=True, help="输出目录")
    parser.add_argument("--max_rows", type=int, default=None, help="最多处理多少条缺失记录")
    parser.add_argument("--sleep_seconds", type=float, default=0.2, help="每行请求间隔秒数")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    input_basename = os.path.splitext(os.path.basename(args.input_file))[0]
    output_file = os.path.join(
        args.output_dir,
        "DeepSeek-V4-Pro_无专业术语_无别名_证候.xlsx"
    )


    print("开始初始化 DeepSeek 客户端...")
    client = init_deepseek_client()
    print("DeepSeek 客户端初始化完成。")

    print(f"读取文件：{args.input_file}")
    print(f"读取工作表：{args.sheet_name}")
    df = pd.read_excel(args.input_file, sheet_name=args.sheet_name)

    if TARGET_COL not in df.columns:
        raise ValueError(f"未找到目标列：{TARGET_COL}")

    missing_required = [c for c in AVAILABLE_INPUT_COLUMNS if c not in df.columns]
    if missing_required:
        raise ValueError(f"以下必要字段不存在：{missing_required}")

    missing_indices = [idx for idx, value in df[TARGET_COL].items() if is_missing(value)]
    if args.max_rows is not None:
        missing_indices = missing_indices[:args.max_rows]

    print(f"检测到“{TARGET_COL}”缺失记录数：{len(missing_indices)}")
    print(f"使用字段：{AVAILABLE_INPUT_COLUMNS}")
    print(f"调用模型：{MODEL_NAME}")
    print("思考模式：已禁用 (extra_body={'thinking': {'type': 'disabled'}})")

    if not missing_indices:
        print("没有缺失值，程序结束。")
        df["证候_原始是否缺失"] = "否"
        df["证候_模型填补"] = pd.Series("", index=df.index, dtype="string")
        df["证候_最终值"] = df[TARGET_COL].astype("string")
        df.to_excel(output_file, index=False)
        return

    df = process_fill(
        df=df,
        indices=missing_indices,
        columns=AVAILABLE_INPUT_COLUMNS,
        client=client,
        sleep_seconds=args.sleep_seconds,
    )

    df = build_final_columns(df)

    keep_cols = [
        "疾病", "症状", "脉象", "证候", "舌象", "结构化实体", "原始医案",
        "证候_原始是否缺失", "证候_模型填补", "证候_最终值"
    ]

    final_df = df[[c for c in keep_cols if c in df.columns]].copy()
    final_df.to_excel(output_file, index=False)

    print(f"\n结果已保存：{output_file}")
    print("处理完成。")


if __name__ == "__main__":
    main()