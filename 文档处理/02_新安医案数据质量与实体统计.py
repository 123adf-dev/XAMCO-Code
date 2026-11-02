"""
文件名称：
02_新安医案数据质量与实体统计.py
功能：
基于01阶段标准化医案数据，
完成：
1. 数据规模统计
2. 字段完整性分析
3. 实体唯一数量统计
4. 治疗知识字段分布分析
输入：01_标准化医案数据.xlsx
输出：02_新安医案数据质量报告.xlsx   02_新安医案实体统计报告.txt
"""
import pandas as pd
import os
from datetime import datetime
# 1. 路径配置
input_file = r"H:\LAB\out-data\out(文档处理)\01_标准化医案数据.xlsx"
output_dir = r"H:\LAB\out-data\out(文档处理)"
quality_output = os.path.join(output_dir, "02_新安医案数据质量报告.xlsx")
entity_output = os.path.join(output_dir, "02_新安医案实体统计报告.txt")
# 2. 读取数据
print("\n[1/5] 正在读取标准化数据...")
df = pd.read_excel(input_file, engine="openpyxl")
print(f"读取医案数量：{len(df)}")
# 3. 数据规模
case_count = len(df)
field_count = len(df.columns)
# 4. 字段完整性统计
print("\n[2/5] 正在统计字段完整性...")
quality_list = []
for col in df.columns:
    total = len(df)
    valid = df[col].notna().sum()
    missing = total - valid
    completeness = round(valid / total * 100, 2)
    quality_list.append([col, total, valid, missing, completeness])

quality_df = pd.DataFrame(
    quality_list,
    columns=["字段", "总数量", "有效数量", "缺失数量", "完整率(%)"]
)
# 5. 实体唯一数量统计
print("\n[3/5] 正在统计实体数量...")
entity_fields = {
    "医家": "physician",
    "出处": "sourceBook",
    "疾病": "disease",
    "症状": "symptom",
    "舌象": "tongueManifestation",
    "脉象": "pulseManifestation",
    "证候": "syndrome",
    "病因病机": "etiologyPathogenesis",
    "原始治则治法": "originalTherapeuticPrincipleAndMethod",
    "治则": "therapeuticPrinciple",
    "治法": "therapeuticMethod",
    "处方": "prescription",
    "药物": "herb"
}
entity_results = []
for cn, en in entity_fields.items():
    count = df[en].dropna().astype(str).str.strip().replace("", None).dropna().nunique()
    entity_results.append([cn, count])
# 6. 治疗知识组合分析
print("\n[4/5] 正在分析治疗知识结构...")
def has_value(x):
    return pd.notna(x) and str(x).strip() != ""
treatment_stats = {
    "仅原始治则治法": 0,
    "仅标准化治则治法": 0,
    "原始表达与标准化同时存在": 0,
    "治疗字段均缺失": 0
}
for _, row in df.iterrows():
    original = has_value(row["originalTherapeuticPrincipleAndMethod"])
    principle = has_value(row["therapeuticPrinciple"])
    method = has_value(row["therapeuticMethod"])
    standard = principle or method
    if original and not standard:
        treatment_stats["仅原始治则治法"] += 1
    elif standard and not original:
        treatment_stats["仅标准化治则治法"] += 1
    elif original and standard:
        treatment_stats["原始表达与标准化同时存在"] += 1
    else:
        treatment_stats["治疗字段均缺失"] += 1
# 7. 保存Excel质量报告
print("\n[5/5] 正在保存分析结果...")
with pd.ExcelWriter(quality_output, engine="openpyxl") as writer:
    quality_df.to_excel(writer, sheet_name="字段完整性", index=False)
    pd.DataFrame(entity_results, columns=["实体类型", "唯一数量"]).to_excel(writer, sheet_name="实体数量统计", index=False)
    pd.DataFrame(list(treatment_stats.items()), columns=["治疗知识类型", "数量"]).to_excel(writer, sheet_name="治疗字段分析", index=False)
# 8. 保存TXT报告
with open(entity_output, "w", encoding="utf-8") as f:
    f.write("新安医学古籍医案实体统计报告\n")
    f.write("="*60+"\n\n")
    f.write(f"生成时间：{datetime.now()}\n")
    f.write(f"医案数量：{case_count}\n")
    f.write(f"字段数量：{field_count}\n\n")
    f.write("实体唯一数量统计：\n")
    f.write("-"*40+"\n")
    for item in entity_results:
        f.write(f"{item[0]}：{item[1]}\n")
    f.write("\n治疗知识结构分析：\n")
    f.write("-"*40+"\n")
    for k, v in treatment_stats.items():
        f.write(f"{k}：{v}\n")
print("\n================================")
print("02 数据质量与实体统计完成")
print("================================")
print("Excel报告：", quality_output)
print("TXT报告：", entity_output)

#输出
'''
[1/5] 正在读取标准化数据...
读取医案数量：312

[2/5] 正在统计字段完整性...

[3/5] 正在统计实体数量...

[4/5] 正在分析治疗知识结构...

[5/5] 正在保存分析结果...

================================
02 数据质量与实体统计完成
================================
Excel报告： H:\LAB\out-data\out(文档处理)\02_新安医案数据质量报告.xlsx
TXT报告： H:\LAB\out-data\out(文档处理)\02_新安医案实体统计报告.txt

'''