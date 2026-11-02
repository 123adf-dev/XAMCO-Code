"""
实验：
    Retriever: Qwen3-Embedding-8B
    Retrieval: Top3 Similar Cases
    Generator: Gemini-3.8-flash
    Method: Retrieval-Augmented Generation + In-context Learning
任务：
    基于完整病因病机案例库检索结果，利用大语言模型推理补全缺失病因病机。
输入：
    011：缺失病因病机目标案例
    015：Qwen3-Embedding-8B检索结果
    009：完整案例LLM_Context_Text
输出：
    预测病因病机 + Prompt + 检索案例信息 + 检索相似度
"""
import os
import time
import torch
import pandas as pd
from tqdm import tqdm
from openai import OpenAI
# 1. GPU检查
print("=" * 80)
print("GPU环境检查")
print("=" * 80)

if not torch.cuda.is_available():
    raise RuntimeError("未检测到GPU")

print("CUDA状态:", "可用")
print("GPU数量:", torch.cuda.device_count())
print("当前GPU:", torch.cuda.get_device_name(0))
print("=" * 80)

# 2. Generator设置
MODEL_NAME = "gemini-3.8-flash"
API_KEY = "xxxxxxxxxxxx"
client = OpenAI(
    api_key=API_KEY,
    base_url="https://ai.amaxsmp.com/v1"
)

# 3. Retriever设置
RETRIEVER_MODEL = "Qwen3-Embedding-8B"
TOP_K = 3

# 4. System Prompt
SYSTEM_PROMPT = """
你是一名专业的中医古籍医案分析专家。

你的任务是：
根据目标医案信息，结合提供的相似完整医案案例，推断目标医案缺失的病因病机。

分析时综合考虑：
1. 疾病特点；
2. 症状表现；
3. 舌象与脉象信息；
4. 证候特点；
5. 治则治法体现的病理机制；
6. 处方及药物反映的病机方向。

参考医案用于提供相似病例知识背景，不要简单复制参考医案中的病因病机。

请结合目标医案自身信息，完成病因病机推理。

输出要求：
仅输出最终病因病机描述。
不要输出分析过程。
不要输出解释。
不要使用列表。
"""

# 5. 文件路径
BASE_DIR = "/home/tengzhaohang/HQD/out_data/out(病因病机填补)"
CASE_FILE = os.path.join(BASE_DIR, "009_RAG_ICL案例表示", "009_完整病因病机RAG_ICL案例表示.xlsx")
TARGET_FILE = os.path.join(BASE_DIR, "011_缺失病因病机目标案例表示构建", "011_缺失病因病机目标案例表示.xlsx")
RETRIEVAL_FILE = os.path.join(
    BASE_DIR,
    "015_RAG相似案例检索",
    "015-3_Qwen3-Embedding-8B相似案例检索",
    "Qwen3-Embedding-8B_Top3_相似案例检索结果.xlsx"
)
OUTPUT_DIR = os.path.join(BASE_DIR, "016_RAG_ICL病因病机生成")
os.makedirs(OUTPUT_DIR, exist_ok=True)
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "016_Gemini-3.8-flash_Qwen3-Embedding-8B_Top3_RAG_ICL结果.xlsx")
LOG_FILE = os.path.join(OUTPUT_DIR, "016运行日志.txt")

# 6. 日志
def log(text):
    print(text)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")

# 7. 读取数据
log("=" * 80)
log("读取实验数据")
case_df = pd.read_excel(CASE_FILE)
target_df = pd.read_excel(TARGET_FILE)
retrieval_df = pd.read_excel(RETRIEVAL_FILE)

log(f"完整案例数量:{len(case_df)}")
log(f"目标案例数量:{len(target_df)}")
log(f"检索结果数量:{len(retrieval_df)}")

# 8. ID标准化
for df, col in [
    (case_df, "ID"),
    (target_df, "ID"),
    (retrieval_df, "目标ID"),
    (retrieval_df, "Top1_ID"),
    (retrieval_df, "Top2_ID"),
    (retrieval_df, "Top3_ID")
]:
    df[col] = df[col].astype(str).str.strip()

log("ID标准化完成")

# 9. 完整案例索引
case_dict = dict(zip(case_df["ID"], case_df["LLM_Context_Text"]))
log(f"案例文本索引:{len(case_dict)}")

# 10. 构建参考案例
def build_reference_text(row):
    text = ""
    for i in range(1, TOP_K + 1):
        case_id = row[f"Top{i}_ID"]
        text += "\n\n" + f"【参考医案{i}】\n" + case_dict.get(case_id, "")
    return text

# 11. Prompt
def build_prompt(target_row, retrieval_row):
    reference_text = build_reference_text(retrieval_row)
    prompt = f"""
请根据以下参考完整医案，补全目标医案缺失的病因病机。

====================
参考完整医案
====================
{reference_text}

====================
目标医案
====================
{target_row["LLM_Target_Text"]}

====================
不要输出：
分析过程；
解释；
列表；
“病因病机：”等提示词。
"""
    return prompt
# 12. 调用LLM
def call_llm(prompt):
    try:
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        log(f"API错误:{e}")
        return "ERROR"

# 13. 初始化结果
if os.path.exists(OUTPUT_FILE):
    result_df = pd.read_excel(OUTPUT_FILE)
    log("检测已有结果，断点续跑")
else:
    result_df = target_df.copy()
    result_df["预测病因病机"] = ""
    result_df["Prompt"] = ""
    result_df["API状态"] = ""
    for i in range(1, 4):
        result_df[f"Top{i}_ID"] = ""
        result_df[f"Top{i}_similarity"] = None

# 14. RAG-ICL生成
log("=" * 80)
log("开始Gemini RAG-ICL病因病机生成")
log("=" * 80)

for idx, row in tqdm(result_df.iterrows(), total=len(result_df)):
    if str(row["预测病因病机"]) not in ["", "nan", "None"]:
        continue

    target_id = str(row["ID"])
    retrieval = retrieval_df[retrieval_df["目标ID"] == target_id]

    if len(retrieval) == 0:
        result_df.loc[idx, "API状态"] = "检索缺失"
        continue

    retrieval_row = retrieval.iloc[0]

    for i in range(1, 4):
        result_df.loc[idx, f"Top{i}_ID"] = retrieval_row[f"Top{i}_ID"]
        if f"Top{i}_相似度" in retrieval_row.index:
            result_df.loc[idx, f"Top{i}_similarity"] = retrieval_row[f"Top{i}_相似度"]

    prompt = build_prompt(row, retrieval_row)
    output = call_llm(prompt)

    result_df.loc[idx, "预测病因病机"] = output
    result_df.loc[idx, "Prompt"] = prompt
    result_df.loc[idx, "API状态"] = "完成"

    result_df.to_excel(OUTPUT_FILE, index=False)
    time.sleep(0.5)
# 15. 完成
log("=" * 80)
log("016执行完成")
log(f"输出文件:{OUTPUT_FILE}")
log("=" * 80)
'''
==========
GPU环境检查
==========
CUDA状态: 可用
GPU数量: 7
当前GPU: NVIDIA GeForce RTX 4090
==========
==========
读取实验数据
完整案例数量:187
目标案例数量:125
检索结果数量:125
ID标准化完成
案例文本索引:187
==========
开始Gemini RAG-ICL病因病机生成
==========
100%|██████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 125/125 [22:18<00:00, 10.71s/it]
==========
016执行完成
输出文件:/home/tengzhaohang/HQD/out_data/out(病因病机填补)/016_RAG_ICL病因病机生成//016_Gemini-3.8-flash_Qwen3-Embedding-8B_Top3_RAG_ICL结果.xlsx
==========
'''