"""
文件名称：
02治则结果list转换.py
功能：
将治则填补结果字符串转换为list格式。
输入：
01治则填补数据读取.py
输出：
1. 治则填补_list结果.xlsx
2. 治则数量分布统计.xlsx
"""
import os
import pandas as pd

# 1. 读取数据
input_file = r"H:\LAB\out-data\模型填补验证(out)\治则治法\治则\治则原始读取结果.xlsx"
df = pd.read_excel(input_file)

# 2. 输出路径
output_dir = r"H:\LAB\out-data\模型填补验证(out)\治则治法\治则"
os.makedirs(output_dir, exist_ok=True)
print("=" * 60)
print("原始数据量：")
print(df.shape)

# 3. 字符串转换list
def convert_to_list(x):
    if pd.isna(x):
        return []
    x = str(x).strip()
    if x == "":
        return []
    return [i.strip() for i in x.split("、") if i.strip()]

# 4. 新增_list字段
df_list = df.copy()
columns = df.columns.tolist()

for col in columns:
    if col != "ID":
        df_list[col + "_list"] = df[col].apply(convert_to_list)

# 5. 删除原始字段（保持证候格式）
for col in columns:
    if col != "ID":
        df_list.drop(columns=[col], inplace=True)

# 6. 调整字段顺序
print("\n========== list转换示例 ==========")
print(df_list.head())

# 7. 保存list结果
list_output = os.path.join(output_dir, "治则填补_list结果.xlsx")
df_list.to_excel(list_output, index=False)

# 8. 数量统计
print("\n========== 治则数量统计 ==========")
statistics = []

for col in df_list.columns:
    if col != "ID":
        counts = df_list[col].apply(len)
        print("\n", col)
        print(counts.value_counts().sort_index())
        statistics.append({
            "来源": col.replace("_list", ""),
            "平均治则数量": counts.mean(),
            "最小数量": counts.min(),
            "最大数量": counts.max(),
            "1个治则数量": (counts == 1).sum(),
            "2个治则数量": (counts == 2).sum(),
            "3个治则数量": (counts == 3).sum(),
            "医案总数": len(df_list),
            "治则总数量": counts.sum()
        })

stat_df = pd.DataFrame(statistics)
stat_output = os.path.join(output_dir, "治则数量分布统计.xlsx")
stat_df.to_excel(stat_output, index=False)

print("\n==============================")
print("list结果：")
print(list_output)
print("\n统计结果：")
print(stat_output)

#输出结果
'''
原始数据量：
(146, 10)

========== list转换示例 ==========
   ID      专家3_list  ... ChatGPT-5.4(无术语+有别名)_list ChatGPT-5.4(无术语+无别名)_list
0   1  [标本兼治, 祛邪扶正]  ...              [补肾纳气, 肃肺降逆]              [补肾纳气, 肃肺降逆]
1   2        [扶正固本]  ...              [补肾纳气, 培补精血]                    [补肾纳气]
2   3        [热者寒之]  ...              [清热宣肺, 化痰止咳]              [清热宣肺, 化痰止咳]
3   4  [标本兼治, 扶正固本]  ...              [滋阴润燥, 清热化痰]              [治病求本, 扶正祛邪]
4   5  [寒者热之, 祛邪扶正]  ...              [宣降肺气, 化痰止咳]              [宣降肺气, 化痰止咳]

[5 rows x 10 columns]

========== 治则数量统计 ==========

 专家3_list
专家3_list
1    47
2    90
3     9
Name: count, dtype: int64

 DeepSeek-V4-Pro(有术语+有别名)_list
DeepSeek-V4-Pro(有术语+有别名)_list
1     46
2    100
Name: count, dtype: int64

 DeepSeek-V4-Pro(有术语+无别名)_list
DeepSeek-V4-Pro(有术语+无别名)_list
1    48
2    98
Name: count, dtype: int64

 DeepSeek-V4-Pro(无术语+有别名)_list
DeepSeek-V4-Pro(无术语+有别名)_list
1      4
2    142
Name: count, dtype: int64

 DeepSeek-V4-Pro(无术语+无别名)_list
DeepSeek-V4-Pro(无术语+无别名)_list
1      3
2    143
Name: count, dtype: int64

 ChatGPT-5.4(有术语+有别名)_list
ChatGPT-5.4(有术语+有别名)_list
1    85
2    61
Name: count, dtype: int64

 ChatGPT-5.4(有术语+无别名)_list
ChatGPT-5.4(有术语+无别名)_list
1      1
2    145
Name: count, dtype: int64

 ChatGPT-5.4(无术语+有别名)_list
ChatGPT-5.4(无术语+有别名)_list
1     21
2    125
Name: count, dtype: int64

 ChatGPT-5.4(无术语+无别名)_list
ChatGPT-5.4(无术语+无别名)_list
1     30
2    116
Name: count, dtype: int64

==============================
list结果：
H:\LAB\out-data\模型填补验证(out)\治则治法\治则\治则填补_list结果.xlsx

统计结果：
H:\LAB\out-data\模型填补验证(out)\治则治法\治则\治则数量分布统计.xlsx

'''