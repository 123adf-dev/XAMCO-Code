"""
功能：
    1. 读取016 Gemini RAG-ICL生成结果
    2. 检查API生成状态
    3. 清洗预测病因病机文本
    4. 统计输出长度
    5. 检查输出质量
    6. 检查RAG检索信息完整性
    7. 输出标准化预测结果
"""
import os
import re
import pandas as pd
# 1. 路径
BASE_DIR = "/home/tengzhaohang/HQD/out_data/out(病因病机填补)"
INPUT_FILE = os.path.join(
    BASE_DIR,
    "016_RAG_ICL病因病机生成",
    "016_Gemini-3.8-flash_Qwen3-Embedding-8B_Top3_RAG_ICL结果.xlsx"
)
OUTPUT_DIR = os.path.join(BASE_DIR, "017_RAG_ICL结果整理与质量检查")
os.makedirs(OUTPUT_DIR, exist_ok=True)

OUTPUT_FILE = os.path.join(
    OUTPUT_DIR,
    "017_Gemini-3.8-flash_Qwen3-Embedding-8B_Top3_RAG_ICL结果整理.xlsx"
)
REPORT_FILE = os.path.join(OUTPUT_DIR, "017_RAG_ICL结果质量检查报告.xlsx")
LOG_FILE = os.path.join(OUTPUT_DIR, "017运行日志.txt")
# 2. 日志
def log(text):
    print(text)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")
# 3. 读取数据
log("=" * 80)
log("017 RAG-ICL结果整理与质量检查")
log("=" * 80)

df = pd.read_excel(INPUT_FILE)
log(f"读取结果数量:{len(df)}")
# 4. 字段检查
required_fields = [
    "ID",
    "预测病因病机",
    "API状态",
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
# 5. API状态统计
status_count = df["API状态"].value_counts().reset_index()
status_count.columns = ["状态", "数量"]
print(status_count)
# 6. 病因病机文本清洗
def clean_text(text):
    if pd.isna(text):
        return ""
    text = str(text).strip()

    patterns = [
        r"^病因病机[:：]\s*",
        r"^病机[:：]\s*",
        r"^答案[:：]\s*"
    ]

    for p in patterns:
        text = re.sub(p, "", text)

    text = re.sub(r"\s+", " ", text)
    return text.strip()

df["预测病因病机_整理"] = df["预测病因病机"].apply(clean_text)
# 7. 输出长度统计
df["预测长度_字符数"] = df["预测病因病机_整理"].apply(len)
# 8. 生成质量检查
def quality_check(row):
    """
    病因病机生成质量检查
    """
    if row["API状态"] != "完成":
        return "API异常"

    prediction = str(row["预测病因病机_整理"]).strip()
    if prediction == "":
        return "空输出"

    if len(prediction) > 500:
        return "过长"

    if len(prediction) <= 3:
        return "短术语输出"

    return "正常"

df["结果质量"] = df.apply(quality_check, axis=1)

# 9. RAG检索信息完整性检查
def retrieval_check(row):
    ids = [row["Top1_ID"], row["Top2_ID"], row["Top3_ID"]]
    for x in ids:
        if pd.isna(x) or str(x).strip() == "":
            return "检索信息缺失"
    return "完整"

df["检索信息状态"] = df.apply(retrieval_check, axis=1)

# 10. RAG检索信息统计
retrieval_summary = pd.DataFrame(
    {
        "指标": [
            "平均Top1相似度",
            "平均Top2相似度",
            "平均Top3相似度",
            "Top1-Top2平均相似度差"
        ],
        "结果": [
            df["Top1_similarity"].mean(),
            df["Top2_similarity"].mean(),
            df["Top3_similarity"].mean(),
            (df["Top1_similarity"] - df["Top2_similarity"]).mean()
        ]
    }
)

# 11. 保存整理结果
df.to_excel(OUTPUT_FILE, index=False)
log("整理结果保存完成")
log(OUTPUT_FILE)

# 12. 质量报告
quality_report = df["结果质量"].value_counts().reset_index()
quality_report.columns = ["质量类别", "数量"]

retrieval_report = df["检索信息状态"].value_counts().reset_index()
retrieval_report.columns = ["检索状态", "数量"]

summary = pd.DataFrame(
    {
        "指标": [
            "案例总数",
            "API完成数量",
            "平均输出长度",
            "最大输出长度",
            "最小输出长度"
        ],
        "结果": [
            len(df),
            sum(df["API状态"] == "完成"),
            df["预测长度_字符数"].mean(),
            df["预测长度_字符数"].max(),
            df["预测长度_字符数"].min()
        ]
    }
)

with pd.ExcelWriter(REPORT_FILE) as writer:
    status_count.to_excel(writer, sheet_name="API状态统计", index=False)
    quality_report.to_excel(writer, sheet_name="结果质量统计", index=False)
    retrieval_report.to_excel(writer, sheet_name="检索完整性统计", index=False)
    summary.to_excel(writer, sheet_name="总体统计", index=False)
    retrieval_summary.to_excel(writer, sheet_name="检索信息统计", index=False)

log("质量报告保存完成")
log(REPORT_FILE)
log("=" * 80)
log("017执行完成")
log("=" * 80)
'''
017 RAG-ICL结果整理与质量检查
读取结果数量:125
字段检查通过
   状态   数量
0  完成  125
整理结果保存完成
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/017_RAG_ICL结果整理与质量检查//017_Gemini-3.8-flash_Qwen3-Embedding-8B_Top3_RAG_ICL结果整理.xlsx
质量报告保存完成
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/017_RAG_ICL结果整理与质量检查//017_RAG_ICL结果质量检查报告.xlsx
017执行完成
'''