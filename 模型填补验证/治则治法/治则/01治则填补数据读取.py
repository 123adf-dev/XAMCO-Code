"""
文件名称：
01治则填补数据读取.py
功能：
读取模型与中医专家治则填补结果数据，
为后续治则术语标准化、严格匹配评价提供基础数据。
输入：
模型与中医专家(治则治法).xlsx
目标Sheet：
治则
输出：
治则原始数据DataFrame
"""
import os
import pandas as pd

# 1. 文件路径
input_file = r"H:\LAB\pri-data\中医专家填补\治则治法\模型与中医专家(治则治法).xlsx"
sheet_name = "治则"

# 2. 文件检查
if not os.path.exists(input_file):
    raise FileNotFoundError(f"文件不存在，请检查路径：\n{input_file}")

# 3. 读取治则Sheet
df = pd.read_excel(input_file, sheet_name=sheet_name)

# 4. 基础信息检查
print("=" * 60)
print("治则数据读取完成")
print("=" * 60)
print("\n【数据规模】")
print(df.shape)
print("\n【字段名称】")
print(df.columns.tolist())
print("\n【前5条数据】")
print(df.head())
print("\n【缺失值统计】")
print(df.isnull().sum())
print("\n【数据类型】")
print(df.dtypes)

# 5. 保存读取结果（可选）
output_file = r"H:\LAB\out-data\模型填补验证(out)\治则治法\治则\治则原始读取结果.xlsx"
df.to_excel(output_file, index=False)
print("\n读取结果已保存：")
print(output_file)

#输出结果
'''
============================================================
治则数据读取完成
============================================================

【数据规模】
(146, 10)

【字段名称】
['ID', '专家3', 'DeepSeek-V4-Pro(有术语+有别名)', 'DeepSeek-V4-Pro(有术语+无别名)', 'DeepSeek-V4-Pro(无术语+有别名)', 'DeepSeek-V4-Pro(无术语+无别名)', 'ChatGPT-5.4(有术语+有别名)', 'ChatGPT-5.4(有术语+无别名)', 'ChatGPT-5.4(无术语+有别名)', 'ChatGPT-5.4(无术语+无别名)']

【前5条数据】
   ID        专家3  ... ChatGPT-5.4(无术语+有别名) ChatGPT-5.4(无术语+无别名)
0   1  标本兼治、祛邪扶正  ...            补肾纳气、肃肺降逆            补肾纳气、肃肺降逆
1   2       扶正固本  ...            补肾纳气、培补精血                 补肾纳气
2   3       热者寒之  ...            清热宣肺、化痰止咳            清热宣肺、化痰止咳
3   4  标本兼治、扶正固本  ...            滋阴润燥、清热化痰            治病求本、扶正祛邪
4   5  寒者热之、祛邪扶正  ...            宣降肺气、化痰止咳            宣降肺气、化痰止咳

[5 rows x 10 columns]

【缺失值统计】
ID                          0
专家3                         0
DeepSeek-V4-Pro(有术语+有别名)    0
DeepSeek-V4-Pro(有术语+无别名)    0
DeepSeek-V4-Pro(无术语+有别名)    0
DeepSeek-V4-Pro(无术语+无别名)    0
ChatGPT-5.4(有术语+有别名)        0
ChatGPT-5.4(有术语+无别名)        0
ChatGPT-5.4(无术语+有别名)        0
ChatGPT-5.4(无术语+无别名)        0
dtype: int64

【数据类型】
ID                           int64
专家3                         object
DeepSeek-V4-Pro(有术语+有别名)    object
DeepSeek-V4-Pro(有术语+无别名)    object
DeepSeek-V4-Pro(无术语+有别名)    object
DeepSeek-V4-Pro(无术语+无别名)    object
ChatGPT-5.4(有术语+有别名)        object
ChatGPT-5.4(有术语+无别名)        object
ChatGPT-5.4(无术语+有别名)        object
ChatGPT-5.4(无术语+无别名)        object
dtype: object

读取结果已保存：
H:\LAB\out-data\模型填补验证(out)\治则治法\治则\治则原始读取结果.xlsx


'''