"""
文件名称：
07_XAMCO_instance_JSON_to_OWL.py
功能：
将04_XAMCO_instance.json转换为XAMCO ABox实例OWL文件。
说明：
只生成实例(ABox)。
Class、ObjectProperty、DataProperty
全部使用XAMCO TBox已有IRI。
"""
import json
from rdflib import (
    Graph,
    Namespace,
    Literal,
    URIRef,
    RDF
)
from rdflib.namespace import (
    XSD,
    OWL
)
# 文件路径
input_file = r"H:\LAB\out-data\out(文档处理)\04_XAMCO_instance.json"
output_file = r"H:\LAB\out-data\out(文档处理)\07_XAMCO_instance.owl"
# XAMCO TBox
XAMCO_IRI = "http://www.semanticweb.org/24134/ontologies/2026/7/XAMCO"
XAMCO = Namespace(XAMCO_IRI + "#")
# Class 映射
class_names = [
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
]
class_map = {}
for name in class_names:
    class_map[name] = URIRef(XAMCO_IRI + "#" + name)
# ObjectProperty 映射
object_property_names = [
    "hasDisease",
    "hasEtiologyPathogenesis",
    "hasHerbComponent",
    "hasPhysician",
    "hasPrescription",
    "hasPulseManifestation",
    "hasSourceBook",
    "hasAssociatedSourceBook",
    "hasSymptom",
    "hasSyndrome",
    "hasTherapeuticMethod",
    "hasTherapeuticPrinciple",
    "hasTongueManifestation"
]
object_property_map = {}
for name in object_property_names:
    object_property_map[name] = URIRef(XAMCO_IRI + "#" + name)
# DataProperty 映射
data_property_names = [
    "bookName",
    "caseID",
    "caseTitle",
    "diseaseName",
    "etiologyPathogenesisName",
    "herbName",
    "originalSyndrome",
    "originalText",
    "originalTherapeuticPrincipleAndMethod",
    "physicianName",
    "prescriptionName",
    "symptomName",
    "syndromeName",
    "therapeuticMethodName",
    "therapeuticPrincipleName",
    "entityName"
]
data_property_map = {}
for name in data_property_names:
    data_property_map[name] = URIRef(XAMCO_IRI + "#" + name)
print("Class数量:", len(class_map))
print("ObjectProperty数量:", len(object_property_map))
print("DataProperty数量:", len(data_property_map))
# ABox Ontology
INSTANCE_IRI = URIRef("http://www.semanticweb.org/24134/ontologies/2026/7/XAMCO-instance")
# 创建Graph
g = Graph()
g.bind("XAMCO", XAMCO)
# Ontology声明
g.add((INSTANCE_IRI, RDF.type, OWL.Ontology))
# Import XAMCO TBox
g.add((INSTANCE_IRI, OWL.imports, URIRef(XAMCO_IRI)))
# 读取JSON
with open(input_file, "r", encoding="utf-8") as f:
    data = json.load(f)

instances = data["instances"]
print("读取实例数量:", len(instances))
# Individual IRI
instance_uri = {}
for item in instances:
    instance_uri[item["id"]] = URIRef(XAMCO_IRI + "#" + item["id"])
# 1 Class Assertion
for item in instances:
    individual = instance_uri[item["id"]]
    class_uri = class_map.get(item["type"])

    if class_uri is None:
        print("未知Class:", item["type"])
        continue

    g.add((individual, RDF.type, class_uri))
# 2 DataProperty Assertion
data_property_count = 0
for item in instances:
    individual = instance_uri[item["id"]]

    for key, value in item.get("dataProperties", {}).items():
        if value is None:
            continue
        if str(value).strip() == "":
            continue

        property_uri = data_property_map.get(key)

        if property_uri is None:
            print("未知DataProperty:", key)
            continue

        g.add((individual, property_uri, Literal(str(value), datatype=XSD.string)))
        data_property_count += 1
# 3 ObjectProperty Assertion

object_property_count = 0

for item in instances:
    source = instance_uri[item["id"]]

    for rel in item.get("relations", []):
        property_uri = object_property_map.get(rel["property"])

        if property_uri is None:
            print("未知ObjectProperty:", rel["property"])
            continue

        target_id = rel["target"]

        if target_id not in instance_uri:
            print("目标不存在:", target_id)
            continue

        target = instance_uri[target_id]
        g.add((source, property_uri, target))
        object_property_count += 1
# 保存
g.serialize(destination=output_file, format="xml")
# 输出
print("==============================")
print("XAMCO ABox OWL生成完成")
print("==============================")
print("Individual数量:", len(instance_uri))
print("DataProperty数量:", data_property_count)
print("ObjectProperty数量:", object_property_count)
print("输出:", output_file)
'''
Class数量: 13
ObjectProperty数量: 13
DataProperty数量: 16
读取实例数量: 3295
==============================
XAMCO ABox OWL生成完成
==============================
Individual数量: 3295
DataProperty数量: 3836
ObjectProperty数量: 7340
输出: H:\LAB\out-data\out(文档处理)\07_XAMCO_instance.owl
'''