"""
文件名称：
06_XAMCO_instance_ontology_validation.py
功能：
对04_XAMCO_instance.json进行XAMCO实例—本体结构一致性检查。
检查内容：
1. XAMCO实例类型统计；
2. Object Property关系统计；
3. Domain-Range方向检查；
4. XinAnMedicalCase关系覆盖检查；
5. Prescription-Herb关系检查；
6. DataProperty完整性检查；
7. 原始表达与标准实体互斥检查。
输入：
04_XAMCO_instance.json
输出：
06_XAMCO_instance_ontology_validation.xlsx
"""
import json
import pandas as pd
import os
# 文件路径
input_file = r"H:\LAB\out-data\out(文档处理)\04_XAMCO_instance.json"
output_file = r"H:\LAB\out-data\out(文档处理)\06_XAMCO_instance_ontology_validation.xlsx"
# XAMCO类定义
XAMCO_CLASSES = {
    "XinAnMedicalCase",
    "XinAnPhysician",
    "XinAnSourceBook",
    "Disease",
    "Symptom",
    "TongueManifestation",
    "PulseManifestation",
    "Syndrome",
    "EtiologyPathogenesis",
    "TherapeuticPrinciple",
    "TherapeuticMethod",
    "Prescription",
    "Herb"
}
# Object Property Domain Range
PROPERTY_RANGE = {
    "hasPhysician": ("XinAnMedicalCase", "XinAnPhysician"),
    "hasSourceBook": ("XinAnMedicalCase", "XinAnSourceBook"),
    "hasAssociatedSourceBook": ("XinAnPhysician", "XinAnSourceBook"),
    "hasDisease": ("XinAnMedicalCase", "Disease"),
    "hasSymptom": ("XinAnMedicalCase", "Symptom"),
    "hasTongueManifestation": ("XinAnMedicalCase", "TongueManifestation"),
    "hasPulseManifestation": ("XinAnMedicalCase", "PulseManifestation"),
    "hasSyndrome": ("XinAnMedicalCase", "Syndrome"),
    "hasEtiologyPathogenesis": ("XinAnMedicalCase", "EtiologyPathogenesis"),
    "hasTherapeuticPrinciple": ("XinAnMedicalCase", "TherapeuticPrinciple"),
    "hasTherapeuticMethod": ("XinAnMedicalCase", "TherapeuticMethod"),
    "hasPrescription": ("XinAnMedicalCase", "Prescription"),
    "hasHerbComponent": ("Prescription", "Herb")
}
# 读取JSON
with open(input_file, "r", encoding="utf-8") as f:
    data = json.load(f)

instances = data["instances"]
print("实例总数量：", len(instances))
# 建立ID索引
instance_dict = {
    item["id"]: item
    for item in instances
}
# 1. 实例类型统计
class_count = {}
for item in instances:
    cls = item["type"]
    class_count[cls] = class_count.get(cls, 0) + 1
df_class = pd.DataFrame([
    {
        "className": k,
        "instanceCount": v
    }
    for k, v in class_count.items()
])
# 2. Object Property统计
property_count = {}
for item in instances:
    for rel in item.get("relations", []):
        prop = rel["property"]
        property_count[prop] = property_count.get(prop, 0) + 1
df_property = pd.DataFrame([
    {
        "objectProperty": k,
        "relationCount": v
    }
    for k, v in property_count.items()
])
# 3. Domain-Range检查
domain_range_result = []
for item in instances:
    source_type = item["type"]
    source_id = item["id"]
    for rel in item.get("relations", []):
        prop = rel["property"]
        target_id = rel["target"]
        target_type = instance_dict.get(target_id, {}).get("type", "Unknown")
        if prop in PROPERTY_RANGE:
            domain, range_cls = PROPERTY_RANGE[prop]
            result = (source_type == domain and target_type == range_cls)
            domain_range_result.append({
                "sourceID": source_id,
                "sourceType": source_type,
                "property": prop,
                "targetID": target_id,
                "targetType": target_type,
                "expectedDomain": domain,
                "expectedRange": range_cls,
                "validation": "Pass" if result else "Fail"
            })
df_domain_range = pd.DataFrame(domain_range_result)
# 4. 医案关系覆盖检查
case_relation = []
for item in instances:
    if item["type"] == "XinAnMedicalCase":
        relations = [
            r["property"]
            for r in item.get("relations", [])
        ]
        case_relation.append({
            "caseID": item["id"],
            "hasPhysician": "Yes" if "hasPhysician" in relations else "No",
            "hasSourceBook": "Yes" if "hasSourceBook" in relations else "No",
            "hasDisease": "Yes" if "hasDisease" in relations else "No",
            "hasPrescription": "Yes" if "hasPrescription" in relations else "No",
            "hasSyndrome": "Yes" if "hasSyndrome" in relations else "No",
            "hasEtiologyPathogenesis": "Yes" if "hasEtiologyPathogenesis" in relations else "No",
            "hasTherapeuticPrinciple": "Yes" if "hasTherapeuticPrinciple" in relations else "No",
            "hasTherapeuticMethod": "Yes" if "hasTherapeuticMethod" in relations else "No"
        })
df_case_relation = pd.DataFrame(case_relation)
# 5. Physician-SourceBook检查
physician_sourcebook = []
for item in instances:
    if item["type"] == "XinAnPhysician":
        for rel in item.get("relations", []):
            if rel["property"] == "hasAssociatedSourceBook":
                physician_sourcebook.append({
                    "PhysicianID": item["id"],
                    "PhysicianName": item.get("name", ""),
                    "SourceBookID": rel["target"],
                    "SourceBookName": rel["targetName"]
                })
df_physician_sourcebook = pd.DataFrame(physician_sourcebook)
# 5. Prescription-Herb检查
herb_relation = []
for item in instances:
    if item["type"] == "Prescription":
        count = 0
        for rel in item.get("relations", []):
            if rel["property"] == "hasHerbComponent":
                count += 1
        herb_relation.append({
            "PrescriptionID": item["id"],
            "HerbRelationCount": count
        })
df_prescription_herb = pd.DataFrame(herb_relation)
# 6. DataProperty检查
property_check = []
for item in instances:
    if item["type"] == "XinAnMedicalCase":
        dp = item.get("dataProperties", {})
        property_check.append({
            "caseID": item["id"],
            "caseID_property": "Yes" if dp.get("caseID") else "No",
            "originalSyndrome": dp.get("originalSyndrome", ""),
            "originalTherapeuticPrincipleAndMethod": dp.get("originalTherapeuticPrincipleAndMethod", "")
        })
df_property_check = pd.DataFrame(property_check)
# 7. 原始表达与标准实体互斥检查
exclusive = []
for item in instances:
    if item["type"] == "XinAnMedicalCase":
        dp = item.get("dataProperties", {})
        original_syndrome = bool(dp.get("originalSyndrome", "").strip())
        has_syndrome = any(r["property"] == "hasSyndrome" for r in item.get("relations", []))
        original_treatment = bool(dp.get("originalTherapeuticPrincipleAndMethod", "").strip())
        has_principle = any(r["property"] == "hasTherapeuticPrinciple" for r in item.get("relations", []))
        has_method = any(r["property"] == "hasTherapeuticMethod" for r in item.get("relations", []))
        exclusive.append({
            "caseID": item["id"],
            "originalSyndrome_exist": original_syndrome,
            "standardSyndrome_exist": has_syndrome,
            "SyndromeConflict": original_syndrome and has_syndrome,
            "originalTreatment_exist": original_treatment,
            "standardTreatment_exist": has_principle or has_method,
            "TreatmentConflict": original_treatment and (has_principle or has_method)
        })
df_exclusive = pd.DataFrame(exclusive)
# 保存Excel
with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
    df_class.to_excel(writer, sheet_name="实例类型统计", index=False)
    df_property.to_excel(writer, sheet_name="关系统计", index=False)
    df_domain_range.to_excel(writer, sheet_name="Domain_Range检查", index=False)
    df_case_relation.to_excel(writer, sheet_name="医案关系覆盖", index=False)
    df_prescription_herb.to_excel(writer, sheet_name="处方药物检查", index=False)
    df_physician_sourcebook.to_excel(writer, sheet_name="医家医籍关系检查", index=False)
    df_property_check.to_excel(writer, sheet_name="医案属性检查", index=False)
    df_exclusive.to_excel(writer, sheet_name="原始标准互斥检查", index=False)
print("======================")
print("XAMCO实例一致性检查完成")
print("======================")
print("输出：", output_file)
#输出
'''
实例总数量： 3295
======================
XAMCO实例一致性检查完成
======================
输出： H:\LAB\out-data\out(文档处理)\06_XAMCO_instance_ontology_validation.xlsx

'''