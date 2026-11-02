"""
功能：检查001基础Instruction数据集质量。
检查内容：
1. 数据结构检查
2. 任务数量统计
3. 每任务随机抽查10条
4. 输入输出泄漏检查
5. 最终证候检查
6. 最终治则治法检查
"""
import os
import json
import random
import pandas as pd
# 路径
INPUT_FILE = r"H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\001_构建基础Instruction数据集\XAMCO基础Instruction数据集.json"
OUTPUT_DIR = r"H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\001_基础Instruction数据集检查"
os.makedirs(OUTPUT_DIR, exist_ok=True)
# 读取数据
print("读取Instruction数据...")
with open(INPUT_FILE, "r", encoding="utf-8") as f:
    dataset = json.load(f)
print(f"数据量：{len(dataset)}")
df = pd.DataFrame(dataset)
# 1. 基础结构检查
required_fields = [
    "id",
    "task_type",
    "instruction",
    "input",
    "output",
    "metadata"
]
structure_result = []
for field in required_fields:
    structure_result.append({
        "字段": field,
        "是否存在": field in df.columns
    })
structure_df = pd.DataFrame(structure_result)
structure_df.to_excel(os.path.join(OUTPUT_DIR, "001_数据结构检查.xlsx"), index=False)
# 2. 任务统计
task_count = df["task_type"].value_counts().reset_index()
task_count.columns = ["任务类型", "数量"]
task_count.to_excel(os.path.join(OUTPUT_DIR, "002_任务数量统计.xlsx"), index=False)
# 3. 随机抽查
random.seed(42)
sample_records = []
for task in df["task_type"].unique():
    task_df = df[df["task_type"] == task]
    sample_num = min(10, len(task_df))
    samples = task_df.sample(sample_num, random_state=42)
    for _, row in samples.iterrows():
        sample_records.append({
            "任务类型": task,
            "ID": row["id"],
            "instruction": row["instruction"],
            "input": json.dumps(row["input"], ensure_ascii=False),
            "output": json.dumps(row["output"], ensure_ascii=False)
        })
sample_df = pd.DataFrame(sample_records)
sample_df.to_excel(os.path.join(OUTPUT_DIR, "003_随机抽查样本.xlsx"), index=False)
# 4. 输入输出泄漏检查
leak_result = []
for _, row in df.iterrows():
    input_text = json.dumps(row["input"], ensure_ascii=False)
    output_text = json.dumps(row["output"], ensure_ascii=False)
    leak = False
    if output_text.replace(" ", "") in input_text.replace(" ", ""):
        leak = True
    leak_result.append({
        "ID": row["id"],
        "任务": row["task_type"],
        "是否泄漏": leak
    })
leak_df = pd.DataFrame(leak_result)
leak_df.to_excel(os.path.join(OUTPUT_DIR, "004_输入输出泄漏检查.xlsx"), index=False)
# 5. 最终字段检查
special_check = []
for _, row in df.iterrows():
    if row["task_type"] == "证候生成":
        output = row["output"]
        special_check.append({
            "ID": row["id"],
            "检查项目": "最终证候存在",
            "结果": "证候" in output
        })
    if row["task_type"] == "治则治法生成":
        output = row["output"]
        special_check.append({
            "ID": row["id"],
            "检查项目": "最终治则治法存在",
            "结果": "治则治法" in output
        })
special_df = pd.DataFrame(special_check)
special_df.to_excel(os.path.join(OUTPUT_DIR, "005_关键字段检查.xlsx"), index=False)
# 6. 汇总报告
report = (
    "001基础Instruction数据集检查报告\n"
    "================================\n\n"
    f"总样本数量：{len(df)}\n\n"
    "任务统计：\n"
)
for _, row in task_count.iterrows():
    report += f"{row['任务类型']}：{row['数量']}\n"
report += "\n检查完成。\n"
with open(os.path.join(OUTPUT_DIR, "检查报告.txt"), "w", encoding="utf-8") as f:
    f.write(report)
print("=" * 60)
print("001检查完成")
print(OUTPUT_DIR)
print("=" * 60)
'''
001基础Instruction数据集检查报告
================================
总样本数量：2808
任务统计：
医案结构化理解：312
临床表现信息抽取：312
疾病识别：312
证候生成：312
病因病机生成：312
治则治法生成：312
处方药物关系：312
医案溯源识别：312
医案摘要生成：312
检查完成。
读取Instruction数据...
数据量：2808
============================================================
001检查完成
H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\001_基础Instruction数据集检查
============================================================
'''