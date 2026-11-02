"""
功能：
    构建125条缺失病因病机医案的RAG-ICL目标输入表示。
用途：
    1. 作为后续Retriever检索目标文本；
    2. 作为LLM病因病机生成任务输入；
    3. 与009构建的187条完整病因病机案例库配套使用。
输入：
    /home/tengzhaohang/HQD/pri_data/病因病机data.xlsx
Sheet:
    缺失病因病机
输出：
    /home/tengzhaohang/HQD/out_data/out(病因病机填补)/
    011_缺失病因病机目标案例表示构建/
    011_缺失病因病机目标案例表示.xlsx
"""
import os
import pandas as pd

# 路径
input_file = "/home/tengzhaohang/HQD/pri_data/病因病机data.xlsx"
sheet_name = "缺失病因病机"

output_dir = "/home/tengzhaohang/HQD/out_data/out(病因病机填补)/011_缺失病因病机目标案例表示构建"
os.makedirs(output_dir, exist_ok=True)
output_file = os.path.join(output_dir, "011_缺失病因病机目标案例表示.xlsx")

# 空值处理
def clean_text(value):
    if pd.isna(value):
        return ""
    value = str(value).strip()
    if value.lower() == "nan":
        return ""
    return value

def clean_feature(value):
    """舌象、脉象等临床特征字段处理，空值转为未记录"""
    if pd.isna(value):
        return "未记录"
    value = str(value).strip()
    if value == "" or value.lower() == "nan":
        return "未记录"
    return value

# 证候统一：原始证候与专家证候互斥，原始证候优先
def get_syndrome(row):
    original = clean_text(row["原始证候"])
    expert = clean_text(row["证候"])
    if original != "":
        return original
    return expert

# 治则治法统一：治则治法存在则直接使用，否则使用 治则；治法
def get_treatment(row):
    treatment = clean_text(row["治则治法"])
    if treatment != "":
        return treatment

    principle = clean_text(row["治则"])
    method = clean_text(row["治法"])

    parts = []
    if principle != "":
        parts.append(principle)
    if method != "":
        parts.append(method)
    return "；".join(parts)

# Retriever_Text：用于Embedding检索
def build_retriever_text(row):
    syndrome = row["标准化证候"]
    treatment = row["标准化治则治法"]
    text = (
        f"【疾病】\n{clean_text(row['疾病'])}\n\n"
        f"【症状】\n{clean_text(row['症状'])}\n\n"
        f"【舌象】\n{clean_feature(row['舌象'])}\n\n"
        f"【脉象】\n{clean_feature(row['脉象'])}\n\n"
        f"【证候】\n{syndrome}\n\n"
        f"【治则治法】\n{treatment}\n\n"
        f"【处方】\n{clean_text(row['处方'])}\n\n"
        f"【药物】\n{clean_text(row['药物'])}"
    )
    return text

# LLM_Target_Text：用于LLM生成Prompt
def build_llm_target_text(row):
    syndrome = get_syndrome(row)
    treatment = get_treatment(row)
    text = (
        f"【医案信息】\n\n"
        f"医案名：\n{clean_text(row['医案名'])}\n\n"
        f"医家：\n{clean_text(row['医家'])}\n\n"
        f"出处：\n{clean_text(row['出处'])}\n\n"
        f"【疾病】\n{clean_text(row['疾病'])}\n\n"
        f"【症状】\n{clean_text(row['症状'])}\n\n"
        f"【舌象】\n{clean_feature(row['舌象'])}\n\n"
        f"【脉象】\n{clean_feature(row['脉象'])}\n\n"
        f"【证候】\n{syndrome}\n\n"
        f"【治则治法】\n{treatment}\n\n"
        f"【处方】\n{clean_text(row['处方'])}\n\n"
        f"【药物】\n{clean_text(row['药物'])}"
    )
    return text

# 主程序
def main():
    print("011：缺失病因病机目标案例表示构建")
    print("\n读取缺失病因病机数据")
    df = pd.read_excel(input_file, sheet_name=sheet_name)
    print("病例数量：", len(df))
    print("字段数量：", len(df.columns))

    required_columns = [
        "序号", "ID", "医案名", "医家", "出处", "疾病", "药物",
        "症状", "治则治法", "治则", "治法", "脉象", "处方",
        "原始证候", "证候", "舌象"
    ]
    for col in required_columns:
        if col not in df.columns:
            raise ValueError(f"缺少字段：{col}")
    print("字段检查通过")

    print("\n开始构建标准化字段")
    df["标准化证候"] = df.apply(get_syndrome, axis=1)
    df["标准化治则治法"] = df.apply(get_treatment, axis=1)
    print("标准化字段构建完成")

    df.insert(
        0,
        "案例编号",
        [f"MissingCase_{i+1:03d}" for i in range(len(df))]
    )

    print("\n开始构建 Retriever_Text")
    df["Retriever_Text"] = df.apply(build_retriever_text, axis=1)

    print("开始构建 LLM_Target_Text")
    df["LLM_Target_Text"] = df.apply(build_llm_target_text, axis=1)

    print("\n文本质量检查")
    if df["Retriever_Text"].isna().sum() > 0:
        raise ValueError("Retriever_Text存在空值")
    if df["LLM_Target_Text"].isna().sum() > 0:
        raise ValueError("LLM_Target_Text存在空值")
    print("质量检查通过")

    df.to_excel(output_file, index=False)

    print("\n目标案例表示构建完成")
    print("案例数量：", len(df))
    print("\n新增字段：")
    print(["案例编号", "标准化证候", "标准化治则治法", "Retriever_Text", "LLM_Target_Text"])

    print("\n第一条 Retriever_Text")
    print("-" * 60)
    print(df.loc[0, "Retriever_Text"])

    print("\n第一条 LLM_Target_Text")
    print("-" * 60)
    print(df.loc[0, "LLM_Target_Text"])

    print("\n输出文件：")
    print(output_file)
    print("011执行完成")

if __name__ == "__main__":
    main()
#服务器输出
'''

011：缺失病因病机目标案例表示构建


读取缺失病因病机数据
病例数量： 125
字段数量： 18
字段检查通过

开始构建标准化字段
标准化字段构建完成

开始构建 Retriever_Text
开始构建 LLM_Target_Text

文本质量检查
质量检查通过

目标案例表示构建完成
案例数量： 125

新增字段：
['案例编号', '标准化证候', '标准化治则治法', 'Retriever_Text', 'LLM_Target_Text']

第一条 Retriever_Text
------------------------------------------------------------
【疾病】
咳嗽

【症状】
气乏,五心作烧,腰背胀痛,咳嗽

【舌象】
未记录

【脉象】
未记录

【证候】
肺阴亏虚证

【治则治法】
育阴宣降

【处方】
叶熙钧治咳嗽方十六

【药物】
南沙参,蒸当归,酒炒白芍,地骨皮,金沸草,泽兰,丹皮,丹参,炙知母,炙桑白皮,丝瓜络,元参

第一条 LLM_Target_Text
------------------------------------------------------------
【医案信息】

医案名：
咳喘

医家：
叶熙钧

出处：
《东山别墅医案》

【疾病】
咳嗽

【症状】
气乏,五心作烧,腰背胀痛,咳嗽

【舌象】
未记录

【脉象】
未记录

【证候】
肺阴亏虚证

【治则治法】
育阴宣降

【处方】
叶熙钧治咳嗽方十六

【药物】
南沙参,蒸当归,酒炒白芍,地骨皮,金沸草,泽兰,丹皮,丹参,炙知母,炙桑白皮,丝瓜络,元参

输出文件：
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/011_缺失病因病机目标案例表示构建/011_缺失病因病机目标案例表示.xlsx

011执行完成
'''