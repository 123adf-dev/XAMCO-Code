"""
XAMCO 处方实例重建 V5.py
数据来源：
1. 原始实例 JSON：04_XAMCO_instance.json
2. Excel：pri_data.xlsx，工作表 001
3. 使用 Excel 的“ID”“处方”“药物”字段重建处方实例。
Excel 字段：
序号、ID、医案名、医家、出处、疾病、药物、症状、
治则治法、治则、治法、脉象、处方、原始证候、证候、
病因病机、舌象、原始医案。
重建规则：
1. “处方”列按照英文分号 ; 或中文分号 ；拆分。
2. “药物”列按照英文分号 ; 或中文分号 ；拆分。
3. 两列拆分后的分组数量必须一致。
4. 两列按顺序一一对应。
5. 每组药物内部按照逗号、中文逗号和顿号拆分。
6. 不根据原始医案文本推断或补充药物。
7. 对全部 312 则医案进行映射与分组检查。
8. 对 4-3-2a 和 4-3-9a 执行强制分组核验。
9. 保留原 JSON 中非处方实例及医案非处方关系。
10. 原始 JSON、原始 OWL、Excel 均不修改。
11. 全部检查通过后才写出新的 V5 JSON。
04_XAMCO_instance.json 在 H:\LAB\demo\文档处理\04_新安医学古籍医案XAMCO转变实例JSON生成.py
"""
from pathlib import Path
from collections import defaultdict, Counter
import copy
import hashlib
import json
import re
import pandas as pd
# 1. 路径配置
JSON_PATH = Path(r"H:\LAB\out-data\out(文档处理)\04_XAMCO_instance.json")
EXCEL_PATH = Path(r"H:\LAB\pri-data\primiary data\pri_data.xlsx")
# 本次输出 V5，禁止覆盖已有文件
OUTPUT_JSON = Path(r"H:\LAB\out-data\out(文档处理)\04_XAMCO_instance_case_specific_v5.json")
SHEET_NAME = "001"
CASE_TYPE = "XinAnMedicalCase"
PRESCRIPTION_TYPE = "Prescription"
HERB_TYPE = "Herb"
# Excel 应有的完整字段。
# 程序依据列名读取，不依赖这些列的物理位置。
EXPECTED_COLUMNS = [
    "序号",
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
    "原始医案",
]
# 2. 工具函数
def sha256_file(path):
    """计算文件 SHA-256。"""
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
def normalize(value):
    """去除空白字符，用于名称匹配，不执行医学别名归并。"""
    return re.sub(r"\s+", "", str(value or "")).strip()
def split_groups(value):
    """
    按分号拆分处方组或药物组。
    例如：
    处方：二陈汤;三子养亲汤加黄芩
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
    拆分一个药物组内部的药物名称。
    不执行别名归并，不根据处方名称补药。
    """
    return [
        item.strip()
        for item in re.split(r"[,，、]+", str(value or ""))
        if item.strip()
    ]
def unique_preserving_order(values):
    """去除同组重复名称，同时保留原始出现顺序。"""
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
    """读取医案 ID。"""
    data_properties = instance.get("dataProperties", {})
    value = data_properties.get("caseID")
    if value is None:
        value = instance.get("id", "")
    return str(value).strip()
def get_instance_name(instance):
    """读取实例名称。"""
    data_properties = instance.get("dataProperties", {})
    return (
        str(instance.get("name", "")).strip()
        or str(data_properties.get("entityName", "")).strip()
    )
def fail_with_errors(title, errors, limit=50):
    """列出检查错误，并立即停止，不写出新 JSON。"""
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
# 3. 关键医案的预期分组
# 这是用户确认的数据分组规则。
# 它仅用于核验当前 Excel 是否符合约定，不用于自动修改 Excel。
# 药物在同组内按集合核验，因此药物排列顺序不同不影响通过；
# 处方名称、处方数量、组间归属及每组药物组成必须正确。
EXPECTED_KEY_CASES = {
    "4-3-2a": [
        (
            "二陈汤",
            [
                "半夏",
                "橘红",
                "茯苓",
                "甘草",
                "枳壳",
                "黄芩",
                "天花粉",
                "苏子",
                "萝蔔子",
            ],
        ),
        (
            "三子养亲汤加黄芩",
            [
                "紫苏子",
                "白芥子",
                "莱菔子",
                "黄芩",
            ],
        ),
    ],
    "4-3-9a": [
        (
            "二陈汤",
            [
                "半夏",
                "橘红",
                "茯苓",
                "甘草",
                "枳壳",
                "黄芩",
                "天花粉",
                "苏子",
                "萝蔔子",
            ],
        ),
    ],
}
def canonicalize_groups(groups):
    """
    将处方分组转换为可比较格式。
    处方名称必须对应，药物组成按集合比较。
    """
    result = []
    for prescription_name, herb_names in groups:
        result.append(
            (
                normalize(prescription_name),
                sorted({
                    normalize(herb)
                    for herb in herb_names
                    if normalize(herb)
                }),
            )
        )
    return result
# 4. 主程序：读取原始 JSON 和 Excel
def main():
    print("=" * 76)
    print("XAMCO 处方实例重建 V5")
    print("=" * 76)

    # 4.1 检查文件
    if not JSON_PATH.exists():
        raise FileNotFoundError(f"找不到原始 JSON：{JSON_PATH}")
    if not EXCEL_PATH.exists():
        raise FileNotFoundError(f"找不到 Excel：{EXCEL_PATH}")
    # 防止覆盖已存在的输出文件
    if OUTPUT_JSON.exists():
        raise FileExistsError(
            "V5 输出文件已经存在，为防止覆盖，程序停止：\n"
            f"{OUTPUT_JSON}\n"
            "请检查现有文件，再明确选择一个新的输出文件名。"
        )
    # 4.2 记录源文件哈希
    json_hash_before = sha256_file(JSON_PATH)
    excel_hash_before = sha256_file(EXCEL_PATH)
    # 4.3 读取 JSON
    with JSON_PATH.open("r", encoding="utf-8-sig") as f:
        source_data = json.load(f)
    # 深拷贝：后续所有修改只针对内存中的副本
    data = copy.deepcopy(source_data)
    instances = data.get("instances")
    if not isinstance(instances, list):
        raise ValueError("原始 JSON 中没有有效的 instances 列表。")
    # 4.4 读取 Excel
    df = pd.read_excel(
        EXCEL_PATH,
        sheet_name=SHEET_NAME,
        dtype=str,
    ).fillna("")
    df.columns = [str(column).strip() for column in df.columns]
    # 4.5 检查用户给定的 18 个字段
    missing_columns = [
        column
        for column in EXPECTED_COLUMNS
        if column not in df.columns
    ]
    if missing_columns:
        raise ValueError(
            "Excel 缺少以下预期字段："
            f"{missing_columns}\n"
            f"实际字段：{df.columns.tolist()}"
        )
    # 统一处理单元格外围空白
    for column in EXPECTED_COLUMNS:
        df[column] = df[column].astype(str).str.strip()
    # 删除全部 18 个字段均为空的空行
    nonempty_rows = df[EXPECTED_COLUMNS].apply(
        lambda row: any(str(value).strip() for value in row),
        axis=1,
    )
    df = df.loc[nonempty_rows].copy()
    # 数据行如果有内容，就必须有 ID
    missing_id_rows = df[df["ID"].astype(str).str.strip().eq("")]
    if not missing_id_rows.empty:
        fail_with_errors(
            "Excel 存在有数据但缺少 ID 的记录",
            [
                f"Excel 数据行索引：{index}"
                for index in missing_id_rows.index.tolist()
            ],
        )
    # 后续只对具有 ID 的医案处理
    df["ID"] = df["ID"].astype(str).str.strip()
    print(f"\n原始 JSON：{JSON_PATH}")
    print(f"原始 JSON SHA-256：{json_hash_before}")
    print(f"Excel：{EXCEL_PATH}")
    print(f"Excel SHA-256：{excel_hash_before}")
    print(f"Excel 有效医案行数：{len(df)}")
    print(f"JSON 原始实例数：{len(instances)}")
    print(f"Excel 字段检查：PASS（18 个预期字段均存在）")
    # 5. 建立 JSON 实例索引
    instances_by_id = {}
    duplicate_instance_ids = []
    missing_instance_ids = []
    for instance in instances:
        instance_id = str(instance.get("id", "")).strip()
        if not instance_id:
            missing_instance_ids.append(
                f"type={instance.get('type')}, "
                f"name={get_instance_name(instance)}"
            )
            continue
        if instance_id in instances_by_id:
            duplicate_instance_ids.append(instance_id)
        else:
            instances_by_id[instance_id] = instance
    if missing_instance_ids:
        fail_with_errors("JSON 存在缺少 ID 的实例", missing_instance_ids)
    if duplicate_instance_ids:
        fail_with_errors(
            "JSON 存在重复实例 ID",
            sorted(set(duplicate_instance_ids)),
        )
    cases_by_id = defaultdict(list)
    herbs_by_name = defaultdict(list)
    old_prescriptions = []
    for instance in instances:
        instance_type = instance.get("type")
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
        raise RuntimeError("原始 JSON 中未找到 XinAnMedicalCase 实例。")
    # 6. 校验 Excel 和 JSON 的医案映射
    errors = []
    excel_ids = df["ID"].tolist()
    id_counts = Counter(excel_ids)
    duplicate_excel_ids = sorted(
        case_id
        for case_id, count in id_counts.items()
        if count > 1
    )
    if duplicate_excel_ids:
        errors.append(f"Excel 存在重复 ID：{duplicate_excel_ids}")

    for case_id in excel_ids:
        matches = cases_by_id.get(case_id, [])
        if len(matches) != 1:
            errors.append(
                f"医案 {case_id} 在 JSON 中匹配到 "
                f"{len(matches)} 个实例，预期为 1 个。"
            )
    excel_id_set = set(excel_ids)
    json_case_ids = set(cases_by_id.keys())
    for case_id in sorted(excel_id_set - json_case_ids):
        errors.append(f"Excel 医案在 JSON 中缺失：{case_id}")
    for case_id in sorted(json_case_ids - excel_id_set):
        errors.append(f"JSON 中存在 Excel 未对应的医案：{case_id}")
    if errors:
        fail_with_errors("Excel 与 JSON 医案 ID 对齐检查失败", errors)

    print(f"\n医案唯一映射：{len(excel_ids)}/{len(excel_ids)} PASS")
    # 7. 按 Excel 的“处方”“药物”列重建分组
    prescription_specs = []
    group_errors = []
    herb_mapping_errors = []

    for _, row in df.iterrows():
        case_id = str(row["ID"]).strip()

        prescription_names = split_groups(row["处方"])
        drug_groups = split_groups(row["药物"])

        if len(prescription_names) != len(drug_groups):
            group_errors.append(
                f"{case_id}: 处方组数={len(prescription_names)}, "
                f"药物组数={len(drug_groups)}。\n"
                f"  处方列：{row['处方']!r}\n"
                f"  药物列：{row['药物']!r}"
            )
            continue
        for index, (prescription_name, drug_group) in enumerate(
            zip(prescription_names, drug_groups),
            start=1,
        ):
            herb_names = unique_preserving_order(split_herbs(drug_group))

            if not herb_names:
                group_errors.append(
                    f"{case_id} 第 {index} 组没有药物名称。\n"
                    f"  处方名称：{prescription_name!r}"
                )
                continue
            resolved_herbs = []
            for herb_name in herb_names:
                candidates = herbs_by_name.get(normalize(herb_name), [])
                candidate_ids = sorted({
                    str(item.get("id", "")).strip()
                    for item in candidates
                })
                if len(candidate_ids) != 1:
                    herb_mapping_errors.append(
                        f"{case_id} 第 {index} 组：药物 "
                        f"{herb_name!r} 匹配到 "
                        f"{len(candidate_ids)} 个 Herb 实例。\n"
                        f"  候选 ID：{candidate_ids}"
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
        fail_with_errors("处方分组与药物分组数量不一致", group_errors)
    if herb_mapping_errors:
        fail_with_errors("药物名称无法唯一映射到 Herb 实例", herb_mapping_errors)
    print(f"处方与药物分组数量一致：{len(prescription_specs)} 组 PASS")
    # 8. 强制校验两个关键医案
    actual_key_groups = defaultdict(list)
    for spec in prescription_specs:
        actual_key_groups[spec["case_id"]].append(
            (
                spec["prescription_name"],
                spec["herb_names"],
            )
        )
    key_case_errors = []
    for case_id, expected_groups in EXPECTED_KEY_CASES.items():
        actual_groups = actual_key_groups.get(case_id, [])
        actual_normalized = canonicalize_groups(actual_groups)
        expected_normalized = canonicalize_groups(expected_groups)

        if actual_normalized != expected_normalized:
            key_case_errors.append(
                f"医案 {case_id} 的处方—药物分组不符合确认规则。\n"
                f"  实际：{actual_normalized}\n"
                f"  预期：{expected_normalized}"
            )
    if key_case_errors:
        fail_with_errors("关键医案处方—药物分组核验失败", key_case_errors)
    print("关键医案分组核验：PASS")
    print("  4-3-2a：二陈汤 9 味；三子养亲汤加黄芩 4 味。")
    print("  4-3-9a：二陈汤 9 味。")
    # 9. 检查旧处方实例是否有未处理的外部关系
    old_prescription_ids = {
        str(item.get("id", "")).strip()
        for item in old_prescriptions
    }
    inbound_errors = []
    for instance in instances:
        instance_id = str(instance.get("id", "")).strip()

        if instance_id in old_prescription_ids:
            unexpected_props = [
                relation.get("property", "")
                for relation in instance.get("relations", [])
                if relation.get("property") != "hasHerbComponent"
            ]
            if unexpected_props:
                inbound_errors.append(
                    f"旧处方 {instance_id} 存在非预期关系："
                    f"{unexpected_props}"
                )
            continue
        for relation in instance.get("relations", []):
            target = str(relation.get("target", "")).strip()
            if target not in old_prescription_ids:
                continue
            allowed_case_relation = (
                instance.get("type") == CASE_TYPE
                and relation.get("property") == "hasPrescription"
            )
            if not allowed_case_relation:
                inbound_errors.append(
                    f"实例 {instance_id} 的关系 "
                    f"{relation.get('property')} 指向旧处方 "
                    f"{target}，不在安全重建规则内。"
                )
    if inbound_errors:
        fail_with_errors("发现未覆盖的旧处方引用或关系", inbound_errors)
    # 10. 在内存中创建新的医案级处方实例
    new_prescriptions = []
    prescription_id_by_case_and_index = {}

    for spec in prescription_specs:
        case_id = spec["case_id"]
        index = spec["index"]
        prescription_name = spec["prescription_name"]

        new_id = f"PrescriptionCase_{case_id}_{index:02d}"
        prescription_id_by_case_and_index[(case_id, index)] = new_id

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
        raise RuntimeError("新处方实例出现重复 ID，程序停止，未写出文件。")
    remaining_instances = [
        item
        for item in instances
        if item.get("type") != PRESCRIPTION_TYPE
    ]
    remaining_ids = {
        str(item.get("id", "")).strip()
        for item in remaining_instances
    }
    collisions = sorted(remaining_ids & set(new_ids))
    if collisions:
        fail_with_errors("新处方 ID 与现有非处方实例 ID 冲突", collisions)

    for instance in remaining_instances:
        if instance.get("type") != CASE_TYPE:
            continue
        case_id = get_case_id(instance)
        instance["relations"] = [
            relation
            for relation in instance.get("relations", [])
            if relation.get("property") != "hasPrescription"
        ]

        case_specs = [
            spec
            for spec in prescription_specs
            if spec["case_id"] == case_id
        ]
        for spec in sorted(case_specs, key=lambda item: item["index"]):
            new_id = prescription_id_by_case_and_index[(case_id, spec["index"])]
            instance["relations"].append({
                "property": "hasPrescription",
                "target": new_id,
                "targetName": spec["prescription_name"],
                "targetType": "prescription",
            })
    data["instances"] = remaining_instances + new_prescriptions
    data["entityCount"] = len(data["instances"])
    data["relationCount"] = sum(
        len(instance.get("relations", []))
        for instance in data["instances"]
    )
    data["medicalCaseCount"] = sum(
        1
        for instance in data["instances"]
        if instance.get("type") == CASE_TYPE
    )
    # 11. 写出之前进行完整性校验
    all_ids = [
        str(instance.get("id", "")).strip()
        for instance in data["instances"]
    ]
    if len(all_ids) != len(set(all_ids)):
        raise RuntimeError("最终 JSON 存在重复实例 ID，程序停止，未写出文件。")
    expected_counts = defaultdict(int)
    for spec in prescription_specs:
        expected_counts[spec["case_id"]] += 1
    final_cases_by_id = defaultdict(list)
    for instance in data["instances"]:
        if instance.get("type") == CASE_TYPE:
            final_cases_by_id[get_case_id(instance)].append(instance)
    final_errors = []
    for case_id in excel_ids:
        cases = final_cases_by_id.get(case_id, [])
        if len(cases) != 1:
            final_errors.append(
                f"{case_id} 在最终 JSON 中匹配到 "
                f"{len(cases)} 个医案实例。"
            )
            continue

        case = cases[0]
        actual_count = sum(
            1
            for relation in case.get("relations", [])
            if relation.get("property") == "hasPrescription"
        )
        expected_count = expected_counts[case_id]

        if actual_count != expected_count:
            final_errors.append(
                f"{case_id} 的 hasPrescription 数量为 "
                f"{actual_count}，预期为 {expected_count}。"
            )
        for relation in case.get("relations", []):
            if relation.get("property") != "hasPrescription":
                continue
            target = str(relation.get("target", "")).strip()
            if target not in set(new_ids):
                final_errors.append(
                    f"{case_id} 的 hasPrescription 指向非新建处方："
                    f"{target}"
                )
    final_instances_by_id = {
        str(instance["id"]).strip(): instance
        for instance in data["instances"]
    }
    for prescription in new_prescriptions:
        prescription_id = prescription["id"]
        for relation in prescription.get("relations", []):
            if relation.get("property") != "hasHerbComponent":
                final_errors.append(
                    f"处方 {prescription_id} 存在非预期关系："
                    f"{relation.get('property')}"
                )
                continue
            target = str(relation.get("target", "")).strip()
            target_instance = final_instances_by_id.get(target)

            if target_instance is None:
                final_errors.append(
                    f"处方 {prescription_id} 指向不存在的药物实例："
                    f"{target}"
                )
            elif target_instance.get("type") != HERB_TYPE:
                final_errors.append(
                    f"处方 {prescription_id} 指向的目标 "
                    f"{target} 不是 Herb 实例。"
                )
    if final_errors:
        fail_with_errors("最终 JSON 完整性检查失败", final_errors)
    print("最终 JSON 完整性检查：PASS")
    # 12. 检查源文件是否在运行期间发生变化
    if sha256_file(JSON_PATH) != json_hash_before:
        raise RuntimeError(
            "运行期间原始 JSON 的 SHA-256 发生变化，"
            "程序停止，未写出新文件。"
        )
    if sha256_file(EXCEL_PATH) != excel_hash_before:
        raise RuntimeError(
            "运行期间 Excel 的 SHA-256 发生变化，"
            "程序停止，未写出新文件。"
        )
    # 13. 全部检查通过，才创建新的 V5 JSON
    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_JSON.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    # 14. 输出运行报告
    print("\n" + "=" * 76)
    print("V5 处方实例重建完成")
    print("=" * 76)
    print(f"Excel 医案数：{len(excel_ids)}")
    print(f"原 JSON 医案数：{len(cases_by_id)}")
    print(f"原处方实例数：{len(old_prescriptions)}")
    print(f"新处方实例数：{len(new_prescriptions)}")
    print(f"最终实例总数：{data['entityCount']}")
    print(f"最终关系总数：{data['relationCount']}")
    print(f"最终医案数：{data['medicalCaseCount']}")
    print(f"\nV5 JSON 路径：{OUTPUT_JSON}")
    print(f"V5 JSON SHA-256：{sha256_file(OUTPUT_JSON)}")
    print("\n关键医案核验结果：")
    for case_id in ("4-3-2a", "4-3-9a"):
        print(f"\n医案 ID：{case_id}")
        for spec in prescription_specs:
            if spec["case_id"] != case_id:
                continue
            prescription_id = prescription_id_by_case_and_index[(case_id, spec["index"])]
            print(f"  处方实例 ID：{prescription_id}")
            print(f"  处方名称：{spec['prescription_name']}")
            print(f"  药物数量：{len(spec['herb_names'])}")
            print("  药物组成：" + "、".join(spec["herb_names"]))
    print("\n源文件保护检查：")
    print("  原始 04_XAMCO_instance.json：未修改")
    print("  原始 XAMCO_complete.owl：未修改")
    print("  原始 Excel：未修改")
    print("  本次输出：独立的 V5 JSON")
    print("\n后续步骤：")
    print("  1. 审核本次生成的 V5 JSON。")
    print("  2. 使用确认后的 JSON 生成独立的新 OWL。")
    print("  3. 核验新旧 OWL 的关系差异。")
    print("  4. 再决定 003 数据集的构建方案。")
if __name__ == "__main__":
    main()