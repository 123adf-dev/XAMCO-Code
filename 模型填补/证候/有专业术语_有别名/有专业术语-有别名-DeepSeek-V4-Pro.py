'''有专业证候术语规范'''
import os
import re
import json
import time
import argparse
import pandas as pd
from openai import OpenAI

TARGET_COL = "证候"
MODEL_NAME = "deepseek-v4-pro"   # 若调用失败可改为 "deepseek-v4-pro"
API_BASE_URL = "https://api.deepseek.com/v1"

MAIN_SHEET_NAME = "证候1"
TERM_SHEET_NAME = "证候术语表"

TERM_COL = "术语"
ALIAS_COLS = ["别名1", "别名2", "别名3", "别名4", "别名5"]
DESC_COL = "描述"

AVAILABLE_INPUT_COLUMNS = [
    "原始医案", "症状", "舌象", "脉象", "疾病", "结构化实体"
]
MISSING_STRINGS = {"", "null", "none", "nan", "nat", "缺失", "空", "未知", "未详", "无"}
SYSTEM_PROMPT = """
你是一名资深中医文本辅助整理助手。
你的任务是：根据给定病例信息，对空缺字段“证候”进行补全。

本任务有一个严格要求：
你只能从提供的“证候术语表”的“术语”列中选择一个标准术语作为答案。
不允许自行创造新术语，不允许输出术语表之外的内容。

规则：
1. 只能依据输入中的病例信息判断，不得臆造。
2. 优先参考：症状、舌象、脉象、疾病、结构化实体、原始医案。
3. 可参考术语表中的“别名”和“描述”来帮助理解，但最终输出必须是“术语”列中的标准术语。
4. 若信息不足，或信息之间存在明显矛盾，无法支持明确判断时，请返回空字符串。
5. 只输出一个结果，不要输出多个候选。
6. 输出必须是严格 JSON，不要输出解释，不要加代码块。

输出格式：
{
  "filled_zhenghou": "标准术语"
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
def normalize_text(text):
    text = clean_text(text).lower()
    text = re.sub(r"[，,。；;：:、\s\-\_/\\（）()【】\[\]《》<>“”\"'‘’]+", "", text)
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
def load_term_table(term_df):
    required_cols = [TERM_COL]
    missing_cols = [c for c in required_cols if c not in term_df.columns]
    if missing_cols:
        raise ValueError(f"术语表缺少必要字段：{missing_cols}")
    standard_terms = []
    alias_to_term = {}
    term_desc_map = {}
    for _, row in term_df.iterrows():
        term = clean_text(row.get(TERM_COL, ""))
        if not term:
            continue
        standard_terms.append(term)
        desc = clean_text(row.get(DESC_COL, "")) if DESC_COL in term_df.columns else ""
        term_desc_map[term] = desc
        alias_to_term[normalize_text(term)] = term
        for alias_col in ALIAS_COLS:
            if alias_col in term_df.columns:
                alias = clean_text(row.get(alias_col, ""))
                if alias:
                    alias_to_term[normalize_text(alias)] = term
    seen = set()
    dedup_terms = []
    for t in standard_terms:
        if t not in seen:
            dedup_terms.append(t)
            seen.add(t)
    return dedup_terms, alias_to_term, term_desc_map
def build_term_prompt(standard_terms, term_desc_map, term_df):
    lines = []
    for _, row in term_df.iterrows():
        term = clean_text(row.get(TERM_COL, ""))
        if not term:
            continue
        aliases = []
        for alias_col in ALIAS_COLS:
            if alias_col in term_df.columns:
                alias = clean_text(row.get(alias_col, ""))
                if alias:
                    aliases.append(alias)
        desc = clean_text(row.get(DESC_COL, "")) if DESC_COL in term_df.columns else ""
        part = f"术语: {term}"
        if aliases:
            part += f" | 别名: {'、'.join(aliases)}"
        if desc:
            part += f" | 描述: {desc}"
        lines.append(part)
    return "\n".join(lines)
def postprocess_term_output(filled_text, standard_terms, alias_to_term):
    filled_text = clean_text(filled_text)
    if not filled_text:
        return ""
    if filled_text in standard_terms:
        return filled_text
    norm = normalize_text(filled_text)
    if norm in alias_to_term:
        return alias_to_term[norm]
    matched_terms = []
    for term in standard_terms:
        term_norm = normalize_text(term)
        if norm and (norm in term_norm or term_norm in norm):
            matched_terms.append(term)
    matched_terms = list(dict.fromkeys(matched_terms))
    if len(matched_terms) == 1:
        return matched_terms[0]
    return ""
def call_deepseek_llm(client, user_prompt, term_prompt, standard_terms, alias_to_term):
    try:
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"以下是\"证候术语表\"：\n{term_prompt}\n\n以下是当前待处理样本：\n{user_prompt}\n\n再次强调：- 最终 filled_zhenghou 必须是上面术语表\"术语\"列中的一个标准术语 - 如果不能确定，请返回空字符串 - 请只输出严格 JSON，不要输出任何额外说明"}
            ],
            stream=False,
            extra_body={"thinking": {"type": "disabled"}}   # 禁用思考模式
        )
        raw_text = response.choices[0].message.content or ""
        data = extract_json(raw_text)
        filled = clean_text(data.get("filled_zhenghou", ""))
        filled = postprocess_term_output(filled, standard_terms, alias_to_term)
        return filled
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
def process_fill(df, indices, columns, client, term_prompt, standard_terms, alias_to_term, sleep_seconds=0.2):
    df["证候_模型填补"] = pd.Series("", index=df.index, dtype="string")
    for idx in indices:
        row = df.loc[idx]
        user_prompt = build_user_prompt(row, columns)
        filled = call_deepseek_llm(
            client=client,
            user_prompt=user_prompt,
            term_prompt=term_prompt,
            standard_terms=standard_terms,
            alias_to_term=alias_to_term,
        )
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
    parser = argparse.ArgumentParser(description="参考术语表，使用 DeepSeek-V4-Pro 填补证候（强制禁用思考模式）")
    parser.add_argument("--input_file", required=True, help="输入 Excel 文件路径")
    parser.add_argument("--main_sheet", default=MAIN_SHEET_NAME, help="主表名称，默认 证候1")
    parser.add_argument("--term_sheet", default=TERM_SHEET_NAME, help="术语表名称，默认 证候术语表")
    parser.add_argument("--output_dir", required=True, help="输出目录")
    parser.add_argument("--max_rows", type=int, default=None, help="最多处理多少条缺失记录")
    parser.add_argument("--sleep_seconds", type=float, default=0.2, help="每行请求间隔秒数")
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)
    input_basename = os.path.splitext(os.path.basename(args.input_file))[0]
    # 输出文件名已包含 DeepSeek-V4-Pro
    # output_file = os.path.join(
    #     args.output_dir,
    #     f"{input_basename}_{args.main_sheet}_填补结果(有标准术语)_DeepSeek-V4-Pro.xlsx"
    # )
    output_file = os.path.join(
        args.output_dir,
        "DeepSeek-V4-Pro_有专业术语_有别名_证候.xlsx"
    )
    print("开始初始化 DeepSeek 客户端...")
    client = init_deepseek_client()
    print("DeepSeek 客户端初始化完成。")
    print(f"读取文件：{args.input_file}")
    print(f"读取主表：{args.main_sheet}")
    df = pd.read_excel(args.input_file, sheet_name=args.main_sheet)
    print(f"读取术语表：{args.term_sheet}")
    term_df = pd.read_excel(args.input_file, sheet_name=args.term_sheet)
    if TARGET_COL not in df.columns:
        raise ValueError(f"未找到目标列：{TARGET_COL}")
    missing_required = [c for c in AVAILABLE_INPUT_COLUMNS if c not in df.columns]
    if missing_required:
        raise ValueError(f"以下必要字段不存在：{missing_required}")
    standard_terms, alias_to_term, term_desc_map = load_term_table(term_df)
    term_prompt = build_term_prompt(standard_terms, term_desc_map, term_df)
    print(f"术语表标准术语数：{len(standard_terms)}")
    missing_indices = [idx for idx, value in df[TARGET_COL].items() if is_missing(value)]
    if args.max_rows is not None:
        missing_indices = missing_indices[:args.max_rows]
    print(f"检测到“{TARGET_COL}”缺失记录数：{len(missing_indices)}")
    print(f"使用字段：{AVAILABLE_INPUT_COLUMNS}")
    print(f"调用模型：{MODEL_NAME}")
    print("思考模式：已禁用 (extra_body={'thinking': {'type': 'disabled'}})，未设置 reasoning_effort 等参数。")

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
        term_prompt=term_prompt,
        standard_terms=standard_terms,
        alias_to_term=alias_to_term,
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