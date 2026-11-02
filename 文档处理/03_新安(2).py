import os
import re
import logging
from collections import defaultdict
import pandas as pd
INPUT_FILE = r"H:\LAB\pri-data\完整数据集.xlsx"
INPUT_SHEET = "0905"
OUTPUT_DIR = r"H:\LAB\out-data\out(文档处理)"
OUTPUT_ENTITY_FILE = os.path.join(OUTPUT_DIR, "03_实体唯一编号映射.xlsx")
OUTPUT_RELATION_FILE = os.path.join(OUTPUT_DIR, "03_医案实体关系映射.xlsx")
OUTPUT_MAPPING_FILE = os.path.join(OUTPUT_DIR, "03_标准实体原始表达映射.xlsx")
OUTPUT_REPORT_FILE = os.path.join(OUTPUT_DIR, "03_实体规范化统计报告.xlsx")
OUTPUT_LOG_FILE = os.path.join(OUTPUT_DIR, "03_实体规范化处理日志.txt")
os.makedirs(OUTPUT_DIR, exist_ok=True)
logger = logging.getLogger("XAMCO_03")
logger.setLevel(logging.INFO)
if logger.handlers:
    logger.handlers.clear()
file_handler = logging.FileHandler(OUTPUT_LOG_FILE, mode="w", encoding="utf-8")
console_handler = logging.StreamHandler()
formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
file_handler.setFormatter(formatter)
console_handler.setFormatter(formatter)
logger.addHandler(file_handler)
logger.addHandler(console_handler)
REQUIRED_FIELDS = [
    "ID",
    "医案名",
    "医家",
    "出处",
    "疾病",
    "药物",
    "症状",
    "治则治法",
    "治则",
    "治法",
    "脉象",
    "处方",
    "原始证候",
    "证候",
    "病因病机",
    "舌象",
    "原始医案"
]
FIELD_RULES = [
    {
        "原始字段": "ID",
        "XAMCO名称": "caseID",
        "类型": "Data Property",
        "对应类": "XinAnMedicalCase",
        "数据来源": "原始数据",
        "处理方式": "原样保留，作为医案唯一编号"
    },
    {
        "原始字段": "医案名",
        "XAMCO名称": "caseTitle",
        "类型": "Data Property",
        "对应类": "XinAnMedicalCase",
        "数据来源": "原始数据",
        "处理方式": "原样保留"
    },
    {
        "原始字段": "医家",
        "XAMCO名称": "hasPhysician",
        "类型": "Object Property",
        "对应类": "XinAnPhysician",
        "数据来源": "原始数据",
        "处理方式": "多值拆分、全局去重、建立医案—医家关系"
    },
    {
        "原始字段": "出处",
        "XAMCO名称": "hasSourceBook",
        "类型": "Object Property",
        "对应类": "XinAnSourceBook",
        "数据来源": "原始数据",
        "处理方式": "多值拆分、全局去重、建立医案—医籍关系"
    },
    {
        "原始字段": "疾病",
        "XAMCO名称": "hasDisease",
        "类型": "Object Property",
        "对应类": "Disease",
        "数据来源": "标准疾病+原始疾病表达",
        "处理方式": "第1项作为标准疾病，第2项及以后作为原始疾病表达"
    },
    {
        "原始字段": "药物",
        "XAMCO名称": "hasHerbComponent",
        "类型": "Object Property",
        "对应类": "Herb",
        "数据来源": "原始数据",
        "处理方式": "按照处方位置匹配药物组，建立 Prescription—Herb 关系"
    },
    {
        "原始字段": "症状",
        "XAMCO名称": "hasSymptom",
        "类型": "Object Property",
        "对应类": "Symptom",
        "数据来源": "原始数据",
        "处理方式": "多值拆分并建立医案—症状关系"
    },
    {
        "原始字段": "治则治法",
        "XAMCO名称": "originalTherapeuticPrincipleAndMethod",
        "类型": "Data Property",
        "对应类": "XinAnMedicalCase",
        "数据来源": "原始数据",
        "处理方式": "完整保留原始治疗表达"
    },
    {
        "原始字段": "治则",
        "XAMCO名称": "hasTherapeuticPrinciple",
        "类型": "Object Property",
        "对应类": "TherapeuticPrinciple",
        "数据来源": "标准术语补填/规范化",
        "处理方式": "多值拆分并建立标准治则关系"
    },
    {
        "原始字段": "治法",
        "XAMCO名称": "hasTherapeuticMethod",
        "类型": "Object Property",
        "对应类": "TherapeuticMethod",
        "数据来源": "标准术语补填/规范化",
        "处理方式": "多值拆分并建立标准治法关系"
    },
    {
        "原始字段": "脉象",
        "XAMCO名称": "hasPulseManifestation",
        "类型": "Object Property",
        "对应类": "PulseManifestation",
        "数据来源": "原始数据",
        "处理方式": "多值拆分并建立医案—脉象关系"
    }
]
FIELD_RULES.extend([
    {
        "原始字段": "处方",
        "XAMCO名称": "hasPrescription",
        "类型": "Object Property",
        "对应类": "Prescription",
        "数据来源": "原始数据",
        "处理方式": "仅按照分号拆分不同处方，建立医案—处方关系"
    },
    {
        "原始字段": "原始证候",
        "XAMCO名称": "originalSyndrome",
        "类型": "Data Property",
        "对应类": "XinAnMedicalCase",
        "数据来源": "原始数据",
        "处理方式": "完整保留原始证候表达，不创建标准证候实体"
    },
    {
        "原始字段": "证候",
        "XAMCO名称": "hasSyndrome",
        "类型": "Object Property",
        "对应类": "Syndrome",
        "数据来源": "标准术语补填/规范化",
        "处理方式": "多值拆分、全局去重、建立医案—证候关系"
    },
    {
        "原始字段": "病因病机",
        "XAMCO名称": "hasEtiologyPathogenesis",
        "类型": "Object Property",
        "对应类": "EtiologyPathogenesis",
        "数据来源": "原始/整理数据",
        "处理方式": "按预设分隔符拆分并建立关系"
    },
    {
        "原始字段": "舌象",
        "XAMCO名称": "hasTongueManifestation",
        "类型": "Object Property",
        "对应类": "TongueManifestation",
        "数据来源": "原始数据",
        "处理方式": "多值拆分并建立医案—舌象关系"
    },
    {
        "原始字段": "原始医案",
        "XAMCO名称": "originalText",
        "类型": "Data Property",
        "对应类": "XinAnMedicalCase",
        "数据来源": "原始数据",
        "处理方式": "完整保留原始医案文本"
    }
])
ENTITY_CONFIG = {
    "医家": {
        "entityType": "physician",
        "className": "XinAnPhysician",
        "prefix": "Physician"
    },
    "出处": {
        "entityType": "sourceBook",
        "className": "XinAnSourceBook",
        "prefix": "SourceBook"
    },
    "疾病": {
        "entityType": "disease",
        "className": "Disease",
        "prefix": "Disease"
    },
    "症状": {
        "entityType": "symptom",
        "className": "Symptom",
        "prefix": "Symptom"
    },
    "舌象": {
        "entityType": "tongue",
        "className": "TongueManifestation",
        "prefix": "Tongue"
    },
    "脉象": {
        "entityType": "pulse",
        "className": "PulseManifestation",
        "prefix": "Pulse"
    },
    "证候": {
        "entityType": "syndrome",
        "className": "Syndrome",
        "prefix": "Syndrome"
    },
    "病因病机": {
        "entityType": "etiology",
        "className": "EtiologyPathogenesis",
        "prefix": "Etiology"
    },
    "治则": {
        "entityType": "principle",
        "className": "TherapeuticPrinciple",
        "prefix": "Principle"
    },
    "治法": {
        "entityType": "method",
        "className": "TherapeuticMethod",
        "prefix": "Method"
    },
    "处方": {
        "entityType": "prescription",
        "className": "Prescription",
        "prefix": "Prescription"
    },
    "药物": {
        "entityType": "herb",
        "className": "Herb",
        "prefix": "Herb"
    }
}
PROPERTY_MAPPING = {
    "医家": "hasPhysician",
    "出处": "hasSourceBook",
    "疾病": "hasDisease",
    "症状": "hasSymptom",
    "舌象": "hasTongueManifestation",
    "脉象": "hasPulseManifestation",
    "证候": "hasSyndrome",
    "病因病机": "hasEtiologyPathogenesis",
    "治则": "hasTherapeuticPrinciple",
    "治法": "hasTherapeuticMethod",
    "处方": "hasPrescription",
    "药物": "hasHerbComponent"
}
CASE_DATA_PROPERTIES = {
    "ID": "caseID",
    "医案名": "caseTitle",
    "原始证候": "originalSyndrome",
    "治则治法": "originalTherapeuticPrincipleAndMethod",
    "原始医案": "originalText"
}
def clean_text(value):
    if value is None:
        return ""
    if pd.isna(value):
        return ""
    text = str(value).strip()
    if text.lower() in {"nan", "none", "null"}:
        return ""
    return text
def is_effectively_empty(value):
    return clean_text(value) == ""
def unique_keep_order(items):
    result = []
    seen = set()
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result
def split_multi_value(value):
    text = clean_text(value)
    if not text:
        return []
    parts = re.split(r"[,，、;；]+", text)
    result = []
    for part in parts:
        part = part.strip()
        if part:
            result.append(part)
    return unique_keep_order(result)
def split_prescription_values(value):
    text = clean_text(value)
    if not text:
        return []
    prescriptions = re.split(r"[;；]", text)
    result = []
    for item in prescriptions:
        item = item.strip()
        if item:
            result.append(item)
    return unique_keep_order(result)
def split_herb_groups(value):
    text = clean_text(value)
    if not text:
        return []
    groups = re.split(r"[;；]", text)
    result = []
    for group in groups:
        group = group.strip()
        if group == "":
            result.append([])
            continue
        herbs = re.split(r"[,，、]+", group)
        cleaned_herbs = []
        for herb in herbs:
            herb = clean_text(herb)
            if herb:
                cleaned_herbs.append(herb)
        cleaned_herbs = unique_keep_order(cleaned_herbs)
        result.append(cleaned_herbs)
    return result
class EntityManager:
    def __init__(self):
        self.entities = []
        self.entity_cache = {}
        self.counter = defaultdict(int)
    def create_entity(self, entity_type, class_name, entity_name, prefix):
        entity_name = clean_text(entity_name)
        if not entity_name:
            return None
        key = (entity_type, entity_name)
        if key in self.entity_cache:
            return self.entity_cache[key]
        self.counter[prefix] += 1
        individual_id = f"{prefix}{self.counter[prefix]:03d}"
        entity_record = {
            "entityType": entity_type,
            "className": class_name,
            "entityName": entity_name,
            "individualID": individual_id
        }
        self.entity_cache[key] = individual_id
        self.entities.append(entity_record)
        return individual_id
    def get_entity_count(self, entity_type=None):
        if entity_type is None:
            return len(self.entities)
        return sum(1 for item in self.entities if item["entityType"] == entity_type)
def add_relation(relation_records, relation_set, case_id, source_type, source_id, property_name, entity_type, entity_name, individual_id):
    if not all([clean_text(case_id), clean_text(source_type), clean_text(source_id), clean_text(property_name), clean_text(entity_type), clean_text(entity_name), clean_text(individual_id)]):
        return False
    key = (case_id, source_type, source_id, property_name, entity_type, entity_name, individual_id)
    if key in relation_set:
        return False
    relation_set.add(key)
    relation_records.append({
        "caseID": case_id,
        "sourceType": source_type,
        "sourceID": source_id,
        "property": property_name,
        "entityType": entity_type,
        "entityName": entity_name,
        "individualID": individual_id
    })
    return True
def process_case_entity_field(row, field_name, case_id, entity_manager, relation_records, relation_set, relation_counter):
    values = split_multi_value(row[field_name])
    if not values:
        return []
    config = ENTITY_CONFIG[field_name]
    property_name = PROPERTY_MAPPING[field_name]
    entity_results = []
    for value in values:
        individual_id = entity_manager.create_entity(config["entityType"], config["className"], value, config["prefix"])
        entity_results.append((value, individual_id))
        added = add_relation(relation_records, relation_set, case_id, "XinAnMedicalCase", case_id, property_name, config["entityType"], value, individual_id)
        if added:
            relation_counter[property_name] += 1
    return entity_results
def process_prescription_field(row, case_id, entity_manager, relation_records, relation_set, relation_counter):
    values = split_prescription_values(row["处方"])
    if not values:
        return []
    config = ENTITY_CONFIG["处方"]
    property_name = PROPERTY_MAPPING["处方"]
    results = []
    for prescription_name in values:
        print("处方原始名称:", repr(prescription_name))
        prescription_id = entity_manager.create_entity(config["entityType"], config["className"], prescription_name, config["prefix"])
        results.append((prescription_name, prescription_id))
        added = add_relation(relation_records, relation_set, case_id, "XinAnMedicalCase", case_id, property_name, config["entityType"], prescription_name, prescription_id)
        if added:
            relation_counter[property_name] += 1
    return results
def main():
    logger.info("=" * 90)
    logger.info("开始执行：03_新安医学古籍医案实体规范化映射与关系构建")
    logger.info("=" * 90)
    logger.info("[1/10] 读取数据")
    if not os.path.exists(INPUT_FILE):
        raise FileNotFoundError(f"输入文件不存在：{INPUT_FILE}")
    df = pd.read_excel(INPUT_FILE, sheet_name=INPUT_SHEET)
    logger.info("读取完成：%d 行，%d 列", len(df), len(df.columns))
    unnamed_columns = [column for column in df.columns if str(column).startswith("Unnamed:")]
    if unnamed_columns:
        logger.info("删除无意义列：%s", unnamed_columns)
        df = df.drop(columns=unnamed_columns)
    logger.info("[2/10] 检查字段")
    missing_fields = [field for field in REQUIRED_FIELDS if field not in df.columns]
    if missing_fields:
        raise ValueError("0905 缺失必要字段：" + str(missing_fields))
    df = df[REQUIRED_FIELDS].copy()
    logger.info("字段检查通过：%d 个字段", len(REQUIRED_FIELDS))
    logger.info("[3/10] 检查 caseID 唯一性")
    df["_caseID"] = df["ID"].apply(clean_text)
    if df["_caseID"].eq("").any():
        raise ValueError("存在 caseID 为空的医案")
    duplicate_ids = df.loc[df["_caseID"].duplicated(keep=False), "_caseID"].drop_duplicates().tolist()
    if duplicate_ids:
        raise ValueError("发现重复 caseID：" + str(duplicate_ids))
    logger.info("caseID 检查通过，共 %d 个医案", len(df))
    logger.info("[4/10] 初始化实体和关系")
    entity_manager = EntityManager()
    relation_records = []
    relation_set = set()
    standard_original_records = []
    case_property_records = []
    prescription_herb_check_records = []
    relation_counter = defaultdict(int)
    logger.info("[5/10] 统计字段完整性")
    field_stat_records = []
    for field in REQUIRED_FIELDS:
        non_empty = int(df[field].apply(lambda x: not is_effectively_empty(x)).sum())
        empty = len(df) - non_empty
        completeness = round(non_empty / len(df) * 100, 2)
        field_stat_records.append({
            "字段": field,
            "总记录数": len(df),
            "非空记录数": non_empty,
            "空记录数": empty,
            "完整率(%)": completeness
        })
    completeness_df = pd.DataFrame(field_stat_records)
    logger.info("[6/10] 开始实体规范化与关系构建")
    for _, row in df.iterrows():
        case_id = clean_text(row["ID"])
        case_title = clean_text(row["医案名"])
        case_property_records.append({
            "caseID": case_id,
            "caseTitle": case_title,
            "originalSyndrome": clean_text(row["原始证候"]),
            "originalTherapeuticPrincipleAndMethod": clean_text(row["治则治法"]),
            "originalText": clean_text(row["原始医案"])
        })
        physician_results = process_case_entity_field(row, "医家", case_id, entity_manager, relation_records, relation_set, relation_counter)
        sourcebook_results = process_case_entity_field(row, "出处", case_id, entity_manager, relation_records, relation_set, relation_counter)
        for physician_name, physician_id in physician_results:
            for sourcebook_name, sourcebook_id in sourcebook_results:
                added = add_relation(relation_records, relation_set, physician_id, "XinAnPhysician", physician_id, "hasAssociatedSourceBook", "出处", sourcebook_name, sourcebook_id)
                if added:
                    relation_counter["hasAssociatedSourceBook"] += 1
        disease_values = split_multi_value(row["疾病"])
        if disease_values:
            standard_disease = disease_values[0]
            config = ENTITY_CONFIG["疾病"]
            disease_id = entity_manager.create_entity(config["entityType"], config["className"], standard_disease, config["prefix"])
            added = add_relation(relation_records, relation_set, case_id, "XinAnMedicalCase", case_id, "hasDisease", "disease", standard_disease, disease_id)
            if added:
                relation_counter["hasDisease"] += 1
            for original_expression in unique_keep_order(disease_values[1:]):
                standard_original_records.append({
                    "entityType": "disease",
                    "className": "Disease",
                    "standardName": standard_disease,
                    "individualID": disease_id,
                    "originalExpression": original_expression
                })
        process_case_entity_field(row, "症状", case_id, entity_manager, relation_records, relation_set, relation_counter)
        process_case_entity_field(row, "治则", case_id, entity_manager, relation_records, relation_set, relation_counter)
        process_case_entity_field(row, "治法", case_id, entity_manager, relation_records, relation_set, relation_counter)
        process_case_entity_field(row, "脉象", case_id, entity_manager, relation_records, relation_set, relation_counter)
        prescription_entities = process_prescription_field(row, case_id, entity_manager, relation_records, relation_set, relation_counter)
        process_case_entity_field(row, "证候", case_id, entity_manager, relation_records, relation_set, relation_counter)
        process_case_entity_field(row, "病因病机", case_id, entity_manager, relation_records, relation_set, relation_counter)
        process_case_entity_field(row, "舌象", case_id, entity_manager, relation_records, relation_set, relation_counter)
        herb_groups = split_herb_groups(row["药物"])
        herb_group_entities = []
        for group in herb_groups:
            group_entities = []
            for herb_name in group:
                config = ENTITY_CONFIG["药物"]
                herb_id = entity_manager.create_entity(config["entityType"], config["className"], herb_name, config["prefix"])
                group_entities.append((herb_name, herb_id))
            herb_group_entities.append(group_entities)
            print("==========药物实体==========")
            print(herb_group_entities)
        prescription_count = len(prescription_entities)
        herb_group_count = len(herb_group_entities)
        print("==========处方==========")
        print(prescription_entities)
        print("==========药物组==========")
        print(herb_group_entities)
        if prescription_count == 0 and herb_group_count == 0:
            prescription_herb_check_records.append({
                "caseID": case_id,
                "caseTitle": case_title,
                "处方数量": 0,
                "药物组数量": 0,
                "处方": "",
                "药物": "",
                "匹配状态": "无处方、无药物",
                "处理结果": "无处方和药物信息"
            })
        elif prescription_count > 0 and herb_group_count == 0:
            prescription_herb_check_records.append({
                "caseID": case_id,
                "caseTitle": case_title,
                "处方数量": prescription_count,
                "药物组数量": 0,
                "处方": "；".join([item[0] for item in prescription_entities]),
                "药物": "",
                "匹配状态": "有处方、无药物",
                "处理结果": "正常创建 Prescription；无药物，不建立 hasHerbComponent"
            })
        elif prescription_count == 0 and herb_group_count > 0:
            prescription_herb_check_records.append({
                "caseID": case_id,
                "caseTitle": case_title,
                "处方数量": 0,
                "药物组数量": herb_group_count,
                "处方": "",
                "药物": "；".join(["，".join([item[0] for item in group_entities]) for group_entities in herb_group_entities]),
                "匹配状态": "无处方、有药物",
                "处理结果": "正常创建 Herb；无 Prescription，不建立 hasHerbComponent"
            })
        elif prescription_count == herb_group_count:
            for index in range(prescription_count):
                prescription_name = prescription_entities[index][0]
                prescription_id = prescription_entities[index][1]
                herb_entities = herb_group_entities[index]
                print("当前处方:", prescription_id)
                print("当前药物:", herb_entities)
                for herb_name, herb_id in herb_entities:
                    added = add_relation(relation_records, relation_set, case_id, "Prescription", prescription_id, "hasHerbComponent", "herb", herb_name, herb_id)
                    if added:
                        relation_counter["hasHerbComponent"] += 1
            prescription_herb_check_records.append({
                "caseID": case_id,
                "caseTitle": case_title,
                "处方数量": prescription_count,
                "药物组数量": herb_group_count,
                "处方": "；".join([item[0] for item in prescription_entities]),
                "药物": "；".join(["，".join([item[0] for item in group_entities]) for group_entities in herb_group_entities]),
                "匹配状态": "位置匹配成功",
                "处理结果": "按照处方顺序与药物组顺序建立 hasHerbComponent；空药物组保留为空"
            })
        else:
            prescription_herb_check_records.append({
                "caseID": case_id,
                "caseTitle": case_title,
                "处方数量": prescription_count,
                "药物组数量": herb_group_count,
                "处方": "；".join([item[0] for item in prescription_entities]),
                "药物": "；".join(["，".join([item[0] for item in group_entities]) for group_entities in herb_group_entities]),
                "匹配状态": "无法一一对应",
                "处理结果": "Prescription 与 Herb 均保留，但不建立 hasHerbComponent，避免错误关联"
            })
    logger.info("[7/10] 汇总数据")
    entities_df = pd.DataFrame(entity_manager.entities)
    print("==========全部处方数量==========")
    print(len(entities_df[entities_df["entityType"] == "prescription"]))
    print(entities_df[entities_df["entityType"] == "prescription"].tail(20))
    prescription_duplicate_check = entities_df[entities_df["entityType"] == "prescription"].groupby("entityName").size().reset_index(name="数量")
    print("==========重复处方名称==========")
    print(prescription_duplicate_check[prescription_duplicate_check["数量"] > 1])
    relations_df = pd.DataFrame(relation_records)
    standard_original_df = pd.DataFrame(standard_original_records)
    case_property_df = pd.DataFrame(case_property_records)
    prescription_herb_check_df = pd.DataFrame(prescription_herb_check_records)
    if relations_df.empty:
        relations_df = pd.DataFrame(columns=["caseID", "sourceType", "sourceID", "property", "entityType", "entityName", "individualID"])
    if standard_original_df.empty:
        standard_original_df = pd.DataFrame(columns=["entityType", "className", "standardName", "individualID", "originalExpression"])
    if prescription_herb_check_df.empty:
        prescription_herb_check_df = pd.DataFrame(columns=["caseID", "caseTitle", "处方数量", "药物组数量", "处方", "药物", "匹配状态", "处理结果"])
    logger.info("[8/10] 统计实体数量")
    entity_stat_records = []
    for field_name, config in ENTITY_CONFIG.items():
        entity_count = entity_manager.get_entity_count(config["entityType"])
        entity_stat_records.append({
            "中文字段": field_name,
            "entityType": config["entityType"],
            "className": config["className"],
            "实体数量": entity_count
        })
    entity_stats_df = pd.DataFrame(entity_stat_records)
    logger.info("[9/10] 统计关系数量")
    property_order = [
        "hasPhysician",
        "hasSourceBook",
        "hasDisease",
        "hasSymptom",
        "hasTongueManifestation",
        "hasPulseManifestation",
        "hasSyndrome",
        "hasEtiologyPathogenesis",
        "hasTherapeuticPrinciple",
        "hasTherapeuticMethod",
        "hasPrescription",
        "hasHerbComponent"
    ]
    relation_stat_records = []
    for property_name in property_order:
        count = sum(1 for item in relation_records if item["property"] == property_name)
        relation_stat_records.append({"property": property_name, "关系数量": count})
    relation_stats_df = pd.DataFrame(relation_stat_records)
    logger.info("[10/10] 生成报告并保存文件")
    original_syndrome_count = int(df["原始证候"].apply(lambda x: not is_effectively_empty(x)).sum())
    standard_syndrome_count = int(df["证候"].apply(lambda x: not is_effectively_empty(x)).sum())
    original_treatment_count = int(df["治则治法"].apply(lambda x: not is_effectively_empty(x)).sum())
    principle_count = int(df["治则"].apply(lambda x: not is_effectively_empty(x)).sum())
    method_count = int(df["治法"].apply(lambda x: not is_effectively_empty(x)).sum())
    herb_match_success_count = int((prescription_herb_check_df["匹配状态"] == "位置匹配成功").sum())
    herb_mismatch_count = int((prescription_herb_check_df["匹配状态"] == "无法一一对应").sum())
    basic_stats_df = pd.DataFrame([
        {"统计项目": "输入文件", "统计结果": INPUT_FILE},
        {"统计项目": "工作表", "统计结果": INPUT_SHEET},
        {"统计项目": "医案总数", "统计结果": len(df)},
        {"统计项目": "字段总数", "统计结果": len(REQUIRED_FIELDS)},
        {"统计项目": "原始证候记录数", "统计结果": original_syndrome_count},
        {"统计项目": "标准化/补填证候记录数", "统计结果": standard_syndrome_count},
        {"统计项目": "原始治则治法记录数", "统计结果": original_treatment_count},
        {"统计项目": "标准治则记录数", "统计结果": principle_count},
        {"统计项目": "标准治法记录数", "统计结果": method_count},
        {"统计项目": "实体总数", "统计结果": len(entities_df)},
        {"统计项目": "关系总数", "统计结果": len(relations_df)},
        {"统计项目": "疾病标准—原始表达映射数", "统计结果": len(standard_original_df)},
        {"统计项目": "处方—药物位置匹配成功案例数", "统计结果": herb_match_success_count},
        {"统计项目": "处方—药物无法一一对应案例数", "统计结果": herb_mismatch_count},
        {"统计项目": "hasHerbComponent关系数", "统计结果": relation_counter["hasHerbComponent"]}
    ])
    case_basic_attribute_df = case_property_df[["caseID", "caseTitle", "originalSyndrome", "originalTherapeuticPrincipleAndMethod", "originalText"]].copy()
    original_syndrome_detail_df = case_property_df[["caseID", "caseTitle", "originalSyndrome"]].copy()
    original_treatment_detail_df = case_property_df[["caseID", "caseTitle", "originalTherapeuticPrincipleAndMethod"]].copy()
    basic_properties = ["hasPhysician", "hasSourceBook"]
    case_basic_relation_df = relations_df.loc[relations_df["property"].isin(basic_properties)].copy()
    logger.info("保存：%s", OUTPUT_ENTITY_FILE)
    with pd.ExcelWriter(OUTPUT_ENTITY_FILE, engine="openpyxl") as writer:
        entities_df.to_excel(writer, sheet_name="实体唯一编号", index=False)
        for field_name, config in ENTITY_CONFIG.items():
            sub_df = entities_df[entities_df["entityType"] == config["entityType"]].copy()
            sub_df.to_excel(writer, sheet_name=field_name, index=False)
    logger.info("保存：%s", OUTPUT_RELATION_FILE)
    with pd.ExcelWriter(OUTPUT_RELATION_FILE, engine="openpyxl") as writer:
        relations_df.to_excel(writer, sheet_name="全部关系", index=False)
        case_basic_relation_df.to_excel(writer, sheet_name="医案-医家-医籍", index=False)
    logger.info("保存：%s", OUTPUT_MAPPING_FILE)
    with pd.ExcelWriter(OUTPUT_MAPPING_FILE, engine="openpyxl") as writer:
        standard_original_df.to_excel(writer, sheet_name="疾病", index=False)
    logger.info("保存：%s", OUTPUT_REPORT_FILE)
    with pd.ExcelWriter(OUTPUT_REPORT_FILE, engine="openpyxl") as writer:
        basic_stats_df.to_excel(writer, sheet_name="基本统计", index=False)
        pd.DataFrame(FIELD_RULES).to_excel(writer, sheet_name="字段处理规则", index=False)
        completeness_df.to_excel(writer, sheet_name="字段完整性统计", index=False)
        entity_stats_df.to_excel(writer, sheet_name="实体数量统计", index=False)
        relation_stats_df.to_excel(writer, sheet_name="关系数量统计", index=False)
        pd.DataFrame([{"映射类型": "疾病标准—原始表达", "映射数量": len(standard_original_df)}]).to_excel(writer, sheet_name="标准原始映射统计", index=False)
        case_basic_attribute_df.to_excel(writer, sheet_name="医案基础属性", index=False)
        original_syndrome_detail_df.to_excel(writer, sheet_name="原始证候详情", index=False)
        original_treatment_detail_df.to_excel(writer, sheet_name="原始治则治法详情", index=False)
        case_basic_relation_df.to_excel(writer, sheet_name="医案-医家-医籍", index=False)
        prescription_herb_check_df.to_excel(writer, sheet_name="处方药物匹配检查", index=False)
        for field_name, config in ENTITY_CONFIG.items():
            sub_df = entities_df[entities_df["entityType"] == config["entityType"]].copy()
            sub_df.to_excel(writer, sheet_name=field_name, index=False)
    logger.info("=" * 90)
    logger.info("03 执行完成")
    logger.info("=" * 90)
    logger.info("医案总数：%d", len(df))
    logger.info("字段总数：%d", len(REQUIRED_FIELDS))
    logger.info("实体总数：%d", len(entities_df))
    logger.info("关系总数：%d", len(relations_df))
    logger.info("标准—原始表达映射：%d", len(standard_original_df))
    logger.info("处方—药物位置匹配成功案例：%d", herb_match_success_count)
    logger.info("处方—药物无法一一对应案例：%d", herb_mismatch_count)
    logger.info("-" * 90)
    logger.info("实体数量：")
    for _, item in entity_stats_df.iterrows():
        logger.info("    %-15s %-30s %d", item["中文字段"], item["className"], item["实体数量"])
    logger.info("-" * 90)
    logger.info("关系数量：")
    for _, item in relation_stats_df.iterrows():
        logger.info("    %-40s %d", item["property"], item["关系数量"])
    logger.info("-" * 90)
    logger.info("输出文件：")
    logger.info("1. %s", OUTPUT_ENTITY_FILE)
    logger.info("2. %s", OUTPUT_RELATION_FILE)
    logger.info("3. %s", OUTPUT_MAPPING_FILE)
    logger.info("4. %s", OUTPUT_REPORT_FILE)
    logger.info("5. %s", OUTPUT_LOG_FILE)
    logger.info("=" * 90)
    logger.info("03_新安医学古籍医案实体规范化映射与关系构建执行成功")
    logger.info("=" * 90)
if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        logger.exception("程序执行失败：%s", error)
        raise
#输出
'''
2026-10-12 12:37:55,755 - INFO - ==========================================================================================
2026-10-12 12:37:55,755 - INFO - 开始执行：03_新安医学古籍医案实体规范化映射与关系构建
2026-10-12 12:37:55,755 - INFO - ==========================================================================================
2026-10-12 12:37:55,755 - INFO - [1/10] 读取数据
2026-10-12 12:37:56,091 - INFO - 读取完成：312 行，19 列
2026-10-12 12:37:56,092 - INFO - [2/10] 检查字段
2026-10-12 12:37:56,095 - INFO - 字段检查通过：17 个字段
2026-10-12 12:37:56,095 - INFO - [3/10] 检查 caseID 唯一性
2026-10-12 12:37:56,102 - INFO - caseID 检查通过，共 312 个医案
2026-10-12 12:37:56,102 - INFO - [4/10] 初始化实体和关系
2026-10-12 12:37:56,102 - INFO - [5/10] 统计字段完整性
2026-10-12 12:37:56,108 - INFO - [6/10] 开始实体规范化与关系构建
==========重复处方名称==========
Empty DataFrame
Columns: [entityName, 数量]
Index: []
2026-10-12 12:37:56,290 - INFO - [8/10] 统计实体数量
2026-10-12 12:37:56,295 - INFO - [9/10] 统计关系数量
2026-10-12 12:37:56,298 - INFO - [10/10] 生成报告并保存文件
2026-10-12 12:37:56,305 - INFO - 保存：H:\LAB\out-data\out(文档处理)\03_实体唯一编号映射.xlsx
2026-10-12 12:38:00,028 - INFO - 保存：H:\LAB\out-data\out(文档处理)\03_医案实体关系映射.xlsx
2026-10-12 12:38:00,882 - INFO - 保存：H:\LAB\out-data\out(文档处理)\03_标准实体原始表达映射.xlsx
2026-10-12 12:38:00,937 - INFO - 保存：H:\LAB\out-data\out(文档处理)\03_实体规范化统计报告.xlsx
2026-10-12 12:38:01,691 - INFO - ==========================================================================================
2026-10-12 12:38:01,691 - INFO - 03 执行完成
2026-10-12 12:38:01,692 - INFO - ==========================================================================================
2026-10-12 12:38:01,692 - INFO - 医案总数：312
2026-10-12 12:38:01,692 - INFO - 字段总数：17
2026-10-12 12:38:01,692 - INFO - 实体总数：2983
2026-10-12 12:38:01,692 - INFO - 关系总数：7340
2026-10-12 12:38:01,692 - INFO - 标准—原始表达映射：20
2026-10-12 12:38:01,692 - INFO - 处方—药物位置匹配成功案例：312
2026-10-12 12:38:01,692 - INFO - 处方—药物无法一一对应案例：0
2026-10-12 12:38:01,692 - INFO - ------------------------------------------------------------------------------------------
2026-10-12 12:38:01,692 - INFO - 实体数量：
2026-10-12 12:38:01,693 - INFO -     医家              XinAnPhysician                 18
2026-10-12 12:38:01,693 - INFO -     出处              XinAnSourceBook                20
2026-10-12 12:38:01,693 - INFO -     疾病              Disease                        11
2026-10-12 12:38:01,693 - INFO -     症状              Symptom                        711
2026-10-12 12:38:01,693 - INFO -     舌象              TongueManifestation            26
2026-10-12 12:38:01,693 - INFO -     脉象              PulseManifestation             97
2026-10-12 12:38:01,693 - INFO -     证候              Syndrome                       150
2026-10-12 12:38:01,695 - INFO -     病因病机            EtiologyPathogenesis           570
2026-10-12 12:38:01,695 - INFO -     治则              TherapeuticPrinciple           15
2026-10-12 12:38:01,695 - INFO -     治法              TherapeuticMethod              152
2026-10-12 12:38:01,695 - INFO -     处方              Prescription                   343
2026-10-12 12:38:01,695 - INFO -     药物              Herb                           870
2026-10-12 12:38:01,695 - INFO - ------------------------------------------------------------------------------------------
2026-10-12 12:38:01,695 - INFO - 关系数量：
2026-10-12 12:38:01,695 - INFO -     hasPhysician                             312
2026-10-12 12:38:01,695 - INFO -     hasSourceBook                            312
2026-10-12 12:38:01,695 - INFO -     hasDisease                               312
2026-10-12 12:38:01,696 - INFO -     hasSymptom                               951
2026-10-12 12:38:01,696 - INFO -     hasTongueManifestation                   48
2026-10-12 12:38:01,696 - INFO -     hasPulseManifestation                    125
2026-10-12 12:38:01,696 - INFO -     hasSyndrome                              364
2026-10-12 12:38:01,696 - INFO -     hasEtiologyPathogenesis                  692
2026-10-12 12:38:01,696 - INFO -     hasTherapeuticPrinciple                  254
2026-10-12 12:38:01,696 - INFO -     hasTherapeuticMethod                     349
2026-10-12 12:38:01,696 - INFO -     hasPrescription                          358
2026-10-12 12:38:01,696 - INFO -     hasHerbComponent                         3243
2026-10-12 12:38:01,696 - INFO - ------------------------------------------------------------------------------------------
2026-10-12 12:38:01,696 - INFO - 输出文件：
2026-10-12 12:38:01,696 - INFO - 1. H:\LAB\out-data\out(文档处理)\03_实体唯一编号映射.xlsx
2026-10-12 12:38:01,696 - INFO - 2. H:\LAB\out-data\out(文档处理)\03_医案实体关系映射.xlsx
2026-10-12 12:38:01,696 - INFO - 3. H:\LAB\out-data\out(文档处理)\03_标准实体原始表达映射.xlsx
2026-10-12 12:38:01,696 - INFO - 4. H:\LAB\out-data\out(文档处理)\03_实体规范化统计报告.xlsx
2026-10-12 12:38:01,696 - INFO - 5. H:\LAB\out-data\out(文档处理)\03_实体规范化处理日志.txt
2026-10-12 12:38:01,696 - INFO - ==========================================================================================
2026-10-12 12:38:01,696 - INFO - 03_新安医学古籍医案实体规范化映射与关系构建执行成功
2026-10-12 12:38:01,696 - INFO - ==========================================================================================
'''
