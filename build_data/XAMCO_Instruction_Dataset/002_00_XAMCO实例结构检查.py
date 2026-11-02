"""
功能：
检查 XAMCO_complete.owl 中 ABox 实例资源结构。

目的：
1. 验证XAMCO本体实例是否完整
2. 统计各Class对应实例数量
3. 分析实例名称来源
4. 检查实例Annotation信息
5. 检查ObjectProperty关系数量
"""
import os
import json
from collections import defaultdict, Counter
from rdflib import (
    Graph,
    Namespace,
    RDF,
    RDFS,
    OWL
)
# 路径
OWL_FILE = r"H:\LAB\out-data\out(文档处理)\XAMCO_complete_v2.owl"
OUTPUT_DIR = r"H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\002_XAMCO本体增强数据集\002_00_XAMCO实例结构检查报告"
JSON_OUTPUT = os.path.join(OUTPUT_DIR, "002_00_XAMCO实例结构检查报告.json")
TXT_OUTPUT = os.path.join(OUTPUT_DIR, "002_00_XAMCO实例结构检查报告.txt")
os.makedirs(OUTPUT_DIR, exist_ok=True)
# Namespace
XAMCO = Namespace("http://www.semanticweb.org/24134/ontologies/2026/7/XAMCO#")
# 读取OWL
print("=" * 60)
print("读取 XAMCO_complete.owl")
print("=" * 60)
g = Graph()
g.parse(OWL_FILE, format="xml")
print("Triple数量:", len(g))

# 名称属性
NAME_PROPERTIES = [
    "entityName", "caseID", "caseTitle", "diseaseName", "symptomName",
    "tongueManifestationName", "pulseManifestationName", "syndromeName",
    "etiologyPathogenesisName", "therapeuticPrincipleName", "therapeuticMethodName",
    "prescriptionName", "herbName", "physicianName", "bookName"
]
# 获取URI名称
def short_name(uri):
    return str(uri).split("#")[-1]
# 获取实例名称
def get_instance_name(uri):
    """优先读取XAMCO DataProperty"""
    result = []
    for prop in NAME_PROPERTIES:
        values = list(g.objects(uri, XAMCO[prop]))
        for value in values:
            result.append(str(value))

    if result:
        return list(dict.fromkeys(result))

    labels = list(g.objects(uri, RDFS.label))
    if labels:
        return [str(x) for x in labels]

    return [short_name(uri)]

# 1. Class统计
print("\n提取Class")
classes = list(g.subjects(RDF.type, OWL.Class))
class_statistics = {}
for cls in classes:
    count = sum(1 for _ in g.subjects(RDF.type, cls))
    class_statistics[short_name(cls)] = count
print("Class数量:", len(classes))
# 2. ObjectProperty统计
object_properties = list(g.subjects(RDF.type, OWL.ObjectProperty))
object_property_statistics = {}
for prop in object_properties:
    count = sum(1 for _, _ in g.subject_objects(prop))
    object_property_statistics[short_name(prop)] = count
print("ObjectProperty数量:", len(object_properties))
# 3. DataProperty统计
data_properties = list(g.subjects(RDF.type, OWL.DatatypeProperty))
data_property_statistics = {}
for prop in data_properties:
    count = sum(1 for _, _ in g.subject_objects(prop))
    data_property_statistics[short_name(prop)] = count
print("DataProperty数量:", len(data_properties))
# 4. 实例统计
print("\n提取Individual实例")
instance_types = defaultdict(list)
for s, p, o in g.triples((None, RDF.type, None)):
    if o in [OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty, OWL.Ontology]:
        continue
    if str(o).startswith(str(XAMCO)):
        instance_types[s].append(short_name(o))
print("实例数量:", len(instance_types))
# 实例类型统计
instance_type_statistics = Counter()
for uri, types in instance_types.items():
    for t in types:
        instance_type_statistics[t] += 1
# 实例名称来源统计
name_source_statistics = Counter()
instance_examples = []
for uri, types in instance_types.items():
    names = []
    source = ""
    for prop in NAME_PROPERTIES:
        values = list(g.objects(uri, XAMCO[prop]))
        if values:
            source = prop
            names.extend([str(v) for v in values])
            break
    if not source:
        labels = list(g.objects(uri, RDFS.label))
        if labels:
            source = "rdfs:label"
            names.extend([str(v) for v in labels])
    if not source:
        source = "URI"
    name_source_statistics[source] += 1
    if len(instance_examples) < 20:
        instance_examples.append({
            "uri": str(uri),
            "type": types,
            "name": names
        })
# 5. 输出JSON报告
report = {
    "ontology": {
        "name": "XAMCO",
        "iri": str(XAMCO)
    },
    "tripleCount": len(g),
    "classCount": len(classes),
    "objectPropertyCount": len(object_properties),
    "dataPropertyCount": len(data_properties),
    "individualCount": len(instance_types),
    "classes": class_statistics,
    "objectProperties": object_property_statistics,
    "dataProperties": data_property_statistics,
    "individualTypeStatistics": dict(instance_type_statistics),
    "instanceNameSourceStatistics": dict(name_source_statistics),
    "instanceExamples": instance_examples
}
with open(JSON_OUTPUT, "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=4)
# TXT报告
with open(TXT_OUTPUT, "w", encoding="utf-8") as f:
    f.write("XAMCO本体实例结构检查报告\n")
    f.write("=" * 60 + "\n\n")
    f.write(f"Triple数量:{len(g)}\n")
    f.write(f"Class数量:{len(classes)}\n")
    f.write(f"ObjectProperty数量:{len(object_properties)}\n")
    f.write(f"DataProperty数量:{len(data_properties)}\n")
    f.write(f"Individual数量:{len(instance_types)}\n\n")
    f.write("实例类型统计:\n")
    for k, v in instance_type_statistics.items():
        f.write(f"{k}:{v}\n")
    f.write("\n实例名称来源统计:\n")
    for k, v in name_source_statistics.items():
        f.write(f"{k}:{v}\n")
print("=" * 60)
print("XAMCO实例结构检查完成")
print("=" * 60)
print("Individual:", len(instance_types))
print("输出目录:", OUTPUT_DIR)
'''
============================================================
读取 XAMCO_complete.owl
============================================================
Triple数量: 14711

提取Class
Class数量: 32
ObjectProperty数量: 13
DataProperty数量: 15

提取Individual实例
实例数量: 3295
============================================================
XAMCO实例结构检查完成
============================================================
Individual: 3295
输出目录: H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\002_XAMCO本体增强数据集\002_00_XAMCO实例结构检查报告
'''