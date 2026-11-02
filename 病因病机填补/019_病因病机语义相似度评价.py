"""
功能：
    对普通RAG-ICL生成的病因病机结果进行语义一致性评价。
输入：
    017_RAG_ICL结果整理.xlsx
评价文本：
    目标医案文本：LLM_Target_Text
    预测文本：预测病因病机_整理
评价模型：
    1. multilingual-e5-large
    2. text2vec-large-chinese
    3. M3E-large
评价方法：
    Embedding编码 + 余弦相似度
"""
import os
import torch
import pandas as pd
from tqdm import tqdm
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity
# 1. 环境
print("=" * 80)
print("019 病因病机语义相似度评价")
print("=" * 80)
device = "cuda" if torch.cuda.is_available() else "cpu"
print("运行设备:", device)
# 2. 路径
BASE_DIR = "/home/tengzhaohang/HQD/out_data/out(病因病机填补)"
INPUT_FILE = os.path.join(
    BASE_DIR,
    "017_RAG_ICL结果整理与质量检查",
    "017_Gemini-3.8-flash_Qwen3-Embedding-8B_Top3_RAG_ICL结果整理.xlsx"
)
OUTPUT_DIR = os.path.join(
    BASE_DIR,
    "019_病因病机语义相似度评价"
)
os.makedirs(OUTPUT_DIR, exist_ok=True)

OUTPUT_FILE = os.path.join(
    OUTPUT_DIR,
    "019_Gemini-3.8-flash_Qwen3-Embedding-8B_Top3_语义相似度评价结果.xlsx"
)
LOG_FILE = os.path.join(
    OUTPUT_DIR,
    "019运行日志.txt"
)

# 3. 日志
def log(text):
    print(text)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")
# 4. 读取017结果
df = pd.read_excel(INPUT_FILE)
log(f"预测结果数量:{len(df)}")
# 5. 字段检查
required_fields = [
    "ID",
    "LLM_Target_Text",
    "预测病因病机_整理",
    "Top1_ID",
    "Top2_ID",
    "Top3_ID",
    "Top1_similarity",
    "Top2_similarity",
    "Top3_similarity"
]

for field in required_fields:
    if field not in df.columns:
        raise ValueError(f"缺少字段:{field}")

log("字段检查通过")

# 6. 文本准备
target_texts = df["LLM_Target_Text"].fillna("").astype(str).tolist()
prediction_texts = df["预测病因病机_整理"].fillna("").astype(str).tolist()

# 7. 模型路径
MODEL_PATHS = {
    "multilingual-e5-large": "/home/tengzhaohang/HQD/model/multilingual-e5-large",
    "text2vec-large-chinese": "/home/tengzhaohang/HQD/model/text2vec-large-chinese-main",
    "m3e-large": "/home/tengzhaohang/HQD/model/M3E-large"
}

# 8. 加载评价模型
models = {}
for name, path in MODEL_PATHS.items():
    log("=" * 80)
    log(f"加载评价Embedding模型:{name}")
    model = SentenceTransformer(path, device=device)
    models[name] = model
    log("加载完成")

# 9. 语义相似度计算
for model_name, model in models.items():
    log("=" * 80)
    log(f"开始评价:{model_name}")

    target_embeddings = model.encode(
        target_texts,
        batch_size=16,
        show_progress_bar=True,
        normalize_embeddings=True
    )
    prediction_embeddings = model.encode(
        prediction_texts,
        batch_size=16,
        show_progress_bar=True,
        normalize_embeddings=True
    )
    scores = []
    for i in tqdm(range(len(df)), desc=model_name):
        score = cosine_similarity(
            [target_embeddings[i]],
            [prediction_embeddings[i]]
        )[0][0]
        scores.append(float(score))
    df[model_name + "_语义相似度"] = scores
    log(f"{model_name}评价完成")
# 10. 汇总统计
summary = pd.DataFrame(
    {
        "评价模型": [
            "multilingual-e5-large",
            "text2vec-large-chinese",
            "m3e-large"
        ],
        "平均语义相似度": [
            df["multilingual-e5-large_语义相似度"].mean(),
            df["text2vec-large-chinese_语义相似度"].mean(),
            df["m3e-large_语义相似度"].mean()
        ],
        "标准差": [
            df["multilingual-e5-large_语义相似度"].std(),
            df["text2vec-large-chinese_语义相似度"].std(),
            df["m3e-large_语义相似度"].std()
        ]
    }
)
# 11. 保存
with pd.ExcelWriter(OUTPUT_FILE) as writer:
    df.to_excel(writer, sheet_name="逐病例评价结果", index=False)
    summary.to_excel(writer, sheet_name="评价模型汇总", index=False)
log("=" * 80)
log("019执行完成")
log(OUTPUT_FILE)
log("=" * 80)
'''
==========
019 病因病机语义相似度评价
==========
运行设备: cuda
预测结果数量:125
字段检查通过
==========
加载评价Embedding模型:multilingual-e5-large
Loading weights: 100%|███████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 391/391 [00:00<00:00, 5902.81it/s]
加载完成
==========
加载评价Embedding模型:text2vec-large-chinese
Loading weights: 100%|████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 391/391 [00:01<00:00, 360.58it/s]
加载完成
==========
加载评价Embedding模型:m3e-large
Loading weights: 100%|███████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 391/391 [00:00<00:00, 8446.81it/s]
加载完成
==========
开始评价:multilingual-e5-large
Batches: 100%|█████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 8/8 [00:00<00:00,  9.92it/s]
Batches: 100%|█████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 8/8 [00:00<00:00, 55.32it/s]
multilingual-e5-large: 100%|█████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 125/125 [00:00<00:00, 3440.16it/s]
multilingual-e5-large评价完成
==========
开始评价:text2vec-large-chinese
Batches: 100%|█████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 8/8 [00:00<00:00, 17.67it/s]
Batches: 100%|█████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 8/8 [00:00<00:00, 37.65it/s]
text2vec-large-chinese: 100%|████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 125/125 [00:00<00:00, 2641.70it/s]
text2vec-large-chinese评价完成
==========
开始评价:m3e-large
Batches: 100%|█████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 8/8 [00:00<00:00, 17.57it/s]
Batches: 100%|█████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 8/8 [00:00<00:00, 57.89it/s]
m3e-large: 100%|█████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 125/125 [00:00<00:00, 3621.77it/s]
m3e-large评价完成
==========
019执行完成
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/019_病因病机语义相似度评价//019_Gemini-3.8-flash_Qwen3-Embedding-8B_Top3_语义相似度评价结果.xlsx
==========

'''