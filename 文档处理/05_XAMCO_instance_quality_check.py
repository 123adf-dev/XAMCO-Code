"""
文件名称：
05_XAMCO_instance_quality_check.py
功能：
对04_XAMCO_instance.json进行XAMCO实例化质量检查。
检查内容：
1. 统计XAMCO各类实例数量；
2. 统计全部对象属性关系数量；
3. 统计不同来源类产生的关系数量；
4. 统计XinAnMedicalCase实例关系情况；
5. 统计Prescription与Herb之间hasHerbComponent关系；
6. 统计实例属性完整性。
输入：
04_XAMCO_instance.json
输出：
05_XAMCO_instance_quality_check.xlsx
"""
import json
import pandas as pd
from collections import Counter
# 文件路径
input_json = r"H:\LAB\out-data\out(文档处理)\04_XAMCO_instance.json"
output_excel = r"H:\LAB\out-data\out(文档处理)\05_XAMCO_instance_quality_check.xlsx"
# 读取JSON
with open(input_json, "r", encoding="utf-8") as f:
    data = json.load(f)
instances = data["instances"]
print("实例总数量：", len(instances))
# 1. 实例数量统计
type_counter = Counter()
for inst in instances:
    type_counter[inst["type"]] += 1
df_instance = pd.DataFrame([{"className": k, "instanceCount": v} for k, v in type_counter.items()])
# 2. 全部对象属性关系统计
property_counter = Counter()
all_relation_rows = []
for inst in instances:
    source_id = inst["id"]
    source_type = inst["type"]
    relations = inst.get("relations", [])
    for rel in relations:
        property_name = rel.get("property", "")
        property_counter[property_name] += 1
        all_relation_rows.append({
            "sourceID": source_id,
            "sourceType": source_type,
            "property": property_name,
            "targetID": rel.get("target", ""),
            "targetName": rel.get("targetName", "")
        })
df_relation = pd.DataFrame([{"objectProperty": k, "relationCount": v} for k, v in property_counter.items()])
# 3. 关系来源统计
source_relation_counter = Counter()
for row in all_relation_rows:
    source_relation_counter[row["sourceType"]] += 1
df_source_relation = pd.DataFrame([{"sourceClass": k, "relationCount": v} for k, v in source_relation_counter.items()])
# 4. 医案实例关系统计
case_relation_rows = []
for inst in instances:
    if inst["type"] != "XinAnMedicalCase":
        continue
    relations = inst.get("relations", [])
    case_relation_rows.append({
        "caseID": inst.get("dataProperties", {}).get("caseID", inst["id"]),
        "caseTitle": inst.get("name", ""),
        "relationCount": len(relations)
    })
df_case_relation = pd.DataFrame(case_relation_rows)
# 5. Physician → SourceBook 关系统计
physician_sourcebook_rows = []
for inst in instances:
    if inst["type"] != "XinAnPhysician":
        continue
    for rel in inst.get("relations", []):
        if rel.get("property") == "hasAssociatedSourceBook":
            physician_sourcebook_rows.append({
                "physicianID": inst["id"],
                "physicianName": inst.get("name", ""),
                "sourceBookID": rel.get("target", ""),
                "sourceBookName": rel.get("targetName", "")
            })
df_physician_sourcebook = pd.DataFrame(physician_sourcebook_rows)
# 5. Prescription → Herb关系统计
prescription_herb_rows = []
for inst in instances:
    if inst["type"] != "Prescription":
        continue
    for rel in inst.get("relations", []):
        if rel.get("property") == "hasHerbComponent":
            prescription_herb_rows.append({
                "prescriptionID": inst["id"],
                "prescriptionName": inst.get("name", ""),
                "herbID": rel.get("target", ""),
                "herbName": rel.get("targetName", "")
            })
df_prescription_herb = pd.DataFrame(prescription_herb_rows)
# 6. 实例属性统计
instance_property_rows = []
for inst in instances:
    data_properties = inst.get("dataProperties", {})
    relations = inst.get("relations", [])
    instance_property_rows.append({
        "id": inst["id"],
        "type": inst["type"],
        "name": inst.get("name", ""),
        "dataPropertyCount": len(data_properties),
        "relationCount": len(relations)
    })
df_property = pd.DataFrame(instance_property_rows)
# 输出Excel
with pd.ExcelWriter(output_excel, engine="openpyxl") as writer:
    df_physician_sourcebook.to_excel(writer, sheet_name="医家医籍关系", index=False)
    df_instance.to_excel(writer, sheet_name="实例数量统计", index=False)
    df_relation.to_excel(writer, sheet_name="全部关系统计", index=False)
    df_source_relation.to_excel(writer, sheet_name="关系来源统计", index=False)
    df_case_relation.to_excel(writer, sheet_name="医案关系统计", index=False)
    df_prescription_herb.to_excel(writer, sheet_name="处方药物关系", index=False)
    df_property.to_excel(writer, sheet_name="实例属性统计", index=False)
# 输出结果
print("======================")
print("XAMCO实例质量检查完成")
print("======================")
print("输出：", output_excel)
print("实例数量：", len(instances))
print("关系总数量：", len(all_relation_rows))
print("医家-医籍关系数量：", len(physician_sourcebook_rows))
print("医案实例数量：", type_counter.get("XinAnMedicalCase", 0))
#输出
'''
实例总数量： 3295
======================
XAMCO实例质量检查完成
======================
输出： H:\LAB\out-data\out(文档处理)\05_XAMCO_instance_quality_check.xlsx
实例数量： 3295
关系总数量： 7340
医家-医籍关系数量： 20
医案实例数量： 312

'''