"""
用途：
从实验结果目录中提取 full_test_summary.json 的关键字段，
生成便于人工审核的文本文件。
只读取原始 JSON，不修改、不覆盖任何实验结果。
"""
from pathlib import Path
import json
import re
# 该目录下应能递归找到各模型的 full_test_summary.json。
ROOT = Path(input("请输入实验结果根目录：").strip().strip('"'))
OUTPUT_NAME = "full_test_summary_关键字段核查.txt"
OUTPUT_PATH = ROOT / OUTPUT_NAME
# 排除大篇幅明细，优先保留整体汇总。
SKIP_PARTS = (
    "per_case",
    "per_relation",
    "raw_response",
    "raw_responses",
    "raw_output",
    "raw_outputs",
    "case_details",
    "relation_details",
)
# 重点关注的字段关键词。
KEY_PATTERN = re.compile(
    r"version|model|condition|schema|case|api|success|strict|format|"
    r"parse|json|graph|shape|integrity|reference|root|finish|truncat|"
    r"non.?empty|micro|macro|f1|precision|recall|align|domain|range|"
    r"type|entity|triple|token|completion|error|warning|pass|fail|"
    r"valid|invalid|violation|request|count|total|status|metric",
    re.IGNORECASE,
)
def short_value(value, limit=300):
    """将单个值转换为适合阅读的简短文本。"""
    text = json.dumps(
        value,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    if len(text) > limit:
        return text[:limit] + "...（已截短）"
    return text
def walk(obj, path, lines, depth=0):
    """提取重点字段，并记录较大的列表或对象的结构信息。"""
    if isinstance(obj, dict):
        keys = list(obj.keys())
        # 记录整体和较浅层级的对象结构，便于确认 JSON 的实际组织方式。
        if depth <= 2:
            shown_keys = keys[:40]
            suffix = " ..." if len(keys) > 40 else ""
            lines.append(
                f"{path or '<根节点>'} [对象；字段数={len(keys)}；"
                f"字段={shown_keys}{suffix}]"
            )
        for key, value in obj.items():
            current = f"{path}.{key}" if path else str(key)
            key_lower = str(key).lower()
            if any(part in key_lower for part in SKIP_PARTS):
                if isinstance(value, (list, dict)):
                    size = len(value)
                    lines.append(
                        f"{current} = <已略过明细；容器长度={size}>"
                    )
                continue
            if isinstance(value, dict):
                walk(value, current, lines, depth + 1)
            elif isinstance(value, list):
                # 小列表（例如 C0/C1/C2）继续检查。
                # 大列表只记录条数和示例结构，避免输出大量明细。
                if len(value) > 10:
                    detail = ""
                    if value and isinstance(value[0], dict):
                        detail = (
                            f"；首条记录字段={list(value[0].keys())[:30]}"
                        )
                    lines.append(
                        f"{current} = <列表；条数={len(value)}{detail}>"
                    )
                else:
                    lines.append(f"{current} = <列表；条数={len(value)}>")
                    for i, item in enumerate(value):
                        walk(item, f"{current}[{i}]", lines, depth + 1)

            else:
                if KEY_PATTERN.search(str(key)) or depth <= 1:
                    lines.append(
                        f"{current} = {short_value(value)}"
                    )
    elif isinstance(obj, list):
        if len(obj) > 10:
            lines.append(f"{path} = <列表；条数={len(obj)}>")
            return
        for i, item in enumerate(obj):
            walk(item, f"{path}[{i}]", lines, depth + 1)

    else:
        lines.append(f"{path} = {short_value(obj)}")
def main():
    if not ROOT.exists() or not ROOT.is_dir():
        raise FileNotFoundError(f"目录不存在或不是文件夹：{ROOT}")
    files = sorted(
        p for p in ROOT.rglob("full_test_summary.json")
        if p.name != OUTPUT_NAME
    )
    if not files:
        print("没有找到 full_test_summary.json。")
        print("请检查输入的目录是否包含模型实验结果子目录。")
        return
    output_lines = [
        "full_test_summary.json 关键字段核查",
        f"扫描目录：{ROOT}",
        f"找到文件数：{len(files)}",
        "=" * 80,
    ]
    for file_path in files:
        output_lines.append("")
        output_lines.append("#" * 80)
        output_lines.append(f"文件：{file_path}")
        output_lines.append("#" * 80)

        try:
            with file_path.open("r", encoding="utf-8-sig") as f:
                data = json.load(f)

            walk(data, "", output_lines)

        except Exception as exc:
            output_lines.append(
                f"读取失败：{type(exc).__name__}: {exc}"
            )

    OUTPUT_PATH.write_text(
        "\n".join(output_lines),
        encoding="utf-8",
    )
    print(f"检查完成：找到 {len(files)} 个 summary 文件。")
    print(f"核查结果已保存至：{OUTPUT_PATH}")
    print("原始 JSON 未修改。")
if __name__ == "__main__":
    main()