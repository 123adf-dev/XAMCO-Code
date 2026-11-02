from rdflib import Graph, URIRef
from rdflib.namespace import RDF, OWL, RDFS

input_file = r"H:\XAMCO.rdf"
output_file = r"H:\XAMCO_clean.rdf"

g = Graph()
g.parse(input_file, format="xml")
new_g = Graph()

for s, p, o in g:
    # 清洗URI
    if isinstance(s, URIRef):
        s = URIRef(str(s).split("（")[0])
    if isinstance(o, URIRef):
        o = URIRef(str(o).split("（")[0])
    new_g.add((s, p, o))

# 保留namespace
for prefix, namespace in g.namespaces():
    new_g.bind(prefix, namespace)

new_g.serialize(destination=output_file, format="xml")
print("完成")
print(output_file)
print("完成")
print(output_file)