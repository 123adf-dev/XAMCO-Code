"""
功能：
基于新安医学古籍医案结构化数据资源，构建基础Instruction数据集。
输入文件：
H:\\LAB\\pri-data\\primiary data\\pri_data.xlsx
输出目录：
H:\\LAB\\out-data\\out(build_data)\\XAMCO_Instruction_Dataset\\001_构建基础Instruction数据集
"""
import os
import json
import pandas as pd
# 1. 文件路径配置
INPUT_FILE = r"H:\LAB\pri-data\primiary data\pri_data.xlsx"
OUTPUT_DIR = r"H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\001_构建基础Instruction数据集"
# 创建输出目录
os.makedirs(OUTPUT_DIR, exist_ok=True)
# 2. 读取Excel数据
print("=" * 70)
print("开始读取Excel数据...")
df = pd.read_excel(INPUT_FILE)
print(f"读取医案数量：{len(df)}")
# 3. 字段完整性检查
required_fields = [
    "序号",
    "ID",
    "医案名",
    "医家",
    "出处",
    "疾病",
    "药物",
    "症状",
    "治则治法",
    "治则",
    "治法",
    "脉象",
    "处方",
    "原始证候",
    "证候",
    "病因病机",
    "舌象",
    "原始医案"
]
for field in required_fields:
    if field not in df.columns:
        raise ValueError(f"Excel缺少字段：{field}")
print("字段检查完成")
# 4. 数据处理函数
def clean_value(value):
    """数据清洗函数，对空值进行统一处理，不删除缺失信息。"""
    if pd.isna(value):
        return "未记录"
    return str(value).strip()
def get_final_syndrome(row):
    """获取最终证候。原始证候与证候互斥，优先使用原始证候，否则使用标准证候。"""
    if pd.notna(row["原始证候"]):
        return str(row["原始证候"]).strip()
    return str(row["证候"]).strip()
def get_final_treatment(row):
    """获取最终治则治法。优先使用治则治法，否则使用 治则 + 治法。"""
    if pd.notna(row["治则治法"]):
        return str(row["治则治法"]).strip()
    treatment = []
    if pd.notna(row["治则"]):
        treatment.append(str(row["治则"]).strip())
    if pd.notna(row["治法"]):
        treatment.append(str(row["治法"]).strip())
    return "；".join(treatment)
def get_clinical_manifestation(row):
    """构建临床表现信息（症状、舌象、脉象）。"""
    return {
        "症状": clean_value(row["症状"]),
        "舌象": clean_value(row["舌象"]),
        "脉象": clean_value(row["脉象"])
    }
# 5. Instruction样本创建函数
dataset = []
def create_sample(task_type, instruction, input_data, output_data, row):
    """创建单条Instruction样本。"""
    sample = {
        "id": str(row["ID"]),
        "task_type": task_type,
        "instruction": instruction,
        "input": input_data,
        "output": output_data,
        "metadata": {
            "医案ID": str(row["ID"]),
            "医案名": clean_value(row["医案名"]),
            "医家": clean_value(row["医家"]),
            "出处": clean_value(row["出处"])
        }
    }
    dataset.append(sample)
# 6. 构建Instruction任务数据
print("=" * 70)
print("开始构建Instruction任务...")
for _, row in df.iterrows():
    final_syndrome = get_final_syndrome(row)
    final_treatment = get_final_treatment(row)
    clinical_manifestation = get_clinical_manifestation(row)
    # Task 01: 医案结构化理解
    create_sample(
        task_type="医案结构化理解",
        instruction="根据古籍医案文本提取结构化医学信息。",
        input_data={"原始医案": clean_value(row["原始医案"])},
        output_data={
            "疾病": clean_value(row["疾病"]),
            "临床表现信息": clinical_manifestation,
            "证候": final_syndrome,
            "病因病机": clean_value(row["病因病机"]),
            "治则治法": final_treatment,
            "处方": clean_value(row["处方"]),
            "药物": clean_value(row["药物"])
        },
        row=row
    )
    # Task 02: 临床表现信息抽取
    create_sample(
        task_type="临床表现信息抽取",
        instruction="根据古籍医案文本提取患者症状、舌象和脉象等临床表现信息。",
        input_data={"原始医案": clean_value(row["原始医案"])},
        output_data={"临床表现信息": clinical_manifestation},
        row=row
    )
    # Task 03: 疾病识别
    create_sample(
        task_type="疾病识别",
        instruction="根据古籍医案文本识别患者疾病信息。",
        input_data={"原始医案": clean_value(row["原始医案"])},
        output_data={"疾病": clean_value(row["疾病"])},
        row=row
    )
    # Task 04: 证候生成
    create_sample(
        task_type="证候生成",
        instruction="根据患者疾病、症状、舌象、脉象等临床表现信息及病因病机判断证候。",
        input_data={
            "疾病": clean_value(row["疾病"]),
            "临床表现信息": clinical_manifestation,
            "病因病机": clean_value(row["病因病机"])
        },
        output_data={"证候": final_syndrome},
        row=row
    )
    # Task 05: 病因病机生成
    create_sample(
        task_type="病因病机生成",
        instruction="根据患者疾病、症状、舌象、脉象等临床表现信息，以及证候、治则治法和方药信息分析病因病机。",
        input_data={
            "疾病": clean_value(row["疾病"]),
            "临床表现信息": clinical_manifestation,
            "证候": final_syndrome,
            "治则治法": final_treatment,
            "处方": clean_value(row["处方"]),
            "药物": clean_value(row["药物"])
        },
        output_data={"病因病机": clean_value(row["病因病机"])},
        row=row
    )
    # Task 06: 治则治法生成
    create_sample(
        task_type="治则治法生成",
        instruction="根据患者疾病、症状、舌象、脉象等临床表现信息，以及证候、病因病机和方药信息判断治则治法。",
        input_data={
            "疾病": clean_value(row["疾病"]),
            "临床表现信息": clinical_manifestation,
            "证候": final_syndrome,
            "病因病机": clean_value(row["病因病机"]),
            "处方": clean_value(row["处方"]),
            "药物": clean_value(row["药物"])
        },
        output_data={"治则治法": final_treatment},
        row=row
    )
    # Task 07: 处方药物关系
    create_sample(
        task_type="处方药物关系",
        instruction="根据处方信息识别对应药物组成。",
        input_data={"处方": clean_value(row["处方"])},
        output_data={"药物": clean_value(row["药物"])},
        row=row
    )
    # Task 08: 医案溯源识别
    create_sample(
        task_type="医案溯源识别",
        instruction="根据古籍医案文本识别医家及出处信息。",
        input_data={"原始医案": clean_value(row["原始医案"])},
        output_data={
            "医家": clean_value(row["医家"]),
            "出处": clean_value(row["出处"])
        },
        row=row
    )
    # Task 09: 医案摘要生成
    create_sample(
        task_type="医案摘要生成",
        instruction="根据古籍医案文本生成结构化医学摘要。",
        input_data={"原始医案": clean_value(row["原始医案"])},
        output_data={
            "疾病": clean_value(row["疾病"]),
            "临床表现信息": clinical_manifestation,
            "证候": final_syndrome,
            "病因病机": clean_value(row["病因病机"]),
            "治则治法": final_treatment,
            "处方": clean_value(row["处方"])
        },
        row=row
    )
print(f"Instruction生成完成，共 {len(dataset)} 条")
# 7. 保存JSON数据
json_file = os.path.join(OUTPUT_DIR, "XAMCO基础Instruction数据集.json")
with open(json_file, "w", encoding="utf-8") as f:
    json.dump(dataset, f, ensure_ascii=False, indent=4)
print("JSON保存完成")
# 8. 保存Excel数据
excel_file = os.path.join(OUTPUT_DIR, "XAMCO基础Instruction数据集.xlsx")
excel_df = pd.DataFrame(dataset)
excel_df.to_excel(excel_file, index=False)
print("Excel保存完成")
# 9. 任务统计
task_statistics = excel_df["task_type"].value_counts().reset_index()
task_statistics.columns = ["任务类型", "数量"]
task_statistics.to_excel(
    os.path.join(OUTPUT_DIR, "任务数量统计.xlsx"),
    index=False
)
# 10. 数据集构建日志
log_file = os.path.join(OUTPUT_DIR, "001_基础Instruction数据集构建报告.txt")
with open(log_file, "w", encoding="utf-8") as f:
    f.write("新安医学古籍医案基础Instruction数据集构建报告\n")
    f.write("=" * 60 + "\n\n")
    f.write(f"原始医案数量：{len(df)}\n")
    f.write(f"Instruction数量：{len(dataset)}\n\n")
    f.write("任务类型统计：\n")
    for _, item in task_statistics.iterrows():
        f.write(f"{item['任务类型']}：{item['数量']}\n")
    f.write("\n字段处理规则：\n")
    f.write("1. 症状、舌象、脉象统一作为临床表现信息。\n")
    f.write("2. 最终证候由原始证候和标准证候按互斥规则生成。\n")
    f.write("3. 最终治则治法由治则治法或治则+治法生成。\n")
    f.write("4. 未进行人工补全舌象和脉象缺失信息。\n")
    f.write("5. 未加入本体和知识图谱信息。\n")
print("=" * 70)
print("001_基础Instruction数据集构建完成")
print(f"输出目录：{OUTPUT_DIR}")
print("=" * 70)
'''
======================================================================
开始读取Excel数据...
读取医案数量：312
字段检查完成
======================================================================
开始构建Instruction任务...
Instruction生成完成，共 2808 条
JSON保存完成
Excel保存完成
======================================================================
001_基础Instruction数据集构建完成
输出目录：H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\001_构建基础Instruction数据集
======================================================================
'''