"""
功能：
1. 读取004阶段5个LLM推理结果
2. 检查每个LLM各项完整性指标（任务数、病例数、Retriever、Fold、重复、失败、空预测、空Gold）
3. 检查5个LLM之间的任务集合与Gold一致性
"""
import os
from typing import Dict
import pandas as pd

# 1. 路径
BASE_DIR = "/home/tengzhaohang/HQD"
INPUT_DIR = os.path.join(BASE_DIR, "out_data", "out(病因病机填补)", "004_API_LLM结果")
OUTPUT_DIR = os.path.join(BASE_DIR, "out_data", "out(病因病机填补)", "005_结果检查")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# 2. 模型文件
MODEL_FILES = {
    "deepseek-v4-pro": "004_deepseek-v4-pro_病因病机推理结果.xlsx",
    "gemini-3.8-flash": "004_gemini-3.8-flash_病因病机推理结果.xlsx",
    "glm-5.3-flash": "004_glm-5.3-flash_病因病机推理结果.xlsx",
    "gpt-5.5": "004_gpt-5.5_病因病机推理结果.xlsx",
    "qwen3.8-max": "004_qwen3.8-max_病因病机推理结果.xlsx"
}

# 3. 实验参数
EXPECTED_TOTAL = 187
EXPECTED_CASES = 187
EXPECTED_FOLDS = 5
EXPECTED_RETRIEVER = "Qwen3-Embedding-8B"

# 4. 字段检查
REQUIRED_COLUMNS = [
    "模型", "Fold", "Retriever", "目标ID", "目标医案名",
    "预测病因病机", "真实病因病机", "原始输出", "输出长度", "任务状态"
]


# 5. 辅助函数
def safe_text(value):
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def build_task_key(df):
    """单Retriever情况下：Fold + 目标ID"""
    return df["Fold"].astype(str).str.strip() + "||" + df["目标ID"].astype(str).str.strip()


# 6. 读取结果
def load_result(model_name, filename):
    filepath = os.path.join(INPUT_DIR, filename)
    print("检查模型：", model_name)
    print(filepath)
    if not os.path.exists(filepath):
        raise FileNotFoundError(filepath)

    df = pd.read_excel(filepath)
    print("记录数：", len(df))

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"{model_name}缺少字段:{missing}")

    return df


# 7. 单模型检查
def check_single_model(model_name, df):
    issues = []
    total = len(df)
    if total != EXPECTED_TOTAL:
        issues.append(f"记录数={total}")

    unique_cases = df["目标ID"].astype(str).nunique()
    if unique_cases != EXPECTED_CASES:
        issues.append(f"唯一病例={unique_cases}")

    # Retriever检查
    retriever_set = set(df["Retriever"].astype(str).str.strip())
    if retriever_set != {EXPECTED_RETRIEVER}:
        issues.append(f"Retriever异常:{retriever_set}")
    retriever_name = list(retriever_set)[0] if len(retriever_set) == 1 else str(retriever_set)

    # Fold检查
    folds = set(df["Fold"].tolist())
    if len(folds) != EXPECTED_FOLDS:
        issues.append(f"Fold数量={len(folds)}")

    # 重复任务
    duplicate = build_task_key(df).duplicated().sum()
    if duplicate > 0:
        issues.append(f"重复任务={duplicate}")

    # 状态
    status = df["任务状态"].apply(safe_text)
    failed = (status != "成功").sum()
    if failed > 0:
        issues.append(f"失败任务={failed}")

    # 空预测
    empty_pred = (df["预测病因病机"].apply(safe_text) == "").sum()
    if empty_pred > 0:
        issues.append(f"空预测={empty_pred}")

    # 空Gold
    empty_gold = (df["真实病因病机"].apply(safe_text) == "").sum()
    if empty_gold > 0:
        issues.append(f"空Gold={empty_gold}")

    return {
        "模型": model_name,
        "总记录数": total,
        "唯一目标ID": unique_cases,
        "Retriever数量": len(retriever_set),
        "Retriever名称": retriever_name,
        "Retriever记录数": total,
        "Fold数量": len(folds),
        "重复任务": int(duplicate),
        "失败任务": int(failed),
        "空预测": int(empty_pred),
        "空Gold": int(empty_gold),
        "检查结果": "通过" if not issues else "存在问题",
        "问题说明": "；".join(issues)
    }


# 8. 跨模型任务一致性
def check_task_consistency(data_dict: Dict[str, pd.DataFrame]):
    names = list(data_dict.keys())
    reference = names[0]
    ref_keys = set(build_task_key(data_dict[reference]))
    results = []

    for name, df in data_dict.items():
        keys = set(build_task_key(df))
        results.append({
            "参考模型": reference,
            "比较模型": name,
            "参考任务数": len(ref_keys),
            "当前任务数": len(keys),
            "缺失任务": len(ref_keys - keys),
            "额外任务": len(keys - ref_keys),
            "是否一致": "是" if keys == ref_keys else "否"
        })
    return pd.DataFrame(results)


# 9. Gold一致性
def check_gold(data_dict):
    records = []
    for name, df in data_dict.items():
        temp = df[["目标ID", "真实病因病机"]].copy()
        temp["模型"] = name
        temp["Gold"] = temp["真实病因病机"].apply(safe_text)
        records.append(temp)

    all_df = pd.concat(records, ignore_index=True)
    result = all_df.groupby("目标ID")["Gold"].nunique()

    return pd.DataFrame({
        "目标ID": result.index,
        "Gold数量": result.values,
        "是否一致": ["是" if x == 1 else "否" for x in result.values]
    })


# 10. 主程序
def main():
    print("005 病因病机推理结果完整性检查")
    data_dict = {}
    for name, file in MODEL_FILES.items():
        data_dict[name] = load_result(name, file)
    summaries = []
    for name, df in data_dict.items():
        summaries.append(check_single_model(name, df))
    summary_df = pd.DataFrame(summaries)
    task_df = check_task_consistency(data_dict)
    gold_df = check_gold(data_dict)
    output = os.path.join(OUTPUT_DIR, "005_病因病机推理结果完整性检查.xlsx")
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="模型汇总", index=False)
        task_df.to_excel(writer, sheet_name="任务一致性", index=False)
        gold_df.to_excel(writer, sheet_name="Gold一致性", index=False)
    print()
    print(summary_df.to_string(index=False))
    print()
    print("输出：", output)
if __name__ == "__main__":
    main()
'''
================================================================================
005 病因病机推理结果完整性检查
================================================================================
================================================================================
检查模型： deepseek-v4-pro
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/004_API_LLM结果/004_deepseek-v4-pro_病因病机推理结果.xlsx
记录数： 187
================================================================================
检查模型： gemini-3.8-flash
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/004_API_LLM结果/004_gemini-3.8-flash_病因病机推理结果.xlsx
记录数： 187
================================================================================
检查模型： glm-5.3-flash
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/004_API_LLM结果/004_glm-5.3-flash_病因病机推理结果.xlsx
记录数： 187
================================================================================
检查模型： gpt-5.5
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/004_API_LLM结果/004_gpt-5.5_病因病机推理结果.xlsx
记录数： 187
================================================================================
检查模型： qwen3.8-max
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/004_API_LLM结果/004_qwen3.8-max_病因病机推理结果.xlsx
记录数： 187
              模型  总记录数  唯一目标ID  Retriever数量        Retriever名称  Retriever记录数  Fold数量  重复任务  失败任务  空预测  空Gold 检查结果 问题说明
 deepseek-v4-pro   187     187            1 Qwen3-Embedding-8B           187       5     0     0    0      0   通过     
gemini-3.8-flash   187     187            1 Qwen3-Embedding-8B           187       5     0     0    0      0   通过     
   glm-5.3-flash   187     187            1 Qwen3-Embedding-8B           187       5     0     0    0      0   通过     
         gpt-5.5   187     187            1 Qwen3-Embedding-8B           187       5     0     0    0      0   通过     
     qwen3.8-max   187     187            1 Qwen3-Embedding-8B           187       5     0     0    0      0   通过     

输出： /home/tengzhaohang/HQD/out_data/out(病因病机填补)/005_结果检查/005_病因病机推理结果完整性检查.xlsx
'''