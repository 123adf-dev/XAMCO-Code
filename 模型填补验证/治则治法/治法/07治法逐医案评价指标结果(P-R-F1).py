"""
文件名称：
07治法逐医案评价指标结果(P-R-F1).py
功能：
基于06严格匹配结果，
逐医案计算治法预测的：
Precision
Recall
F1-score
输入：
06逐医案严格匹配结果.xlsx
输出：
07逐医案评价指标结果(P-R-F1).xlsx
"""
import os
import pandas as pd
# 1. 文件路径
base_dir = r"H:\LAB\out-data\模型填补验证(out)\治则治法\治法"
input_file = os.path.join(base_dir, "06逐医案严格匹配结果.xlsx")
output_file = os.path.join(base_dir, "07逐医案评价指标结果(P-R-F1).xlsx")
# 2. 读取数据
df = pd.read_excel(input_file)
print("数据规模：", df.shape)
# 3. 安全计算函数
def safe_divide(a, b):
    return a / b if b != 0 else 0
def calculate_f1(p, r):
    return (2 * p * r) / (p + r) if (p + r) != 0 else 0
# 4. 逐医案计算 Precision Recall F1
df["医案Precision"] = df.apply(lambda x: safe_divide(x["TP"], x["TP"] + x["FP"]), axis=1)
df["医案Recall"] = df.apply(lambda x: safe_divide(x["TP"], x["TP"] + x["FN"]), axis=1)
df["医案F1-score"] = df.apply(lambda x: calculate_f1(x["医案Precision"], x["医案Recall"]), axis=1)
# 5. 查看结果
print("\n========== 示例 ==========")
print(df[[
    "模型",
    "专家治法",
    "模型预测治法",
    "TP",
    "FP",
    "FN",
    "医案Precision",
    "医案Recall",
    "医案F1-score"
]].head(10))
# 6. 保存
df.to_excel(output_file, index=False)
print("\n计算完成")
print("输出文件：")
print(output_file)
#输出结果
'''
数据规模： (1168, 8)

========== 示例 ==========
                         模型                      专家治法  ...  医案Recall  医案F1-score
0  DeepSeek-V4-Pro(有术语+有别名)  ['降逆平喘', '化痰止咳', '补肾纳气']  ...  0.333333         0.4
1  DeepSeek-V4-Pro(有术语+有别名)          ['补肾益精', '补肾纳气']  ...  0.500000         0.5
2  DeepSeek-V4-Pro(有术语+有别名)  ['疏风清热', '清肺止咳', '清热化痰']  ...  0.000000         0.0
3  DeepSeek-V4-Pro(有术语+有别名)  ['补益气阴', '增液润肺', '化痰止咳']  ...  0.333333         0.4
4  DeepSeek-V4-Pro(有术语+有别名)  ['辛温解表', '宣肺降逆', '化痰止咳']  ...  0.000000         0.0
5  DeepSeek-V4-Pro(有术语+有别名)  ['温肺化痰', '降逆平喘', '理气化痰']  ...  0.666667         0.8
6  DeepSeek-V4-Pro(有术语+有别名)  ['辛凉清热', '清心豁痰', '熄风解痉']  ...  0.000000         0.0
7  DeepSeek-V4-Pro(有术语+有别名)  ['泻肺平喘', '理气化痰', '燥湿化痰']  ...  0.333333         0.4
8  DeepSeek-V4-Pro(有术语+有别名)          ['泻肺平喘', '滋肾纳气']  ...  0.000000         0.0
9  DeepSeek-V4-Pro(有术语+有别名)  ['宣肺降逆', '化痰止咳', '补肺固表']  ...  0.000000         0.0

[10 rows x 9 columns]

计算完成
输出文件：
H:\LAB\out-data\模型填补验证(out)\治则治法\治法\07逐医案评价指标结果(P-R-F1).xlsx
'''