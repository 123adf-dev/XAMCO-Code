"""001｜55则病例随机抽样
功能：从 pri_data.xlsx 的 001 工作表按唯一医案 ID 随机抽取 55 则，
输出带有完整原始字段、抽样说明与可复现随机种子的 Excel 清单。
代码：H:\\LAB\\demo\\build_data\\XAMCO_Instruction_Dataset\\evaulate_data\\001_55则病例随机抽样.py
输出：H:\\LAB\\out-data\\out(build_data)\\XAMCO_Instruction_Dataset\\evaulate_data\\001_55则病例随机抽样\\55则病例随机抽样清单.xlsx
说明：输出文件一旦存在，脚本将拒绝覆盖，以防后续误运行导致抽样清单变化。
"""
from __future__ import annotations

import argparse
import random
import sys
from datetime import datetime
from pathlib import Path
try:
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.worksheet.table import Table, TableStyleInfo
except ImportError as exc:  # 在用户环境缺少依赖时提供明确提示
    print("错误：当前 Python 环境缺少 openpyxl。请先运行：python -m pip install openpyxl")
    raise SystemExit(2) from exc
# ============================== 固定配置 ==============================
SOURCE_EXCEL = Path(r"H:\LAB\pri-data\primiary data\pri_data.xlsx")
SOURCE_SHEET = "001"
CODE_ROOT = Path(r"H:\LAB\demo\build_data\XAMCO_Instruction_Dataset\evaulate_data")
OUTPUT_ROOT = Path(r"H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data")
OUTPUT_SUBDIR_NAME = "001_55则病例随机抽样"
OUTPUT_FILENAME = "55则病例随机抽样清单.xlsx"
SAMPLE_SIZE = 55
EXPECTED_POPULATION_SIZE = 312
RANDOM_SEED = 42
ID_FIELD = "ID"
# 这些列保留完整原始内容；其他原始列也会一并输出。
PREFERRED_WIDTHS = {
    "抽样序号": 10,
    "源Excel行号": 12,
    "序号": 10,
    "ID": 20,
    "医案名": 28,
    "医家": 18,
    "出处": 30,
    "疾病": 20,
    "药物": 32,
    "症状": 38,
    "治则治法": 30,
    "治则": 24,
    "治法": 24,
    "脉象": 24,
    "处方": 36,
    "原始证候": 30,
    "证候": 30,
    "病因病机": 38,
    "舌象": 24,
    "原始医案": 52,
}
LONG_TEXT_FIELDS = {"症状", "药物", "治则治法", "处方", "原始证候", "证候", "病因病机", "原始医案"}
def normalized_header(value: object) -> str:
    return "" if value is None else str(value).strip()
def is_blank(value: object) -> bool:
    return value is None or (isinstance(value, str) and value.strip() == "")
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="从 pri_data.xlsx 的 001 工作表随机抽取 55 则唯一医案。")
    parser.add_argument("--source-excel", default=str(SOURCE_EXCEL), help="源 Excel 路径；默认使用项目固定路径")
    parser.add_argument("--source-sheet", default=SOURCE_SHEET, help="源工作表名称，默认 001")
    parser.add_argument("--output-dir", default=str(OUTPUT_ROOT / OUTPUT_SUBDIR_NAME), help="抽样结果目录")
    parser.add_argument("--seed", type=int, default=RANDOM_SEED, help="随机种子；默认 42，保证结果可复现")
    return parser.parse_args()
def load_case_records(source_path: Path, sheet_name: str) -> tuple[list[str], list[dict[str, object]], int]:
    if not source_path.is_file():
        raise FileNotFoundError(f"找不到源 Excel：{source_path}")
    source_wb = load_workbook(filename=str(source_path), read_only=True, data_only=True)
    try:
        if sheet_name not in source_wb.sheetnames:
            raise ValueError(f"源工作簿不存在工作表 {sheet_name!r}；现有工作表：{source_wb.sheetnames}")
        ws = source_wb[sheet_name]

        raw_headers = [cell.value for cell in ws[1]]
        while raw_headers and is_blank(raw_headers[-1]):
            raw_headers.pop()
        headers = [normalized_header(value) for value in raw_headers]
        if not headers:
            raise ValueError("源工作表第 1 行为空，无法识别字段名。")
        if any(not header for header in headers):
            raise ValueError("源工作表表头中存在空字段名，请先检查第 1 行。")
        if len(set(headers)) != len(headers):
            duplicates = sorted({h for h in headers if headers.count(h) > 1})
            raise ValueError(f"源工作表存在重复字段名：{duplicates}")
        if ID_FIELD not in headers:
            raise ValueError(f"源工作表缺少必需字段 {ID_FIELD!r}；实际字段：{headers}")

        records: list[dict[str, object]] = []
        seen_ids: set[str] = set()
        id_col_index = headers.index(ID_FIELD)

        for excel_row_number, row_values in enumerate(
            ws.iter_rows(min_row=2, max_col=len(headers), values_only=True), start=2
        ):
            if all(is_blank(value) for value in row_values):
                continue

            values = list(row_values[: len(headers)])
            case_id_raw = values[id_col_index]
            if is_blank(case_id_raw):
                raise ValueError(f"源工作表第 {excel_row_number} 行有数据但 ID 为空，不能安全抽样。")

            case_id = str(case_id_raw).strip()
            if case_id in seen_ids:
                raise ValueError(f"源工作表存在重复医案 ID：{case_id!r}（至少重复到第 {excel_row_number} 行）。")
            seen_ids.add(case_id)
            values[id_col_index] = case_id  # 确保 ID 以字符串写入输出 Excel

            record = dict(zip(headers, values))
            record["_source_excel_row"] = excel_row_number
            records.append(record)

        if len(records) != EXPECTED_POPULATION_SIZE:
            raise ValueError(
                f"源数据有效病例数为 {len(records)}，与项目预期的 {EXPECTED_POPULATION_SIZE} 则不一致。"
                "为避免从错误版本或错误工作表抽样，程序已停止；请先核对源 Excel。"
            )
        return headers, records, len(records)
    finally:
        source_wb.close()


def style_header(ws, row_number: int, start_col: int, end_col: int) -> None:
    header_fill = PatternFill("solid", fgColor="1F4E78")
    header_font = Font(name="等线", size=10, bold=True, color="FFFFFF")
    bottom_side = Side(style="thin", color="D9E2F3")
    for col in range(start_col, end_col + 1):
        cell = ws.cell(row=row_number, column=col)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = Border(bottom=bottom_side)
    ws.row_dimensions[row_number].height = 30


def write_sample_workbook(
    output_path: Path,
    source_path: Path,
    sheet_name: str,
    headers: list[str],
    sampled_records: list[dict[str, object]],
    population_size: int,
    seed: int,
) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "55则抽样清单"
    ws.sheet_view.showGridLines = False

    output_headers = ["抽样序号", "源Excel行号", *headers]
    ws.append(output_headers)

    thin_grey = Side(style="thin", color="D9E1F2")
    for sample_index, record in enumerate(sampled_records, start=1):
        source_row_number = int(record["_source_excel_row"])
        row_values = [sample_index, source_row_number]
        row_values.extend(record.get(header) for header in headers)
        ws.append(row_values)

        output_row = ws.max_row
        for col_index, value in enumerate(row_values, start=1):
            cell = ws.cell(row=output_row, column=col_index)
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = Border(bottom=thin_grey)
            if isinstance(value, str):
                # 防止原始文本以“=”开头时被 Excel 当成公式。
                cell.data_type = "s"
            if output_headers[col_index - 1] == ID_FIELD:
                cell.number_format = "@"
        ws.row_dimensions[output_row].height = 42

    style_header(ws, 1, 1, len(output_headers))
    ws.freeze_panes = "E2"  # 固定表头、抽样序号、源Excel行号、源表序号/ID附近关键列
    ws.auto_filter.ref = ws.dimensions
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.page_setup.orientation = "landscape"
    ws.sheet_properties.outlinePr.summaryBelow = True

    for col_index, column_name in enumerate(output_headers, start=1):
        width = PREFERRED_WIDTHS.get(column_name, 18)
        ws.column_dimensions[chr(64 + col_index) if col_index <= 26 else _excel_col_letter(col_index)].width = width

    # 添加 Excel 表格，便于筛选和排序。
    last_col = _excel_col_letter(len(output_headers))
    table = Table(displayName="RandomSample55Cases", ref=f"A1:{last_col}{ws.max_row}")
    table.tableStyleInfo = TableStyleInfo(
        name="TableStyleMedium2",
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=True,
        showColumnStripes=False,
    )
    ws.add_table(table)

    # 抽样说明工作表，记录抽样依据与可复现参数。
    meta = wb.create_sheet("抽样说明")
    meta.sheet_view.showGridLines = False
    meta.append(["项目", "值", "说明"])
    metadata_rows = [
        ["任务编号", "001", "001阶段：55则病例随机抽样"],
        ["源文件", str(source_path), "抽样母体来自用户指定的 pri_data.xlsx"],
        ["源工作表", sheet_name, "按工作表中的唯一医案 ID 抽样"],
        ["抽样字段", ID_FIELD, "以医案 ID 为抽样单位，不从 2,808 条任务记录中直接抽取"],
        ["母体病例数", population_size, "程序已检查有效记录数及 ID 唯一性"],
        ["目标抽样数", SAMPLE_SIZE, "无放回简单随机抽样"],
        ["随机种子", seed, "固定随机种子，便于复现同一抽样结果"],
        ["抽样方法", "random.Random(seed).sample", "从 312 则唯一医案中无放回抽取 55 则"],
        ["抽样执行时间", datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "执行本脚本的本机时间"],
        ["抽样顺序", "按随机抽取顺序编号 1–55", "抽样序号不是源 Excel 原始序号"],
        ["冻结规则", "本清单生成后固定使用", "脚本发现目标文件已存在时会停止，不自动覆盖或重新抽样"],
        ["输出文件", str(output_path), "后续任务筛选以本文件中的 55 个 ID 为准"],
    ]
    for row in metadata_rows:
        meta.append(row)
    style_header(meta, 1, 1, 3)
    meta.freeze_panes = "A2"
    meta.column_dimensions["A"].width = 20
    meta.column_dimensions["B"].width = 72
    meta.column_dimensions["C"].width = 66
    for row_num in range(2, meta.max_row + 1):
        meta.row_dimensions[row_num].height = 34
        for col_num in range(1, 4):
            cell = meta.cell(row=row_num, column=col_num)
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = Border(bottom=thin_grey)
            if col_num == 1:
                cell.font = Font(name="等线", size=10, bold=True, color="1F1F1F")

    wb.properties.title = "55则病例随机抽样清单"
    wb.properties.subject = "XAMCO基础Instruction数据集后续LLM任务验证的病例抽样清单"
    wb.properties.creator = "XAMCO Instruction Dataset project"
    wb.save(output_path)
    wb.close()


def _excel_col_letter(col_index: int) -> str:
    result = ""
    n = col_index
    while n:
        n, remainder = divmod(n - 1, 26)
        result = chr(65 + remainder) + result
    return result


def verify_output(output_path: Path, expected_rows: int = SAMPLE_SIZE) -> None:
    check_wb = load_workbook(filename=str(output_path), read_only=True, data_only=True)
    try:
        if "55则抽样清单" not in check_wb.sheetnames or "抽样说明" not in check_wb.sheetnames:
            raise RuntimeError(f"输出工作簿工作表不完整：{check_wb.sheetnames}")
        check_ws = check_wb["55则抽样清单"]
        rows = list(check_ws.iter_rows(min_row=2, values_only=True))
        if len(rows) != expected_rows:
            raise RuntimeError(f"输出清单记录数为 {len(rows)}，预期为 {expected_rows}。")
        headers = [cell.value for cell in check_ws[1]]
        id_index = headers.index(ID_FIELD)
        ids = [str(row[id_index]).strip() for row in rows if row[id_index] is not None]
        if len(ids) != expected_rows or len(set(ids)) != expected_rows:
            raise RuntimeError("输出清单的 ID 数量不正确或存在重复 ID。")
    finally:
        check_wb.close()


def main() -> int:
    args = parse_args()
    source_path = Path(args.source_excel)
    output_dir = Path(args.output_dir)
    output_path = output_dir / OUTPUT_FILENAME

    # 防止误运行而改变已冻结的病例样本。
    if output_path.exists():
        print("停止：抽样清单文件已经存在，为保护已冻结样本，程序不会覆盖或重新抽样。")
        print(f"现有文件：{output_path}")
        print("如确需重新抽样，请先手动备份现有清单，再明确调整输出文件名或输出目录。")
        return 2

    try:
        print("[1/4] 读取源 Excel 并检查病例 ID……")
        headers, records, population_size = load_case_records(source_path, args.source_sheet)
        if population_size < SAMPLE_SIZE:
            raise ValueError(f"母体仅有 {population_size} 则病例，少于目标抽样数 {SAMPLE_SIZE}。")

        print(f"[2/4] 母体检查通过：{population_size} 则病例，ID 均非空且唯一。")
        print(f"[3/4] 使用随机种子 {args.seed} 无放回随机抽取 {SAMPLE_SIZE} 则病例……")
        sampled_records = random.Random(args.seed).sample(records, SAMPLE_SIZE)

        output_dir.mkdir(parents=True, exist_ok=True)
        print("[4/4] 写入 Excel 并复核输出记录……")
        write_sample_workbook(
            output_path=output_path,
            source_path=source_path,
            sheet_name=args.source_sheet,
            headers=headers,
            sampled_records=sampled_records,
            population_size=population_size,
            seed=args.seed,
        )
        verify_output(output_path)

        selected_ids = [str(record[ID_FIELD]) for record in sampled_records]
        print("\nPASS：55 则病例随机抽样完成，输出文件复核通过。")
        print(f"母体病例数：{population_size}")
        print(f"抽样病例数：{len(selected_ids)}")
        print(f"随机种子：{args.seed}")
        print(f"结果文件：{output_path}")
        print("本次抽样 ID（按抽样顺序）：")
        for number, case_id in enumerate(selected_ids, start=1):
            print(f"{number:02d}. {case_id}")
        print("\n请保留该清单作为后续 4 项任务筛选的唯一病例抽样依据；不要再次抽样。")
        return 0

    except Exception as exc:
        print(f"\nFAIL：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

'''
[1/4] 读取源 Excel 并检查病例 ID……
[2/4] 母体检查通过：312 则病例，ID 均非空且唯一。
[3/4] 使用随机种子 42 无放回随机抽取 55 则病例……
[4/4] 写入 Excel 并复核输出记录……

PASS：55 则病例随机抽样完成，输出文件复核通过。
母体病例数：312
抽样病例数：55
随机种子：42
结果文件：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\evaulate_data\001_55则病例随机抽样\55则病例随机抽样清单.xlsx
本次抽样 ID（按抽样顺序）：
4-1-347a
4-1-273a
4-1-300a
4-3-56a
4-3-22a
4-1-375a
4-4-8a
3-14-73a
4-6-9a
3-12-1a
3-14-83a
4-4-3a
4-4-4a
4-1-395a
4-5-14a
4-4-1a
3-14-108a
3-14-101a
4-3-83a
3-14-58a
4-1-316a
3-14-100a
4-7-3a
3-14-28a
3-11-27a
4-4-6a
4-6-2a
4-3-46a
4-3-49a
4-1-283a
4-1-390a
4-1-383a
3-14-40a
4-3-60a
4-5-9a
4-3-55a
3-11-28a
4-1-293a
4-3-27a
3-14-51a
3-11-32a
4-1-317a
3-14-102a
4-3-64a
3-11-41a
4-3-33a
4-1-393a
3-14-4a
4-3-65a
4-3-52a
4-1-351a
4-3-24a
4-4-10a
4-1-282a
3-11-8a


请保留该清单作为后续 4 项任务筛选的唯一病例抽样依据；不要再次抽样。

进程已结束,退出代码0

'''