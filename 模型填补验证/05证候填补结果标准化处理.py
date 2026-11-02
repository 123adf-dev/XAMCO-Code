import pandas as pd, json, os, ast
base_dir = r"H:\LAB\out-data\模型填补验证(out)\证候"
input_file = os.path.join(base_dir, "中医证候填补_list结果.xlsx")
mapping_file = os.path.join(base_dir, "证候术语语义归一化映射表.json")
output_file = os.path.join(base_dir, "中医证候填补_标准化结果.xlsx")
df = pd.read_excel(input_file)
print("输入数据：", df.shape)
with open(mapping_file, "r", encoding="utf-8") as f: mapping = json.load(f)
print("语义归一化映射数量：", len(mapping))
def restore_list(value):
    if pd.isna(value): return []
    if isinstance(value, list): return value
    try:
        res = ast.literal_eval(str(value))
        return res if isinstance(res, list) else []
    except: return []

list_columns = [
    "专家3_list",
    "DeepSeek-V4-Pro(有术语+有别名)_list", "DeepSeek-V4-Pro(有术语+无别名)_list", "DeepSeek-V4-Pro(无术语+有别名)_list", "DeepSeek-V4-Pro(无术语+无别名)_list",
    "ChatGPT-5.4(有术语+有别名)_list", "ChatGPT-5.4(有术语+无别名)_list", "ChatGPT-5.4(无术语+有别名)_list", "ChatGPT-5.4(无术语+无別名)_list"
]
for col in list_columns:
    if col in df.columns: df[col] = df[col].apply(restore_list)
def normalize_syndrome(syndrome_list):
    result = []
    for item in syndrome_list:
        item = str(item).strip()
        if item in mapping: item = mapping[item]
        if item not in result: result.append(item)
    return result
for col in list_columns:
    if col in df.columns:
        df[col.replace("_list", "_norm_list")] = df[col].apply(normalize_syndrome)
        df[col.replace("_list", "_标准体系覆盖检查")] = df[col].apply(lambda x: [item in mapping for item in x])
print("\n========== 标准化示例 ==========")
sample_cols = [c for c in ["专家3_list", "专家3_norm_list", "专家3_标准体系覆盖检查", "DeepSeek-V4-Pro(有术语+有别名)_list", "DeepSeek-V4-Pro(有术语+有别名)_norm_list", "DeepSeek-V4-Pro(有术语+有别名)_标准体系覆盖检查"] if c in df.columns]
print(df[sample_cols].head(10))
df.to_excel(output_file, index=False)
print(f"\n================================\n处理完成\n输出文件：\n{output_file}")
#输出结果
'''
输入数据： (249, 10)
语义归一化映射数量： 3187

========== 标准化示例 ==========
  专家3_list  ... DeepSeek-V4-Pro(有术语+有别名)_标准体系覆盖检查
0  [肺肾气虚证]  ...                            [True]
1  [肾不纳气证]  ...                            [True]
2  [肺阴亏虚证]  ...                            [True]
3  [痰瘀阻肺证]  ...                            [True]
4  [肺郁水停证]  ...                            [True]
5  [肾阳不足证]  ...                            [True]
6  [表寒里热证]  ...                            [True]
7  [热犯肺胃证]  ...                            [True]
8  [燥邪伤阴证]  ...                            [True]
9  [肺胃湿热证]  ...                            [True]

[10 rows x 6 columns]

================================
处理完成
输出文件：
H:\LAB\out-data\模型填补验证(out)\证候\中医证候填补_标准化结果.xlsx

'''