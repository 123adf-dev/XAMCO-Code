"""
功能：
    检查009生成的完整病因病机RAG-ICL案例表示质量。
检查内容：
1. 文件读取检查
2. 案例数量检查
3. 字段完整性检查
4. 标准化字段检查
5. Retriever_Text模板完整性检查
6. LLM_Context_Text模板完整性检查
7. 异常字符检查
8. 病因病机完整性检查
输入：
    /home/tengzhaohang/HQD/out_data/out(病因病机填补)/
    009_RAG_ICL案例表示/
    009_完整病因病机RAG_ICL案例表示.xlsx
输出：
    /home/tengzhaohang/HQD/out_data/out(病因病机填补)/
    010_RAG_ICL案例表示质量检查/
    010_RAG_ICL案例表示质量检查结果.xlsx
"""
import os
import pandas as pd

# 路径
input_file = (
    "/home/tengzhaohang/HQD/out_data/out(病因病机填补)/"
    "009_RAG_ICL案例表示/"
    "009_完整病因病机RAG_ICL案例表示.xlsx"
)
output_dir = (
    "/home/tengzhaohang/HQD/out_data/out(病因病机填补)/"
    "010_RAG_ICL案例表示质量检查"
)
os.makedirs(output_dir, exist_ok=True)
output_file = os.path.join(output_dir, "010_RAG_ICL案例表示质量检查结果.xlsx")
print("010：RAG-ICL案例表示质量检查")

# 1. 读取文件
if not os.path.exists(input_file):
    raise FileNotFoundError(input_file)
df = pd.read_excel(input_file)
print("\n读取文件")
print("案例数量：", len(df))
print("字段数量：", len(df.columns))

# 2. 字段完整性检查
required_columns = [
    "案例编号",
    "疾病",
    "症状",
    "标准化证候",
    "标准化治则治法",
    "处方",
    "药物",
    "病因病机",
    "Retriever_Text",
    "LLM_Context_Text"
]
missing_columns = [c for c in required_columns if c not in df.columns]
if missing_columns:
    raise ValueError(f"缺少字段：{missing_columns}")
print("\n字段检查通过")

# 3. 标准化字段检查
standard_result = []
for col in ["标准化证候", "标准化治则治法"]:
    count = df[col].astype(str).str.strip().ne("").sum()
    standard_result.append({
        "字段": col,
        "非空数量": count,
        "总案例": len(df)
    })
print("标准化字段检查完成")

# 4. Retriever_Text检查
retriever_keywords = [
    "【疾病】",
    "【症状】",
    "【舌象】",
    "【脉象】",
    "【证候】",
    "【治则治法】",
    "【处方】",
    "【药物】"
]
retriever_result = []
for keyword in retriever_keywords:
    count = df["Retriever_Text"].astype(str).str.contains(keyword).sum()
    retriever_result.append({
        "字段": "Retriever_Text",
        "检查内容": keyword,
        "包含数量": count,
        "总案例": len(df)
    })
print("Retriever_Text检查完成")

# 5. LLM_Context_Text检查
context_keywords = [
    "【医案信息】",
    "医案名",
    "医家",
    "出处",
    "【疾病】",
    "【症状】",
    "【舌象】",
    "【脉象】",
    "【证候】",
    "【治则治法】",
    "【处方】",
    "【药物】",
    "【病因病机】"
]
context_result = []
for keyword in context_keywords:
    count = df["LLM_Context_Text"].astype(str).str.contains(keyword).sum()
    context_result.append({
        "字段": "LLM_Context_Text",
        "检查内容": keyword,
        "包含数量": count,
        "总案例": len(df)
    })
print("LLM_Context_Text检查完成")

# 6. 异常字符检查
abnormal_result = []
for col in ["Retriever_Text", "LLM_Context_Text"]:
    text = df[col].astype(str)
    abnormal_result.append({
        "字段": col,
        "包含nan数量": text.str.contains("nan", case=False).sum(),
        "包含None数量": text.str.contains("None", case=False).sum(),
        "空文本数量": (text.str.strip() == "").sum()
    })
print("异常字符检查完成")

# 7. 未记录规范检查
placeholder_result = []
for col in ["Retriever_Text", "LLM_Context_Text"]:
    count = df[col].astype(str).str.contains("未记录").sum()
    placeholder_result.append({
        "字段": col,
        "包含未记录数量": count,
        "总案例": len(df)
    })
# 8. 病因病机完整性检查
pathogenesis_result = [{
    "字段": "病因病机",
    "缺失数量": df["病因病机"].isna().sum(),
    "总案例": len(df)
}]
print("病因病机完整性检查完成")
# 保存结果
with pd.ExcelWriter(output_file) as writer:
    pd.DataFrame(standard_result).to_excel(writer, sheet_name="标准化字段检查", index=False)
    pd.DataFrame(retriever_result).to_excel(writer, sheet_name="Retriever检查", index=False)
    pd.DataFrame(context_result).to_excel(writer, sheet_name="LLM_Context检查", index=False)
    pd.DataFrame(abnormal_result).to_excel(writer, sheet_name="异常字符检查", index=False)
    pd.DataFrame(placeholder_result).to_excel(writer, sheet_name="缺失值规范检查", index=False)
    pd.DataFrame(pathogenesis_result).to_excel(writer, sheet_name="病因病机完整性检查", index=False)

print("\n质量检查完成")
print("输出文件：")
print(output_file)
print("010执行完成")

#服务器输出
'''
010：RAG-ICL案例表示质量检查
读取文件
案例数量： 187
字段数量： 24

字段检查通过

Retriever_Text检查完成
LLM_Context_Text检查完成
异常字符检查完成

质量检查完成
输出文件：
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/010_RAG_ICL案例表示质量检查/010_RAG_ICL案例表示质量检查结果.xlsx
'''