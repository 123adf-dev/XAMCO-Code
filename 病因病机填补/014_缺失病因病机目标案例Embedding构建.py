"""
功能：
    基于125条缺失病因病机目标案例构建Qwen3-Embedding-8B查询向量。
实验设置：
    1. 当前实验仅使用Qwen3-Embedding-8B作为检索Embedding模型；
    2. 125条缺失病因病机医案作为RAG检索阶段的query；
    3. 对目标案例中的Retriever_Text进行query Embedding；
    4. 使用Qwen3-Embedding-8B的query prompt；
    5. 为后续与187条完整案例库Embedding进行余弦相似度计算、
       Top-K相似案例检索提供目标案例向量。
注意：
    013生成的是案例库document Embedding：
        model.encode(documents)
    014生成的是目标案例query Embedding：
        model.encode(queries, prompt_name="query")
输入：
    /home/tengzhaohang/HQD/out_data/out(病因病机填补)/
    011_缺失病因病机目标案例表示构建/
    011_缺失病因病机目标案例表示.xlsx
输出：
    /home/tengzhaohang/HQD/out_data/out(病因病机填补)/
    014_缺失病因病机目标案例Embedding构建/
模型文件夹：
    014-3_Qwen3-Embedding-8B目标案例Embedding构建
保存：
    1. 目标案例Embedding向量文件(.npy)
    2. 目标案例映射文件(.xlsx)
    3. Retriever_Text文件(.xlsx)
"""
import os
import gc
import numpy as np
import pandas as pd
import torch
from sentence_transformers import SentenceTransformer
# 1. 固定检索Embedding模型
MODEL_NAME = "Qwen3-Embedding-8B"
MODEL_PATH = "/home/tengzhaohang/HQD/model/Qwen3-Embedding-8B"
MODEL_FOLDER = "014-3_Qwen3-Embedding-8B目标案例Embedding构建"

# 2. 输入与输出路径
input_file = (
    "/home/tengzhaohang/HQD/out_data/"
    "out(病因病机填补)/"
    "011_缺失病因病机目标案例表示构建/"
    "011_缺失病因病机目标案例表示.xlsx"
)

output_root = (
    "/home/tengzhaohang/HQD/out_data/"
    "out(病因病机填补)/"
    "014_缺失病因病机目标案例Embedding构建"
)

output_dir = os.path.join(
    output_root,
    MODEL_FOLDER
)

os.makedirs(
    output_dir,
    exist_ok=True
)

# 3. 输出文件
embedding_file = os.path.join(
    output_dir,
    f"{MODEL_NAME}_目标案例_embeddings.npy"
)

mapping_file = os.path.join(
    output_dir,
    f"{MODEL_NAME}_目标案例案例映射.xlsx"
)

text_file = os.path.join(
    output_dir,
    f"{MODEL_NAME}_目标案例_Retriever_Text.xlsx"
)

# 4. 文本清理
def clean_text(value):
    """将字段转换为标准文本格式。"""
    if pd.isna(value):
        return ""
    return str(value).strip()

# 5. 主程序
def main():
    print("014：缺失病因病机目标案例Embedding构建")
    print("\n当前检索Embedding模型：")
    print(MODEL_NAME)

    print("\n读取011缺失病因病机目标案例")
    df = pd.read_excel(input_file)
    print("案例数量：", len(df))
    print("字段数量：", len(df.columns))

    if len(df) != 125:
        raise ValueError(
            f"缺失病因病机目标案例数量异常："
            f"应为125，实际为{len(df)}"
        )

    required_columns = [
        "案例编号",
        "序号",
        "ID",
        "医案名",
        "疾病",
        "Retriever_Text"
    ]

    missing_columns = [
        col
        for col in required_columns
        if col not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"缺少必要字段：{missing_columns}"
        )

    print("字段检查通过")

    if df["Retriever_Text"].isna().sum() > 0:
        raise ValueError(
            "Retriever_Text存在空值"
        )

    texts = [
        clean_text(value)
        for value in df["Retriever_Text"]
    ]

    empty_indices = [
        index
        for index, text in enumerate(texts)
        if text == ""
    ]

    if empty_indices:
        raise ValueError(
            f"Retriever_Text存在空文本，"
            f"案例索引：{empty_indices}"
        )

    print("Retriever_Text检查完成")
    print("待Embedding文本数量：", len(texts))

    text_df = df[
        [
            "案例编号",
            "序号",
            "ID",
            "医案名",
            "疾病",
            "Retriever_Text"
        ]
    ].copy()

    text_df.to_excel(
        text_file,
        index=False
    )

    print("\n加载Embedding模型")
    if torch.cuda.is_available():
        device = "cuda"
        print("CUDA可用")
        print("GPU数量：", torch.cuda.device_count())
        print("当前GPU：", torch.cuda.get_device_name(0))
    else:
        device = "cpu"
        print("CUDA不可用，使用CPU")

    print("当前计算设备：", device)

    model = SentenceTransformer(
        MODEL_PATH,
        device=device
    )

    print("Embedding模型设备：", model.device)
    print("模型加载完成")

    print("\n开始Query Embedding计算")
    embeddings = model.encode(
        texts,
        batch_size=4,
        prompt_name="query",
        show_progress_bar=True,
        normalize_embeddings=True,
        convert_to_numpy=True
    )

    embeddings = np.asarray(
        embeddings,
        dtype="float32"
    )

    print("Query Embedding完成")
    print("向量矩阵维度：", embeddings.shape)

    if embeddings.ndim != 2:
        raise ValueError(
            f"Embedding矩阵维度异常："
            f"{embeddings.shape}"
        )

    if embeddings.shape[0] != 125:
        raise ValueError(
            f"Embedding数量异常："
            f"应为125，实际为{embeddings.shape[0]}"
        )

    if not np.isfinite(embeddings).all():
        raise ValueError(
            "Embedding矩阵存在NaN或Inf值"
        )

    np.save(
        embedding_file,
        embeddings
    )

    mapping_df = df[
        [
            "案例编号",
            "序号",
            "ID",
            "医案名",
            "疾病"
        ]
    ].copy()

    mapping_df.insert(
        0,
        "Embedding索引",
        range(len(mapping_df))
    )

    mapping_df.to_excel(
        mapping_file,
        index=False
    )

    del model
    gc.collect()

    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    print("\n目标案例Query Embedding构建完成")
    print("Embedding文件：")
    print(embedding_file)
    print("\n案例映射文件：")
    print(mapping_file)
    print("\nRetriever_Text文件：")
    print(text_file)
    print("014执行完成")

if __name__ == "__main__":
    main()
'''
014：缺失病因病机目标案例Embedding构建
当前检索Embedding模型：
Qwen3-Embedding-8B
读取011缺失病因病机目标案例
案例数量： 125
字段数量： 23
字段检查通过
Retriever_Text检查完成
待Embedding文本数量： 125
加载Embedding模型
CUDA可用
GPU数量： 7
当前GPU： NVIDIA GeForce RTX 4090
当前计算设备： cuda
Loading weights: 100%|███████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 398/398 [00:00<00:00, 6007.09it/s]
Embedding模型设备： cuda:0
模型加载完成
开始Query Embedding计算
Batches: 100%|███████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 32/32 [00:02<00:00, 11.54it/s]
Query Embedding完成
向量矩阵维度： (125, 4096)
目标案例Query Embedding构建完成
Embedding文件：
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/014_缺失病因病机目标案例Embedding构建/014-3_Qwen3-Embedding-8B目标案例Embedding构建/Qwen3-Embedding-8B_目标案例_embeddings.npy
案例映射文件：
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/014_缺失病因病机目标案例Embedding构建/014-3_Qwen3-Embedding-8B目标案例Embedding构建/Qwen3-Embedding-8B_目标案例案例映射.xlsx
Retriever_Text文件：
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/014_缺失病因病机目标案例Embedding构建/014-3_Qwen3-Embedding-8B目标案例Embedding构建/Qwen3-Embedding-8B_目标案例_Retriever_Text.xlsx
014执行完成
'''