import pandas as pd
import json
# 文件路径
ENTITY_FILE = r"H:\LAB\out-data\out(文档处理)\03_实体唯一编号映射.xlsx"
RELATION_FILE = r"H:\LAB\out-data\out(文档处理)\03_医案实体关系映射.xlsx"
CASE_FILE = r"H:\LAB\pri-data\完整数据集.xlsx"
CASE_SHEET = "0905"
OUTPUT_FILE = r"H:\LAB\out-data\out(文档处理)\04_XAMCO_instance.json"
# 读取数据
print("读取实体数据...")
entities_df = pd.read_excel(ENTITY_FILE, sheet_name="实体唯一编号")
print("读取关系数据...")
relations_df = pd.read_excel(RELATION_FILE, sheet_name="全部关系")
print("读取医案数据...")
case_df = pd.read_excel(CASE_FILE, sheet_name=CASE_SHEET)

print("实体数量：", len(entities_df))
print("关系数量：", len(relations_df))
print("医案数量：", len(case_df))
# 建立实体索引
entity_dict = {}
# 1. 加载标准实体
for _, row in entities_df.iterrows():
    entity_id = str(row["individualID"])
    entity_name = str(row["entityName"])
    entity_dict[entity_id] = {
        "id": entity_id,
        "type": row["className"],
        "name": entity_name,
        "dataProperties": {
            # 实体名称作为OWL数据属性保存
            "entityName": entity_name
        },
        "relations": []
    }
# 2. 创建XinAnMedicalCase实例
for _, row in case_df.iterrows():
    case_id = str(row["ID"])
    case_name = str(row["医案名"])
    entity_dict[case_id] = {
        "id": case_id,
        "type": "XinAnMedicalCase",
        "name": case_name,
        "dataProperties": {
            "entityName": case_name,
            "caseID": case_id,
            "originalSyndrome": "" if pd.isna(row["原始证候"]) else str(row["原始证候"]),
            "originalTherapeuticPrincipleAndMethod": "" if pd.isna(row["治则治法"]) else str(row["治则治法"])
        },
        "relations": []
    }
# 3. 添加对象关系
for _, row in relations_df.iterrows():
    source_id = str(row["sourceID"])
    target_id = str(row["individualID"])
    if source_id in entity_dict:
        entity_dict[source_id]["relations"].append({
            "property": row["property"],
            "target": target_id,
            "targetName": row["entityName"],
            "targetType": row["entityType"]
        })
# 新增关系检查
associated_count = 0
for item in entity_dict.values():
    for rel in item["relations"]:
        if rel["property"] == "hasAssociatedSourceBook":
            associated_count += 1
print("hasAssociatedSourceBook数量：", associated_count)
# 4. 医案数量统计
case_count = set(case_df["ID"].astype(str))
# 5. 输出JSON
json_data = {
    "ontology": "XAMCO",
    "description": "XinAn Ancient Medical Case Ontology Instance Data",
    "entityCount": len(entity_dict),
    "relationCount": len(relations_df),
    "medicalCaseCount": len(case_count),
    "instances": list(entity_dict.values())
}
with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
    json.dump(json_data, f, ensure_ascii=False, indent=4)
print("="*80)
print("XAMCO实例JSON生成完成")
print("="*80)
print("输出：", OUTPUT_FILE)
print("实例数量：", len(entity_dict))
print("医案数量：", len(case_count))
print("关系数量：", len(relations_df))
print("="*80)
"""
读取实体数据...
读取关系数据...
读取医案数据...
实体数量： 2983
关系数量： 7340
医案数量： 312
hasAssociatedSourceBook数量： 20
================================================================================
XAMCO实例JSON生成完成
================================================================================
输出： H:\LAB\out-data\out(文档处理)\04_XAMCO_instance.json
实例数量： 3295
医案数量： 312
关系数量： 7340
================================================================================
"""