"""
功能：
    基于Qwen3-Embedding-8B生成的案例库Embedding和目标案例Query
    Embedding，计算125条缺失病因病机目标案例与187条完整病因病机
    案例之间的余弦相似度，并检索Top-K相似案例。
"""
import os
import numpy as np
import pandas as pd
from sklearn.metrics.pairwise import cosine_similarity
# 1. 固定检索Embedding模型
MODEL_NAME = "Qwen3-Embedding-8B"
MODEL_FOLDER = "015-3_Qwen3-Embedding-8B相似案例检索"
# 2. 013完整案例库Embedding路径
FULL_EMBEDDING = (
    "/home/tengzhaohang/HQD/out_data/"
    "out(病因病机填补)/"
    "013_RAG检索索引构建/"
    "013-3_Qwen3-Embedding-8B检索索引构建/"
    "Qwen3-Embedding-8B_embeddings.npy"
)
FULL_MAPPING = (
    "/home/tengzhaohang/HQD/out_data/"
    "out(病因病机填补)/"
    "013_RAG检索索引构建/"
    "013-3_Qwen3-Embedding-8B检索索引构建/"
    "Qwen3-Embedding-8B_案例映射.xlsx"
)
# 3. 014目标案例Query Embedding路径
TARGET_EMBEDDING = (
    "/home/tengzhaohang/HQD/out_data/"
    "out(病因病机填补)/"
    "014_缺失病因病机目标案例Embedding构建/"
    "014-3_Qwen3-Embedding-8B目标案例Embedding构建/"
    "Qwen3-Embedding-8B_目标案例_embeddings.npy"
)
TARGET_MAPPING = (
    "/home/tengzhaohang/HQD/out_data/"
    "out(病因病机填补)/"
    "014_缺失病因病机目标案例Embedding构建/"
    "014-3_Qwen3-Embedding-8B目标案例Embedding构建/"
    "Qwen3-Embedding-8B_目标案例案例映射.xlsx"
)

# 4. 输出路径
output_root = (
    "/home/tengzhaohang/HQD/out_data/"
    "out(病因病机填补)/"
    "015_RAG相似案例检索"
)
output_dir = os.path.join(output_root, MODEL_FOLDER)
os.makedirs(output_dir, exist_ok=True)

# 5. 主程序
def main():
    print("=" * 70)
    print("015：RAG相似案例检索")
    print("=" * 70)

    print("\n当前检索Embedding模型：")
    print(MODEL_NAME)

    print("\n读取完整案例Embedding")
    full_embeddings = np.load(FULL_EMBEDDING)
    print("完整案例向量：", full_embeddings.shape)

    print("\n读取目标案例Query Embedding")
    target_embeddings = np.load(TARGET_EMBEDDING)
    print("目标案例向量：", target_embeddings.shape)

    if full_embeddings.ndim != 2:
        raise ValueError(f"完整案例Embedding维度异常：{full_embeddings.shape}")
    if target_embeddings.ndim != 2:
        raise ValueError(f"目标案例Embedding维度异常：{target_embeddings.shape}")
    if full_embeddings.shape[0] != 187:
        raise ValueError(f"完整案例Embedding数量异常：应为187，实际为{full_embeddings.shape[0]}")
    if target_embeddings.shape[0] != 125:
        raise ValueError(f"目标案例Embedding数量异常：应为125，实际为{target_embeddings.shape[0]}")
    if full_embeddings.shape[1] != target_embeddings.shape[1]:
        raise ValueError(
            "完整案例Embedding与目标案例Embedding维度不一致："
            f"{full_embeddings.shape[1]} vs {target_embeddings.shape[1]}"
        )
    if not np.isfinite(full_embeddings).all():
        raise ValueError("完整案例Embedding存在NaN或Inf值")
    if not np.isfinite(target_embeddings).all():
        raise ValueError("目标案例Embedding存在NaN或Inf值")

    print("Embedding检查通过")

    print("\n读取案例映射")
    full_df = pd.read_excel(FULL_MAPPING)
    target_df = pd.read_excel(TARGET_MAPPING)

    print("\n完整案例数量：", len(full_df))
    print("目标案例数量：", len(target_df))

    if len(full_df) != 187:
        raise ValueError(f"完整案例映射数量异常：应为187，实际为{len(full_df)}")
    if len(target_df) != 125:
        raise ValueError(f"目标案例映射数量异常：应为125，实际为{len(target_df)}")

    full_required_columns = ["Embedding索引", "案例编号", "ID", "医案名", "疾病", "病因病机"]
    target_required_columns = ["Embedding索引", "案例编号", "序号", "ID", "医案名", "疾病"]

    for col in full_required_columns:
        if col not in full_df.columns:
            raise ValueError(f"完整案例映射缺少字段：{col}")
    for col in target_required_columns:
        if col not in target_df.columns:
            raise ValueError(f"目标案例映射缺少字段：{col}")

    print("映射字段检查通过")

    expected_full_indices = np.arange(187)
    actual_full_indices = full_df["Embedding索引"].to_numpy()
    if not np.array_equal(actual_full_indices, expected_full_indices):
        raise ValueError("完整案例Embedding索引与映射文件不一致")

    expected_target_indices = np.arange(125)
    actual_target_indices = target_df["Embedding索引"].to_numpy()
    if not np.array_equal(actual_target_indices, expected_target_indices):
        raise ValueError("目标案例Embedding索引与映射文件不一致")

    print("Embedding索引检查通过")

    print("\n开始计算余弦相似度")
    similarity_matrix = cosine_similarity(target_embeddings, full_embeddings)
    print("相似度矩阵：", similarity_matrix.shape)

    if similarity_matrix.shape != (125, 187):
        raise ValueError(f"相似度矩阵维度异常：{similarity_matrix.shape}")

    def retrieve_topk(k):
        if k <= 0:
            raise ValueError("Top-K必须大于0")
        if k > len(full_df):
            raise ValueError(f"Top-K不能大于完整案例数量187：{k}")
        results = []
        for i in range(len(target_df)):
            scores = similarity_matrix[i]
            top_indices = np.argsort(scores)[::-1][:k]

            row = {
                "目标案例编号": target_df.loc[i, "案例编号"],
                "目标序号": target_df.loc[i, "序号"],
                "目标ID": target_df.loc[i, "ID"],
                "目标医案名": target_df.loc[i, "医案名"],
                "目标疾病": target_df.loc[i, "疾病"]
            }
            for rank, idx in enumerate(top_indices, start=1):
                row[f"Top{rank}_案例编号"] = full_df.loc[idx, "案例编号"]
                row[f"Top{rank}_ID"] = full_df.loc[idx, "ID"]
                row[f"Top{rank}_医案名"] = full_df.loc[idx, "医案名"]
                row[f"Top{rank}_疾病"] = full_df.loc[idx, "疾病"]
                row[f"Top{rank}_病因病机"] = full_df.loc[idx, "病因病机"]
                row[f"Top{rank}_相似度"] = round(float(scores[idx]), 6)
            results.append(row)
        return pd.DataFrame(results)
    for k in [3, 5, 10]:
        print(f"\n生成Top{k}检索结果")
        result_df = retrieve_topk(k)
        output_file = os.path.join(output_dir, f"{MODEL_NAME}_Top{k}_相似案例检索结果.xlsx")
        result_df.to_excel(output_file, index=False)
        print(output_file)
    print("\n" + "=" * 70)
    print("015执行完成")
    print("=" * 70)

if __name__ == "__main__":
    main()
'''
015：RAG相似案例检索
当前检索Embedding模型：
Qwen3-Embedding-8B
读取完整案例Embedding
完整案例向量： (187, 4096)
读取目标案例Query Embedding
目标案例向量： (125, 4096)
Embedding检查通过
读取案例映射
完整案例数量： 187
目标案例数量： 125
映射字段检查通过
Embedding索引检查通过
开始计算余弦相似度
相似度矩阵： (125, 187)
生成Top3检索结果
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/015_RAG相似案例检索/015-3_Qwen3-Embedding-8B相似案例检索/Qwen3-Embedding-8B_Top3_相似案例检索结果.xlsx
生成Top5检索结果
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/015_RAG相似案例检索/015-3_Qwen3-Embedding-8B相似案例检索/Qwen3-Embedding-8B_Top5_相似案例检索结果.xlsx
生成Top10检索结果
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/015_RAG相似案例检索/015-3_Qwen3-Embedding-8B相似案例检索/Qwen3-Embedding-8B_Top10_相似案例检索结果.xlsx
015执行完成
'''