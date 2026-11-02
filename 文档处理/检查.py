"""
统计：
1. Class实例数量
2. ObjectProperty关系数量
3. DataProperty数量
输入：
XAMCO_complete_v2.owl
输出：
XAMCO_statistics_v2.xlsx
"""
from rdflib import Graph, RDF, URIRef
from rdflib.namespace import OWL
import pandas as pd
# 文件路径
OWL_FILE = r"H:\LAB\out-data\out(文档处理)\XAMCO_complete_v2.owl"
OUTPUT_FILE = r"H:\LAB\out-data\out(文档处理)\XAMCO_statistics_v2.xlsx"
XAMCO = "http://www.semanticweb.org/24134/ontologies/2026/7/XAMCO#"
# 读取OWL
print("="*60)
print("读取XAMCO_complete_v2.owl")
print("="*60)

g = Graph()
g.parse(OWL_FILE, format="xml")
print("Triple数量:", len(g))
# 1. Class实例统计
class_counter = {}
for s, p, o in g.triples((None, RDF.type, None)):
    obj = str(o)
    if obj.startswith(XAMCO):
        class_name = obj.split("#")[-1]
        if class_name not in ["Ontology"]:
            class_counter[class_name] = class_counter.get(class_name, 0) + 1

class_df = pd.DataFrame([{"Class": k, "InstanceCount": v} for k, v in class_counter.items()])
class_df = class_df.sort_values(by="InstanceCount", ascending=False)
# 2. ObjectProperty统计
object_counter = {}
for s, p, o in g:
    if isinstance(s, URIRef) and isinstance(o, URIRef) and str(p).startswith(XAMCO) and p != RDF.type:
        prop = str(p).split("#")[-1]
        object_counter[prop] = object_counter.get(prop, 0) + 1

object_df = pd.DataFrame([{"ObjectProperty": k, "RelationCount": v} for k, v in object_counter.items()])
object_df = object_df.sort_values(by="RelationCount", ascending=False)
# 3. DataProperty统计
data_counter = {}

for s, p, o in g:
    if isinstance(o, str) and str(p).startswith(XAMCO):
        prop = str(p).split("#")[-1]
        data_counter[prop] = data_counter.get(prop, 0) + 1

data_df = pd.DataFrame([{"DataProperty": k, "Count": v} for k, v in data_counter.items()])
data_df = data_df.sort_values(by="Count", ascending=False)
# 输出Excel
with pd.ExcelWriter(OUTPUT_FILE, engine="openpyxl") as writer:
    class_df.to_excel(writer, sheet_name="Class统计", index=False)
    object_df.to_excel(writer, sheet_name="ObjectProperty统计", index=False)
    data_df.to_excel(writer, sheet_name="DataProperty统计", index=False)

print("="*60)
print("统计完成")
print("="*60)
print("\nClass数量:")
print(class_df)
print("\nObjectProperty数量:")
print(object_df)
print("\nDataProperty数量:")
print(data_df)
print("\n输出:")
print(OUTPUT_FILE)
'''
============================================================
读取XAMCO_complete_v2.owl
============================================================
Triple数量: 14850
============================================================
统计完成
============================================================

Class数量:
                   Class  InstanceCount
2                   Herb            870
4                Symptom            711
3   EtiologyPathogenesis            570
0           Prescription            358
1       XinAnMedicalCase            312
8      TherapeuticMethod            152
5               Syndrome            150
9     PulseManifestation             97
10   TongueManifestation             26
6        XinAnSourceBook             20
11        XinAnPhysician             18
12  TherapeuticPrinciple             15
7                Disease             11

ObjectProperty数量:
             ObjectProperty  RelationCount
1          hasHerbComponent           3248
0                hasSymptom            951
5   hasEtiologyPathogenesis            692
6               hasSyndrome            364
11          hasPrescription            358
7      hasTherapeuticMethod            349
9             hasSourceBook            312
2              hasPhysician            312
4                hasDisease            312
3   hasTherapeuticPrinciple            254
8     hasPulseManifestation            125
10   hasTongueManifestation             48
12  hasAssociatedSourceBook             20

DataProperty数量:
                             DataProperty  Count
7                        hasHerbComponent   3248
6                              hasSymptom    951
3                                herbName    870
2                             symptomName    711
12                hasEtiologyPathogenesis    692
14               etiologyPathogenesisName    570
13                            hasSyndrome    364
0                        prescriptionName    358
21                        hasPrescription    358
15                   hasTherapeuticMethod    349
1                                  caseID    312
11                             hasDisease    312
8                            hasPhysician    312
18                          hasSourceBook    312
9                               caseTitle    312
10                hasTherapeuticPrinciple    254
5   originalTherapeuticPrincipleAndMethod    166
22                  therapeuticMethodName    152
4                            syndromeName    150
17                  hasPulseManifestation    125
23                             entityName    123
16                       originalSyndrome     63
19                 hasTongueManifestation     48
26                hasAssociatedSourceBook     20
25                               bookName     20
27                          physicianName     18
24               therapeuticPrincipleName     15
20                            diseaseName     11
28                        hasAbbreviation      5

输出:
H:\LAB\out-data\out(文档处理)\XAMCO_statistics_v2.xlsx
'''