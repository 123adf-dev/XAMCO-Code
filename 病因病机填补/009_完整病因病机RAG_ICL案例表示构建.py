"""
功能：
    将187条完整病因病机医案构建为RAG-ICL案例库。
用途：
    1. 作为Retriever相似案例检索库；
    2. 作为LLM In-context Learning示例案例；
    3. 支撑后续125条缺失病因病机医案补全。
输入：
    /home/tengzhaohang/HQD/out_data/out(病因病机填补)/
    完整病因病机案例库.xlsx
输出：
    /home/tengzhaohang/HQD/out_data/out(病因病机填补)/
    009_RAG_ICL案例表示/
    009_完整病因病机RAG_ICL案例表示.xlsx
"""
import os
import pandas as pd

# 路径
input_file = "/home/tengzhaohang/HQD/out_data/out(病因病机填补)/完整病因病机案例库.xlsx"
output_dir = "/home/tengzhaohang/HQD/out_data/out(病因病机填补)/009_RAG_ICL案例表示"
os.makedirs(output_dir, exist_ok=True)
output_file = os.path.join(output_dir, "009_完整病因病机RAG_ICL案例表示.xlsx")

# 通用文本清洗
def clean_text(value):
    """普通字段处理，空值转为未记录，防止nan和None"""
    if pd.isna(value):
        return "未记录"
    value = str(value).strip()
    if value == "" or value.lower() == "nan":
        return "未记录"
    return value

# 标准化证候
def get_syndrome(row):
    """原始证候与专家证候互斥，原始证候优先"""
    original = row["原始证候"]
    expert = row["证候"]
    if pd.notna(original):
        original = str(original).strip()
        if original != "":
            return original
    if pd.notna(expert):
        expert = str(expert).strip()
        if expert != "":
            return expert
    return "未记录"

# 标准化治则治法
def get_treatment(row):
    """治则治法规则：第一：治则治法字段；第二：治则 + 治法"""
    original = row["治则治法"]
    principle = row["治则"]
    method = row["治法"]
    
    if pd.notna(original):
        original = str(original).strip()
        if original != "":
            return original

    parts = []
    if pd.notna(principle):
        principle = str(principle).strip()
        if principle != "":
            parts.append(principle)
    if pd.notna(method):
        method = str(method).strip()
        if method != "":
            parts.append(method)
    if len(parts) > 0:
        return "；".join(parts)
    return "未记录"

# Retriever文本
def build_retriever_text(row):
    return (
        f"【疾病】\n{clean_text(row['疾病'])}\n\n"
        f"【症状】\n{clean_text(row['症状'])}\n\n"
        f"【舌象】\n{clean_text(row['舌象'])}\n\n"
        f"【脉象】\n{clean_text(row['脉象'])}\n\n"
        f"【证候】\n{row['标准化证候']}\n\n"
        f"【治则治法】\n{row['标准化治则治法']}\n\n"
        f"【处方】\n{clean_text(row['处方'])}\n\n"
        f"【药物】\n{clean_text(row['药物'])}"
    )

# LLM上下文示例文本
def build_llm_context(row):
    return (
        f"【医案信息】\n\n"
        f"医案名：{clean_text(row['医案名'])}\n\n"
        f"医家：{clean_text(row['医家'])}\n\n"
        f"出处：{clean_text(row['出处'])}\n\n"
        f"【疾病】\n{clean_text(row['疾病'])}\n\n"
        f"【症状】\n{clean_text(row['症状'])}\n\n"
        f"【舌象】\n{clean_text(row['舌象'])}\n\n"
        f"【脉象】\n{clean_text(row['脉象'])}\n\n"
        f"【证候】\n{row['标准化证候']}\n\n"
        f"【治则治法】\n{row['标准化治则治法']}\n\n"
        f"【处方】\n{clean_text(row['处方'])}\n\n"
        f"【药物】\n{clean_text(row['药物'])}\n\n"
        f"【病因病机】\n{clean_text(row['病因病机'])}"
    )

# 主程序
def main():
    print("009：完整病因病机RAG_ICL案例表示构建")

    print("\n读取完整病因病机案例库")
    df = pd.read_excel(input_file)
    print("病例数量：", len(df))
    print("字段数量：", len(df.columns))

    required_columns = [
        "序号", "ID", "医案名", "医家", "出处", "疾病", "药物",
        "症状", "治则治法", "治则", "治法", "脉象", "处方",
        "原始证候", "证候", "病因病机", "舌象", "原始医案"
    ]
    missing = [c for c in required_columns if c not in df.columns]
    if missing:
        raise ValueError(f"缺少字段：{missing}")
    print("字段检查通过")

    print("\n开始标准化证候")
    df["标准化证候"] = df.apply(get_syndrome, axis=1)

    print("开始标准化治则治法")
    df["标准化治则治法"] = df.apply(get_treatment, axis=1)

    print("\n开始构建 Retriever_Text")
    df["Retriever_Text"] = df.apply(build_retriever_text, axis=1)

    print("开始构建 LLM_Context_Text")
    df["LLM_Context_Text"] = df.apply(build_llm_context, axis=1)

    df.to_excel(output_file, index=False)

    print("\n案例表示构建完成")
    print("案例数量：", len(df))
    print("\n新增字段：")
    print(["标准化证候", "标准化治则治法", "Retriever_Text", "LLM_Context_Text"])

    print("\n第一条 Retriever_Text")
    print("-" * 60)
    print(df.loc[0, "Retriever_Text"])

    print("\n第一条 LLM_Context_Text")
    print("-" * 60)
    print(df.loc[0, "LLM_Context_Text"])

    print("\n输出文件：")
    print(output_file)
    print("009执行完成")

if __name__ == "__main__":
    main()


#服务器输出
'''
009：完整病因病机RAG_ICL案例表示构建
读取完整病因病机案例库
病例数量： 187
字段数量： 20
字段检查通过

开始标准化证候
开始标准化治则治法

开始构建 Retriever_Text
开始构建 LLM_Context_Text

案例表示构建完成
案例数量： 187

新增字段：
['标准化证候', '标准化治则治法', 'Retriever_Text', 'LLM_Context_Text']

第一条 Retriever_Text
------------------------------------------------------------
【疾病】
咳嗽

【症状】
咳嗽气逆

【舌象】
未记录

【脉象】
未记录

【证候】
肺肾气虚证

【治则治法】
标本兼治、祛邪扶正；降逆平喘、化痰止咳、补肾纳气

【处方】
旋覆代赭汤;金匱肾气丸

【药物】
旋覆花,姜半夏,大熟地,生二抽芪,代赭石,制南星,地骨皮,沉香曲,玉苏子,广橘红,生白芍,炙甘草,煨白豆蔻仁,枳壳,浮小麦;地黄,山药,山茱萸,茯苓,泽泻,牡丹皮,桂枝,附子,牛膝,车前子

第一条 LLM_Context_Text
------------------------------------------------------------
【医案信息】

医案名：刘君 七月初九日

医家：程六如

出处：《程六如医案》

【疾病】
咳嗽

【症状】
咳嗽气逆

【舌象】
未记录

【脉象】
未记录

【证候】
肺肾气虚证

【治则治法】
标本兼治、祛邪扶正；降逆平喘、化痰止咳、补肾纳气

【处方】
旋覆代赭汤;金匱肾气丸

【药物】
旋覆花,姜半夏,大熟地,生二抽芪,代赭石,制南星,地骨皮,沉香曲,玉苏子,广橘红,生白芍,炙甘草,煨白豆蔻仁,枳壳,浮小麦;地黄,山药,山茱萸,茯苓,泽泻,牡丹皮,桂枝,附子,牛膝,车前子

【病因病机】
肾气不纳,肺气不降

输出文件：
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/009_RAG_ICL案例表示/009_完整病因病机RAG_ICL案例表示.xlsx

009执行完成
'''