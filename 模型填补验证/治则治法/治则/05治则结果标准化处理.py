"""
文件名称：
05治则结果标准化处理.py
功能：
基于国家标准治则术语体系，
对模型填补治则结果进行语义归一化处理。
输入：
1. 治则填补_list结果.xlsx
2. 治则术语语义归一化映射表.json
输出：
治则填补结果_标准化.xlsx
处理：
原始治则list -> 标准治则norm_list -> 标准体系覆盖检查
"""
import ast
import json
import os
import pandas as pd

# 1. 路径
base_dir = r"H:\LAB\out-data\模型填补验证(out)\治则治法\治则"
input_file = os.path.join(base_dir, "治则填补_list结果.xlsx")
mapping_file = os.path.join(base_dir, "治则术语语义归一化映射表.json")
output_file = os.path.join(base_dir, "治则填补结果_标准化.xlsx")

# 2. 读取数据
df = pd.read_excel(input_file)
print("=" * 60)
print("治则结果标准化处理")
print("=" * 60)
print("\n数据规模:")
print(df.shape)

# 3. 读取mapping
with open(mapping_file, "r", encoding="utf-8") as f:
    mapping = json.load(f)

print("\n语义归一化映射数量:")
print(len(mapping))

# 4. list恢复
def restore_list(value):
    """Excel读取后的字符串list恢复"""
    if pd.isna(value):
        return []
    if isinstance(value, list):
        return value
    try:
        result = ast.literal_eval(str(value))
        if isinstance(result, list):
            return result
        return []
    except:
        return []

# 5. 治则list字段
list_columns = [
    "专家3_list",
    "DeepSeek-V4-Pro(有术语+有别名)_list",
    "DeepSeek-V4-Pro(有术语+无别名)_list",
    "DeepSeek-V4-Pro(无术语+有别名)_list",
    "DeepSeek-V4-Pro(无术语+无别名)_list",
    "ChatGPT-5.4(有术语+有别名)_list",
    "ChatGPT-5.4(有术语+无别名)_list",
    "ChatGPT-5.4(无术语+有别名)_list",
    "ChatGPT-5.4(无术语+无别名)_list"
]

for col in list_columns:
    df[col] = df[col].apply(restore_list)

# 6. 治则语义归一化
def normalize_rule(rule_list):
    """治则术语及别名映射为标准治则概念"""
    result = []
    for item in rule_list:
        item = str(item).strip()
        if item in mapping:
            item = mapping[item]
        if item not in result:
            result.append(item)
    return result

for col in list_columns:
    norm_col = col.replace("_list", "_norm_list")
    df[norm_col] = df[col].apply(normalize_rule)

# 7. 标准体系覆盖检查
for col in list_columns:
    check_col = col.replace("_list", "_标准体系覆盖检查")
    df[check_col] = df[col].apply(lambda x: [item in mapping for item in x])

# 8. 示例输出
print("\n========== 标准化示例 ==========")
print(df[[
    "专家3_list",
    "专家3_norm_list",
    "专家3_标准体系覆盖检查",
    "DeepSeek-V4-Pro(有术语+有别名)_list",
    "DeepSeek-V4-Pro(有术语+有别名)_norm_list",
    "DeepSeek-V4-Pro(有术语+有别名)_标准体系覆盖检查"
]].head(10))

# 9. 保存
df.to_excel(output_file, index=False)
print("\n==============================")
print("标准化完成")
print(output_file)
print("==============================")
#输出结果
'''
============================================================
治则结果标准化处理
============================================================

数据规模:
(146, 10)

语义归一化映射数量:
47

========== 标准化示例 ==========
       专家3_list  ... DeepSeek-V4-Pro(有术语+有别名)_标准体系覆盖检查
0  [标本兼治, 祛邪扶正]  ...                            [True]
1        [扶正固本]  ...                            [True]
2        [热者寒之]  ...                      [True, True]
3  [标本兼治, 扶正固本]  ...                      [True, True]
4  [寒者热之, 祛邪扶正]  ...                            [True]
5  [标本兼治, 祛邪扶正]  ...                            [True]
6  [急则治标, 热者寒之]  ...                      [True, True]
7  [急则治标, 实则泻之]  ...                      [True, True]
8  [急则治标, 缓则治本]  ...                            [True]
9        [实则泻之]  ...                      [True, True]

[10 rows x 6 columns]

==============================
标准化完成
H:\LAB\out-data\模型填补验证(out)\治则治法\治则\治则填补结果_标准化.xlsx
==============================

'''