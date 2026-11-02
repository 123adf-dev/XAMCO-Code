"""
功能：
    基于187条完整病因病机案例库构建RAG检索Embedding索引。
实验设置：
    1. 当前实验仅使用Qwen3-Embedding-8B作为检索Embedding模型；
    2. 对187条完整病因病机医案的Retriever_Text进行向量化；
    3. Retriever_Text不包含病因病机信息；
    4. 保存案例Embedding向量及其对应案例映射关系；
    5. 为后续目标医案的余弦相似度检索提供案例库索引。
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
MODEL_FOLDER = "013-3_Qwen3-Embedding-8B检索索引构建"

# 2. 输入与输出路径
input_file = "/home/tengzhaohang/HQD/out_data/out(病因病机填补)/009_RAG_ICL案例表示/009_完整病因病机RAG_ICL案例表示.xlsx"
output_root = "/home/tengzhaohang/HQD/out_data/out(病因病机填补)/013_RAG检索索引构建"
output_dir = os.path.join(output_root, MODEL_FOLDER)
os.makedirs(output_dir, exist_ok=True)

# 3. 输出文件
embedding_file = os.path.join(output_dir, f"{MODEL_NAME}_embeddings.npy")
mapping_file = os.path.join(output_dir, f"{MODEL_NAME}_案例映射.xlsx")
text_file = os.path.join(output_dir, f"{MODEL_NAME}_Retriever_Text.xlsx")

# 4. 文本处理
def clean_text(value):
    """将字段转换为标准文本格式。"""
    if pd.isna(value):
        return ""
    return str(value).strip()

# 5. 主程序
def main():
    print("=" * 70)
    print("013：RAG检索索引构建")
    print("=" * 70)

    print("\n当前检索Embedding模型：")
    print(MODEL_NAME)

    print("\n读取009完整案例库")
    df = pd.read_excel(input_file)
    print("案例数量：", len(df))
    print("字段数量：", len(df.columns))

    if len(df) != 187:
        raise ValueError(f"完整病因病机案例数量异常：应为187，实际为{len(df)}")

    required_columns = ["案例编号", "ID", "医案名", "疾病", "病因病机", "Retriever_Text"]
    missing_columns = [col for col in required_columns if col not in df.columns]
    if missing_columns:
        raise ValueError(f"缺少必要字段：{missing_columns}")
    print("字段检查通过")

    if df["Retriever_Text"].isna().sum() > 0:
        raise ValueError("Retriever_Text存在空值")

    texts = [clean_text(value) for value in df["Retriever_Text"]]
    empty_indices = [index for index, text in enumerate(texts) if text == ""]
    if empty_indices:
        raise ValueError(f"Retriever_Text存在空文本，案例索引：{empty_indices}")

    print("Retriever_Text检查完成")
    print("待Embedding文本数量：", len(texts))

    text_df = df[["案例编号", "ID", "医案名", "疾病", "病因病机", "Retriever_Text"]].copy()
    text_df.to_excel(text_file, index=False)

    print("\n加载Embedding模型")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cuda":
        print("CUDA可用")
        print("GPU数量：", torch.cuda.device_count())
        print("当前GPU：", torch.cuda.get_device_name(0))
    else:
        print("CUDA不可用，使用CPU")
    print("当前计算设备：", device)

    model = SentenceTransformer(MODEL_PATH, device=device)
    print("Embedding模型设备：", model.device)
    print("模型加载完成")

    print("\n开始Embedding计算")
    embeddings = model.encode(
        texts,
        batch_size=4,
        show_progress_bar=True,
        normalize_embeddings=True,
        convert_to_numpy=True
    )
    embeddings = np.asarray(embeddings, dtype="float32")
    print("Embedding完成")
    print("向量矩阵维度：", embeddings.shape)

    if embeddings.ndim != 2:
        raise ValueError(f"Embedding矩阵维度异常：{embeddings.shape}")
    if embeddings.shape[0] != 187:
        raise ValueError(f"Embedding数量异常：应为187，实际为{embeddings.shape[0]}")
    if not np.isfinite(embeddings).all():
        raise ValueError("Embedding矩阵存在NaN或Inf值")

    np.save(embedding_file, embeddings)

    mapping_df = df[["案例编号", "ID", "医案名", "疾病", "病因病机"]].copy()
    mapping_df.insert(0, "Embedding索引", range(len(mapping_df)))
    mapping_df.to_excel(mapping_file, index=False)

    del model
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    print("\n索引数据构建完成")
    print("Embedding文件：")
    print(embedding_file)
    print("\n案例映射文件：")
    print(mapping_file)
    print("\nRetriever文本文件：")
    print(text_file)
    print("=" * 70)
    print("013执行完成")
    print("=" * 70)

if __name__ == "__main__":
    main()
'''
(HD) tengzhaohang@amax:~/HQD/demo/病因病机填补$ python 013_RAG检索索引构建（Qwen3-embdedding）.py 
013：RAG检索索引构建
当前检索Embedding模型：
Qwen3-Embedding-8B
读取009完整案例库
案例数量： 187
字段数量： 24
字段检查通过
Retriever_Text检查完成
待Embedding文本数量： 187
加载Embedding模型
CUDA可用
GPU数量： 7
当前GPU： NVIDIA GeForce RTX 4090
当前计算设备： cuda
Loading weights: 100%|███████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 398/398 [00:00<00:00, 3485.42it/s]
Embedding模型设备： cuda:0
模型加载完成

开始Embedding计算
Batches: 100%|███████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 47/47 [00:03<00:00, 13.52it/s]
Embedding完成
向量矩阵维度： (187, 4096)
索引数据构建完成
Embedding文件：
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/013_RAG检索索引构建/013-3_Qwen3-Embedding-8B检索索引构建/Qwen3-Embedding-8B_embeddings.npy
案例映射文件：
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/013_RAG检索索引构建/013-3_Qwen3-Embedding-8B检索索引构建/Qwen3-Embedding-8B_案例映射.xlsx
Retriever文本文件：
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/013_RAG检索索引构建/013-3_Qwen3-Embedding-8B检索索引构建/Qwen3-Embedding-8B_Retriever_Text.xlsx
013执行完成
'''