"""
目标：
1. 从 Excel 的“处方”和“药物”字段重建医案级处方实例；
2. 避免仅凭处方名称复用个体，导致不同医案的药物组成合并；
3. 保留原 JSON 中除处方实例及医案处方连接外的其他内容；
4. 输出新的 JSON，不覆盖源 JSON；
5. 在所有校验通过前，不写出结果文件。
实例 ID 规则：
PrescriptionCase_<医案ID>_<处方序号>
例如：
PrescriptionCase_4-3-2a_01
PrescriptionCase_4-3-2a_02
PrescriptionCase_4-3-9a_01
"""
from pathlib import Path
from collections import defaultdict
import copy
import hashlib
import json
import re

import pandas as pd
# 1. 路径配置：源文件只读，输出使用新文件名
JSON_PATH = Path(r"H:\LAB\out-data\out(文档处理)\04_XAMCO_instance.json")
EXCEL_PATH = Path(r"H:\LAB\pri-data\primiary data\pri_data.xlsx")
# OUTPUT_JSON = Path(
#     r"H:\LAB\out-data\out(文档处理)"
#     r"\04_XAMCO_instance_case_specific_v2.json"
# )
# OUTPUT_JSON = Path(
#     r"H:\LAB\out-data\out(文档处理)"
#     r"\04_XAMCO_instance_case_specific_v3.json"
# )
OUTPUT_JSON = Path(
    r"H:\LAB\out-data\out(文档处理)"
    r"\04_XAMCO_instance_case_specific_v4.json"
)
SHEET_NAME = "001"
CASE_TYPE = "XinAnMedicalCase"
PRESCRIPTION_TYPE = "Prescription"
HERB_TYPE = "Herb"
# 2. 工具函数
def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
def normalize(value):
    return re.sub(r"\s+", "", str(value or "")).strip()
def split_groups(value):
    """
    按分号拆分处方组。
    例如：
    二陈汤;三子养亲汤加黄芩
    返回：
    ["二陈汤", "三子养亲汤加黄芩"]
    """
    return [
        item.strip()
        for item in re.split(r"[;；]+", str(value or ""))
        if item.strip()
    ]
def split_herbs(value):
    """
    拆分单组药物名称。
    不自动进行别名归并或医学同义词推断。
    """
    return [
        item.strip()
        for item in re.split(r"[,，、]+", str(value or ""))
        if item.strip()
    ]
def unique_preserving_order(values):
    result = []
    seen = set()
    for value in values:
        key = normalize(value)

        if not key or key in seen:
            continue
        seen.add(key)
        result.append(value.strip())
    return result
def get_case_id(instance):
    data_properties = instance.get("dataProperties", {})
    value = data_properties.get("caseID")
    if value is None:
        value = instance.get("id", "")
    return str(value).strip()
def get_instance_name(instance):
    data_properties = instance.get("dataProperties", {})
    return (
        str(instance.get("name", "")).strip()
        or str(data_properties.get("entityName", "")).strip()
    )
def fail_with_errors(title, errors, limit=50):
    print(f"\n{title}")
    print("=" * 72)
    for error in errors[:limit]:
        print(error)
    if len(errors) > limit:
        print(f"...另有 {len(errors) - limit} 项未显示")
    raise RuntimeError(
        f"{title}：共 {len(errors)} 项。"
        "程序已停止，未写出新 JSON。请先核实问题。"
    )
# 3. 读取源 JSON 和 Excel
def main():
    print("=" * 72)
    print("XAMCO 处方实例重建 V2")
    print("原 JSON、原 OWL 和 Excel 均只读")
    print("=" * 72)
    if not JSON_PATH.exists():
        raise FileNotFoundError(f"找不到源 JSON：{JSON_PATH}")
    if not EXCEL_PATH.exists():
        raise FileNotFoundError(f"找不到 Excel：{EXCEL_PATH}")
    # 防止重复运行时覆盖之前生成的版本。
    if OUTPUT_JSON.exists():
        raise FileExistsError(
            f"输出文件已经存在，为防止覆盖已停止：{OUTPUT_JSON}\n"
            "请先检查已有输出，或明确指定另一个新的输出文件名。"
        )
    json_hash_before = sha256_file(JSON_PATH)
    excel_hash_before = sha256_file(EXCEL_PATH)
    with JSON_PATH.open("r", encoding="utf-8-sig") as f:
        source_data = json.load(f)
    data = copy.deepcopy(source_data)
    instances = data.get("instances")
    if not isinstance(instances, list):
        raise ValueError("JSON 中没有有效的 instances 列表。")
    df = pd.read_excel(
        EXCEL_PATH,
        sheet_name=SHEET_NAME,
        dtype=str,
    ).fillna("")
    df.columns = [str(column).strip() for column in df.columns]
    required_fields = ["ID", "处方", "药物"]
    missing_fields = [
        field for field in required_fields
        if field not in df.columns
    ]
    if missing_fields:
        raise ValueError(f"Excel 缺少字段：{missing_fields}")
    df["ID"] = df["ID"].astype(str).str.strip()
    df = df[
        df[required_fields].apply(
            lambda row: any(str(x).strip() for x in row),
            axis=1,
        )
    ].copy()
    print(f"\n原 JSON：{JSON_PATH}")
    print(f"原 JSON SHA-256：{json_hash_before}")
    print(f"Excel：{EXCEL_PATH}")
    print(f"Excel SHA-256：{excel_hash_before}")
    print(f"Excel 医案记录数：{len(df)}")
    print(f"JSON 实例数：{len(instances)}")
    # 4. 建立 JSON 实例索引
    instances_by_id = {}
    duplicate_ids = []
    for instance in instances:
        instance_id = str(instance.get("id", "")).strip()
        if not instance_id:
            continue
        if instance_id in instances_by_id:
            duplicate_ids.append(instance_id)
        else:
            instances_by_id[instance_id] = instance
    if duplicate_ids:
        fail_with_errors(
            "JSON 中存在重复实例 ID",
            sorted(set(duplicate_ids)),
        )
    cases_by_id = defaultdict(list)
    herbs_by_name = defaultdict(list)
    old_prescriptions = []
    for instance in instances:
        instance_type = instance.get("type")
        instance_id = str(instance.get("id", "")).strip()
        if instance_type == CASE_TYPE:
            cases_by_id[get_case_id(instance)].append(instance)
        elif instance_type == HERB_TYPE:
            labels = set()
            name = get_instance_name(instance)
            if name:
                labels.add(name)
            props = instance.get("dataProperties", {})
            for key in ("herbName", "entityName"):
                value = props.get(key)
                if value:
                    labels.add(str(value).strip())
            for label in labels:
                herbs_by_name[normalize(label)].append(instance)
        elif instance_type == PRESCRIPTION_TYPE:
            old_prescriptions.append(instance)
    if not cases_by_id:
        raise RuntimeError(
            "JSON 中未找到 XinAnMedicalCase 实例。"
        )
    # 5. 校验 Excel 和 JSON 的医案映射
    errors = []
    excel_ids = df["ID"].tolist()
    if len(excel_ids) != len(set(excel_ids)):
        duplicates = sorted(
            case_id
            for case_id, count in
            __import__("collections").Counter(excel_ids).items()
            if count > 1
        )
        errors.append(
            f"Excel 存在重复 ID：{duplicates[:20]}"
        )
    for case_id in excel_ids:
        matches = cases_by_id.get(case_id, [])
        if len(matches) != 1:
            errors.append(
                f"医案 {case_id} 在 JSON 中匹配到 {len(matches)} 个实例"
            )
    excel_id_set = set(excel_ids)
    json_case_ids = set(cases_by_id)
    for case_id in sorted(excel_id_set - json_case_ids):
        errors.append(f"Excel 医案在 JSON 中缺失：{case_id}")
    if errors:
        fail_with_errors("医案 ID 对齐检查失败", errors)
    print(f"\n医案唯一映射：{len(excel_ids)}/{len(excel_ids)} PASS")
    # 6. 解析每个医案的处方分组与药物分组
    prescription_specs = []
    group_errors = []
    herb_mapping_errors = []
    for _, row in df.iterrows():
        case_id = str(row["ID"]).strip()
        prescription_names = split_groups(row["处方"])
        drug_groups = split_groups(row["药物"])
        if len(prescription_names) != len(drug_groups):
            group_errors.append(
                f"{case_id}: 处方组={len(prescription_names)}, "
                f"药物组={len(drug_groups)}；"
                f"处方={row['处方']!r}；药物={row['药物']!r}"
            )
            continue
        for index, (prescription_name, drug_group) in enumerate(
            zip(prescription_names, drug_groups),
            start=1,
        ):
            herb_names = unique_preserving_order(
                split_herbs(drug_group)
            )
            if not herb_names:
                group_errors.append(
                    f"{case_id} 第 {index} 组没有药物名称。"
                )
                continue
            resolved_herbs = []
            for herb_name in herb_names:
                candidates = herbs_by_name.get(
                    normalize(herb_name), []
                )
                # 同名实体必须唯一，防止误连到别的药物个体。
                candidate_ids = sorted({
                    str(item.get("id", "")).strip()
                    for item in candidates
                })
                if len(candidate_ids) != 1:
                    herb_mapping_errors.append(
                        f"{case_id} 第 {index} 组：药物 "
                        f"{herb_name!r} 匹配到 {len(candidate_ids)} "
                        f"个 Herb 实例；候选 ID={candidate_ids}"
                    )
                    continue
                herb_instance = instances_by_id[candidate_ids[0]]
                resolved_herbs.append({
                    "id": candidate_ids[0],
                    "name": get_instance_name(herb_instance),
                    "targetType": "herb",
                })
            prescription_specs.append({
                "case_id": case_id,
                "index": index,
                "prescription_name": prescription_name,
                "herb_names": herb_names,
                "resolved_herbs": resolved_herbs,
            })
    if group_errors:
        fail_with_errors(
            "处方分组与药物分组数量不一致",
            group_errors,
        )
    if herb_mapping_errors:
        fail_with_errors(
            "药物名称无法唯一映射到 Herb 实例",
            herb_mapping_errors,
        )
    print(f"处方与药物分组数量一致：{len(prescription_specs)} 组")
    # 7. 确认旧处方实体没有其他未处理的入边
    old_prescription_ids = {
        str(item.get("id", "")).strip()
        for item in old_prescriptions
    }
    inbound_errors = []
    for instance in instances:
        instance_id = str(instance.get("id", "")).strip()
        if instance_id in old_prescription_ids:
            # 旧处方节点仅允许用 hasHerbComponent 关联药物。
            unexpected_props = [
                relation.get("property", "")
                for relation in instance.get("relations", [])
                if relation.get("property") != "hasHerbComponent"
            ]
            if unexpected_props:
                inbound_errors.append(
                    f"旧处方 {instance_id} 有其他关系："
                    f"{unexpected_props}"
                )
            continue
        # 对旧处方的外部引用，只允许医案的 hasPrescription。
        for relation in instance.get("relations", []):
            target = str(relation.get("target", "")).strip()
            if target not in old_prescription_ids:
                continue
            if (
                instance.get("type") == CASE_TYPE
                and relation.get("property") == "hasPrescription"
            ):
                continue
            inbound_errors.append(
                f"实例 {instance_id} 的关系 "
                f"{relation.get('property')} 指向旧处方 {target}，"
                "该引用不在本次安全重建规则内。"
            )
    if inbound_errors:
        fail_with_errors(
            "发现未覆盖的旧处方引用或关系",
            inbound_errors,
        )
    # 8. 建立新处方实例（仅在内存中）
    new_prescriptions = []
    prescription_id_by_case_and_index = {}
    for spec in prescription_specs:
        case_id = spec["case_id"]
        index = spec["index"]
        prescription_name = spec["prescription_name"]
        new_id = (
            f"PrescriptionCase_{case_id}_{index:02d}"
        )
        prescription_id_by_case_and_index[
            (case_id, index)
        ] = new_id
        herb_relations = []
        for herb in spec["resolved_herbs"]:
            herb_relations.append({
                "property": "hasHerbComponent",
                "target": herb["id"],
                "targetName": herb["name"],
                "targetType": "herb",
            })
        new_prescriptions.append({
            "id": new_id,
            "type": PRESCRIPTION_TYPE,
            "name": prescription_name,
            "dataProperties": {
                "entityName": prescription_name,
            },
            "relations": herb_relations,
        })
    new_ids = [item["id"] for item in new_prescriptions]
    if len(new_ids) != len(set(new_ids)):
        raise RuntimeError(
            "新处方 ID 不唯一，程序停止，未写出文件。"
        )
    remaining_instances = [
        item for item in instances
        if item.get("type") != PRESCRIPTION_TYPE
    ]
    remaining_ids = {
        str(item.get("id", "")).strip()
        for item in remaining_instances
    }
    collisions = sorted(remaining_ids & set(new_ids))
    if collisions:
        fail_with_errors(
            "新处方 ID 与现有非处方实例 ID 冲突",
            collisions,
        )
    # 删除旧的处方实例，只在深拷贝的内存数据上操作。
    for instance in remaining_instances:
        if instance.get("type") != CASE_TYPE:
            continue
        case_id = get_case_id(instance)
        # 保留所有非处方关系，只重建 hasPrescription。
        instance["relations"] = [
            relation
            for relation in instance.get("relations", [])
            if relation.get("property") != "hasPrescription"
        ]
        case_specs = [
            spec for spec in prescription_specs
            if spec["case_id"] == case_id
        ]
        for spec in sorted(case_specs, key=lambda x: x["index"]):
            new_id = prescription_id_by_case_and_index[
                (case_id, spec["index"])
            ]
            instance["relations"].append({
                "property": "hasPrescription",
                "target": new_id,
                "targetName": spec["prescription_name"],
                "targetType": "prescription",
            })
    data["instances"] = remaining_instances + new_prescriptions
    # 更新 JSON 顶层统计，避免保留过期计数。
    data["entityCount"] = len(data["instances"])
    data["relationCount"] = sum(
        len(instance.get("relations", []))
        for instance in data["instances"]
    )
    data["medicalCaseCount"] = sum(
        1 for instance in data["instances"]
        if instance.get("type") == CASE_TYPE
    )
    # 9. 写出前的完整性验证
    all_ids = [
        str(instance.get("id", "")).strip()
        for instance in data["instances"]
        if str(instance.get("id", "")).strip()
    ]
    if len(all_ids) != len(set(all_ids)):
        raise RuntimeError(
            "最终 JSON 出现重复 ID，程序停止，未写出文件。"
        )
    # 验证每个医案的处方数与 Excel 中的处方组数一致。
    expected_counts = defaultdict(int)
    for spec in prescription_specs:
        expected_counts[spec["case_id"]] += 1
    for case_id in excel_ids:
        case = cases_by_id[case_id][0]
        actual = sum(
            1 for relation in case.get("relations", [])
            if relation.get("property") == "hasPrescription"
        )
        expected = expected_counts[case_id]
        if actual != expected:
            raise RuntimeError(
                f"最终验证失败：{case_id} 的 hasPrescription 数量"
                f"为 {actual}，预期 {expected}。未写出文件。"
            )
    # 对于示例中的黄芩/黄芪冲突，明确提示但不擅自改动。
    print("\n数据内容提示：")
    print(
        "4-3-2a 的处方名称含“加黄芩”，原始医案也写到“加黄芩”，"
        "而 Excel 药物分组记录了“黄芪”。"
    )
    print(
        "本程序按 Excel 的结构化药物字段重建，不自动把黄芪替换为黄芩；"
        "请保留此项作为独立的源数据复核问题。"
    )
    # 确认源文件运行期间未被改动。
    if sha256_file(JSON_PATH) != json_hash_before:
        raise RuntimeError("源 JSON 哈希发生变化，停止写出。")
    if sha256_file(EXCEL_PATH) != excel_hash_before:
        raise RuntimeError("源 Excel 哈希发生变化，停止写出。")
    # 10. 只写入全新的输出路径
    with OUTPUT_JSON.open("x", encoding="utf-8") as f:
        json.dump(
            data,
            f,
            ensure_ascii=False,
            indent=2,
        )
        f.write("\n")
    print("\n" + "=" * 72)
    print("处方实例重建完成")
    print("=" * 72)
    print(f"原处方实例数：{len(old_prescriptions)}")
    print(f"新处方实例数：{len(new_prescriptions)}")
    print(f"医案数量：{data['medicalCaseCount']}")
    print(f"最终实例数量：{data['entityCount']}")
    print(f"最终关系数量：{data['relationCount']}")
    print(f"\n新 JSON：{OUTPUT_JSON}")
    print(f"新 JSON SHA-256：{sha256_file(OUTPUT_JSON)}")
    print("\n示例：")
    for case_id in ("4-3-2a", "4-3-9a"):
        print(f"\n医案 {case_id}")
        for spec in prescription_specs:
            if spec["case_id"] != case_id:
                continue
            new_id = prescription_id_by_case_and_index[
                (case_id, spec["index"])
            ]
            print(
                f"  {new_id}：{spec['prescription_name']}"
            )
            print(
                "    药物："
                + "、".join(spec["herb_names"])
            )
    print("\n保护检查：")
    print("  原始 04_XAMCO_instance.json：未修改")
    print("  原始 XAMCO_complete.owl：未修改")
    print("  Excel：未修改")
    print("  输出采用独立的新文件名，不覆盖原文件")
    print("\n下一步：先审核新 JSON，然后再使用现有 OWL 生成程序，")
    print("将输入路径切换到新 JSON，将输出路径设置为新的 V2 OWL 文件。")
    print("不要直接覆盖 XAMCO_complete.owl。")
if __name__ == "__main__":
    main()