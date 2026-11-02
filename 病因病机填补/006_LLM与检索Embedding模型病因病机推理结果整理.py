"""
功能：
1. 读取004阶段5个LLM在固定检索Embedding模型 Qwen3-Embedding-8B 条件下生成的病因病机推理结果
2. 汇总：5个LLM × 1个检索Embedding模型 × 187个完整病因病机医案 = 共935条推理结果
3. 验证：LLM数量、检索Embedding模型数量、目标医案数量、每组记录数、唯一性、任务状态
4. 建立5组实验条件：LLM × 检索Embedding模型
5. 建立统一实验结果长表
6. 建立LLM × 检索Embedding模型完整性矩阵
7. 输出统一数据文件，为后续病因病机语义评价及LLM组合分析提供数据基础。
"""
import os
import pandas as pd

# 一、路径配置
BASE_DIR = "/home/tengzhaohang/HQD"
INPUT_DIR = os.path.join(BASE_DIR, "out_data", "out(病因病机填补)", "004_API_LLM结果")
OUTPUT_DIR = os.path.join(BASE_DIR, "out_data", "out(病因病机填补)", "006_LLM与检索Embedding模型")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# 二、实验参数
EXPECTED_LLM_COUNT = 5
EXPECTED_RETRIEVAL_EMBEDDING_COUNT = 1
EXPECTED_CASE_COUNT = 187
EXPECTED_ROWS_PER_CONDITION = 187
EXPECTED_TOTAL_ROWS = 935

EXPECTED_MODELS = [
    "deepseek-v4-pro",
    "gemini-3.8-flash",
    "glm-5.3-flash",
    "gpt-5.5",
    "qwen3.8-max"
]
EXPECTED_RETRIEVAL_EMBEDDING_MODELS = ["Qwen3-Embedding-8B"]

# 三、输入文件
MODEL_FILES = {
    "deepseek-v4-pro": "004_deepseek-v4-pro_病因病机推理结果.xlsx",
    "gemini-3.8-flash": "004_gemini-3.8-flash_病因病机推理结果.xlsx",
    "glm-5.3-flash": "004_glm-5.3-flash_病因病机推理结果.xlsx",
    "gpt-5.5": "004_gpt-5.5_病因病机推理结果.xlsx",
    "qwen3.8-max": "004_qwen3.8-max_病因病机推理结果.xlsx"
}

# 四、辅助函数
def safe_text(value):
    """统一处理Excel空值。"""
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()

def build_task_key(df):
    """建立实验任务唯一键：LLM + Fold + 检索Embedding模型 + 目标ID"""
    return (
        df["模型"].astype(str).str.strip() + "||" +
        df["Fold"].astype(str).str.strip() + "||" +
        df["检索Embedding模型"].astype(str).str.strip() + "||" +
        df["目标ID"].astype(str).str.strip()
    )

# 五、读取单个LLM结果
def load_one_model(model_name, filename):
    filepath = os.path.join(INPUT_DIR, filename)
    print(f"读取模型：{model_name}")
    print(f"文件：{filepath}")
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"输入文件不存在：{filepath}")

    df = pd.read_excel(filepath)

    if "Retriever" in df.columns:
        df = df.rename(columns={"Retriever": "检索Embedding模型"})
    elif "文本向量模型" in df.columns:
        df = df.rename(columns={"文本向量模型": "检索Embedding模型"})

    required_columns = [
        "模型", "Fold", "检索Embedding模型", "目标ID", "目标医案名",
        "预测病因病机", "真实病因病机", "原始输出", "输出长度", "任务状态"
    ]
    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        raise ValueError(f"{model_name}缺少字段：{missing}")

    for col in ["模型", "检索Embedding模型", "目标ID", "目标医案名", "任务状态"]:
        df[col] = df[col].apply(safe_text)

    model_values = sorted(df["模型"].unique().tolist())
    if model_values != [model_name]:
        raise ValueError(f"{model_name}文件中的“模型”字段异常：{model_values}")

    embedding_values = sorted(df["检索Embedding模型"].unique().tolist())
    expected_embedding_values = sorted(EXPECTED_RETRIEVAL_EMBEDDING_MODELS)
    if embedding_values != expected_embedding_values:
        raise ValueError(f"{model_name}文件中的“检索Embedding模型”异常：{embedding_values}；期望：{expected_embedding_values}")

    if len(df) != EXPECTED_ROWS_PER_CONDITION:
        raise ValueError(f"{model_name}记录数异常：{len(df)}；期望：{EXPECTED_ROWS_PER_CONDITION}")

    case_count = df["目标ID"].nunique()
    if case_count != EXPECTED_CASE_COUNT:
        raise ValueError(f"{model_name}目标医案数量异常：{case_count}；期望：{EXPECTED_CASE_COUNT}")

    duplicate_count = build_task_key(df).duplicated().sum()
    if duplicate_count > 0:
        raise ValueError(f"{model_name}存在重复任务：{duplicate_count}条")
    print(f"记录数：{len(df)}")
    print(f"目标医案数：{case_count}")
    print(f"检索Embedding模型：{embedding_values}")
    print(f"重复任务：{duplicate_count}")
    return df
# 六、读取全部LLM结果
def load_all_models():
    data_list = []
    for model_name, filename in MODEL_FILES.items():
        df = load_one_model(model_name, filename)
        data_list.append(df)
    combined = pd.concat(data_list, ignore_index=True)
    return combined
# 七、整体结构检查
def check_overall_structure(df):
    print("整体结构检查")
    total = len(df)
    print(f"总记录数：{total}")
    if total != EXPECTED_TOTAL_ROWS:
        raise ValueError(f"总记录数错误：{total}；期望：{EXPECTED_TOTAL_ROWS}")
    models = sorted(df["模型"].unique().tolist())
    print(f"LLM数量：{len(models)}")
    print(f"LLM：{models}")
    if len(models) != EXPECTED_LLM_COUNT or set(models) != set(EXPECTED_MODELS):
        raise ValueError(f"LLM异常：{models}")
    embeddings = sorted(df["检索Embedding模型"].unique().tolist())
    print(f"检索Embedding模型数量：{len(embeddings)}")
    print(f"检索Embedding模型：{embeddings}")
    if len(embeddings) != EXPECTED_RETRIEVAL_EMBEDDING_COUNT or set(embeddings) != set(EXPECTED_RETRIEVAL_EMBEDDING_MODELS):
        raise ValueError(f"检索Embedding模型异常：{embeddings}")
    cases = df["目标ID"].nunique()
    print(f"目标医案数量：{cases}")
    if cases != EXPECTED_CASE_COUNT:
        raise ValueError(f"目标医案数量异常：{cases}；期望：{EXPECTED_CASE_COUNT}")
    duplicate = build_task_key(df).duplicated().sum()
    print(f"重复任务：{duplicate}")
    if duplicate > 0:
        raise ValueError(f"存在重复任务：{duplicate}")

    status_counts = df["任务状态"].value_counts(dropna=False).to_dict()
    print(f"任务状态：{status_counts}")

    success_count = df["任务状态"].astype(str).str.strip().eq("成功").sum()
    print(f"成功任务数量：{success_count}")
    if success_count != EXPECTED_TOTAL_ROWS:
        raise ValueError(f"成功任务数量异常：{success_count}；期望：{EXPECTED_TOTAL_ROWS}")

    prediction_missing = df["预测病因病机"].apply(safe_text).eq("").sum()
    print(f"缺失预测病因病机：{prediction_missing}")
    if prediction_missing > 0:
        raise ValueError(f"存在缺失预测病因病机：{prediction_missing}")

    gold_missing = df["真实病因病机"].apply(safe_text).eq("").sum()
    print(f"缺失真实病因病机：{gold_missing}")
    if gold_missing > 0:
        raise ValueError(f"存在缺失真实病因病机：{gold_missing}")

    print("\n整体结构检查通过。")

# 八、建立5组LLM × 检索Embedding模型实验条件
def build_condition_summary(df):
    print("建立5组LLM × 检索Embedding模型实验条件")
    summary = df.groupby(["模型", "检索Embedding模型"]).size().reset_index(name="记录数")
    expected_condition_count = EXPECTED_LLM_COUNT * EXPECTED_RETRIEVAL_EMBEDDING_COUNT

    if len(summary) != expected_condition_count:
        raise ValueError(f"实验条件数量异常：{len(summary)}；期望：{expected_condition_count}")

    invalid = summary[summary["记录数"] != EXPECTED_ROWS_PER_CONDITION]
    if len(invalid) > 0:
        print(invalid.to_string(index=False))
        raise ValueError("存在LLM × 检索Embedding模型条件数量异常")

    case_summary = df.groupby(["模型", "检索Embedding模型"])["目标ID"].nunique().reset_index(name="目标病例数")
    summary = summary.merge(case_summary, on=["模型", "检索Embedding模型"], how="left")

    invalid_cases = summary[summary["目标病例数"] != EXPECTED_CASE_COUNT]
    if len(invalid_cases) > 0:
        print(invalid_cases.to_string(index=False))
        raise ValueError("存在实验条件目标病例数量异常")

    summary["模型"] = pd.Categorical(summary["模型"], categories=EXPECTED_MODELS, ordered=True)
    summary = summary.sort_values(["模型", "检索Embedding模型"]).reset_index(drop=True)
    return summary

# 九、建立LLM × 检索Embedding模型完整性矩阵
def build_matrix(df):
    matrix = df.groupby(["模型", "检索Embedding模型"]).agg(
        目标病例数=("目标ID", "nunique"),
        推理记录数=("目标ID", "count"),
        成功数量=("任务状态", lambda x: (x.astype(str).str.strip().eq("成功")).sum())
    ).reset_index()

    matrix["完整性"] = matrix.apply(
        lambda row: "完整" if (
            row["目标病例数"] == EXPECTED_CASE_COUNT and
            row["推理记录数"] == EXPECTED_CASE_COUNT and
            row["成功数量"] == EXPECTED_CASE_COUNT
        ) else "异常",
        axis=1
    )

    matrix["模型"] = pd.Categorical(matrix["模型"], categories=EXPECTED_MODELS, ordered=True)
    matrix = matrix.sort_values(["模型", "检索Embedding模型"]).reset_index(drop=True)

    if not matrix["完整性"].eq("完整").all():
        print(matrix.to_string(index=False))
        raise ValueError("LLM × 检索Embedding模型存在完整性异常")

    return matrix

# 十、建立统一长表
def build_long_table(df):
    columns = [
        "模型", "检索Embedding模型", "Fold", "目标ID", "目标医案名",
        "真实病因病机", "预测病因病机", "原始输出", "输出长度", "任务状态"
    ]
    result = df[columns].copy()
    for col in ["模型", "检索Embedding模型", "目标ID", "目标医案名", "任务状态"]:
        result[col] = result[col].astype(str).str.strip()
    result["模型"] = pd.Categorical(result["模型"], categories=EXPECTED_MODELS, ordered=True)
    result = result.sort_values(["模型", "Fold", "目标ID"]).reset_index(drop=True)
    return result
# 十一、保存结果
def save_results(long_df, condition_summary, matrix):
    output_file = os.path.join(OUTPUT_DIR, "006_LLM与检索Embedding模型病因病机推理结果整理.xlsx")
    with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
        long_df.to_excel(writer, sheet_name="935条推理结果", index=False)
        condition_summary.to_excel(writer, sheet_name="5组条件汇总", index=False)
        matrix.to_excel(writer, sheet_name="LLM-检索Embedding模型矩阵", index=False)
    return output_file
# 十二、主程序
def main():
    print("006：LLM与检索Embedding模型病因病机推理结果整理")
    combined_df = load_all_models()
    check_overall_structure(combined_df)
    condition_summary = build_condition_summary(combined_df)
    matrix = build_matrix(combined_df)
    long_df = build_long_table(combined_df)
    output_file = save_results(long_df, condition_summary, matrix)

    print("5组LLM × 检索Embedding模型实验条件")
    print(condition_summary.to_string(index=False))
    print("LLM × 检索Embedding模型完整性")
    print(matrix.to_string(index=False))
    print("006完成")
    print(f"总推理记录：{len(combined_df)}")
    print(f"目标病例：{combined_df['目标ID'].nunique()}")
    print(f"LLM数量：{combined_df['模型'].nunique()}")
    print(f"检索Embedding模型数量：{combined_df['检索Embedding模型'].nunique()}")
    print(f"检索Embedding模型：{', '.join(combined_df['检索Embedding模型'].unique())}")
    print("\n输出文件：")
    print(output_file)
if __name__ == "__main__":
    main()