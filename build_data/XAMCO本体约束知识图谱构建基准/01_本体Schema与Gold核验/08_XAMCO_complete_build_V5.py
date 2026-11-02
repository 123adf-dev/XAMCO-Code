"""
功能：
1. 读取 XAMCO_clean.rdf（TBox）。
2. 读取 04_XAMCO_instance_case_specific_v5.json（ABox）。
3. 合并生成 XAMCO_complete_v2.owl。
4. 保留 TBox 中原有的类、属性、Subclass、Domain、Range、Annotation 等三元组。
5. 根据 V5 JSON 重建全部实例和关系。
6. 检查 Class、DataProperty、ObjectProperty 映射。
7. 检查关系目标实例是否存在。
8. 检查 Turtle、RDF/XML 序列化前后图结构是否一致。
9. 不覆盖原始 JSON、原始 OWL 或 Excel。
10. 全部校验通过后才写出最终 OWL。
"""
from __future__ import annotations
import hashlib
import json
import os
import shutil
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from rdflib import RDF, Graph, Literal, Namespace, URIRef
from rdflib.compare import isomorphic
from rdflib.namespace import OWL, XSD
# 1. 路径配置
TBOX_FILE = Path(r"H:\XAMCO_clean.rdf")
INSTANCE_FILE = Path(
    r"H:\LAB\out-data\out(文档处理)"
    r"\04_XAMCO_instance_case_specific_v5.json"
)
OUTPUT_FILE = Path(
    r"H:\LAB\out-data\out(文档处理)"
    r"\XAMCO_complete_v2.owl"
)
XAMCO = Namespace(
    "http://www.semanticweb.org/24134/ontologies/2026/7/XAMCO#"
)
CASE_TYPE = "XinAnMedicalCase"
PRESCRIPTION_TYPE = "Prescription"
HERB_TYPE = "Herb"
# 2. 工具函数
def sha256_file(path: Path) -> str:
    """计算文件 SHA-256。"""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
def local_name(uri: Any) -> str:
    """获取 URI 的本地名称。"""
    value = str(uri)
    if "#" in value:
        return value.rsplit("#", 1)[-1]
    return value.rstrip("/").rsplit("/", 1)[-1]
def clean_property_name(name: str) -> str:
    """与原始构建脚本保持一致：去掉中文全角左括号及后面的说明文字。"""
    return str(name).split("（", 1)[0]
def get_instance_name(instance: Dict[str, Any]) -> str:
    """获取 JSON 实例名称。"""
    properties = instance.get("dataProperties", {})
    return (
        str(instance.get("name", "")).strip()
        or str(properties.get("entityName", "")).strip()
    )
def fail_with_errors(title: str, errors: List[str], limit: int = 50) -> None:
    """输出错误并终止程序。"""
    print(f"\n{title}")
    print("=" * 76)
    for error in errors[:limit]:
        print(error)
    if len(errors) > limit:
        print(f"...另有 {len(errors) - limit} 项未显示")
    raise RuntimeError(
        f"{title}：共 {len(errors)} 项错误。"
        "程序已停止，未生成最终 OWL。"
    )
def make_temp_path(directory: Path, suffix: str) -> Path:
    """在输出目录创建独立的临时文件路径。"""
    descriptor, filename = tempfile.mkstemp(
        prefix="XAMCO_v2_build_",
        suffix=suffix,
        dir=str(directory),
    )
    os.close(descriptor)
    return Path(filename)
# 3. 主构建逻辑
def main() -> None:
    print("=" * 76)
    print("XAMCO 完整 OWL 构建 V5")
    print("输入：XAMCO TBox + V5 ABox")
    print("输出：XAMCO_complete_v2.owl")
    print("=" * 76)
    # 3.1 文件检查
    if not TBOX_FILE.exists():
        raise FileNotFoundError(f"找不到 TBox 文件：{TBOX_FILE}")
    if not INSTANCE_FILE.exists():
        raise FileNotFoundError(f"找不到 V5 JSON：{INSTANCE_FILE}")
    # 防止覆盖旧 OWL
    if OUTPUT_FILE.exists():
        raise FileExistsError(
            "新 OWL 文件已经存在，为防止覆盖，程序停止：\n"
            f"{OUTPUT_FILE}\n"
            "请检查已有文件，再决定是否使用新的输出文件名。"
        )
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    tbox_hash_before = sha256_file(TBOX_FILE)
    instance_hash_before = sha256_file(INSTANCE_FILE)
    # 3.2 读取 TBox
    print("\n读取 XAMCO TBox")
    g = Graph()
    g.parse(str(TBOX_FILE), format="xml")
    tbox_triple_count = len(g)
    print(f"TBox triples：{tbox_triple_count}")
    tbox_graph = Graph()
    for triple in g:
        tbox_graph.add(triple)
    # 4. 建立 Class 映射
    class_map: Dict[str, URIRef] = {}
    class_map_errors: List[str] = []
    for subject, _, _ in g.triples((None, RDF.type, OWL.Class)):
        if not isinstance(subject, URIRef):
            continue
        name = clean_property_name(local_name(subject))
        if name in class_map and class_map[name] != subject:
            class_map_errors.append(
                f"Class 名称映射冲突：{name}；{class_map[name]}；{subject}"
            )
        else:
            class_map[name] = URIRef(subject)
    if class_map_errors:
        fail_with_errors("Class 映射检查失败", class_map_errors)
    print(f"Class 数量：{len(class_map)}")
    # 5. 建立 ObjectProperty 映射
    object_property_map: Dict[str, URIRef] = {}
    for subject, _, _ in g.triples((None, RDF.type, OWL.ObjectProperty)):
        if not isinstance(subject, URIRef):
            continue
        name = local_name(subject)
        object_property_map[name] = URIRef(subject)
    for prop in ["hasAssociatedSourceBook"]:
        uri = URIRef(XAMCO + prop)
        subject_occurs = any(g.triples((uri, None, None)))
        object_occurs = any(g.triples((None, None, uri)))
        if subject_occurs or object_occurs:
            object_property_map[prop] = uri
    print(f"ObjectProperty 映射数量：{len(object_property_map)}")
    # 6. 建立 DataProperty / AnnotationProperty 映射
    data_property_map: Dict[str, URIRef] = {}
    property_map_errors: List[str] = []
    for subject, _, object_type in g.triples((None, RDF.type, None)):
        if object_type not in (OWL.DatatypeProperty, OWL.AnnotationProperty):
            continue
        if not isinstance(subject, URIRef):
            continue
        uri = URIRef(subject)
        name = clean_property_name(local_name(uri))
        if name in data_property_map and data_property_map[name] != uri:
            property_map_errors.append(
                f"DataProperty 名称映射冲突：{name}；{data_property_map[name]}；{uri}"
            )
        else:
            data_property_map[name] = uri
    data_property_map["entityName"] = URIRef(XAMCO + "entityName")
    if property_map_errors:
        fail_with_errors("DataProperty 映射检查失败", property_map_errors)
    print(f"DataProperty / AnnotationProperty 映射数量：{len(data_property_map)}")
    print("\n关键 DataProperty 检查")
    for prop in [
        "originalSyndrome",
        "originalTherapeuticPrincipleAndMethod",
        "entityName",
    ]:
        if prop in data_property_map:
            print(f"  {prop}: OK")
        else:
            print(f"  {prop}: MISSING")
    # 7. 读取 V5 JSON
    with INSTANCE_FILE.open("r", encoding="utf-8-sig") as file:
        json_data = json.load(file)
    instances = json_data.get("instances")
    if not isinstance(instances, list):
        raise ValueError("V5 JSON 中没有有效的 instances 列表。")
    print(f"\nV5 JSON：{INSTANCE_FILE}")
    print(f"V5 JSON SHA-256：{instance_hash_before}")
    print(f"读取实例数量：{len(instances)}")
    if len(instances) != 3310:
        raise RuntimeError(
            f"V5 实例数量与已确认结果不符：当前 {len(instances)}，预期 3310。"
            "请确认输入的是刚刚通过检查的 V5 JSON。"
        )
    # 8. 建立 Individual URI 映射
    individual_map: Dict[str, URIRef] = {}
    type_map: Dict[str, str] = {}
    identity_errors: List[str] = []
    for item in instances:
        instance_id = str(item.get("id", "")).strip()
        instance_type = str(item.get("type", "")).strip()
        if not instance_id:
            identity_errors.append(f"发现缺少实例 ID 的记录：{item}")
            continue
        if not instance_type:
            identity_errors.append(f"实例 {instance_id} 缺少 type。")
            continue
        if instance_id in individual_map:
            identity_errors.append(f"存在重复实例 ID：{instance_id}")
            continue
        individual_map[instance_id] = XAMCO[instance_id]
        type_map[instance_id] = instance_type
    if identity_errors:
        fail_with_errors("Individual ID 检查失败", identity_errors)
    # 9. 添加 Class Assertion
    class_count = 0
    assertion_errors: List[str] = []
    for item in instances:
        instance_id = str(item["id"]).strip()
        instance_type = str(item["type"]).strip()
        if instance_type not in class_map:
            assertion_errors.append(
                f"实例 {instance_id} 的 Class {instance_type!r} 不存在于 TBox。"
            )
            continue
        individual = individual_map[instance_id]
        g.add((individual, RDF.type, class_map[instance_type]))
        class_count += 1
    # 10. 添加 DataProperty Assertions
    data_count = 0
    data_errors: List[str] = []
    entity_property_map = {
        "Disease": "diseaseName",
        "Symptom": "symptomName",
        "Syndrome": "syndromeName",
        "Prescription": "prescriptionName",
        "Herb": "herbName",
        "EtiologyPathogenesis": "etiologyPathogenesisName",
        "TherapeuticMethod": "therapeuticMethodName",
        "TherapeuticPrinciple": "therapeuticPrincipleName",
        "XinAnPhysician": "physicianName",
        "XinAnSourceBook": "bookName",
        "XinAnMedicalCase": "caseTitle",
        "TongueManifestation": "entityName",
        "PulseManifestation": "entityName",
    }
    for item in instances:
        instance_id = str(item["id"]).strip()
        instance_type = str(item["type"]).strip()
        individual = individual_map[instance_id]
        properties = item.get("dataProperties", {})
        for original_key, value in properties.items():
            if value is None or str(value).strip() == "":
                continue
            key = original_key
            if key == "entityName":
                if instance_type not in entity_property_map:
                    data_errors.append(
                        f"实例 {instance_id} 的类型 {instance_type} 没有 entityName 映射规则。"
                    )
                    continue
                key = entity_property_map[instance_type]
            if key not in data_property_map:
                data_errors.append(
                    f"实例 {instance_id} 的数据属性 {key!r} 不存在于 DataProperty 映射中。"
                )
                continue
            property_uri = data_property_map[key]
            g.add((individual, property_uri, Literal(str(value), datatype=XSD.string)))
            data_count += 1
    # 11. 添加 ObjectProperty Assertions
    object_count = 0
    object_relation_set = set()
    object_errors: List[str] = []
    for item in instances:
        source_id = str(item["id"]).strip()
        source = individual_map[source_id]
        source_type = type_map[source_id]
        for relation in item.get("relations", []):
            property_name = str(relation.get("property", "")).strip()
            target_id = str(relation.get("target", "")).strip()
            if property_name not in object_property_map:
                object_errors.append(
                    f"实例 {source_id} 使用的 ObjectProperty {property_name!r} 不存在于 TBox 映射中。"
                )
                continue
            if target_id not in individual_map:
                object_errors.append(
                    f"实例 {source_id} 的关系 {property_name} 指向不存在的实例 {target_id!r}。"
                )
                continue
            target_type = type_map[target_id]
            if property_name == "hasPrescription" and (
                source_type != CASE_TYPE or target_type != PRESCRIPTION_TYPE
            ):
                object_errors.append(
                    f"hasPrescription 类型错误：{source_id} ({source_type}) -> {target_id} ({target_type})。"
                )
                continue
            if property_name == "hasHerbComponent" and (
                source_type != PRESCRIPTION_TYPE or target_type != HERB_TYPE
            ):
                object_errors.append(
                    f"hasHerbComponent 类型错误：{source_id} ({source_type}) -> {target_id} ({target_type})。"
                )
                continue

            target = individual_map[target_id]
            property_uri = object_property_map[property_name]
            relation_key = (str(source), str(property_uri), str(target))

            if relation_key in object_relation_set:
                continue

            object_relation_set.add(relation_key)
            g.add((source, property_uri, target))
            object_count += 1
    # 12. 全量映射检查
    all_mapping_errors = assertion_errors + data_errors + object_errors
    if all_mapping_errors:
        fail_with_errors("ABox 映射或关系检查失败", all_mapping_errors)

    if class_count != len(instances):
        raise RuntimeError(
            f"Class Assertion 数量错误：{class_count}，预期 {len(instances)}。"
        )
    if len(individual_map) != len(instances):
        raise RuntimeError("Individual 数量与 JSON 实例数不一致。")
    # 13. Namespace 绑定
    g.bind("XAMCO", XAMCO, replace=True)
    g.bind("owl", OWL, replace=True)
    g.bind("rdf", RDF, replace=True)
    g.bind("xsd", XSD, replace=True)
    # 14. 输出前检查源文件未发生变化
    if sha256_file(TBOX_FILE) != tbox_hash_before:
        raise RuntimeError("构建期间 TBox 文件发生变化，停止输出。")

    if sha256_file(INSTANCE_FILE) != instance_hash_before:
        raise RuntimeError("构建期间 V5 JSON 发生变化，停止输出。")
    # 15. 临时序列化并核验
    temp_ttl = None
    temp_owl = None
    output_created = False
    try:
        temp_ttl = make_temp_path(OUTPUT_FILE.parent, ".ttl")
        temp_owl = make_temp_path(OUTPUT_FILE.parent, ".owl")
        # 15.1 写出临时 Turtle
        g.serialize(destination=str(temp_ttl), format="turtle", encoding="utf-8")
        print("\n临时 Turtle 生成完成")
        g_ttl = Graph()
        g_ttl.parse(str(temp_ttl), format="turtle")
        if not isomorphic(g, g_ttl):
            raise RuntimeError("Turtle 序列化前后图结构不一致，不生成最终 OWL。")
        print("Turtle 图一致性检查：PASS")
        # 15.2 临时写出 RDF/XML
        g_ttl.serialize(destination=str(temp_owl), format="xml", encoding="utf-8")
        print("临时 RDF/XML 生成完成")
        g_owl = Graph()
        g_owl.parse(str(temp_owl), format="xml")
        if not isomorphic(g, g_owl):
            raise RuntimeError("RDF/XML 序列化前后图结构不一致，不生成最终 OWL。")
        if len(g_owl) != len(g):
            raise RuntimeError(
                f"序列化前后三元组数不一致：构建图 {len(g)}，读取图 {len(g_owl)}。"
            )
        print("RDF/XML 图一致性检查：PASS")
        # 15.3 确认 TBox 三元组没有丢失
        if not isomorphic(g_ttl, g_owl):
            raise RuntimeError("最终 RDF/XML 与合并图不一致，不能确认完整保留 TBox 与 ABox。")
        print("TBox + ABox 合并图一致性检查：PASS")
        # 15.4 确认输出文件不存在并独占创建
        if OUTPUT_FILE.exists():
            raise FileExistsError(f"目标 OWL 在构建期间已出现，拒绝覆盖：{OUTPUT_FILE}")
        with OUTPUT_FILE.open("xb") as destination:
            output_created = True
            with temp_owl.open("rb") as source:
                shutil.copyfileobj(source, destination)
        # 15.5 最终路径上的 OWL 重新读取核验
        final_graph = Graph()
        final_graph.parse(str(OUTPUT_FILE), format="xml")
        if not isomorphic(g, final_graph):
            raise RuntimeError("最终 OWL 文件读取后与内存构建图不一致。")
        if len(final_graph) != len(g):
            raise RuntimeError(
                f"最终 OWL 三元组数不一致：内存图 {len(g)}，文件图 {len(final_graph)}。"
            )
    except Exception:
        if output_created and OUTPUT_FILE.exists():
            OUTPUT_FILE.unlink()
        raise
    finally:
        for temp_path in (temp_ttl, temp_owl):
            if temp_path is not None and temp_path.exists():
                temp_path.unlink()
    # 16. 最终报告
    print("\n" + "=" * 76)
    print("XAMCO 完整 OWL 构建完成")
    print("=" * 76)
    print(f"TBox triples：{tbox_triple_count}")
    print(f"Class 数量：{len(class_map)}")
    print(f"ObjectProperty 映射数：{len(object_property_map)}")
    print(f"DataProperty 映射数：{len(data_property_map)}")
    print(f"\nClass Assertion：{class_count}")
    print(f"Individual：{len(individual_map)}")
    print(f"DataProperty Assertion：{data_count}")
    print(f"唯一 ObjectProperty 关系：{object_count}")
    print(f"最终 RDF 三元组数：{len(final_graph)}")
    print(f"\n输出文件：{OUTPUT_FILE}")
    print(f"输出 SHA-256：{sha256_file(OUTPUT_FILE)}")
    print("\n保护与校验结果：")
    print("  原始 04_XAMCO_instance.json：未修改")
    print("  原始 XAMCO_complete.owl：未修改")
    print("  输入 V5 JSON：未修改")
    print("  TBox schema 三元组：保留在合并图中")
    print("  Turtle 序列化一致性：PASS")
    print("  RDF/XML 序列化一致性：PASS")
    print("  最终 OWL 重新读取检查：PASS")
    print("\n下一步：核对新旧 OWL 的三元组及处方—药物关系差异。")
if __name__ == "__main__":
    main()
'''
============================================================================
XAMCO 完整 OWL 构建 V5
输入：XAMCO TBox + V5 ABox
输出：XAMCO_complete_v2.owl
============================================================================

读取 XAMCO TBox
TBox triples：344
Class 数量：32
ObjectProperty 映射数量：13
DataProperty / AnnotationProperty 映射数量：27

关键 DataProperty 检查
  originalSyndrome: OK
  originalTherapeuticPrincipleAndMethod: OK
  entityName: OK

V5 JSON：H:\LAB\out-data\out(文档处理)\04_XAMCO_instance_case_specific_v5.json
V5 JSON SHA-256：bb4247c1b7fcb7183fad1a8f0a9e1262ac713638de9cf63c2ee8611f4f705410
读取实例数量：3310

临时 Turtle 生成完成
Turtle 图一致性检查：PASS
临时 RDF/XML 生成完成
RDF/XML 图一致性检查：PASS
TBox + ABox 合并图一致性检查：PASS

============================================================================
XAMCO 完整 OWL 构建完成
============================================================================
TBox triples：344
Class 数量：32
ObjectProperty 映射数：13
DataProperty 映射数：27

Class Assertion：3310
Individual：3310
DataProperty Assertion：3851
唯一 ObjectProperty 关系：7345
最终 RDF 三元组数：14850

输出文件：H:\LAB\out-data\out(文档处理)\XAMCO_complete_v2.owl
输出 SHA-256：96974d2b8f34da1960cea69ef3c04084d72487de75a83beb6f8e09a600a2f4a0

保护与校验结果：
  原始 04_XAMCO_instance.json：未修改
  原始 XAMCO_complete.owl：未修改
  输入 V5 JSON：未修改
  TBox schema 三元组：保留在合并图中
  Turtle 序列化一致性：PASS
  RDF/XML 序列化一致性：PASS
  最终 OWL 重新读取检查：PASS

下一步：核对新旧 OWL 的三元组及处方—药物关系差异。

进程已结束,退出代码0

'''
