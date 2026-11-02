"""
文件名称：
01_新安医案数据读取与字段映射.py
功能：
读取新安医学古籍医案结构化数据，
完成字段标准化映射。
输入：
H:\LAB\pri-data\完整数据集.xlsx
Sheet：0905
输出：
H:\LAB\out-data\out(文档处理)
    01_标准化医案数据.xlsx
    01_字段映射说明.xlsx
    01_数据读取日志.txt
"""
import pandas as pd
import os
from datetime import datetime
# 1. 路径配置
input_file = r"H:\LAB\pri-data\完整数据集.xlsx"
sheet_name = "0905"
output_dir = r"H:\LAB\out-data\out(文档处理)"
if not os.path.exists(output_dir):
    os.makedirs(output_dir)
standard_file = os.path.join(output_dir, "01_标准化医案数据.xlsx")
mapping_file = os.path.join(output_dir, "01_字段映射说明.xlsx")
log_file = os.path.join(output_dir, "01_数据读取日志.txt")
# 2. 字段映射
field_mapping = {
    # 医案基本信息
    "ID": "caseID",
    "医案名": "caseTitle",
    "医家": "physician",
    "出处": "sourceBook",

    # 临床信息
    "疾病": "disease",
    "症状": "symptom",
    "舌象": "tongueManifestation",
    "脉象": "pulseManifestation",

    # 辨证信息
    "证候": "syndrome",
    "病因病机": "etiologyPathogenesis",

    # 治疗知识
    # 原始综合治疗表达
    "治则治法": "originalTherapeuticPrincipleAndMethod",
    # 专家标准化结果
    "治则": "therapeuticPrinciple",
    "治法": "therapeuticMethod",

    # 方药信息
    "处方": "prescription",
    "药物": "herb",

    # 原文
    "原始医案": "originalText"
}
# 3. 读取Excel
print("正在读取Excel...")
df = pd.read_excel(input_file, sheet_name=sheet_name)
print(f"读取医案数量：{len(df)}")
# 4. 字段完整性检查
missing = []
for col in field_mapping.keys():
    if col not in df.columns:
        missing.append(col)
if missing:
    raise Exception("缺少字段：" + str(missing))
# 5. 字段转换
df_standard = df.rename(columns=field_mapping)
# 6. 空值统一
df_standard = df_standard.where(pd.notnull(df_standard), None)
# 7. 保存标准化数据
df_standard.to_excel(standard_file, index=False, engine="openpyxl")
# 8. 保存字段映射说明
mapping_df = pd.DataFrame(
    {
        "原始字段": list(field_mapping.keys()),
        "标准字段": list(field_mapping.values()),
        "说明": ["用于XAMCO本体实例化"] * len(field_mapping)
    }
)
mapping_df.to_excel(mapping_file, index=False, engine="openpyxl")
# 9. 输出日志
with open(log_file, "w", encoding="utf-8") as f:
    f.write("新安医学古籍医案数据读取日志\n")
    f.write("="*60+"\n")
    f.write(f"时间：{datetime.now()}\n")
    f.write(f"输入文件：{input_file}\n")
    f.write(f"数据表：{sheet_name}\n")
    f.write(f"医案数量：{len(df_standard)}\n\n")
    f.write("标准字段列表：\n")
    for c in df_standard.columns:
        f.write(c+"\n")

print("\n==============================")
print("01 数据读取与字段映射完成")
print("==============================")
print("标准数据：", standard_file)
print("字段说明：", mapping_file)
print("运行日志：", log_file)
#输出
'''
正在读取Excel...
读取医案数量：312

==============================
01 数据读取与字段映射完成
==============================
标准数据： H:\LAB\out-data\out(文档处理)\01_标准化医案数据.xlsx
字段说明： H:\LAB\out-data\out(文档处理)\01_字段映射说明.xlsx
运行日志： H:\LAB\out-data\out(文档处理)\01_数据读取日志.txt
'''