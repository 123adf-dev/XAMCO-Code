"""
功能：
    构建普通RAG-ICL病因病机推理结果评价输入数据。
输入：
    017：普通RAG-ICL生成结果
    011：缺失病因病机目标案例表示
输出：
    018_RAG_ICL评价数据集.xlsx
用途：
    用于后续：
    1. 知识要素一致性评价
    2. 语义相似一致性评价
    3. 专家一致性评价
"""
import os
import pandas as pd

# 1. 路径
BASE_DIR = "/home/tengzhaohang/HQD/out_data/out(病因病机填补)"

PRED_FILE = os.path.join(
    BASE_DIR,
    "017_RAG_ICL结果整理与质量检查",
    "017_Gemini-3.8-flash_Qwen3-Embedding-8B_Top3_RAG_ICL结果整理.xlsx"
)

TARGET_FILE = os.path.join(
    BASE_DIR,
    "011_缺失病因病机目标案例表示构建",
    "011_缺失病因病机目标案例表示.xlsx"
)
OUTPUT_DIR = os.path.join(
    BASE_DIR,
    "018_RAG_ICL评价数据整理"
)
os.makedirs(OUTPUT_DIR, exist_ok=True)
OUTPUT_FILE = os.path.join(
    OUTPUT_DIR,
    "018_Gemini-3.8-flash_Qwen3-Embedding-8B_Top3_RAG_ICL评价数据集.xlsx"
)
LOG_FILE = os.path.join(
    OUTPUT_DIR,
    "018运行日志.txt"
)
# 2. 日志
def log(text):
    print(text)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")
# 3. 读取
log("=" * 80)
log("018 普通RAG-ICL评价数据整理")
log("=" * 80)

pred_df = pd.read_excel(PRED_FILE)
target_df = pd.read_excel(TARGET_FILE)

log(f"017预测结果数量:{len(pred_df)}")
log(f"011目标案例数量:{len(target_df)}")

# 4. 字段检查
pred_fields = [
    "ID",
    "预测病因病机_整理",
    "Top1_ID",
    "Top2_ID",
    "Top3_ID",
    "Top1_similarity",
    "Top2_similarity",
    "Top3_similarity"
]
target_fields = [
    "ID",
    "LLM_Target_Text"
]
for f in pred_fields:
    if f not in pred_df.columns:
        raise ValueError(f"017缺少字段:{f}")

for f in target_fields:
    if f not in target_df.columns:
        raise ValueError(f"011缺少字段:{f}")

log("字段检查通过")
# 5. ID标准化
pred_df["ID"] = pred_df["ID"].astype(str).str.strip()
target_df["ID"] = target_df["ID"].astype(str).str.strip()
log("ID标准化完成")
# 6. 合并评价数据
merge_fields = ["ID", "LLM_Target_Text"]
evaluation_df = pd.merge(
    target_df[merge_fields],
    pred_df[[
        "ID",
        "预测病因病机_整理",
        "Top1_ID",
        "Top2_ID",
        "Top3_ID",
        "Top1_similarity",
        "Top2_similarity",
        "Top3_similarity"
    ]],
    on="ID",
    how="inner"
)
log(f"合并后评价病例数量:{len(evaluation_df)}")
if len(evaluation_df) != len(target_df):
    raise ValueError("存在目标病例未匹配预测结果")
# 7. 字段重命名
evaluation_df.rename(
    columns={
        "LLM_Target_Text": "目标医案信息",
        "预测病因病机_整理": "预测病因病机"
    },
    inplace=True
)
# 8. 添加评价状态字段
evaluation_df["知识要素评价"] = ""
evaluation_df["语义相似评价"] = ""
evaluation_df["专家评价"] = ""
# 9. 保存
evaluation_df.to_excel(OUTPUT_FILE, index=False)
log("评价数据集保存完成")
log(OUTPUT_FILE)
log("=" * 80)
log("018执行完成")
log("=" * 80)
'''
==========
018 普通RAG-ICL评价数据整理
==========
017预测结果数量:125
011目标案例数量:125
字段检查通过
ID标准化完成
合并后评价病例数量:125
评价数据集保存完成
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/018_RAG_ICL评价数据整理//018_Gemini-3.8-flash_Qwen3-Embedding-8B_Top3_RAG_ICL评价数据集.xlsx
==========
018执行完成
==========
'''