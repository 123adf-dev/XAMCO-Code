import pandas as pd
import os
# 1. 文件路径
base_dir = r"H:\LAB\out-data\模型填补验证(out)\证候"
input_file = os.path.join(
    base_dir,
    "06逐医案严格匹配结果.xlsx"
)
output_file = os.path.join(
    base_dir,
    "07逐医案评价指标结果(P-R-F1).xlsx"
)
# 2. 读取数据
df = pd.read_excel(input_file)
print("数据规模：", df.shape)
# 3. 安全计算函数
def safe_divide(a, b):
    if b == 0:
        return 0
    return a / b
def calculate_f1(p, r):
    if p + r == 0:
        return 0
    return 2 * p * r / (p + r)
# 4. 逐医案计算 Precision Recall F1
df["医案Precision"] = df.apply(
    lambda x:
    safe_divide(
        x["TP"],
        x["TP"] + x["FP"]
    ),
    axis=1
)
df["医案Recall"] = df.apply(
    lambda x:

    safe_divide(
        x["TP"],
        x["TP"] + x["FN"]
    ),
    axis=1
)
df["医案F1-score"] = df.apply(
    lambda x:
    calculate_f1(
        x["医案Precision"],
        x["医案Recall"]
    ),
    axis=1
)
# 5. 查看结果
print("\n========== 示例 ==========")
print(
    df[
        [
            "模型",
            "专家证候",
            "模型预测",
            "TP",
            "FP",
            "FN",
            "医案Precision",
            "医案Recall",
            "医案F1-score"
        ]

    ].head(10)

)
# 6. 保存
df.to_excel(output_file,index=False)
print("\n计算完成")
print("输出文件：")
print(output_file)
'''
数据规模： (1992, 8)

========== 示例 ==========
                         模型       专家证候  ... 医案Recall  医案F1-score
0  DeepSeek-V4-Pro(有术语+有别名)  ['肺肾气虚证']  ...      0.0         0.0
1  DeepSeek-V4-Pro(有术语+有别名)  ['肾不纳气证']  ...      1.0         1.0
2  DeepSeek-V4-Pro(有术语+有别名)   ['肺阴虚证']  ...      0.0         0.0
3  DeepSeek-V4-Pro(有术语+有别名)  ['痰瘀阻肺证']  ...      0.0         0.0
4  DeepSeek-V4-Pro(有术语+有别名)  ['肺郁水停证']  ...      0.0         0.0
5  DeepSeek-V4-Pro(有术语+有别名)  ['肾阳不足证']  ...      0.0         0.0
6  DeepSeek-V4-Pro(有术语+有别名)  ['表寒里热证']  ...      0.0         0.0
7  DeepSeek-V4-Pro(有术语+有别名)  ['热犯肺胃证']  ...      0.0         0.0
8  DeepSeek-V4-Pro(有术语+有别名)  ['燥邪伤阴证']  ...      0.0         0.0
9  DeepSeek-V4-Pro(有术语+有别名)  ['肺胃湿热证']  ...      0.0         0.0

[10 rows x 9 columns]

计算完成
输出文件：
H:\LAB\out-data\模型填补验证(out)\证候\07逐医案评价指标结果(P-R-F1).xlsx
'''