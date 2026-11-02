"""
003_XAMCO_OSKGC_Benchmark_V4_auto_gold.py
用途：基于固定版本 XAMCO V2 OWL、V5 ABox 与 312 则结构化医案，自动构建有来源追踪的参考 Gold；逐条人工审核不是构建前置条件。
任务范式（借鉴 OSKGC，不照搬其数据规模与通用领域设置）：
    医案原文 + XAMCO 本体 Schema  ->  实体节点 + 关系三元组 + 对应类型级 Schema
关键原则：
1. 唯一新版本体输入：XAMCO_complete_v2.owl。
2. 实例标签来自 V5 JSON；原文和结构化字段来自 Excel 001。
3. 以医案为分组单位生成样本；一则医案及其关联处方、药物不会跨数据集泄漏。
4. Schema 由 OWL 实际声明读取；不臆造不存在的 domain/range/定义。
5. 图谱自动参考标签来自 V5 ABox：医案的一跳关系 + 处方 hasHerbComponent 二跳关系。
6. hasAssociatedSourceBook 是医家相关书目关系，不作为医案出处，不错误加入医案子图。
7. 每条自动参考三元组生成一条文本/结构化字段对齐审计记录。词面命中不等于语义支持，自动分层标记，不要求逐条人工审查。
8. 标签来自结构化图谱事实，自动分层记录原文/字段的词面证据；不宣称经过人工语义验证。
9. 输出到全新目录，不覆盖历史 003、原 JSON 或原 OWL。
10. 按医案级 70/10/20 固定种子划分，只是基准数据资源划分；实体可跨医案重复，不能宣称 entity-disjoint。
依赖：pip install rdflib pandas openpyxl
"""
from __future__ import annotations

import csv
import hashlib
import json
import random
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

import pandas as pd
from rdflib import BNode, Graph, Literal, URIRef
from rdflib.namespace import OWL, RDF, RDFS, SKOS, DC, DCTERMS
# 1. 固定输入与独立输出路径
OWL_PATH = Path(r"H:\LAB\out-data\out(文档处理)\XAMCO_complete_v2.owl")
ABOX_JSON_PATH = Path(r"H:\LAB\out-data\out(文档处理)\04_XAMCO_instance_case_specific_v5.json")
EXCEL_PATH = Path(r"H:\LAB\pri-data\primiary data\pri_data.xlsx")
EXCEL_SHEET = "001"
OUTPUT_ROOT = Path(
    r"H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset"
    r"\003_XAMCO本体Schema约束知识图谱构建基准_V4_自动Gold"
)
RUN_DIR = OUTPUT_ROOT / "01_自动Gold首次构建"
XAMCO_NS = "http://www.semanticweb.org/24134/ontologies/2026/7/XAMCO#"
XAMCO = "http://www.semanticweb.org/24134/ontologies/2026/7/XAMCO#"
EXPECTED_CASES = 312
EXPECTED_JSON_INSTANCES = 3310
EXPECTED_OWL_TRIPLES = 14850
RANDOM_SEED = 42
TRAIN_RATIO = 0.70
VALIDATION_RATIO = 0.10
EXPECTED_OWL_SHA256 = "96974d2b8f34da1960cea69ef3c04084d72487de75a83beb6f8e09a600a2f4a0"
EXPECTED_ABOX_SHA256 = "bb4247c1b7fcb7183fad1a8f0a9e1262ac713638de9cf63c2ee8611f4f705410"
EXPECTED_EXCEL_SHA256 = "2d4ab6ef9b9990e1106287dec6bdc872c7a4a98f4d0bd64cb4a79f2fda97396c"
EXPECTED_COLUMNS = [
    "序号", "ID", "医案名", "医家", "出处", "疾病", "药物", "症状",
    "治则治法", "治则", "治法", "脉象", "处方", "原始证候", "证候",
    "病因病机", "舌象", "原始医案",
]
CASE_RELATIONS = {
    "hasDisease", "hasSymptom", "hasSyndrome", "hasEtiologyPathogenesis",
    "hasPrescription", "hasTherapeuticMethod", "hasTherapeuticPrinciple",
    "hasPhysician", "hasSourceBook", "hasPulseManifestation",
    "hasTongueManifestation",
}
FIELD_BY_RELATION = {
    "hasDisease": ["疾病"],
    "hasSymptom": ["症状"],
    "hasSyndrome": ["证候", "原始证候"],
    "hasEtiologyPathogenesis": ["病因病机"],
    "hasPrescription": ["处方"],
    "hasTherapeuticMethod": ["治法", "治则治法"],
    "hasTherapeuticPrinciple": ["治则", "治则治法"],
    "hasPhysician": ["医家"],
    "hasSourceBook": ["出处"],
    "hasPulseManifestation": ["脉象"],
    "hasTongueManifestation": ["舌象"],
    "hasHerbComponent": ["药物"],
}
# 用户确认的 XAMCO 命名类集合与大致分组顺序。直接父类与完整路径一律从 OWL 的
# rdfs:subClassOf 实际声明提取，不根据列表顺序自行猜测父子关系。
# Herb、Prescription 明确为独立顶层类：不得归入 ClinicalEntity/TherapeuticEntity。
CLASS_ID_ALIASES = {
    "Lunglmpediment": "LungImpediment",
    "LungImpediment": "LungImpediment",
}
CLASS_DISPLAY_ORDER = [
    "BibliographicEntity", "XinAnSourceBook",
    "ClinicalEntity", "Disease", "LungDisease", "AsthmaDisease", "Cough",
    "LungAbscess", "LungDistension", "LungHeatDisease", "LungImpediment",
    "LungWilting", "SpleenDisease", "CerealConsumptiveDisease", "Epigastralgia",
    "FoodDamageDisease", "HungerHernia", "PulseManifestation", "Symptom",
    "TongueManifestation", "DialecticalEntity", "EtiologyPathogenesis", "Syndrome",
    "Herb", "MedicalCaseEntity", "XinAnMedicalCase", "PersonEntity", "XinAnPhysician",
    "Prescription", "TherapeuticEntity", "TherapeuticMethod", "TherapeuticPrinciple",
]
EXPECTED_CLASS_IDS = set(CLASS_DISPLAY_ORDER)
INDEPENDENT_TOP_LEVEL_CLASSES = {"Herb", "Prescription"}
# 2. 通用工具
def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()
def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as f:
        return json.load(f)
def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write("\n")
def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("x", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
            count += 1
    return count
def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
def txt(value: Any) -> str:
    return "" if value is None else str(value).strip()
def local_name(term: Any) -> str:
    s = str(term)
    if "#" in s:
        return s.rsplit("#", 1)[-1]
    return s.rstrip("/").rsplit("/", 1)[-1]
def canonical_class_id(value: Any) -> str:
    raw = txt(value)
    return CLASS_ID_ALIASES.get(raw, raw)
def normalize_for_match(value: Any) -> str:
    """词面审计专用：统一空白、标点；不会进行医学同义词归并。"""
    s = unicodedata.normalize("NFKC", txt(value)).casefold()
    return "".join(ch for ch in s if ch.isalnum())
def split_groups(value: Any) -> list[str]:
    return [x.strip() for x in re.split(r"[;；]+", txt(value)) if x.strip()]
def split_terms(value: Any) -> list[str]:
    return [x.strip() for x in re.split(r"[,，、;；|/]+", txt(value)) if x.strip()]
def contains_literal(container: Any, term: Any) -> bool:
    c = normalize_for_match(container)
    t = normalize_for_match(term)
    if not c or not t:
        return False
    # 单字匹配几乎没有证据价值，避免大量误判。
    if len(t) == 1:
        return t in c
    return t in c
def get_case_id(instance: dict[str, Any]) -> str:
    props = instance.get("dataProperties", {})
    value = props.get("caseID")
    if value is None:
        value = instance.get("id", "")
    return txt(value)
def get_instance_name(instance: dict[str, Any]) -> str:
    props = instance.get("dataProperties", {})
    return txt(instance.get("name")) or txt(props.get("entityName"))
def fail(title: str, errors: list[str], limit: int = 40) -> None:
    print(f"\nFAIL：{title}")
    print("-" * 88)
    for e in errors[:limit]:
        print(e)
    if len(errors) > limit:
        print(f"……其余 {len(errors) - limit} 项未显示")
    raise RuntimeError(f"{title}；共 {len(errors)} 项错误，未生成正式输出。")
def rdf_label(graph: Graph, uri: URIRef) -> str:
    references = []
    for pred in (RDFS.label, SKOS.prefLabel):
        for obj in graph.objects(uri, pred):
            if isinstance(obj, Literal) and txt(obj):
                references.append((str(obj.language or ""), txt(obj)))
    if not references:
        return local_name(uri)
    references.sort(key=lambda x: (0 if x[0].lower().startswith("zh") else 1, len(x[0]), x[1]))
    return references[0][1]
def rdf_definitions(graph: Graph, uri: URIRef) -> list[str]:
    preds = [RDFS.comment, SKOS.definition, DCTERMS.description, DC.description]
    found = []
    for p in preds:
        for obj in graph.objects(uri, p):
            if isinstance(obj, Literal) and txt(obj):
                found.append(txt(obj))
    return list(dict.fromkeys(found))
def schema_term(graph: Graph, term: Any) -> str:
    if isinstance(term, URIRef):
        return f"{rdf_label(graph, term)} [{local_name(term)}]"
    if isinstance(term, BNode):
        # 不猜测匿名 OWL 表达式的语义；保留可识别的最小提示。
        if graph.value(term, OWL.unionOf) is not None:
            return "匿名 OWL unionOf 表达式（需按 OWL 语义解析）"
        if graph.value(term, OWL.intersectionOf) is not None:
            return "匿名 OWL intersectionOf 表达式（需按 OWL 语义解析）"
        if graph.value(term, OWL.onProperty) is not None:
            return "匿名 OWL restriction 表达式（需按 OWL 语义解析）"
        return "匿名 OWL 表达式（未简化）"
    return str(term)
def load_graph(path: Path) -> Graph:
    g = Graph()
    g.parse(str(path), format="xml")
    return g
# 3. 提取真实 Schema（不臆造缺失的 Domain / Range）
def build_hierarchy_metadata(graph: Graph, classes: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """直接读取 OWL 中的命名类父子边，生成所有可用路径和祖先闭包。"""
    canonical_to_actual: dict[str, str] = {}
    for actual_id in classes:
        canonical_id = canonical_class_id(actual_id)
        if canonical_id in canonical_to_actual and canonical_to_actual[canonical_id] != actual_id:
            raise RuntimeError(
                f"类标识符别名冲突：{canonical_to_actual[canonical_id]} 与 {actual_id} "
                f"都映射为 {canonical_id}。"
            )
        canonical_to_actual[canonical_id] = actual_id

    actual_canonical = set(canonical_to_actual)
    missing = sorted(EXPECTED_CLASS_IDS - actual_canonical)
    extra = sorted(actual_canonical - EXPECTED_CLASS_IDS)
    if missing or extra:
        raise RuntimeError(
            "V2 OWL 命名类集合与用户提供的 XAMCO 类清单不一致。"
            f"缺少类={missing}；额外类={extra}。请先核对 OWL，不要自动修补。"
        )

    # 按 OWL 的 rdfs:subClassOf 提取命名 XAMCO 父类。
    parent_map: dict[str, list[str]] = {}
    for canonical_id, actual_id in canonical_to_actual.items():
        uri = URIRef(classes[actual_id]["iri"])
        named_parents = set()
        for parent in graph.objects(uri, RDFS.subClassOf):
            if isinstance(parent, URIRef) and str(parent).startswith(XAMCO_NS):
                parent_id = canonical_class_id(local_name(parent))
                if parent_id in EXPECTED_CLASS_IDS:
                    named_parents.add(parent_id)
        # 若 OWL 未声明 XAMCO 命名父类，则按顶层类挂到 owl:Thing。
        # 这不覆盖 OWL 的匿名限制表达式；它们仍保留在 direct_superclasses 中。
        parent_map[canonical_id] = sorted(
            named_parents,
            key=lambda x: CLASS_DISPLAY_ORDER.index(x) if x in CLASS_DISPLAY_ORDER else len(CLASS_DISPLAY_ORDER),
        ) if named_parents else ["owl:Thing"]

    independence_errors = []
    for cid in INDEPENDENT_TOP_LEVEL_CLASSES:
        if parent_map.get(cid) != ["owl:Thing"]:
            independence_errors.append(
                f"{cid} 应为独立顶层类，但 OWL 命名父类为 {parent_map.get(cid)}"
            )
    if independence_errors:
        raise RuntimeError(
            "Herb/Prescription 的独立顶层类约束与 OWL 不一致，停止构建：\n- "
            + "\n- ".join(independence_errors)
        )

    def get_paths(canonical_id: str, visiting: set[str] | None = None) -> list[list[str]]:
        if visiting is None:
            visiting = set()
        if canonical_id in visiting:
            raise RuntimeError(f"类层级存在循环：{canonical_id} -> {sorted(visiting)}")
        paths = []
        for parent in parent_map[canonical_id]:
            if parent == "owl:Thing":
                parent_paths = [["owl:Thing"]]
            else:
                parent_paths = get_paths(parent, visiting | {canonical_id})
            paths.extend(path + [canonical_id] for path in parent_paths)
        return paths or [["owl:Thing", canonical_id]]
    hierarchy_nodes = []
    all_paths: dict[str, list[list[str]]] = {}
    for canonical_id in CLASS_DISPLAY_ORDER:
        path_options = get_paths(canonical_id)
        path_options = sorted(set(tuple(p) for p in path_options), key=lambda p: (len(p), p))
        path_options_list = [list(p) for p in path_options]
        all_paths[canonical_id] = path_options_list
        primary_path = path_options_list[0]
        ancestors = sorted(
            {a for p in path_options_list for a in p[:-1]},
            key=lambda x: (-1 if x == "owl:Thing" else CLASS_DISPLAY_ORDER.index(x)),
        )
        actual_id = canonical_to_actual[canonical_id]
        hierarchy_nodes.append({
            "class_id": actual_id,
            "canonical_class_id": canonical_id,
            "parent_class_ids": parent_map[canonical_id],
            "depth": len(primary_path) - 1,
            "hierarchy_path": primary_path,
            "all_hierarchy_paths": path_options_list,
            "ancestor_classes": ancestors,
        })
    # 使用每个类的主路径形成便于阅读的树；多继承的其他父类保留在 parent_class_ids/all_hierarchy_paths。
    display_names = {canonical: canonical_to_actual[canonical] for canonical in canonical_to_actual}
    tree_lines = ["owl:Thing"]
    children: dict[str, list[str]] = defaultdict(list)
    for canonical_id in CLASS_DISPLAY_ORDER:
        primary_path = all_paths[canonical_id][0]
        parent = primary_path[-2] if len(primary_path) > 1 else "owl:Thing"
        children[parent].append(canonical_id)
    def render_children(parent: str, depth: int, active: set[str]) -> None:
        for child in children.get(parent, []):
            if child in active:
                tree_lines.append("  " * depth + f"└─ {display_names[child]} [循环引用]")
                continue
            extra_parents = [p for p in parent_map[child] if p != parent]
            suffix = f"（另有父类：{'、'.join(extra_parents)}）" if extra_parents else ""
            tree_lines.append("  " * depth + f"└─ {display_names[child]}{suffix}")
            render_children(child, depth + 1, active | {child})
    render_children("owl:Thing", 1, set())
    hierarchy = {
        "root": "owl:Thing",
        "node_count_including_root": len(hierarchy_nodes) + 1,
        "xamco_named_class_count": len(hierarchy_nodes),
        "status": "PASS",
        "source": "Direct named parent edges are extracted from actual XAMCO_complete_v2.owl rdfs:subClassOf assertions; not inferred from class-list order.",
        "parent_map": {canonical_to_actual[k]: v for k, v in parent_map.items()},
        "nodes": hierarchy_nodes,
        "tree_text": "\n".join(tree_lines),
        "validation": {
            "missing_expected_classes": missing,
            "unexpected_classes": extra,
            "independent_top_level_checks": {
                cid: {"expected_parent": "owl:Thing", "actual_parent": parent_map[cid], "status": "PASS"}
                for cid in sorted(INDEPENDENT_TOP_LEVEL_CLASSES)
            },
            "all_listed_classes_present": True,
            "parent_edges_source": "OWL assertions; no hardcoded parent edges",
        },
        "special_independent_classes": sorted(INDEPENDENT_TOP_LEVEL_CLASSES),
    }
    return hierarchy
def extract_schema(graph: Graph) -> dict[str, Any]:
    classes: dict[str, dict[str, Any]] = {}
    for uri in sorted(set(graph.subjects(RDF.type, OWL.Class)), key=str):
        if not isinstance(uri, URIRef) or not str(uri).startswith(XAMCO_NS):
            continue
        cid = local_name(uri)
        parents = []
        for p in graph.objects(uri, RDFS.subClassOf):
            parents.append(schema_term(graph, p))
        classes[cid] = {
            "class_id": cid,
            "canonical_class_id": canonical_class_id(cid),
            "iri": str(uri),
            "label": rdf_label(graph, uri),
            "definitions": rdf_definitions(graph, uri),
            "direct_superclasses": list(dict.fromkeys(parents)),
        }

    hierarchy = build_hierarchy_metadata(graph, classes)
    hierarchy_by_canonical = {x["canonical_class_id"]: x for x in hierarchy["nodes"]}
    for cid, class_record in classes.items():
        h = hierarchy_by_canonical[class_record["canonical_class_id"]]
        class_record["hierarchy_path"] = h["hierarchy_path"]
        class_record["ancestor_classes"] = h["ancestor_classes"]
        class_record["parent_class_ids"] = h["parent_class_ids"]
        class_record["depth"] = h["depth"]

    object_properties: dict[str, dict[str, Any]] = {}
    declared_object_property_uris = set(graph.subjects(RDF.type, OWL.ObjectProperty))

    # 兼容历史 TBox 中可能未显式声明 owl:ObjectProperty 类型的 hasAssociatedSourceBook。
    special_associated_book = URIRef(XAMCO_NS + "hasAssociatedSourceBook")
    if any(graph.triples((None, special_associated_book, None))):
        declared_object_property_uris.add(special_associated_book)

    for uri in sorted(declared_object_property_uris, key=str):
        if not isinstance(uri, URIRef) or not str(uri).startswith(XAMCO_NS):
            continue
        pid = local_name(uri)
        domains = [schema_term(graph, x) for x in graph.objects(uri, RDFS.domain)]
        ranges = [schema_term(graph, x) for x in graph.objects(uri, RDFS.range)]
        object_properties[pid] = {
            "relation_id": pid,
            "iri": str(uri),
            "label": rdf_label(graph, uri),
            "definitions": rdf_definitions(graph, uri),
            "domain": list(dict.fromkeys(domains)),
            "range": list(dict.fromkeys(ranges)),
            "explicit_domain_count": len(set(domains)),
            "explicit_range_count": len(set(ranges)),
            "domain_range_status": (
                "EXPLICIT_DOMAIN_AND_RANGE" if domains and ranges
                else "DOMAIN_ONLY" if domains
                else "RANGE_ONLY" if ranges
                else "NOT_EXPLICITLY_DECLARED"
            ),
        }

    # Schema 提示明确给出完整类树，再给出属性 Schema。
    schema_prompt_lines = [
        "XAMCO 医学领域本体 Schema（由 XAMCO_complete_v2.owl 实际读取并核验）",
        "基本规则：子类继承全部祖先类；Herb 与 Prescription 是独立的 owl:Thing 直接子类，不属于 ClinicalEntity/TherapeuticEntity。",
        "抽取实体时尽量标注文本支持的最具体 XAMCO 类型；不得把仅属同一父类的兄弟类型互换。",
        "关系 Schema 只允许规定范围内的谓词；Schema 合法不代表该事实一定被原文支持。",
        "\n[完整类层级 / Class hierarchy]",
        hierarchy["tree_text"],
        "\n[类定义及路径 / Class descriptions]",
    ]
    for canonical_id in CLASS_DISPLAY_ORDER:
        cid = next(k for k, v in classes.items() if v["canonical_class_id"] == canonical_id)
        c = classes[cid]
        row = f"- {cid}；路径=" + " > ".join(c["hierarchy_path"])
        if c["definitions"]:
            row += "；定义=" + "；".join(c["definitions"])
        schema_prompt_lines.append(row)

    schema_prompt_lines.append("\n[对象属性 / ObjectProperties]")
    for pid, p in sorted(object_properties.items()):
        dom = "、".join(p["domain"]) if p["domain"] else "OWL 中未显式声明"
        ran = "、".join(p["range"]) if p["range"] else "OWL 中未显式声明"
        row = f"- {pid}（{p['label']}）：Domain={dom}；Range={ran}"
        if p["definitions"]:
            row += "；定义=" + "；".join(p["definitions"])
        schema_prompt_lines.append(row)

    return {
        "ontology_name": "XAMCO",
        "ontology_version": "XAMCO_complete_v2.owl",
        "schema_source": str(OWL_PATH),
        "class_count": len(classes),
        "class_hierarchy": hierarchy,
        "object_property_count": len(object_properties),
        "classes": classes,
        "object_properties": object_properties,
        "schema_prompt_text": "\n".join(schema_prompt_lines),
        "method_note": (
            "命名类层级按实际 OWL subClassOf 读取，不根据清单顺序推断父子关系；类集合需与用户清单匹配，Herb/Prescription 须为独立顶层类。"
            "对象属性、定义域、值域及注释从 OWL 读取；未声明的 Domain/Range 不根据实例标签推断。"
        ),
    }
# 4. 从 V5 JSON 构建医案局部图的自动 Gold 参考标签
def audit_explicit_domain_range(
    owl_graph: Graph, subject_type: str, relation: str, object_type: str, schema: dict[str, Any]
) -> dict[str, Any]:
    """Check only explicitly declared named-class Domain/Range constraints.
    Anonymous class expressions are recorded as not fully evaluated instead of guessed.
    Multiple OWL domain/range axioms are all enforced (intersection semantics).
    """
    prop_uri = URIRef(XAMCO_NS + relation)
    domains = list(owl_graph.objects(prop_uri, RDFS.domain))
    ranges = list(owl_graph.objects(prop_uri, RDFS.range))
    hierarchy_nodes = schema.get("class_hierarchy", {}).get("nodes", [])
    parent_map = {
        canonical_class_id(node.get("canonical_class_id", node.get("class_id", ""))): [
            canonical_class_id(parent) for parent in node.get("parent_class_ids", [])
        ]
        for node in hierarchy_nodes
    }
    known_classes = {canonical_class_id(key) for key in schema.get("classes", {})}
    def satisfies(actual_type: str, constraint: Any) -> bool | None:
        if constraint == OWL.Thing:
            return True
        if not isinstance(constraint, URIRef):
            return None
        target = canonical_class_id(local_name(constraint))
        if str(constraint).startswith(XAMCO_NS) and target in known_classes:
            actual = canonical_class_id(actual_type)
            if actual == target:
                return True
            seen: set[str] = set()
            stack = [actual]
            while stack:
                cur = stack.pop()
                if cur in seen:
                    continue
                seen.add(cur)
                for par in parent_map.get(cur, []):
                    par_id = canonical_class_id(par)
                    if par_id == target:
                        return True
                    if par_id != "owl:Thing":
                        stack.append(par_id)
            return False
        # Unrecognised URI constraints (e.g. external vocabulary) are not guessed.
        return None
    def check(actual_type: str, constraints: list[Any]) -> dict[str, Any]:
        if not constraints:
            return {"status": "NOT_EXPLICITLY_DECLARED", "constraints": []}
        details = []
        for c in constraints:
            result = satisfies(actual_type, c)
            details.append({"constraint": str(c), "match": result})
        if any(d["match"] is False for d in details):
            status = "VIOLATION"
        elif all(d["match"] is True for d in details):
            status = "PASS"
        else:
            status = "PARTIALLY_UNCHECKABLE_COMPLEX_OR_EXTERNAL_CONSTRAINT"
        return {"status": status, "constraints": details}
    domain_result = check(subject_type, domains)
    range_result = check(object_type, ranges)
    if "VIOLATION" in {domain_result["status"], range_result["status"]}:
        overall = "VIOLATION"
    elif all(x["status"] == "PASS" for x in (domain_result, range_result)):
        overall = "PASS"
    elif all(x["status"] == "NOT_EXPLICITLY_DECLARED" for x in (domain_result, range_result)):
        overall = "NOT_EXPLICITLY_DECLARED"
    else:
        overall = "PARTIAL_OR_UNCHECKABLE"
    return {"overall_status": overall, "domain": domain_result, "range": range_result}
def get_class_hierarchy_info(type_id: str, schema: dict[str, Any]) -> dict[str, Any]:
    canonical_id = canonical_class_id(type_id)
    for c in schema["classes"].values():
        if c["canonical_class_id"] == canonical_id:
            return {
                "canonical_type": canonical_id,
                "ancestor_types": c["ancestor_classes"],
                "type_path": c["hierarchy_path"],
                "type_depth": c["depth"],
                "known_type": True,
            }
    return {
        "canonical_type": canonical_id,
        "ancestor_types": [],
        "type_path": [],
        "type_depth": None,
        "known_type": False,
    }
def build_case_graph_references(
    row: dict[str, str],
    case: dict[str, Any],
    instance_by_id: dict[str, dict[str, Any]],
    schema: dict[str, Any],
    owl_graph: Graph,
    excel_fields: list[str],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    case_id = txt(row["ID"])
    case_name = get_instance_name(case)
    case_inst_id = txt(case.get("id"))
    props = schema["object_properties"]

    triples: list[dict[str, Any]] = []
    relation_records: list[dict[str, Any]] = []
    seen_triples = set()

    def add_triple(subject_id: str, relation: str, object_id: str, path_kind: str, prescription_index: str = "") -> None:
        if subject_id not in instance_by_id or object_id not in instance_by_id:
            raise ValueError(f"关系端点不存在：{subject_id} - {relation} -> {object_id}")
        if relation not in props:
            raise ValueError(f"OWL Schema 中不存在对象属性：{relation}")

        s_item = instance_by_id[subject_id]
        o_item = instance_by_id[object_id]
        s_name = get_instance_name(s_item)
        o_name = get_instance_name(o_item)
        s_type = txt(s_item.get("type"))
        o_type = txt(o_item.get("type"))
        s_hierarchy = get_class_hierarchy_info(s_type, schema)
        o_hierarchy = get_class_hierarchy_info(o_type, schema)
        if not s_hierarchy["known_type"] or not o_hierarchy["known_type"]:
            raise ValueError(
                f"关系端点实例类型不属于已核验的 XAMCO 类层级："
                f"{subject_id}:{s_type}; {object_id}:{o_type}"
            )
        key = (subject_id, relation, object_id)
        if key in seen_triples:
            return
        seen_triples.add(key)

        # OWL 关系存在性必须有证据；不能只凭 JSON 生成标签而跳过图谱核验。
        prop_uri = URIRef(XAMCO_NS + relation)
        owl_triple = (URIRef(XAMCO_NS + subject_id), prop_uri, URIRef(XAMCO_NS + object_id))
        if owl_triple not in owl_graph:
            raise ValueError(
                f"新版 OWL 中找不到 V5 对应关系：{subject_id} - {relation} -> {object_id}"
            )

        triple_id = f"{case_id}::T{len(triples) + 1:04d}"
        schema_pattern = {
            "subject_type": s_type,
            "subject_ancestor_types": s_hierarchy["ancestor_types"],
            "subject_type_path": s_hierarchy["type_path"],
            "relation": relation,
            "object_type": o_type,
            "object_ancestor_types": o_hierarchy["ancestor_types"],
            "object_type_path": o_hierarchy["type_path"],
        }

        # Deterministically align an OWL/ABox reference fact with its Excel fields and raw text.
        # This is provenance evidence, not an assertion of human-verified semantic entailment.
        evidence = source_field_evidence(
            relation=relation,
            object_name=o_name,
            row=row,
            prescription_index=prescription_index,
        )
        raw_text = txt(row.get("原始医案"))
        raw_match = contains_literal(raw_text, o_name)
        subject_text_match = contains_literal(raw_text, s_name)
        if raw_match and evidence["field_match"]:
            automatic_tier = "A1_TEXT_AND_STRUCTURED_FIELD_CORROBORATED"
        elif evidence["field_match"]:
            automatic_tier = "A2_STRUCTURED_FIELD_MATCH_TEXT_LITERAL_NOT_FOUND"
        elif raw_match:
            automatic_tier = "A3_TEXT_LITERAL_MATCH_FIELD_MAPPING_NOT_CONFIRMED"
        else:
            automatic_tier = "A4_NO_LITERAL_MATCH_ABOX_REFERENCE_ONLY"
        schema_constraint_audit = audit_explicit_domain_range(
            owl_graph, s_type, relation, o_type, schema
        )

        triples.append({
            "triple_id": triple_id,
            "subject": {
                "id": subject_id, "name": s_name, "type": s_type,
                "canonical_type": s_hierarchy["canonical_type"],
                "ancestor_types": s_hierarchy["ancestor_types"],
                "type_path": s_hierarchy["type_path"],
            },
            "predicate": relation,
            "object": {
                "id": object_id, "name": o_name, "type": o_type,
                "canonical_type": o_hierarchy["canonical_type"],
                "ancestor_types": o_hierarchy["ancestor_types"],
                "type_path": o_hierarchy["type_path"],
            },
            "schema_pattern": schema_pattern,
            "schema_constraint_audit": schema_constraint_audit,
            "provenance": path_kind,
            "gold_label_basis": "XAMCO_V2_OWL_ASSERTION_AND_V5_ABOX_RELATION_MAPPING",
            "automatic_text_support_tier": automatic_tier,
            "text_literal_match_object": raw_match,
            "structured_field_match_object": evidence["field_match"],
            "structured_evidence_fields": evidence["fields"],
            "prescription_group_index": prescription_index,
        })

        relation_records.append({
            "triple_id": triple_id,
            "case_id": case_id,
            "case_title": txt(row.get("医案名")) or case_name,
            "source_path_type": path_kind,
            "subject_id": subject_id,
            "subject_name": s_name,
            "subject_type": s_type,
            "subject_ancestor_types": " > ".join(s_hierarchy["ancestor_types"]),
            "subject_type_path": " > ".join(s_hierarchy["type_path"]),
            "predicate": relation,
            "object_id": object_id,
            "object_name": o_name,
            "object_type": o_type,
            "object_ancestor_types": " > ".join(o_hierarchy["ancestor_types"]),
            "object_type_path": " > ".join(o_hierarchy["type_path"]),
            "schema_pattern": f"{s_type} -> {relation} -> {o_type}",
            "schema_constraint_status": schema_constraint_audit["overall_status"],
            "schema_constraint_audit": json.dumps(schema_constraint_audit, ensure_ascii=False),
            "original_text_literal_match_object": raw_match,
            "original_text_literal_match_subject": subject_text_match,
            "structured_evidence_fields": ";".join(evidence["fields"]),
            "structured_evidence_value": evidence["value"],
            "structured_field_literal_match_object": evidence["field_match"],
            "alignment_audit_tier": automatic_tier,
            "automatic_text_support_tier": automatic_tier,
            "gold_label_basis": "XAMCO_V2_OWL_ASSERTION_AND_V5_ABOX_RELATION_MAPPING",
            "automatic_alignment_method": "deterministic normalised literal containment in raw text and relation-specific structured-field matching; no LLM and no manual review",
            "original_text": raw_text,
        })

    # A. 医案实体的一跳关系。只读取允许的医案主语关系；不把医家关联书目改成医案出处。
    case_relations = case.get("relations", [])
    prescription_ids: list[str] = []
    for rel in case_relations:
        prop = txt(rel.get("property"))
        target = txt(rel.get("target"))
        if prop == "hasPrescription":
            prescription_ids.append(target)
        if prop in CASE_RELATIONS:
            add_triple(case_inst_id, prop, target, "CASE_DIRECT_ASSERTED_RELATION")

    # B. 处方实体的药物组成，是处方节点的关系；这是案例图中的二跳路径，不改挂到医案节点。
    for rx_id in prescription_ids:
        rx = instance_by_id.get(rx_id)
        if rx is None:
            raise ValueError(f"医案 {case_id} 引用的处方不存在：{rx_id}")
        match = re.search(r"_(\d+)$", rx_id)
        group_index = match.group(1) if match else ""
        for rel in rx.get("relations", []):
            if txt(rel.get("property")) == "hasHerbComponent":
                add_triple(
                    rx_id,
                    "hasHerbComponent",
                    txt(rel.get("target")),
                    "PRESCRIPTION_HERB_TWO_HOP_PATH",
                    group_index,
                )

    # 三元组数与节点数均保持明确统计。
    nodes_by_id: dict[str, dict[str, Any]] = {}
    for t in triples:
        nodes_by_id[t["subject"]["id"]] = t["subject"]
        nodes_by_id[t["object"]["id"]] = t["object"]

    case_input = {
        "sample_id": f"XAMCO-KG-{case_id}",
        "case_id": case_id,
        "task": "XAMCO本体Schema约束的医学知识图谱构建",
        "task_en": "Ontology Schema-constrained Medical Knowledge Graph Construction",
        "task_instruction": (
            "根据给定的新安医学古籍医案原文和 XAMCO 本体 Schema 构建医学知识图谱。"
            "抽取能够从原文或其明确结构化表达中得到支持的实体和关系；关系必须使用 Schema 中列出的对象属性标识。"
            "为每个实体标注文本支持的最具体 XAMCO 类类型，并遵守类层级的父子继承关系；"
            "不要把 Herb 或 Prescription 错归到 ClinicalEntity 或 TherapeuticEntity，也不要互换兄弟类。"
            "输出 JSON，包含 entities 和 triples 两个数组。"
            "每个 triple 包含 subject、predicate、object；每个实体包含 name、type。"
            "不要输出原文无法支持的事实，不要把医家关联书目当成本案出处，不要依据处方名自行补充原文没有依据的药物。"
            "若关系在 Schema 中没有明确 Domain/Range，不要自行编造限制，但仍须使用已有类和关系标识。"
            "只输出 JSON，不要解释、不要诊断或提出治疗建议。"
        ),
        "input": {
            "source_text": txt(row.get("原始医案")),
            "ontology_schema": schema["schema_prompt_text"],
        },
    }

    auto_reference_record = {
        **case_input,
        "auto_gold_reference": {
            "entities": sorted(nodes_by_id.values(), key=lambda x: (x["type"], x["name"], x["id"])),
            "triples": triples,
        },
        "metadata": {
            "case_title": txt(row.get("医案名")) or case_name,
            "physician": txt(row.get("医家")),
            "source_book": txt(row.get("出处")),
            "split_unit": "medical_case",
            "provenance": "V5 ABox + XAMCO V2 OWL Schema + Excel original case text/structured fields",
            "gold_status": "AUTO_REFERENCE_GOLD_FROM_XAMCO_ABOX_WITH_TEXT_EVIDENCE_TIER",
            "gold_note": (
                "自动参考 Gold 来自版本固定的 XAMCO V2 OWL 关系断言及 V5 ABox 映射。"
                "文本词面/结构化字段匹配是自动来源证据分层，不代表经过人工语义确认。"
            ),
        },
    }
    return auto_reference_record, relation_records
def source_field_evidence(
    relation: str,
    object_name: str,
    row: dict[str, str],
    prescription_index: str = "",
) -> dict[str, Any]:
    if relation == "hasHerbComponent":
        all_groups = split_groups(row.get("药物"))
        i = int(prescription_index) - 1 if prescription_index.isdigit() else -1
        value = all_groups[i] if 0 <= i < len(all_groups) else txt(row.get("药物"))
        fields = ["药物" + (f"（第{prescription_index}组）" if prescription_index else "")]
        return {"fields": fields, "value": value, "field_match": contains_literal(value, object_name)}

    if relation == "hasPrescription":
        value = txt(row.get("处方"))
        fields = ["处方"]
        group_vals = split_groups(value)
        match = any(normalize_for_match(v) == normalize_for_match(object_name) for v in group_vals)
        return {"fields": fields, "value": value, "field_match": match}

    fields = FIELD_BY_RELATION.get(relation, [])
    nonempty = [(f, txt(row.get(f))) for f in fields if txt(row.get(f))]
    field_match = any(contains_literal(v, object_name) for _, v in nonempty)
    return {
        "fields": [f for f, _ in nonempty] or fields,
        "value": " | ".join(f"{f}={v}" for f, v in nonempty),
        "field_match": field_match,
    }
# 5. split, model inputs, gold keys and audits
def split_cases(records: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    ids = [r["case_id"] for r in records]
    if len(ids) != len(set(ids)):
        raise ValueError("病例级样本 ID 不唯一，不能划分。")
    shuffled = records[:]
    random.Random(RANDOM_SEED).shuffle(shuffled)
    n = len(shuffled)
    n_train = int(n * TRAIN_RATIO)
    n_val = int(n * VALIDATION_RATIO)
    return {
        "train": shuffled[:n_train],
        "validation": shuffled[n_train:n_train + n_val],
        "test": shuffled[n_train + n_val:],
    }
def input_only_record(record: dict[str, Any], split: str) -> dict[str, Any]:
    return {
        "sample_id": record["sample_id"],
        "case_id": record["case_id"],
        "split": split,
        "task": record["task"],
        "task_en": record["task_en"],
        "task_instruction": record["task_instruction"],
        "input": record["input"],
    }
def gold_only_record(record: dict[str, Any], split: str) -> dict[str, Any]:
    return {
        "sample_id": record["sample_id"],
        "case_id": record["case_id"],
        "split": split,
        "auto_gold_reference": record["auto_gold_reference"],
        "gold_status": record["metadata"]["gold_status"],
    }
def filtered_gold_record(record: dict[str, Any], split: str, allowed_tiers: set[str], track_name: str) -> dict[str, Any]:
    """Return an evaluation-specific view of the automatically sourced graph reference.

    These are reference tracks, not a claim that string matching proves semantics.
    """
    triples = [
        t for t in record["auto_gold_reference"]["triples"]
        if t.get("automatic_text_support_tier") in allowed_tiers
    ]
    used_ids = {t["subject"]["id"] for t in triples} | {t["object"]["id"] for t in triples}
    entities = [e for e in record["auto_gold_reference"]["entities"] if e["id"] in used_ids]
    return {
        "sample_id": record["sample_id"],
        "case_id": record["case_id"],
        "split": split,
        "track": track_name,
        "auto_gold_reference": {"entities": entities, "triples": triples},
        "gold_status": "AUTO_REFERENCE_GOLD_WITH_EXPLICIT_PROVENANCE_TIER_FILTER",
        "interpretation": "Reference-track restriction by deterministic lexical/field evidence; not a complete gold graph and not human semantic validation.",
    }
def relation_counter(records: list[dict[str, Any]]) -> Counter:
    c = Counter()
    for r in records:
        for triple in r["auto_gold_reference"]["triples"]:
            c[triple["predicate"]] += 1
    return c
def select_relation_coverage_sample(records: list[dict[str, Any]], n: int = 50) -> list[dict[str, Any]]:
    """从 Test 病例中确定性选择紧凑评价子集，尽量覆盖所有关系类型。"""
    if len(records) <= n:
        return sorted(records, key=lambda r: r["case_id"])
    remaining = records[:]
    rng = random.Random(RANDOM_SEED)
    rng.shuffle(remaining)
    relation_frequency = Counter(
        t["predicate"] for r in remaining for t in r["auto_gold_reference"]["triples"]
    )
    uncovered = set(relation_frequency)
    chosen: list[dict[str, Any]] = []
    chosen_ids = set()

    while uncovered and len(chosen) < n:
        best = None
        best_score = -1.0
        for rec in remaining:
            if rec["case_id"] in chosen_ids:
                continue
            rels = {t["predicate"] for t in rec["auto_gold_reference"]["triples"]}
            newly_covered = rels & uncovered
            score = sum(1.0 / max(1, relation_frequency[r]) for r in newly_covered)
            if score > best_score:
                best_score = score
                best = rec
        if best is None or best_score <= 0:
            break
        chosen.append(best)
        chosen_ids.add(best["case_id"])
        uncovered -= {t["predicate"] for t in best["auto_gold_reference"]["triples"]}

    leftovers = [r for r in remaining if r["case_id"] not in chosen_ids]
    rng.shuffle(leftovers)
    chosen.extend(leftovers[:max(0, n - len(chosen))])
    return sorted(chosen[:n], key=lambda r: r["case_id"])
def schema_pattern_counter(records: list[dict[str, Any]]) -> Counter:
    c = Counter()
    for r in records:
        for triple in r["auto_gold_reference"]["triples"]:
            p = triple["schema_pattern"]
            c[(p["subject_type"], p["relation"], p["object_type"])] += 1
    return c
# 6. Main
def main() -> int:
    print("=" * 88)
    print("003 XAMCO 本体 Schema 约束医学知识图谱构建基准 V4（自动 Gold + 层级 Schema）")
    print("OSKGC 方法原则借鉴版：Text + Hierarchical Schema -> Typed KG + Triple/Schema Alignment")
    print("自动生成参考 Gold 与证据分层，不覆盖任何旧数据")
    print("=" * 88)
    for p in (OWL_PATH, ABOX_JSON_PATH, EXCEL_PATH):
        if not p.exists():
            raise FileNotFoundError(f"缺少必要输入：{p}")
    if RUN_DIR.exists():
        raise FileExistsError(
            f"输出目录已存在，为防止覆盖而停止：{RUN_DIR}\n"
            "若要重跑，请将 RUN_DIR 改为新的 run 名称，不要删除历史结果。"
        )
    owl_hash = sha256_file(OWL_PATH)
    abox_hash = sha256_file(ABOX_JSON_PATH)
    excel_hash = sha256_file(EXCEL_PATH)
    if owl_hash != EXPECTED_OWL_SHA256:
        raise RuntimeError(
            "输入 OWL 的 SHA-256 与当前确认的 XAMCO V2 不一致。\n"
            f"实际：{owl_hash}\n预期：{EXPECTED_OWL_SHA256}"
        )
    if abox_hash != EXPECTED_ABOX_SHA256:
        raise RuntimeError(
            "输入 V5 JSON 的 SHA-256 与当前确认版本不一致。\n"
            f"实际：{abox_hash}\n预期：{EXPECTED_ABOX_SHA256}"
        )
    if excel_hash != EXPECTED_EXCEL_SHA256:
        raise RuntimeError(
            "输入 Excel 的 SHA-256 与 V5 构建时确认的版本不一致。\n"
            f"实际：{excel_hash}\n预期：{EXPECTED_EXCEL_SHA256}\n"
            "请先确认 Excel 是否被修改，不要直接忽略此检查。"
        )
    owl_graph = load_graph(OWL_PATH)
    if len(owl_graph) != EXPECTED_OWL_TRIPLES:
        raise RuntimeError(
            f"OWL 三元组数不符合当前版本记录：实际 {len(owl_graph)}，预期 {EXPECTED_OWL_TRIPLES}。"
        )
    schema = extract_schema(owl_graph)
    if schema["class_count"] != 32 or schema["object_property_count"] != 13:
        raise RuntimeError(
            f"Schema 数量与确认版本不一致：Class={schema['class_count']}，"
            f"ObjectProperty={schema['object_property_count']}。"
        )
    raw_json = read_json(ABOX_JSON_PATH)
    instances = raw_json.get("instances")
    if not isinstance(instances, list):
        raise ValueError("V5 JSON 缺少 instances 列表。")
    if len(instances) != EXPECTED_JSON_INSTANCES:
        raise RuntimeError(f"V5 JSON 实例数不符合当前版本：{len(instances)}，预期 {EXPECTED_JSON_INSTANCES}。")
    instance_by_id: dict[str, dict[str, Any]] = {}
    duplicate_ids = []
    for inst in instances:
        iid = txt(inst.get("id"))
        if not iid:
            raise ValueError(f"存在缺少 id 的实例：{inst}")
        if iid in instance_by_id:
            duplicate_ids.append(iid)
        else:
            instance_by_id[iid] = inst
    if duplicate_ids:
        fail("V5 JSON 实例 ID 重复", sorted(set(duplicate_ids)))
    cases_by_id: dict[str, dict[str, Any]] = {}
    for inst in instances:
        if txt(inst.get("type")) != "XinAnMedicalCase":
            continue
        cid = get_case_id(inst)
        if cid in cases_by_id:
            raise ValueError(f"JSON 中医案 ID 重复：{cid}")
        cases_by_id[cid] = inst
    df = pd.read_excel(EXCEL_PATH, sheet_name=EXCEL_SHEET, dtype=str).fillna("")
    df.columns = [txt(c) for c in df.columns]
    missing_cols = [c for c in EXPECTED_COLUMNS if c not in df.columns]
    if missing_cols:
        fail("Excel 缺少预期字段", missing_cols)
    df = df[EXPECTED_COLUMNS].copy().fillna("")
    for c in EXPECTED_COLUMNS:
        df[c] = df[c].map(txt)
    df = df[df[EXPECTED_COLUMNS].apply(lambda r: any(txt(v) for v in r), axis=1)].copy()
    ids = df["ID"].tolist()
    duplicate_excel_ids = [x for x, n in Counter(ids).items() if n > 1]
    if duplicate_excel_ids:
        fail("Excel 医案 ID 重复", duplicate_excel_ids)
    if len(df) != EXPECTED_CASES:
        raise RuntimeError(f"Excel 医案数不是 312：实际 {len(df)}。")
    if set(ids) != set(cases_by_id):
        missing_json = sorted(set(ids) - set(cases_by_id))
        missing_excel = sorted(set(cases_by_id) - set(ids))
        raise RuntimeError(
            f"Excel 与 V5 JSON 医案集合不一致。Excel有但JSON缺失={missing_json[:20]}；"
            f"JSON有但Excel缺失={missing_excel[:20]}"
        )
    # 关键医案硬性检查，防止之前的处方分组错误再次进入自动 Gold 基准。
    expected_key = {
        "4-3-2a": {
            "二陈汤": {"半夏", "橘红", "茯苓", "甘草", "枳壳", "黄芩", "天花粉", "苏子", "萝蔔子"},
            "三子养亲汤加黄芩": {"紫苏子", "白芥子", "莱菔子", "黄芩"},
        },
        "4-3-9a": {
            "二陈汤": {"半夏", "橘红", "茯苓", "甘草", "枳壳", "黄芩", "天花粉", "苏子", "萝蔔子"},
        },
    }
    key_errors = []
    for cid, expected_rx in expected_key.items():
        case = cases_by_id.get(cid)
        if case is None:
            key_errors.append(f"缺少关键医案：{cid}")
            continue
        actual_rx = {}
        for rel in case.get("relations", []):
            if txt(rel.get("property")) != "hasPrescription":
                continue
            rx = instance_by_id.get(txt(rel.get("target")))
            if not rx:
                continue
            herb_names = {
                get_instance_name(instance_by_id[txt(hr.get("target"))])
                for hr in rx.get("relations", [])
                if txt(hr.get("property")) == "hasHerbComponent"
                and txt(hr.get("target")) in instance_by_id
            }
            actual_rx[get_instance_name(rx)] = herb_names
        if set(actual_rx) != set(expected_rx):
            key_errors.append(f"{cid} 处方集合不符：实际={sorted(actual_rx)}，预期={sorted(expected_rx)}")
        for rx_name, expected_herbs in expected_rx.items():
            if actual_rx.get(rx_name) != expected_herbs:
                key_errors.append(
                    f"{cid}/{rx_name} 药物组成不符：实际={sorted(actual_rx.get(rx_name, set()))}，"
                    f"预期={sorted(expected_herbs)}"
                )
    if key_errors:
        fail("关键医案处方—药物关系校验失败", key_errors)
    # Build one graph-construction example per source case.
    auto_reference_records = []
    alignment_rows = []
    error_rows = []
    excel_by_id = {txt(row["ID"]): {k: txt(row[k]) for k in EXPECTED_COLUMNS} for _, row in df.iterrows()}
    for cid in sorted(ids):
        row = excel_by_id[cid]
        case = cases_by_id[cid]
        raw_text = txt(row.get("原始医案"))
        if not raw_text:
            error_rows.append(f"医案 {cid} 缺少原始医案文本，不能作为 Text-to-KG 样本。")
            continue
        try:
            record, audit = build_case_graph_references(
                row=row,
                case=case,
                instance_by_id=instance_by_id,
                schema=schema,
                owl_graph=owl_graph,
                excel_fields=EXPECTED_COLUMNS,
            )
            auto_reference_records.append(record)
            alignment_rows.extend(audit)
        except Exception as exc:
            error_rows.append(f"医案 {cid} 构建失败：{type(exc).__name__}: {exc}")
    if error_rows:
        fail("病例参考图生成失败", error_rows)
    if len(auto_reference_records) != EXPECTED_CASES:
        raise RuntimeError(f"参考病例数={len(auto_reference_records)}，预期={EXPECTED_CASES}。")
    # Split by whole cases; triple groups from one case can never cross splits.
    splits = split_cases(auto_reference_records)
    split_by_id = {}
    for split_name, recs in splits.items():
        for rec in recs:
            split_by_id[rec["case_id"]] = split_name
    for audit in alignment_rows:
        audit["dataset_split"] = split_by_id[audit["case_id"]]
    # 紧凑 API 评价子集：从 Test 病例中选最多 50 则，优先覆盖关系类型。
    test_eval_50 = select_relation_coverage_sample(splits["test"], n=50)
    test_eval_50_ids = {r["case_id"] for r in test_eval_50}
    # Build statistical reports.
    rel_counts = Counter(t["predicate"] for rec in auto_reference_records for t in rec["auto_gold_reference"]["triples"])
    triple_count_dist = Counter(len(rec["auto_gold_reference"]["triples"]) for rec in auto_reference_records)
    align_tier_counts = Counter(a["alignment_audit_tier"] for a in alignment_rows)
    schema_constraint_counts = Counter(a.get("schema_constraint_status", "MISSING") for a in alignment_rows)
    split_stats = {}
    for sname, recs in splits.items():
        c = relation_counter(recs)
        split_stats[sname] = {
            "case_count": len(recs),
            "triple_count": sum(len(r["auto_gold_reference"]["triples"]) for r in recs),
            "relation_distribution": dict(sorted(c.items())),
            "unique_relations_covered": len(c),
        }
    # Schema patterns in one-to-one alignment with reference triples.
    schema_pattern_rows = []
    pattern_counter = schema_pattern_counter(auto_reference_records)
    for (st, rel, ot), n in sorted(pattern_counter.items()):
        subject_class = next((c for c in schema["classes"].values() if c["canonical_class_id"] == canonical_class_id(st)), None)
        object_class = next((c for c in schema["classes"].values() if c["canonical_class_id"] == canonical_class_id(ot)), None)
        schema_pattern_rows.append({
            "subject_type": st,
            "subject_type_path": " > ".join(subject_class["hierarchy_path"]) if subject_class else "",
            "relation": rel,
            "object_type": ot,
            "object_type_path": " > ".join(object_class["hierarchy_path"]) if object_class else "",
            "reference_triple_count": n,
        })
    # Dataset files. Automatic reference Gold and model input are separated physically.
    # Existing output files are never overwritten: open(..., 'x') will fail safely.
    RUN_DIR.mkdir(parents=True, exist_ok=False)
    schema_dir = RUN_DIR / "01_XAMCO_Schema"
    audit_dir = RUN_DIR / "02_自动证据对齐与来源追踪"
    reference_dir = RUN_DIR / "03_病例级自动Gold基准"
    input_dir = RUN_DIR / "04_模型输入_无Gold"
    gold_dir = RUN_DIR / "05_Gold评分密钥_不得提交模型"
    split_dir = RUN_DIR / "06_数据划分与统计"
    for d in (schema_dir, audit_dir, reference_dir, input_dir, gold_dir, split_dir):
        d.mkdir(parents=True, exist_ok=True)
    write_json(schema_dir / "XAMCO_v2_ontology_schema.json", schema)
    split_rows = []
    for split_name, stats in split_stats.items():
        split_rows.append({
            "split": split_name,
            "case_count": stats["case_count"],
            "reference_triple_count": stats["triple_count"],
            "unique_relations_covered": stats["unique_relations_covered"],
        })
    write_csv(
        split_dir / "病例级数据划分统计.csv",
        split_rows,
        ["split", "case_count", "reference_triple_count", "unique_relations_covered"],
    )
    write_csv(
        split_dir / "关系类型自动参考三元组数量.csv",
        [
            {"relation": rel, "reference_triple_count": count}
            for rel, count in sorted(rel_counts.items())
        ],
        ["relation", "reference_triple_count"],
    )
    write_csv(
        split_dir / "病例自动参考三元组数量.csv",
        [
            {
                "case_id": rec["case_id"],
                "sample_id": rec["sample_id"],
                "split": split_by_id[rec["case_id"]],
                "reference_triple_count": len(rec["auto_gold_reference"]["triples"]),
            }
            for rec in sorted(auto_reference_records, key=lambda x: x["case_id"])
        ],
        ["case_id", "sample_id", "split", "reference_triple_count"],
    )

    write_csv(
        audit_dir / "XAMCO_v2_自动Gold三元组证据对齐.csv",
        alignment_rows,
        [
            "triple_id", "dataset_split", "case_id", "case_title", "source_path_type",
            "subject_id", "subject_name", "subject_type", "subject_ancestor_types", "subject_type_path",
            "predicate", "object_id", "object_name", "object_type", "object_ancestor_types", "object_type_path",
            "schema_pattern", "original_text_literal_match_object",
            "original_text_literal_match_subject", "structured_evidence_fields", "structured_evidence_value",
            "structured_field_literal_match_object", "automatic_text_support_tier", "gold_label_basis", "automatic_alignment_method",
            "schema_constraint_status", "schema_constraint_audit", "original_text",
        ],
    )
    write_csv(
        audit_dir / "XAMCO_v2_类型级Schema模式统计.csv",
        schema_pattern_rows,
        ["subject_type", "subject_type_path", "relation", "object_type", "object_type_path", "reference_triple_count"],
    )

    for sname, recs in splits.items():
        # Complete records are automatic graph references; their evidence tiers are stated explicitly.
        tagged = [{**r, "dataset_split": sname} for r in recs]
        write_jsonl(reference_dir / f"{sname}_病例级自动Gold.jsonl", tagged)
        # Model input only: original text + hierarchical Schema, no Gold or target graph.
        write_jsonl(input_dir / f"{sname}_model_input.jsonl", [input_only_record(r, sname) for r in recs])
        # Auto Gold key is physically separated from all model input.
        write_jsonl(gold_dir / f"{sname}_auto_reference_gold.jsonl", [gold_only_record(r, sname) for r in recs])

    # Entire 312-case auto-reference graph pool.
    write_jsonl(reference_dir / "all_312_cases_auto_reference_gold.jsonl", auto_reference_records)

    # 紧凑的模型评价子集：最多 50 则 Test 医案；自动 Gold 与模型输入物理分离。
    write_jsonl(
        input_dir / "test_eval_50_model_input.jsonl",
        [input_only_record(r, "test_eval_50") for r in test_eval_50],
    )
    write_jsonl(
        gold_dir / "test_eval_50_auto_reference_gold.jsonl",
        [gold_only_record(r, "test_eval_50") for r in test_eval_50],
    )

    # Three automatic reference tracks. The tier-filtered tracks are subsets, so report
    # them as subset-agreement evaluations rather than complete recall denominators.
    tier_sets = {
        "text_and_field_corroborated": {"A1_TEXT_AND_STRUCTURED_FIELD_CORROBORATED"},
        "structured_field_corroborated": {"A1_TEXT_AND_STRUCTURED_FIELD_CORROBORATED", "A2_STRUCTURED_FIELD_MATCH_TEXT_LITERAL_NOT_FOUND"},
    }
    for track_name, allowed_tiers in tier_sets.items():
        write_jsonl(
            gold_dir / f"test_eval_50_{track_name}_reference_subset.jsonl",
            [filtered_gold_record(r, "test_eval_50", allowed_tiers, track_name) for r in test_eval_50],
        )
    write_csv(
        split_dir / "test_eval_50病例清单.csv",
        [
            {
                "sample_id": r["sample_id"],
                "case_id": r["case_id"],
                "reference_triple_count": len(r["auto_gold_reference"]["triples"]),
                "relations_covered": "；".join(sorted({t["predicate"] for t in r["auto_gold_reference"]["triples"]})),
            }
            for r in test_eval_50
        ],
        ["sample_id", "case_id", "reference_triple_count", "relations_covered"],
    )

    # Summary and audit report
    issue_notes = []
    if align_tier_counts.get("A4_NO_LITERAL_MATCH_ABOX_REFERENCE_ONLY", 0):
        issue_notes.append("存在原文未命中客体词面的自动参考关系；它们来自结构化参考图谱，不可解释为原文直接表述。")
    if align_tier_counts.get("A2_STRUCTURED_FIELD_MATCH_TEXT_LITERAL_NOT_FOUND", 0):
        issue_notes.append("部分关系只与结构化字段自动对齐，原文没有词面命中；保留为结构化参考标签并标为 A2，不宣称是显式文本事实。")
    issue_notes.append("所有参考 Gold 均自动从版本固定的 OWL/V5 ABox 生成；A1–A4 是自动文本证据分层，不是人工语义审核结果。论文中须将主结果表述为与结构化参考图谱的一致性。")
    issue_notes.append("数据集按医案划分，保证同一医案关系不跨 split；但标准医学实体可跨不同医案重复，因此不是实体完全不相交划分。")
    issue_notes.append("本构建任务评价三元组事实正确性与类型级 Schema 合规性。")

    report = {
        "project": "XAMCO 本体 Schema 约束的新安医学古籍医案知识图谱构建基准",
        "version": "V4_auto_gold_with_provenance_tiers_build_1",
        "status": "AUTO_GOLD_BUILT_WITH_PROVENANCE_TIERS",
        "generated_at": now_iso(),
        "inputs": {
            "owl": str(OWL_PATH),
            "owl_sha256": owl_hash,
            "owl_triples": len(owl_graph),
            "abox_json": str(ABOX_JSON_PATH),
            "abox_json_sha256": abox_hash,
            "excel": str(EXCEL_PATH),
            "excel_sha256": excel_hash,
            "excel_sheet": EXCEL_SHEET,
        },
        "schema": {
            "class_count": schema["class_count"],
            "class_hierarchy": schema["class_hierarchy"],
            "object_property_count": schema["object_property_count"],
            "relations_used_in_case_graph": sorted(CASE_RELATIONS | {"hasHerbComponent"}),
            "schema_relations_without_case_gold_by_design": ["hasAssociatedSourceBook"],
        },
        "dataset": {
            "case_count": len(auto_reference_records),
            "reference_triple_count": sum(len(r["auto_gold_reference"]["triples"]) for r in auto_reference_records),
            "reference_entity_node_mentions": sum(len(r["auto_gold_reference"]["entities"]) for r in auto_reference_records),
            "reference_triples_by_relation": dict(sorted(rel_counts.items())),
            "cases_by_triple_count": {str(k): v for k, v in sorted(triple_count_dist.items())},
            "schema_pattern_count": len(schema_pattern_rows),
            "schema_pattern_distribution": [
                {"subject_type": st, "relation": rel, "object_type": ot, "count": n}
                for (st, rel, ot), n in sorted(pattern_counter.items())
            ],
            "split_seed": RANDOM_SEED,
            "split_ratios_target": {"train": TRAIN_RATIO, "validation": VALIDATION_RATIO, "test": 1 - TRAIN_RATIO - VALIDATION_RATIO},
            "split_stats": split_stats,
            "test_eval_subset": {
                "case_count": len(test_eval_50),
                "reference_triple_count": sum(len(r["auto_gold_reference"]["triples"]) for r in test_eval_50),
                "unique_relations_covered": len({t["predicate"] for r in test_eval_50 for t in r["auto_gold_reference"]["triples"]}),
                "selected_case_ids": sorted(test_eval_50_ids),
                "selection_rule": "test split 内确定性贪心优先覆盖关系类型，随后固定种子补足至最多50例；不按Gold输出模型。",
            },
        },
        "alignment_audit": {
            "reference_triple_count": len(alignment_rows),
            "automatic_text_support_tier_counts": dict(sorted(align_tier_counts.items())),
            "text_and_field_corroborated_reference_count": align_tier_counts.get("A1_TEXT_AND_STRUCTURED_FIELD_CORROBORATED", 0),
            "structured_field_corroborated_reference_count": align_tier_counts.get("A1_TEXT_AND_STRUCTURED_FIELD_CORROBORATED", 0) + align_tier_counts.get("A2_STRUCTURED_FIELD_MATCH_TEXT_LITERAL_NOT_FOUND", 0),
            "manual_review_required_for_build": False,
            "automatic_alignment_status": "COMPLETED_BY_DETERMINISTIC_RULES",
            "gold_semantic_validation": "NOT_CLAIMED; reference facts are sourced from XAMCO V2 OWL/V5 ABox; automatic text tiers are corroboration signals, not human-verified semantic judgments",
            "explicit_domain_range_audit_counts": dict(sorted(schema_constraint_counts.items())),
            "important_note": "词面命中不等于语义证据；结构化字段匹配不等于原文明确陈述。每条三元组保留 OWL/ABox 来源、关系端点类型与自动文本/字段证据层级；不把自动词面匹配宣称为人工语义确认。",
        },
        "evaluation_design": {
            "primary_task": "weakly_supervised_medical_case_text_to_schema_constrained_knowledge_graph",
            "input": "原始医案文本 + XAMCO 类层级/对象属性 Schema；参考图谱由独立的版本固定 OWL/V5 ABox 生成并与模型输入物理隔离",
            "output": "实体节点 + (subject, relation, object) triples + each triple's (subject_type, relation, object_type) schema pattern",
            "triple_level_metrics": ["与完整自动参考图谱的一致性：entity/triple Precision/Recall/Micro-F1、Macro-F1、per-relation F1", "A1/A2证据分层下的分层一致性指标"],
            "schema_level_metrics": ["合法关系使用率", "实体类型 Exact Accuracy", "层级祖先兼容率", "显式 Domain/Range 违反率（仅在 OWL 已显式声明且可直接判断时计算）", "三元组与类型级 Schema 对齐率"],
            "hierarchy_metric_note": "每个实体 Gold 同时保留最具体类型、祖先类型闭包和层级路径；正式评价时同时报告精确类型匹配和层级兼容情况，不把只预测到宽泛祖先类当成与具体叶节点完全等价。",
        },
        "notes": issue_notes,
        "output_dir": str(RUN_DIR),
    }
    write_json(RUN_DIR / "00_构建审计报告.json", report)
    readme = f"""# XAMCO 本体 Schema 约束医学知识图谱构建基准 V4（自动 Gold + 层级 Schema）
## 当前输出状态

**{report['status']}**。自动 Gold 已从版本固定的 OWL/V5 ABox 生成并通过结构一致性审计；逐条人工审核不是构建前置条件。文本词面和结构化字段对齐信号按规则分层输出，独立于 Gold 的来源身份。

## 数据范式

`医案原文 + XAMCO Schema -> 医学实体与关系三元组 + 类型级 Schema`。

借鉴 OSKGC 的文本、三元组、Schema 对齐思想，保留新安医学领域语义，不复制 OSKGC 的规模和任务细节。

## 目录

- `01_XAMCO_Schema/XAMCO_v2_ontology_schema.json`：从新版 OWL 提取的类、直接父类、多继承路径/祖先闭包、对象属性、显式 Domain/Range 与定义。父子关系以 OWL 实际断言为准，不凭类列表顺序推断；并核验 Herb、Prescription 是独立顶层类。
- `02_自动证据对齐与来源追踪/XAMCO_v2_自动Gold三元组证据对齐.csv`：逐三元组自动证据对齐表。每条事实记录 `gold_label_basis`、`automatic_text_support_tier`、结构化字段来源、词面匹配信号及可自动判定的显式 Domain/Range 合规状态；不设置人工审核阻塞。
- `02_自动证据对齐与来源追踪/XAMCO_v2_类型级Schema模式统计.csv`：每条关系对应的类型级 `(subject_type, relation, object_type)` 模式、类型层级路径及频数。
- `03_病例级自动Gold基准/`：病例级自动 Gold 参考标签 文件；标签来自当前 V5 ABox，用于图谱重构参考；文本证据强度分层独立记录。
- `04_模型输入_无Gold/`：模型输入文件，仅含原文和完整层级 Schema，不含Gold 答案；额外提供 `test_eval_50_model_input.jsonl` 作为紧凑评价参考集。
- `05_Gold评分密钥_不得提交模型/`：自动 Gold 参考标签 单独保存，严禁与模型输入合并。
- `06_数据划分与统计/`：病例级划分、关系频数、每病例三元组数和 Test 50 例清单。

## 自动 Gold 来源与证据分层

- `AUTO_GOLD` 的事实来源是版本固定的 `XAMCO_complete_v2.owl` 中实际存在的关系断言，并与 V5 ABox 进行 ID 映射；所有关系端点必须存在、类型必须属于经核验类层级，且关系三元组必须在 OWL 中确实存在。
- 每条关系自动分为 A1/A2/A3/A4：A1=客体词面命中原文且与对应结构化字段匹配；A2=结构化字段匹配但原文未命中客体词面；A3=原文词面命中但对应结构化字段未确认；A4=没有客体词面命中。分层是确定性证据描述，不是人工语义判断。
- `test_eval_50_auto_reference_gold.jsonl` 是完整结构化参考图谱；`text_and_field_corroborated_reference_subset.jsonl` 与 `structured_field_corroborated_reference_subset.jsonl` 是证据分层子集。子集用于报告“与该参考子集的一致性”，不能把它们的召回率解释为完整原文事实召回率。
- 无需逐条人工审核才能生成/运行基准。论文中应明确这是结构化资源驱动的自动参考 Gold / 弱监督文本对齐基准，而非已人工验证的原文事实全集。

## 划分

固定随机种子 {RANDOM_SEED}，按医案级划分，目标比例 70/10/20。实际数量见 `00_构建审计报告.json`。同一医案的所有三元组只属于一个 split；跨医案重复出现的标准概念/药物可能同时存在于不同 split，因此这不是实体完全不相交划分。

## 重要的质量门槛

1. `A1_TEXT_AND_STRUCTURED_FIELD_CORROBORATED` 表示原文词面与结构化字段双重对齐，但不代表经过独立人工语义确认。
2. `A2`–`A4` 表示较弱的原文词面证据；不能宣称它们已由原文直接表达。
3. 医案 `hasSourceBook` 与医家 `hasAssociatedSourceBook` 严格区分。
4. 正式结果须明确解释为与自动结构化参考图谱的一致性；不得宣称自动 Gold 已完成独立人工语义验证。
5. 推荐主指标：三元组 Micro-F1、Macro-F1、分关系 F1、实体规范化匹配；类型指标同时报告最具体类型 Exact Accuracy 和层级祖先兼容率；Schema 指标独立报告合法关系使用率及可判定的 Domain/Range 违反率。
6. 层级有实际评价作用：子类继承祖先类，但宽泛祖先类预测不等同于正确预测叶节点类型；Herb 和 Prescription 明确作为独立顶层类处理。
7. 不直接使用 OSKGC 的 Structural Similarity (SS)，因为 XAMCO 的医学关系结构不是其 DBpedia 类型层级，需另行论证后才能设计迁移指标。
"""
    readme_path = RUN_DIR / "README_先看这里.md"
    with readme_path.open("x", encoding="utf-8") as f:
        f.write(readme)
    print("\n" + "=" * 88)
    print("层级 Schema 自动 Gold 基准构建完成（自动证据分层已生成，不要求人工审核）")
    print("=" * 88)
    print(f"Schema Classes：{schema['class_count']}")
    print(f"Schema 层级核验：{schema['class_hierarchy']['status']}；节点（含 owl:Thing）：{schema['class_hierarchy']['node_count_including_root']}")
    print(f"Schema ObjectProperties：{schema['object_property_count']}")
    print(f"病例级样本：{len(auto_reference_records)}")
    print(f"自动 Gold 参考三元组：{report['dataset']['reference_triple_count']}")
    print(f"类型级 Schema 模式：{len(schema_pattern_rows)}")
    print(f"自动证据对齐行：{len(alignment_rows)}")
    print(f"紧凑 Test 评价参考：{len(test_eval_50)} 例 / {sum(len(r['auto_gold_reference']['triples']) for r in test_eval_50)} 条自动参考三元组")
    print("\n划分：")
    for split_name, stats in split_stats.items():
        print(f"  {split_name}: cases={stats['case_count']}, triples={stats['triple_count']}, relations={stats['unique_relations_covered']}")
    print("\n对齐审计分层：")
    for tier, count in sorted(align_tier_counts.items()):
        print(f"  {tier}: {count}")
    print(f"\n输出目录：{RUN_DIR}")
    print(f"审计报告：{RUN_DIR / '00_构建审计报告.json'}")
    print(f"自动证据对齐表：{audit_dir / 'XAMCO_v2_自动Gold三元组证据对齐.csv'}")
    print(f"模型输入（无 Gold）：{input_dir}")
    print(f"自动 Gold 评分密钥：{gold_dir}（不可提交模型）")
    print("状态：AUTO_GOLD_BUILT_WITH_PROVENANCE_TIERS")
    return 0
if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("用户中断。", file=sys.stderr)
        sys.exit(130)
