"""
功能：
    统计019三个评价Embedding模型语义相似度结果。
输入：
    019_Gemini-3.8-flash_Qwen3-Embedding-8B_Top3_语义相似度评价结果.xlsx
评价模型：
    multilingual-e5-large
    text2vec-large-chinese
    m3e-large
输出：
    1. 评价模型汇总
    2. 逐病例评价结果
"""
import os
import pandas as pd

# 路径
BASE_DIR = "/home/tengzhaohang/HQD/out_data/out(病因病机填补)"
INPUT_FILE = os.path.join(
    BASE_DIR,
    "019_病因病机语义相似度评价",
    "019_Gemini-3.8-flash_Qwen3-Embedding-8B_Top3_语义相似度评价结果.xlsx"
)
OUTPUT_DIR = os.path.join(
    BASE_DIR,
    "020_语义相似度评价结果统计"
)
os.makedirs(OUTPUT_DIR, exist_ok=True)

OUTPUT_FILE = os.path.join(
    OUTPUT_DIR,
    "020_Gemini-3.8-flash_Qwen3-Embedding-8B_Top3_语义相似度统计.xlsx"
)
# 读取
print("020 语义相似度评价结果统计")

df = pd.read_excel(
    INPUT_FILE,
    sheet_name="逐病例评价结果"
)
print(f"读取评价结果数量:{len(df)}")

# 字段检查
score_fields = [
    "multilingual-e5-large_语义相似度",
    "text2vec-large-chinese_语义相似度",
    "m3e-large_语义相似度"
]

for field in score_fields:
    if field not in df.columns:
        raise ValueError(f"缺少字段:{field}")

print("字段检查通过")

# 模型统计
records = []
for field in score_fields:
    model_name = field.replace("_语义相似度", "")
    values = df[field]
    records.append({
        "评价模型": model_name,
        "平均语义相似度": values.mean(),
        "标准差": values.std(),
        "中位数": values.median(),
        "最大值": values.max(),
        "最小值": values.min(),
        "评价数量": values.count()
    })
summary_df = pd.DataFrame(records)
# 逐病例结果
case_columns = [
    "ID",
    "医案名",
    "疾病",
    "预测病因病机_整理",
    "multilingual-e5-large_语义相似度",
    "text2vec-large-chinese_语义相似度",
    "m3e-large_语义相似度"
]

case_df = df[[c for c in case_columns if c in df.columns]].copy()
case_df.rename(
    columns={"预测病因病机_整理": "预测病因病机"},
    inplace=True
)

# 保存
with pd.ExcelWriter(OUTPUT_FILE) as writer:
    summary_df.to_excel(writer, sheet_name="评价模型汇总", index=False)
    case_df.to_excel(writer, sheet_name="逐病例评价结果", index=False)

print("020执行完成")
print(OUTPUT_FILE)
'''
==========
020 语义相似度评价结果统计
==========
读取评价结果数量:125
字段检查通过
==========
020执行完成
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/020_语义相似度评价结果统计//020_Gemini-3.8-flash_Qwen3-Embedding-8B_Top3_语义相似度统计.xlsx
==========
'''