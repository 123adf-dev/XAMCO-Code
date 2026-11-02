"""
功能：
1. 读取187条完整病因病机医案；
2. 进行5折交叉划分；
3. 每一折中：
- 其余病例作为案例库；
- 当前折病例作为待推理病例；
4. 待推理病例不使用其真实病因病机；
5. 使用Qwen3-Embedding-8B进行病例相似度检索
6. 保存Top-3、Top-5、Top-10结果；
7. 保存Gold与LLM任务分离的数据文件。
注意：
- “病因病机”绝不参与检索文本构建；
- 目标病例自身绝不会出现在自己的案例库中；
- 不调用大语言模型；
- 不进行病因病机生成；
- 不进行专家评价。
"""
import os
import gc
import json
import pandas as pd
import numpy as np
import torch
from tqdm import tqdm
from sklearn.model_selection import KFold
from sentence_transformers import SentenceTransformer
# 1. 全局参数
RANDOM_SEED = 42
N_SPLITS = 5
TOP_K_LIST = [3, 5, 10]

MODEL_PATHS = {
    "Qwen3-Embedding-8B": "/home/tengzhaohang/HQD/model/Qwen3-Embedding-8B"
}
INPUT_FILE = "/home/tengzhaohang/HQD/out_data/out(病因病机填补)/完整病因病机案例库.xlsx"
OUTPUT_DIR = "/home/tengzhaohang/HQD/out_data/out(病因病机填补)/003_五折案例检索结果"
os.makedirs(OUTPUT_DIR, exist_ok=True)

# 2. 基础字段处理
def has_value(value):
    """判断字段是否有有效内容。"""
    if pd.isna(value):
        return False
    return str(value).strip() != ""

def safe_value(value):
    """空值统一表示。"""
    if not has_value(value):
        return "未记录"
    return str(value).strip()

def get_syndrome(row):
    """证候数据结构：证候有值 → 使用证候，否则使用原始证候"""
    if has_value(row["证候"]):
        return str(row["证候"]).strip()
    if has_value(row["原始证候"]):
        return str(row["原始证候"]).strip()
    return "未记录"
def get_treatment(row):
    """治则治法数据结构：治则治法有值 → 使用治则治法，否则使用治则 + 治法"""
    if has_value(row["治则治法"]):
        return str(row["治则治法"]).strip()
    parts = []
    if has_value(row["治则"]):
        parts.append("治则：" + str(row["治则"]).strip())
    if has_value(row["治法"]):
        parts.append("治法：" + str(row["治法"]).strip())
    if parts:
        return "；".join(parts)
    return "未记录"

# 3. 构建检索文本
def build_retrieval_text(row):
    """用于Embedding检索的病例表示。"""
    syndrome = get_syndrome(row)
    treatment = get_treatment(row)
    text = (
        f"疾病：{safe_value(row['疾病'])}；"
        f"症状：{safe_value(row['症状'])}；"
        f"舌象：{safe_value(row['舌象'])}；"
        f"脉象：{safe_value(row['脉象'])}；"
        f"证候：{syndrome}；"
        f"治则治法：{treatment}；"
        f"处方：{safe_value(row['处方'])}；"
        f"药物：{safe_value(row['药物'])}"
    )
    return text
# 4. 模型编码
def encode_documents(model, texts, model_name):
    """对案例库文本进行文档编码。"""
    if hasattr(model, "encode_document"):
        embeddings = model.encode_document(
            texts,
            batch_size=8,
            normalize_embeddings=True,
            show_progress_bar=True
        )
    else:
        embeddings = model.encode(
            texts,
            batch_size=8,
            normalize_embeddings=True,
            show_progress_bar=True
        )
    return np.asarray(embeddings)

def encode_queries(model, texts, model_name):
    """对目标病例进行查询编码。"""
    if hasattr(model, "encode_query"):
        embeddings = model.encode_query(
            texts,
            batch_size=8,
            normalize_embeddings=True,
            show_progress_bar=True
        )
    else:
        embeddings = model.encode(
            texts,
            batch_size=8,
            normalize_embeddings=True,
            show_progress_bar=True
        )
    return np.asarray(embeddings)

# 5. 单Fold单模型检索
def retrieve_for_one_fold(model, model_name, fold_number, case_library_df, evaluation_df):
    """当前Fold检索逻辑"""
    print(f"\nFold {fold_number} | {model_name}")
    print(f"案例库：{len(case_library_df)}")
    print(f"待推理病例：{len(evaluation_df)}")
    
    library_texts = case_library_df["检索文本"].tolist()
    library_embeddings = encode_documents(model, library_texts, model_name)
    
    query_texts = evaluation_df["检索文本"].tolist()
    query_embeddings = encode_queries(model, query_texts, model_name)
    
    similarity_matrix = query_embeddings @ library_embeddings.T
    results = []
    
    for query_pos, (_, target_row) in enumerate(evaluation_df.iterrows()):
        scores = similarity_matrix[query_pos]
        sorted_indices = np.argsort(scores)[::-1]
        top_indices = sorted_indices[:max(TOP_K_LIST)]
        
        for rank, library_pos in enumerate(top_indices, start=1):
            matched_row = case_library_df.iloc[library_pos]
            results.append({
                "Fold": fold_number,
                "模型": model_name,
                "目标ID": str(target_row["ID"]),
                "目标医案名": safe_value(target_row["医案名"]),
                "目标病例检索文本": target_row["检索文本"],
                "排名": rank,
                "相似案例ID": str(matched_row["ID"]),
                "相似案例编号": str(matched_row["案例编号"]),
                "相似案例名称": safe_value(matched_row["医案名"]),
                "相似度": float(scores[library_pos]),
                "相似案例病因病机": safe_value(matched_row["病因病机"])
            })
    return results

# 6. 主程序
def main():
    print("003：五折病因病机案例检索任务构建")
    df = pd.read_excel(INPUT_FILE)
    if len(df) != 187:
        raise ValueError(f"完整病因病机案例数量应为187，当前为{len(df)}。")

    print(f"\n完整病例数量：{len(df)}")

    df = df.copy()
    df["检索文本"] = df.apply(build_retrieval_text, axis=1)

    kf = KFold(n_splits=N_SPLITS, shuffle=True, random_state=RANDOM_SEED)
    all_results = []
    fold_assignment = []

    for fold_number, (library_indices, evaluation_indices) in enumerate(kf.split(df), start=1):
        print(f"Fold {fold_number}/{N_SPLITS}")

        case_library_df = df.iloc[library_indices].copy()
        evaluation_df = df.iloc[evaluation_indices].copy()

        print("案例库：", len(case_library_df))
        print("待推理病例：", len(evaluation_df))

        for idx in library_indices:
            fold_assignment.append({
                "Fold": fold_number,
                "ID": str(df.iloc[idx]["ID"]),
                "角色": "案例库"
            })
        for idx in evaluation_indices:
            fold_assignment.append({
                "Fold": fold_number,
                "ID": str(df.iloc[idx]["ID"]),
                "角色": "待推理病例"
            })

        for model_name, model_path in MODEL_PATHS.items():
            print("\n" + "-" * 60)
            print(f"加载模型：{model_name}")
            print(f"路径：{model_path}")

            model = SentenceTransformer(
                model_path,
                trust_remote_code=True,
                device="cuda"
            )

            fold_results = retrieve_for_one_fold(
                model=model,
                model_name=model_name,
                fold_number=fold_number,
                case_library_df=case_library_df,
                evaluation_df=evaluation_df
            )
            all_results.extend(fold_results)

            del model
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

    # 7. 保存全部检索结果
    result_df = pd.DataFrame(all_results)
    result_df["相似度"] = result_df["相似度"].round(6)
    all_result_file = os.path.join(OUTPUT_DIR, "003_全部五折检索结果.xlsx")
    result_df.to_excel(all_result_file, index=False)

    # 8. 保存Fold归属
    assignment_df = pd.DataFrame(fold_assignment)
    assignment_file = os.path.join(OUTPUT_DIR, "003_五折病例归属.xlsx")
    assignment_df.to_excel(assignment_file, index=False)

    # 9. 分模型保存Top-K任务
    top3_df = result_df[result_df["排名"] <= 3].copy()
    top3_file = os.path.join(OUTPUT_DIR, "003_Top3检索任务.xlsx")
    top3_df.to_excel(top3_file, index=False)

    top5_df = result_df[result_df["排名"] <= 5].copy()
    top5_file = os.path.join(OUTPUT_DIR, "003_Top5检索任务.xlsx")
    top5_df.to_excel(top5_file, index=False)

    top10_df = result_df[result_df["排名"] <= 10].copy()
    top10_file = os.path.join(OUTPUT_DIR, "003_Top10检索任务.xlsx")
    top10_df.to_excel(top10_file, index=False)

    # 10. 生成给LLM使用的JSON任务文件
    llm_tasks = []
    for (fold, model_name, target_id), group in result_df.groupby(["Fold", "模型", "目标ID"], sort=False):
        group = group.sort_values("排名")
        target_row = df[df["ID"].astype(str) == str(target_id)]
        if len(target_row) != 1:
            raise ValueError(f"无法唯一找到目标ID：{target_id}")
        target_row = target_row.iloc[0]

        top3 = group[group["排名"] <= 3]
        task = {
            "Fold": int(fold),
            "Retriever": model_name,
            "目标ID": str(target_id),
            "目标医案名": safe_value(target_row["医案名"]),
            "目标病例信息": {
                "疾病": safe_value(target_row["疾病"]),
                "药物": safe_value(target_row["药物"]),
                "症状": safe_value(target_row["症状"]),
                "治则治法": get_treatment(target_row),
                "治则": safe_value(target_row["治则"]),
                "治法": safe_value(target_row["治法"]),
                "脉象": safe_value(target_row["脉象"]),
                "处方": safe_value(target_row["处方"]),
                "原始证候": safe_value(target_row["原始证候"]),
                "证候": safe_value(target_row["证候"]),
                "舌象": safe_value(target_row["舌象"]),
                "原始医案": safe_value(target_row["原始医案"])
            },
            "Top3示范案例": []
        }

        for _, example_row in top3.iterrows():
            example_id = str(example_row["相似案例ID"])
            case_row = df[df["ID"].astype(str) == example_id]
            if len(case_row) != 1:
                raise ValueError(f"无法找到示范案例ID：{example_id}")
            case_row = case_row.iloc[0]

            task["Top3示范案例"].append({
                "排名": int(example_row["排名"]),
                "案例编号": str(case_row["案例编号"]),
                "ID": example_id,
                "医案名": safe_value(case_row["医案名"]),
                "疾病": safe_value(case_row["疾病"]),
                "症状": safe_value(case_row["症状"]),
                "舌象": safe_value(case_row["舌象"]),
                "脉象": safe_value(case_row["脉象"]),
                "证候": get_syndrome(case_row),
                "治则治法": get_treatment(case_row),
                "处方": safe_value(case_row["处方"]),
                "药物": safe_value(case_row["药物"]),
                "原始医案": safe_value(case_row["原始医案"]),
                "病因病机": safe_value(case_row["病因病机"]),
                "相似度": float(example_row["相似度"])
            })
        llm_tasks.append(task)

    llm_task_file = os.path.join(OUTPUT_DIR, "003_Top3_LLM任务.json")
    with open(llm_task_file, "w", encoding="utf-8") as f:
        json.dump(llm_tasks, f, ensure_ascii=False, indent=2)

    # 11. 单独保存Gold
    gold_records = []
    for _, row in df.iterrows():
        gold_records.append({
            "ID": str(row["ID"]),
            "医案名": safe_value(row["医案名"]),
            "真实病因病机": safe_value(row["病因病机"])
        })
    gold_df = pd.DataFrame(gold_records)
    gold_file = os.path.join(OUTPUT_DIR, "003_Gold_病因病机.xlsx")
    gold_df.to_excel(gold_file, index=False)
    # 12. 最终检查
    print("003执行完成")
    print("病例总数：", len(df))
    print("Fold数量：", N_SPLITS)
    print("模型数量：", len(MODEL_PATHS))
    print("完整检索记录数：", len(result_df))
    print("\n输出文件：")
    print(all_result_file)
    print(assignment_file)
    print(top3_file)
    print(top5_file)
    print(top10_file)
    print(llm_task_file)
    print(gold_file)
    print("\n003完成。")

if __name__ == "__main__":
    main()