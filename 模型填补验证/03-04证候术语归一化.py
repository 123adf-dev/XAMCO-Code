"""
文件名称：
03-04证候术语归一化.py
功能：
基于国家标准证候术语表，
构建证候语义归一化资源。
输出：
1. 证候术语语义归一化映射表.json
2. 证候标准术语列表.json
3. 证候术语语义归一化检查.xlsx
"""
import pandas as pd, json, os

input_file = r"H:\LAB\pri-data\标准表\国家标准证候术语.xlsx"
output_dir = r"H:\LAB\out-data\模型填补验证(out)\证候"
os.makedirs(output_dir, exist_ok=True)

df = pd.read_excel(input_file)

print("=" * 60 + "\n证候术语语义归一化\n" + "=" * 60)
print(f"\n【数据规模】\n{df.shape}\n\n【字段】\n{df.columns.tolist()}")

mapping, standard_terms, check_records, alias_conflict = {}, [], [], []
alias_columns = ["别名1", "别名2", "别名3", "别名4", "别名5"]

for _, row in df.iterrows():
    term = str(row["术语"]).strip()
    if term == "" or term == "nan": continue
    standard_terms.append(term)
    if term not in mapping: mapping[term] = term
    check_records.append({"原始术语": term, "标准证候": term, "类型": "标准术语"})

    for col in alias_columns:
        alias = row[col]
        if pd.isna(alias): continue
        alias = str(alias).strip()
        if not alias: continue
        if alias in mapping:
            if mapping[alias] != term: alias_conflict.append(
                {"别名": alias, "已有标准": mapping[alias], "当前标准": term})
        else:
            mapping[alias] = term
        check_records.append({"原始术语": alias, "标准证候": term, "类型": "别名"})

standard_terms = list(dict.fromkeys(standard_terms))

print(
    f"\n==============================\n标准证候数量： {len(standard_terms)}\n映射数量： {len(mapping)}\n重复别名数量： {len(alias_conflict)}")
if len(alias_conflict) == 0:
    print("未发现别名冲突")
else:
    print("发现冲突，请检查：\n", pd.DataFrame(alias_conflict))

mapping_file = os.path.join(output_dir, "证候术语语义归一化映射表.json")
with open(mapping_file, "w", encoding="utf-8") as f: json.dump(mapping, f, ensure_ascii=False, indent=4)

standard_file = os.path.join(output_dir, "证候标准术语列表.json")
with open(standard_file, "w", encoding="utf-8") as f: json.dump(standard_terms, f, ensure_ascii=False, indent=4)

check_file = os.path.join(output_dir, "证候术语语义归一化检查.xlsx")
pd.DataFrame(check_records).to_excel(check_file, index=False)

print(f"\n生成文件：\n{mapping_file}\n{standard_file}\n{check_file}\n==============================")

#输出
'''
============================================================
证候术语语义归一化
============================================================

【数据规模】
(2060, 7)

【字段】
['术语', '别名1', '别名2', '别名3', '别名4', '别名5', '描述']

==============================
标准证候数量： 2060
映射数量： 3187
重复别名数量： 0
未发现别名冲突

生成文件：
H:\LAB\out-data\模型填补验证(out)\证候\证候术语语义归一化映射表.json
H:\LAB\out-data\模型填补验证(out)\证候\证候标准术语列表.json
H:\LAB\out-data\模型填补验证(out)\证候\证候术语语义归一化检查.xlsx
==============================
'''