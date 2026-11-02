"""
08_XAMCO_complete_build.py
功能：
XAMCO.rdf(TBox)
+
04_XAMCO_instance.json(ABox)
合并生成：
XAMCO_complete.owl
保持：
Class
ObjectProperty
DataProperty
Subclass
Domain
Range
Annotation
全部保留
"""
import json

from rdflib import (
    Graph,
    Namespace,
    URIRef,
    Literal,
    RDF
)

from rdflib.namespace import (
    OWL,
    XSD
)
# 文件路径
TBOX_FILE = r"H:\XAMCO_clean.rdf"
INSTANCE_FILE = (
    r"H:\LAB\out-data\out(文档处理)\04_XAMCO_instance.json"
)
OUTPUT_FILE = (
    r"H:\LAB\out-data\out(文档处理)\XAMCO_complete.owl"
)
# XAMCO namespace

XAMCO = Namespace(
    "http://www.semanticweb.org/24134/ontologies/2026/7/XAMCO#"
)
# 读取原始TBox
print("==============================")
print("读取XAMCO TBox")
print("==============================")
g = Graph()
g.parse(
    TBOX_FILE,
    format="xml"
)
print(
    "TBox triples:",
    len(g)
)
# Class映射
class_map = {}
for s,p,o in g.triples(
    (
        None,
        RDF.type,
        OWL.Class
    )
):
    uri = URIRef(s)
    name = str(uri).split("#")[-1]
    # 去掉中文说明
    clean_name = name.split("（")[0]
    class_map[clean_name] = uri
print(
    "Class数量:",
    len(class_map)
)
# ObjectProperty映射

object_property_map = {}


for s,p,o in g.triples(
    (
        None,
        RDF.type,
        None
    )
):

    uri = URIRef(s)

    name = str(uri).split("#")[-1]


    if o == OWL.ObjectProperty:

        object_property_map[name] = uri
# 补充可能被Protégé标记异常的ObjectProperty
# =====================================================
for prop in [
    "hasAssociatedSourceBook"
]:

    uri = URIRef(
        XAMCO + prop
    )


    if (
        (uri, None, None) in g
        or
        (None, None, uri) in g
    ):

        object_property_map[prop] = uri
print(
    "ObjectProperty数量:",
    len(object_property_map)
)
# DataProperty + AnnotationProperty 映射
# =====================================================

data_property_map = {}


for s,p,o in g.triples(
    (
        None,
        RDF.type,
        None
    )
):

    if o in [
        OWL.DatatypeProperty,
        OWL.AnnotationProperty
    ]:

        uri = URIRef(s)

        name = str(uri).split("#")[-1]

        clean_name = name.split("（")[0]

        data_property_map[clean_name] = uri



# =====================================================
# entityName补充
# Tongue/Pulse统一名称属性
# =====================================================

entity_name_property = URIRef(
    XAMCO + "entityName"
)


data_property_map["entityName"] = entity_name_property



print(
    "DataProperty数量:",
    len(data_property_map)
)

print("==============================")
print("关键DataProperty检查")
print("==============================")


for p in [
    "originalSyndrome",
    "originalTherapeuticPrincipleAndMethod",
    "entityName"
]:

    if p in data_property_map:

        print(
            p,
            "OK"
        )

    else:

        print(
            p,
            "MISSING"
        )

# =====================================================
# 读取JSON
# =====================================================

with open(
        INSTANCE_FILE,
        "r",
        encoding="utf-8"
) as f:

    json_data = json.load(f)



instances = json_data["instances"]




print(
    "读取实例数量:",
    len(instances)
)
# =====================================================
# Individual URI

individual_map = {}


for item in instances:

    individual_map[item["id"]] = XAMCO[
        item["id"]
    ]
# 添加Class Assertion

class_count = 0



for item in instances:


    ind = individual_map[
        item["id"]
    ]


    cname = item["type"]


    if cname not in class_map:

        print(
            "Class不存在:",
            cname
        )

        continue



    g.add(
        (
            ind,
            RDF.type,
            class_map[cname]
        )
    )


    class_count += 1
# 添加DataProperty
# entityName自动映射
# =====================================================

data_count = 0


# entityName对应关系

entity_property_map = {

    "Disease":
    "diseaseName",

    "Symptom":
    "symptomName",

    "Syndrome":
    "syndromeName",

    "Prescription":
    "prescriptionName",

    "Herb":
    "herbName",

    "EtiologyPathogenesis":
    "etiologyPathogenesisName",

    "TherapeuticMethod":
    "therapeuticMethodName",

    "TherapeuticPrinciple":
    "therapeuticPrincipleName",

    "XinAnPhysician":
    "physicianName",

    "XinAnSourceBook":
    "bookName",

    "XinAnMedicalCase":
    "caseTitle",
    # ==========================
    # 新增
    # 临床表现实体统一名称属性
    # ==========================

    "TongueManifestation":
    "entityName",

    "PulseManifestation":
    "entityName"

}
for item in instances:


    ind = individual_map[
        item["id"]
    ]


    instance_type = item["type"]


    properties = item.get(
        "dataProperties",
        {}
    )


    for key,value in properties.items():


        if value is None:
            continue


        if str(value).strip()=="":
            continue



        # ==============================
        # 关键修复
        # entityName转换
        if key == "entityName":


            if instance_type in entity_property_map:


                key = entity_property_map[
                    instance_type
                ]

            else:

                continue
        # ==============================
        # 查找TBox DataProperty
        if key not in data_property_map:


            print(
                "DataProperty不存在:",
                key
            )

            continue
        g.add(
            (
                ind,

                data_property_map[key],

                Literal(

                    str(value),

                    datatype=XSD.string

                )

            )

        )
        data_count += 1
# 添加ObjectProperty
# 仅写入ABox已有关系
# 防止重复关系

object_count = 0


object_relation_set = set()



for item in instances:


    source = individual_map[
        item["id"]
    ]


    for rel in item.get(
        "relations",
        []
    ):


        pname = rel["property"]


        if pname not in object_property_map:


            print(
                "ObjectProperty不存在:",
                pname
            )

            continue
        target_id = rel["target"]


        if target_id not in individual_map:

            continue
        target = individual_map[target_id]
        # ---------------------------------
        # 去重
        # ---------------------------------
        relation_key = (

            str(source),

            pname,

            str(target)

        )


        if relation_key in object_relation_set:

            continue



        object_relation_set.add(
            relation_key
        )
        g.add(

            (

                source,

                object_property_map[pname],

                target

            )

        )
        object_count += 1
# Namespace绑定

g.namespace_manager.reset()


g.bind(
    "XAMCO",
    XAMCO,
    replace=True
)


g.bind(
    "owl",
    OWL,
    replace=True
)


g.bind(
    "rdf",
    RDF,
    replace=True
)


g.bind(
    "xsd",
    XSD,
    replace=True
)
# 关键：
# 防止中文URI导致RDF/XML QName错误
# 保存

temp_file = OUTPUT_FILE.replace(
    ".owl",
    ".ttl"
)
# 先保存 Turtle
g.serialize(
    destination=temp_file,
    format="turtle",
    encoding="utf-8"
)
print("临时TTL生成完成")
# 重新读取
g2 = Graph()

g2.parse(
    temp_file,
    format="turtle"
)
# 再输出OWL RDF/XML
g2.serialize(
    destination=OUTPUT_FILE,
    format="xml",
    encoding="utf-8"
)
print("OWL输出完成")
# 输出
print("==============================")
print("XAMCO完整OWL生成完成")
print("==============================")


print(
    "Class Assertion:",
    class_count
)


print(
    "Individual:",
    len(individual_map)
)


print(
    "DataProperty:",
    data_count
)


print(
    "ObjectProperty:",
    object_count
)


print(
    "Triple:",
    len(g)
)
print(
    "唯一ObjectProperty关系:",
    len(object_relation_set)
)

print(
    "输出:",
    OUTPUT_FILE
)

#输出
'''
==============================
读取XAMCO TBox
==============================
TBox triples: 338
Class数量: 32
ObjectProperty数量: 12
DataProperty数量: 27
==============================
关键DataProperty检查
==============================
originalSyndrome OK
originalTherapeuticPrincipleAndMethod OK
entityName OK
读取实例数量: 2937
临时TTL生成完成
OWL输出完成
==============================
XAMCO完整OWL生成完成
==============================
Class Assertion: 2937
Individual: 2937
DataProperty: 3478
ObjectProperty: 6848
Triple: 13497
输出: H:\LAB\out-data\out(文档处理)\XAMCO_complete.owl

进程已结束,退出代码0


==============================
读取XAMCO TBox
==============================
TBox triples: 344
Class数量: 32
ObjectProperty数量: 13
DataProperty数量: 27
==============================
关键DataProperty检查
==============================
originalSyndrome OK
originalTherapeuticPrincipleAndMethod OK
entityName OK
读取实例数量: 3295
临时TTL生成完成
OWL输出完成
==============================
XAMCO完整OWL生成完成
==============================
Class Assertion: 3295
Individual: 3295
DataProperty: 3836
ObjectProperty: 7236
Triple: 14711
唯一ObjectProperty关系: 7236
输出: H:\LAB\out-data\out(文档处理)\XAMCO_complete.owl

进程已结束,退出代码0


'''