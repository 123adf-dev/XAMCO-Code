"""
文件名称：
02治法结果list转换.py
功能：
将治法填补结果字符串转换为list格式。
输入：
治法原始读取结果.xlsx
输出：
1. 治法填补_list结果.xlsx
2. 治法数量分布统计.xlsx
"""
import pandas as pd, os

input_file = r"H:\LAB\out-data\模型填补验证(out)\治则治法\治法\治法原始读取结果.xlsx"
df = pd.read_excel(input_file)
output_dir = r"H:\LAB\out-data\模型填补验证(out)\治则治法\治法"
os.makedirs(output_dir, exist_ok=True)

print("="*60 + "\n原始数据量：\n" + str(df.shape))

def convert_to_list(x):
    if pd.isna(x): return []
    x = str(x).strip()
    return [i.strip() for i in x.split("、") if i.strip()] if x else []

df_list = df.copy()
columns = df.columns.tolist()
for col in columns:
    if col != "ID":
        df_list[col + "_list"] = df[col].apply(convert_to_list)

for col in columns:
    if col != "ID":
        df_list.drop(columns=[col], inplace=True)

print("\n========== list转换示例 ==========\n", df_list.head())

list_output = os.path.join(output_dir, "治法填补_list结果.xlsx")
df_list.to_excel(list_output, index=False)

print("\n========== 治法数量统计 ==========")
statistics = []
for col in df_list.columns:
    if col != "ID":
        counts = df_list[col].apply(len)
        print(f"\n{col}\n", counts.value_counts().sort_index())
        statistics.append({
            "来源": col.replace("_list", ""),
            "平均治法数量": counts.mean(),
            "最小数量": counts.min(),
            "最大数量": counts.max(),
            "1个治法数量": (counts == 1).sum(),
            "2个治法数量": (counts == 2).sum(),
            "3个治法数量": (counts == 3).sum(),
            "医案总数": len(df_list),
            "治法总数量": counts.sum()
        })

stat_df = pd.DataFrame(statistics)
stat_output = os.path.join(output_dir, "治法数量分布统计.xlsx")
stat_df.to_excel(stat_output, index=False)
print(f"\n==============================\nlist结果：\n{list_output}\n\n统计结果：\n{stat_output}\n==============================")
#输出
'''
============================================================
原始数据量：
(146, 10)

========== list转换示例 ==========
   ID            专家3_list  ... ChatGPT-5.4(无术语+有别名)_list ChatGPT-5.4(无术语+无别名)_list
0   1  [降逆平喘, 化痰止咳, 补肾纳气]  ...              [补肾纳气, 降逆止咳]              [补肾纳气, 降逆止咳]
1   2        [补肾填精, 补肾纳气]  ...              [温补肾阳, 纳气平喘]              [温补肾阳, 纳气平喘]
2   3  [疏风清热, 清肺止咳, 清热化痰]  ...              [辛凉宣肺, 清热化痰]              [疏风清热, 润肺化痰]
3   4  [益气养阴, 增液润肺, 化痰止咳]  ...              [养阴润肺, 清热化痰]              [滋阴润肺, 化痰止咳]
4   5  [辛温解表, 宣肺降逆, 化痰止咳]  ...              [宣肺平喘, 燥湿化痰]              [宣肺平喘, 化痰降逆]

[5 rows x 10 columns]

========== 治法数量统计 ==========

 专家3_list
专家3_list
1     4
2    85
3    53
4     4
Name: count, dtype: int64

 DeepSeek-V4-Pro(有术语+有别名)_list
DeepSeek-V4-Pro(有术语+有别名)_list
1     12
2    134
Name: count, dtype: int64

 DeepSeek-V4-Pro(有术语+无别名)_list
DeepSeek-V4-Pro(有术语+无别名)_list
1      5
2    141
Name: count, dtype: int64

 DeepSeek-V4-Pro(无术语+有别名)_list
DeepSeek-V4-Pro(无术语+有别名)_list
1      1
2    145
Name: count, dtype: int64

 DeepSeek-V4-Pro(无术语+无别名)_list
DeepSeek-V4-Pro(无术语+无别名)_list
1      1
2    145
Name: count, dtype: int64

 ChatGPT-5.4(有术语+有别名)_list
ChatGPT-5.4(有术语+有别名)_list
1     14
2    132
Name: count, dtype: int64

 ChatGPT-5.4(有术语+无别名)_list
ChatGPT-5.4(有术语+无别名)_list
1      4
2    142
Name: count, dtype: int64

 ChatGPT-5.4(无术语+有别名)_list
ChatGPT-5.4(无术语+有别名)_list
1      2
2    144
Name: count, dtype: int64

 ChatGPT-5.4(无术语+无别名)_list
ChatGPT-5.4(无术语+无别名)_list
1      7
2    139
Name: count, dtype: int64

==============================
list结果：
H:\LAB\out-data\模型填补验证(out)\治则治法\治法\治法填补_list结果.xlsx

统计结果：
H:\LAB\out-data\模型填补验证(out)\治则治法\治法\治法数量分布统计.xlsx
==============================

'''