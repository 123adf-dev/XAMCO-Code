"""
文件名称：
03-04治法术语归一化.py
功能：
基于国家标准治则治法术语表，
构建治法语义归一化资源。
同时生成：
1. 治法术语语义归一化映射表.json
2. 治法标准术语列表.json
3. 治法术语语义归一化检查.xlsx
用于后续：
治法填补结果标准化处理
治法严格匹配评价
"""
import json
import os
import pandas as pd

# 1. 路径
input_file = r"H:\LAB\pri-data\标准表\国家标准治则治法术语.xlsx"
output_dir = r"H:\LAB\out-data\模型填补验证(out)\治则治法\治法"
os.makedirs(output_dir, exist_ok=True)

# 2. 读取标准表
df = pd.read_excel(input_file, sheet_name="Sheet1")
print("=" * 60)
print("治法术语归一化")
print("=" * 60)
print("\n【原始数据规模】")
print(df.shape)

# 3. 筛选治法
df_method = df[df["编号"].astype(str).str.startswith("3")].copy()
print("\n【治法数据规模】")
print(df_method.shape)

# 4. 构建映射
mapping = {}
check_records = []
conflict = []
standard_terms = []
alias_columns = ["治法1", "治法2", "治法3", "治法4", "治法5"]

for _, row in df_method.iterrows():
    standard = str(row["治法名称"]).strip()
    if standard == "" or standard == "nan":
        continue
    standard_terms.append(standard)
    terms = [standard]

    # 添加别名
    for col in alias_columns:
        value = row[col]
        if pd.notna(value):
            value = str(value).strip()
            if value:
                terms.append(value)

    # 去重
    terms = list(dict.fromkeys(terms))
    for term in terms:
        # 冲突检测
        if term in mapping:
            if mapping[term] != standard:
                conflict.append({
                    "术语": term,
                    "已有标准": mapping[term],
                    "当前标准": standard
                })
        else:
            mapping[term] = standard
        check_records.append({
            "原始术语": term,
            "标准治法": standard,
            "类型": "标准术语" if term == standard else "别名"
        })

# 标准术语去重
standard_terms = list(dict.fromkeys(standard_terms))

# 5. 输出治法映射JSON
mapping_file = os.path.join(output_dir, "治法术语语义归一化映射表.json")
with open(mapping_file, "w", encoding="utf-8") as f:
    json.dump(mapping, f, ensure_ascii=False, indent=4)

# 6. 输出治法标准术语列表JSON
standard_file = os.path.join(output_dir, "治法标准术语列表.json")
with open(standard_file, "w", encoding="utf-8") as f:
    json.dump(standard_terms, f, ensure_ascii=False, indent=4)

# 7. 输出检查Excel
check_file = os.path.join(output_dir, "治法术语语义归一化检查.xlsx")
check_df = pd.DataFrame(check_records)
check_df.to_excel(check_file, index=False)

# 8. 输出统计
print("\n==============================")
print("标准治法数量：", len(standard_terms))
print("映射数量：", len(mapping))
print("冲突数量：", len(conflict))

if len(conflict) == 0:
    print("未发现别名冲突")
else:
    print("存在冲突，请检查")
    print(pd.DataFrame(conflict))

print("\n生成文件：")
print(mapping_file)
print(standard_file)
print(check_file)
print("==============================")
#输出
'''
============================================================
治法术语归一化
============================================================

【原始数据规模】
(990, 9)

【治法数据规模】
(956, 9)

==============================
标准治法数量： 956
映射数量： 1504
冲突数量： 0
未发现别名冲突

生成文件：
H:\LAB\out-data\模型填补验证(out)\治则治法\治法\治法术语语义归一化映射表.json
H:\LAB\out-data\模型填补验证(out)\治则治法\治法\治法标准术语列表.json
H:\LAB\out-data\模型填补验证(out)\治则治法\治法\治法术语语义归一化检查.xlsx
==============================
'''