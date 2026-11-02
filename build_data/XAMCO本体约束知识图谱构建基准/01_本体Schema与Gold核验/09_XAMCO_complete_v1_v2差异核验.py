"""
09_XAMCO_complete_v1_v2差异核验.py
目的：
1. 比较原 XAMCO_complete.owl 与新版 XAMCO_complete_v2.owl。
2. 检查两个 OWL 中的类断言、对象属性关系是否分别与对应 JSON 一致。
3. 检查 TBox 与新旧 ABox 合并后的差异。
4. 强制核验 4-3-2a 和 4-3-9a 的处方—药物关系。
5. 确认变化是否局限于重建的处方实例及其关联关系。
6. 输出三元组差异 CSV，不修改源文件。
"""
from pathlib import Path
from collections import Counter
import csv
import json
from rdflib import Graph, Namespace, URIRef, RDF
from rdflib.namespace import OWL
# 1. 路径
TBOX_FILE = Path(r"H:\XAMCO_clean.rdf")
OLD_JSON = Path(
    r"H:\LAB\out-data\out(文档处理)\04_XAMCO_instance.json"
)
NEW_JSON = Path(
    r"H:\LAB\out-data\out(文档处理)"
    r"\04_XAMCO_instance_case_specific_v5.json"
)
OLD_OWL = Path(
    r"H:\LAB\out-data\out(文档处理)\XAMCO_complete.owl"
)
NEW_OWL = Path(
    r"H:\LAB\out-data\out(文档处理)\XAMCO_complete_v2.owl"
)
DIFF_CSV = Path(
    r"H:\LAB\out-data\out(文档处理)"
    r"\XAMCO_complete_v1_v2_triple_diff.csv"
)
XAMCO = Namespace(
    "http://www.semanticweb.org/24134/ontologies/2026/7/XAMCO#"
)
CASE_TYPE = "XinAnMedicalCase"
PRESCRIPTION_TYPE = "Prescription"
HERB_TYPE = "Herb"
# 2. 工具函数
def get_instance_name(item):
    props = item.get("dataProperties", {})
    return (
        str(item.get("name", "")).strip()
        or str(props.get("entityName", "")).strip()
    )
def get_case_id(item):
    props = item.get("dataProperties", {})
    value = props.get("caseID")
    if value is None:
        value = item.get("id", "")
    return str(value).strip()
def clean_class_name(uri):
    return str(uri).split("#")[-1].split("（")[0]
def norm(value):
    return "".join(str(value or "").split())
def fail_with_errors(title, errors, limit=40):
    print(f"\n{title}")
    print("=" * 76)
    for error in errors[:limit]:
        print(error)
    if len(errors) > limit:
        print(f"...另有 {len(errors) - limit} 项未显示")
    raise RuntimeError(
        f"{title}：共 {len(errors)} 项。请先核验问题。"
    )
def read_json(path):
    with path.open("r", encoding="utf-8-sig") as f:
        return json.load(f)
def read_owl(path):
    graph = Graph()
    graph.parse(str(path), format="xml")
    return graph
def build_schema_maps(tbox_graph):
    """按照原始构建脚本的命名规则建立 TBox 映射。"""
    class_map = {}
    for subject, _, _ in tbox_graph.triples(
        (None, RDF.type, OWL.Class)
    ):
        if isinstance(subject, URIRef):
            class_map[clean_class_name(subject)] = URIRef(subject)
    object_property_map = {}
    for subject, _, _ in tbox_graph.triples(
        (None, RDF.type, OWL.ObjectProperty)
    ):
        if isinstance(subject, URIRef):
            object_property_map[
                str(subject).split("#")[-1]
            ] = URIRef(subject)
    # 与原本体构建脚本的处理保持一致。
    special_prop = URIRef(XAMCO + "hasAssociatedSourceBook")
    if (
        any(tbox_graph.triples((special_prop, None, None)))
        or any(tbox_graph.triples((None, None, special_prop)))
    ):
        object_property_map["hasAssociatedSourceBook"] = special_prop
    return class_map, object_property_map
def build_expected_assertions(json_data, class_map, property_map):
    """
    从 JSON 构建预期类断言及对象属性关系。
    如果类、关系或目标实例不存在，记录错误。
    """
    instances = json_data.get("instances", [])
    id_map = {}
    type_map = {}
    errors = []
    for item in instances:
        instance_id = str(item.get("id", "")).strip()
        instance_type = str(item.get("type", "")).strip()
        if not instance_id:
            errors.append("JSON 存在缺少 ID 的实例。")
            continue
        if instance_id in id_map:
            errors.append(f"JSON 存在重复 ID：{instance_id}")
            continue
        id_map[instance_id] = XAMCO[instance_id]
        type_map[instance_id] = instance_type
    expected_class = set()
    expected_object = set()
    for item in instances:
        instance_id = str(item.get("id", "")).strip()
        if instance_id not in id_map:
            continue
        instance_type = str(item.get("type", "")).strip()
        if instance_type not in class_map:
            errors.append(
                f"实例 {instance_id} 的类型 {instance_type!r} "
                "不在 TBox Class 映射中。"
            )
        else:
            expected_class.add(
                (
                    id_map[instance_id],
                    RDF.type,
                    class_map[instance_type],
                )
            )
        for relation in item.get("relations", []):
            prop = str(relation.get("property", "")).strip()
            target_id = str(relation.get("target", "")).strip()

            if prop not in property_map:
                errors.append(
                    f"{instance_id} 使用了未映射的关系属性：{prop}"
                )
                continue
            if target_id not in id_map:
                errors.append(
                    f"{instance_id} 的关系 {prop} 指向不存在的实例："
                    f"{target_id}"
                )
                continue
            expected_object.add(
                (
                    id_map[instance_id],
                    property_map[prop],
                    id_map[target_id],
                )
            )
    return (
        id_map,
        type_map,
        expected_class,
        expected_object,
        errors,
    )
def actual_class_assertions(graph, individual_uris, class_map):
    class_uris = set(class_map.values())
    return {
        (s, RDF.type, o)
        for s, _, o in graph.triples((None, RDF.type, None))
        if s in individual_uris and o in class_uris
    }
def actual_object_assertions(graph, individual_uris, property_map):
    property_uris = set(property_map.values())
    return {
        (s, p, o)
        for s, p, o in graph
        if s in individual_uris
        and p in property_uris
        and isinstance(o, URIRef)
    }
def local_name(term):
    return str(term).split("#")[-1]
def canonical_groups(groups):
    """处方名称保持顺序，药物组成按集合比较。"""
    return [
        (
            norm(prescription_name),
            frozenset(norm(herb) for herb in herb_names),
        )
        for prescription_name, herb_names in groups
    ]
# 3. 核验两则关键医案在 OWL 中的实际关系
EXPECTED_KEY_CASES = {
    "4-3-2a": [
        (
            "二陈汤",
            [
                "半夏", "橘红", "茯苓", "甘草",
                "枳壳", "黄芩", "天花粉", "苏子", "萝蔔子",
            ],
        ),
        (
            "三子养亲汤加黄芩",
            ["紫苏子", "白芥子", "莱菔子", "黄芩"],
        ),
    ],
    "4-3-9a": [
        (
            "二陈汤",
            [
                "半夏", "橘红", "茯苓", "甘草",
                "枳壳", "黄芩", "天花粉", "苏子", "萝蔔子",
            ],
        ),
    ],
}
def audit_key_cases(new_graph, new_json, property_map):
    errors = []
    items = new_json.get("instances", [])
    item_by_id = {
        str(item.get("id", "")).strip(): item
        for item in items
    }
    case_by_case_id = {
        get_case_id(item): item
        for item in items
        if item.get("type") == CASE_TYPE
    }
    uri_to_id = {
        XAMCO[instance_id]: instance_id
        for instance_id in item_by_id
    }
    has_prescription = property_map.get("hasPrescription")
    has_herb_component = property_map.get("hasHerbComponent")
    if has_prescription is None or has_herb_component is None:
        return ["TBox 中缺少 hasPrescription 或 hasHerbComponent。"]
    for case_id, expected_groups in EXPECTED_KEY_CASES.items():
        case_item = case_by_case_id.get(case_id)
        if case_item is None:
            errors.append(f"V5 JSON 中找不到医案：{case_id}")
            continue
        case_uri = XAMCO[case_item["id"]]
        # JSON 中记录的处方顺序作为预期顺序。
        json_prescription_ids = [
            str(rel.get("target", "")).strip()
            for rel in case_item.get("relations", [])
            if rel.get("property") == "hasPrescription"
        ]
        graph_prescription_ids = {
            uri_to_id.get(target, f"<未知目标:{target}>")
            for target in new_graph.objects(
                case_uri,
                has_prescription,
            )
        }
        if set(json_prescription_ids) != graph_prescription_ids:
            errors.append(
                f"{case_id}：OWL 中 hasPrescription 关系"
                "与 V5 JSON 不一致。\n"
                f"  JSON：{json_prescription_ids}\n"
                f"  OWL：{sorted(graph_prescription_ids)}"
            )
        graph_groups = []
        for prescription_id in json_prescription_ids:
            prescription_item = item_by_id.get(prescription_id)
            if prescription_item is None:
                errors.append(
                    f"{case_id} 指向的处方在 V5 JSON 中不存在："
                    f"{prescription_id}"
                )
                continue

            prescription_uri = XAMCO[prescription_id]
            json_herb_ids = {
                str(rel.get("target", "")).strip()
                for rel in prescription_item.get("relations", [])
                if rel.get("property") == "hasHerbComponent"
            }
            graph_herb_ids = {
                uri_to_id.get(target, f"<未知目标:{target}>")
                for target in new_graph.objects(
                    prescription_uri,
                    has_herb_component,
                )
            }
            if json_herb_ids != graph_herb_ids:
                errors.append(
                    f"{case_id} / {prescription_id}："
                    "OWL 中 hasHerbComponent 关系与 V5 JSON 不一致。\n"
                    f"  JSON：{sorted(json_herb_ids)}\n"
                    f"  OWL：{sorted(graph_herb_ids)}"
                )
            herb_names = []
            for herb_id in sorted(json_herb_ids):
                herb_item = item_by_id.get(herb_id)

                if herb_item is None:
                    errors.append(
                        f"处方 {prescription_id} 指向不存在的药物："
                        f"{herb_id}"
                    )
                    continue
                herb_names.append(get_instance_name(herb_item))
            graph_groups.append(
                (
                    get_instance_name(prescription_item),
                    herb_names,
                )
            )
        if canonical_groups(graph_groups) != canonical_groups(expected_groups):
            errors.append(
                f"{case_id} 的实际处方组成与已确认的分组规则不一致。\n"
                f"  实际：{graph_groups}\n"
                f"  预期：{expected_groups}"
            )
        print(f"\n关键医案：{case_id}")
        for prescription_name, herb_names in graph_groups:
            print(
                f"  {prescription_name}："
                f"{len(herb_names)} 味药"
            )
            print("    " + "、".join(herb_names))
    return errors
# 4. 主程序
def main():
    print("=" * 76)
    print("XAMCO 完整 OWL 新旧版本差异核验")
    print("=" * 76)
    required_files = [
        TBOX_FILE,
        OLD_JSON,
        NEW_JSON,
        OLD_OWL,
        NEW_OWL,
    ]
    for path in required_files:
        if not path.exists():
            raise FileNotFoundError(f"找不到文件：{path}")
    if DIFF_CSV.exists():
        raise FileExistsError(
            f"差异报告已经存在，为避免覆盖而停止：{DIFF_CSV}\n"
            "请先检查或重命名已有报告，再运行脚本。"
        )
    # 4.1 读取文件
    print("\n读取 TBox、两个 JSON 和两个 OWL...")
    tbox_graph = Graph()
    tbox_graph.parse(str(TBOX_FILE), format="xml")
    old_json = read_json(OLD_JSON)
    new_json = read_json(NEW_JSON)
    old_graph = read_owl(OLD_OWL)
    new_graph = read_owl(NEW_OWL)
    class_map, property_map = build_schema_maps(tbox_graph)
    print(f"TBox 三元组：{len(tbox_graph)}")
    print(f"Class：{len(class_map)}")
    print(f"ObjectProperty 映射：{len(property_map)}")
    print(f"旧 JSON 实例：{len(old_json.get('instances', []))}")
    print(f"新 JSON 实例：{len(new_json.get('instances', []))}")
    print(f"旧 OWL 三元组：{len(old_graph)}")
    print(f"新 OWL 三元组：{len(new_graph)}")
    # 4.2 生成预期断言集合
    (
        old_id_map,
        old_type_map,
        old_expected_classes,
        old_expected_relations,
        old_json_errors,
    ) = build_expected_assertions(
        old_json,
        class_map,
        property_map,
    )
    (
        new_id_map,
        new_type_map,
        new_expected_classes,
        new_expected_relations,
        new_json_errors,
    ) = build_expected_assertions(
        new_json,
        class_map,
        property_map,
    )
    old_individual_uris = set(old_id_map.values())
    new_individual_uris = set(new_id_map.values())
    old_actual_classes = actual_class_assertions(
        old_graph,
        old_individual_uris,
        class_map,
    )
    new_actual_classes = actual_class_assertions(
        new_graph,
        new_individual_uris,
        class_map,
    )
    old_actual_relations = actual_object_assertions(
        old_graph,
        old_individual_uris,
        property_map,
    )
    new_actual_relations = actual_object_assertions(
        new_graph,
        new_individual_uris,
        property_map,
    )
    errors = []
    errors.extend(old_json_errors)
    errors.extend(new_json_errors)
    if old_actual_classes != old_expected_classes:
        errors.append(
            "旧 OWL 的类断言与原始 JSON 不一致："
            f"缺少 {len(old_expected_classes - old_actual_classes)}，"
            f"多出 {len(old_actual_classes - old_expected_classes)}。"
        )
    if new_actual_classes != new_expected_classes:
        errors.append(
            "新 OWL 的类断言与 V5 JSON 不一致："
            f"缺少 {len(new_expected_classes - new_actual_classes)}，"
            f"多出 {len(new_actual_classes - new_expected_classes)}。"
        )
    if old_actual_relations != old_expected_relations:
        errors.append(
            "旧 OWL 的对象属性关系与原始 JSON 不一致："
            f"缺少 {len(old_expected_relations - old_actual_relations)}，"
            f"多出 {len(old_actual_relations - old_expected_relations)}。"
        )
    if new_actual_relations != new_expected_relations:
        errors.append(
            "新 OWL 的对象属性关系与 V5 JSON 不一致："
            f"缺少 {len(new_expected_relations - new_actual_relations)}，"
            f"多出 {len(new_actual_relations - new_expected_relations)}。"
        )
    print("\nJSON 与 OWL 断言核验")
    print("-" * 76)
    print(
        f"旧版类断言：OWL {len(old_actual_classes)}；"
        f"JSON {len(old_expected_classes)}"
    )
    print(
        f"新版类断言：OWL {len(new_actual_classes)}；"
        f"V5 JSON {len(new_expected_classes)}"
    )
    print(
        f"旧版对象属性关系：OWL {len(old_actual_relations)}；"
        f"JSON {len(old_expected_relations)}"
    )
    print(
        f"新版对象属性关系：OWL {len(new_actual_relations)}；"
        f"V5 JSON {len(new_expected_relations)}"
    )
    # 4.3 重点关系数量与准确性
    has_prescription = property_map.get("hasPrescription")
    has_herb_component = property_map.get("hasHerbComponent")
    if has_prescription is None or has_herb_component is None:
        errors.append(
            "TBox 中缺少 hasPrescription 或 hasHerbComponent。"
        )
    else:
        old_hp = {
            t for t in old_actual_relations
            if t[1] == has_prescription
        }
        new_hp = {
            t for t in new_actual_relations
            if t[1] == has_prescription
        }

        old_hh = {
            t for t in old_actual_relations
            if t[1] == has_herb_component
        }
        new_hh = {
            t for t in new_actual_relations
            if t[1] == has_herb_component
        }
        print("\n处方关键关系数量")
        print("-" * 76)
        print(f"旧版 hasPrescription：{len(old_hp)}")
        print(f"新版 hasPrescription：{len(new_hp)}")
        print(f"旧版 hasHerbComponent：{len(old_hh)}")
        print(f"新版 hasHerbComponent：{len(new_hh)}")
    # 4.4 强制核验两则医案的 OWL 实际路径
    errors.extend(
        audit_key_cases(
            new_graph,
            new_json,
            property_map,
        )
    )
    # 4.5 比较新旧 OWL 三元组
    old_triples = set(old_graph)
    new_triples = set(new_graph)
    old_only = old_triples - new_triples
    new_only = new_triples - old_triples
    common = old_triples & new_triples

    print("\n新旧 OWL 三元组差异")
    print("-" * 76)
    print(f"共同三元组：{len(common)}")
    print(f"仅旧版存在：{len(old_only)}")
    print(f"仅新版存在：{len(new_only)}")
    print(
        f"三元组总量净变化："
        f"{len(new_triples) - len(old_triples):+d}"
    )
    # 4.6 判断差异是否仅涉及被重建的处方实例
    old_prescription_ids = {
        str(item.get("id", "")).strip()
        for item in old_json.get("instances", [])
        if item.get("type") == PRESCRIPTION_TYPE
    }
    new_prescription_ids = {
        str(item.get("id", "")).strip()
        for item in new_json.get("instances", [])
        if item.get("type") == PRESCRIPTION_TYPE
    }
    changed_prescription_uris = {
        XAMCO[instance_id]
        for instance_id in old_prescription_ids | new_prescription_ids
        if instance_id
    }
    def touches_rebuilt_prescription(triple):
        subject, _, obj = triple

        return (
            subject in changed_prescription_uris
            or (
                isinstance(obj, URIRef)
                and obj in changed_prescription_uris
            )
        )
    unexpected_old = [
        triple for triple in old_only
        if not touches_rebuilt_prescription(triple)
    ]
    unexpected_new = [
        triple for triple in new_only
        if not touches_rebuilt_prescription(triple)
    ]
    print("\n非处方范围差异检查")
    print("-" * 76)
    print(f"仅旧版存在且不涉及处方重建：{len(unexpected_old)}")
    print(f"仅新版存在且不涉及处方重建：{len(unexpected_new)}")
    if unexpected_old:
        errors.append(
            f"发现 {len(unexpected_old)} 条旧版差异三元组"
            "不涉及被重建的处方实例。"
        )
    if unexpected_new:
        errors.append(
            f"发现 {len(unexpected_new)} 条新版差异三元组"
            "不涉及被重建的处方实例。"
        )
    # 4.7 输出差异 CSV
    all_diff_rows = []

    for direction, triples in [
        ("仅旧版存在", old_only),
        ("仅新版存在", new_only),
    ]:
        for subject, predicate, obj in triples:
            scope = (
                "涉及处方重建"
                if touches_rebuilt_prescription(
                    (subject, predicate, obj)
                )
                else "处方范围之外，需检查"
            )

            all_diff_rows.append({
                "差异方向": direction,
                "差异范围": scope,
                "Subject": str(subject),
                "Predicate": str(predicate),
                "Object": str(obj),
                "PredicateLocalName": local_name(predicate),
            })
    with DIFF_CSV.open(
        "x",
        encoding="utf-8-sig",
        newline="",
    ) as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "差异方向",
                "差异范围",
                "Subject",
                "Predicate",
                "Object",
                "PredicateLocalName",
            ],
        )
        writer.writeheader()
        writer.writerows(all_diff_rows)
    print(f"\n三元组差异报告：{DIFF_CSV}")
    print(f"报告记录数：{len(all_diff_rows)}")
# 4.8 最终结论
    if errors:
        fail_with_errors(
            "OWL 新旧版本差异核验未全部通过",
            errors,
        )
    print("\n" + "=" * 76)
    print("OWL 新旧版本差异核验：全部通过")
    print("=" * 76)
    print("1. 旧 OWL 的类断言和关系与原始 JSON 一致。")
    print("2. 新 OWL 的类断言和关系与 V5 JSON 一致。")
    print("3. 两则关键医案的处方—药物关系核验通过。")
    print("4. 新旧版本的差异局限于处方重建相关三元组。")
    print("5. 原始 JSON、V5 JSON、原 OWL、新 OWL 均未修改。")
    print("\n下一步：审核差异 CSV，确认后再冻结新版 OWL。")
if __name__ == "__main__":
    main()
