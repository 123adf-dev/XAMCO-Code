"""
文件名称：
06治则严格标准匹配评价.py
功能：
基于标准化后的治则结果，
进行模型预测结果与专家结果的严格集合匹配评价。
评价：
TP, FP, FN, 完全匹配, 部分匹配, 不匹配
指标：
Precision, Recall, Micro-F1, Macro-F1
数量分析：
平均输出治则数量, 治则数量偏差
输入：
治则填补结果_标准化.xlsx
输出：
1. 06逐医案严格匹配结果.xlsx
2. 06模型严格评价指标统计.xlsx
"""
import ast
import os
import pandas as pd

# 1. 路径
base_dir = r"H:\LAB\out-data\模型填补验证(out)\治则治法\治则"
input_file = os.path.join(base_dir, "治则填补结果_标准化.xlsx")
output_detail = os.path.join(base_dir, "06逐医案严格匹配结果.xlsx")
output_summary = os.path.join(base_dir, "06模型严格评价指标统计.xlsx")

# 2. 读取
df = pd.read_excel(input_file)
print("=" * 60)
print("治则严格匹配评价")
print("=" * 60)
print("\n数据规模：")
print(df.shape)

# 3. 模型列
models = {
    "DeepSeek-V4-Pro(有术语+有别名)": "DeepSeek-V4-Pro(有术语+有别名)_norm_list",
    "DeepSeek-V4-Pro(有术语+无别名)": "DeepSeek-V4-Pro(有术语+无别名)_norm_list",
    "DeepSeek-V4-Pro(无术语+有别名)": "DeepSeek-V4-Pro(无术语+有别名)_norm_list",
    "DeepSeek-V4-Pro(无术语+无别名)": "DeepSeek-V4-Pro(无术语+无别名)_norm_list",
    "ChatGPT-5.4(有术语+有别名)": "ChatGPT-5.4(有术语+有别名)_norm_list",
    "ChatGPT-5.4(有术语+无别名)": "ChatGPT-5.4(有术语+无别名)_norm_list",
    "ChatGPT-5.4(无术语+有别名)": "ChatGPT-5.4(无术语+有别名)_norm_list",
    "ChatGPT-5.4(无术语+无别名)": "ChatGPT-5.4(无术语+无别名)_norm_list"
}


# 4. list恢复
def restore_list(x):
    if isinstance(x, list):
        return x
    try:
        return ast.literal_eval(str(x))
    except:
        return []


for col in ["专家3_norm_list"] + list(models.values()):
    df[col] = df[col].apply(restore_list)


# 5. 单医案严格匹配
def evaluate(gold, pred):
    gold = set(gold)
    pred = set(pred)
    TP = len(gold & pred)
    FP = len(pred - gold)
    FN = len(gold - pred)
    if pred == gold:
        status = "完全匹配"
    elif TP > 0:
        status = "部分匹配"
    else:
        status = "不匹配"
    return TP, FP, FN, status


records = []
for model, col in models.items():
    for _, row in df.iterrows():
        gold = row["专家3_norm_list"]
        pred = row[col]
        TP, FP, FN, status = evaluate(gold, pred)
        records.append({
            "ID": row["ID"],
            "模型": model,
            "专家治则": gold,
            "模型预测治则": pred,
            "匹配状态": status,
            "TP": TP,
            "FP": FP,
            "FN": FN
        })

detail = pd.DataFrame(records)
detail.to_excel(output_detail, index=False)

# 6. 模型总体指标
summary = []
for model in models.keys():
    temp = detail[detail["模型"] == model]
    TP = temp["TP"].sum()
    FP = temp["FP"].sum()
    FN = temp["FN"].sum()
    precision = TP / (TP + FP) if TP + FP else 0
    recall = TP / (TP + FN) if TP + FN else 0
    micro_f1 = (2 * precision * recall) / (precision + recall) if precision + recall else 0

    # Macro-F1
    f1_list = []
    for _, r in temp.iterrows():
        p = r["TP"] / (r["TP"] + r["FP"]) if r["TP"] + r["FP"] else 0
        rec = r["TP"] / (r["TP"] + r["FN"]) if r["TP"] + r["FN"] else 0
        f1 = (2 * p * rec) / (p + rec) if p + rec else 0
        f1_list.append(f1)
    macro_f1 = sum(f1_list) / len(f1_list)

    complete = sum(temp["匹配状态"] == "完全匹配")
    partial = sum(temp["匹配状态"] == "部分匹配")
    mismatch = sum(temp["匹配状态"] == "不匹配")

    # 数量统计
    output_num = sum(df[models[model]].apply(len))
    expert_num = sum(df["专家3_norm_list"].apply(len))
    avg_output = output_num / len(df)
    bias = (output_num - expert_num) / expert_num

    summary.append({
        "模型": model,
        "完全匹配医案数": complete,
        "部分匹配医案数": partial,
        "不匹配医案数": mismatch,
        "Micro-Precision": precision,
        "Micro-Recall": recall,
        "Micro-F1": micro_f1,
        "Macro-F1": macro_f1,
        "平均输出治则数量": avg_output,
        "治则数量偏差": bias
    })

summary_df = pd.DataFrame(summary)
summary_df.to_excel(output_summary, index=False)

# 7. 标准化治则数量统计
output_num_file = os.path.join(base_dir, "治则填补结果_标准化数量统计.xlsx")
print("\n========== 标准化治则数量统计 ==========")
statistics = []
for model, col in models.items():
    counts = df[col].apply(len)
    print("\n", model)
    print(counts.value_counts().sort_index())
    statistics.append({
        "来源": model,
        "平均治则数量": counts.mean(),
        "最小数量": counts.min(),
        "最大数量": counts.max(),
        "1个治则数量": (counts == 1).sum(),
        "2个治则数量": (counts == 2).sum(),
        "3个治则数量": (counts == 3).sum(),
        "医案总数": len(df),
        "治则总数量": counts.sum()
    })

stat_df = pd.DataFrame(statistics)
stat_df.to_excel(output_num_file, index=False)

print("\n标准化治则数量统计完成:")
print(output_num_file)
print("\n完成")
print(output_detail)
print(output_summary)
#输出结果
'''
============================================================
治则严格匹配评价
============================================================

数据规模：
(146, 28)

========== 标准化治则数量统计 ==========

 DeepSeek-V4-Pro(有术语+有别名)
DeepSeek-V4-Pro(有术语+有别名)_norm_list
1     46
2    100
Name: count, dtype: int64

 DeepSeek-V4-Pro(有术语+无别名)
DeepSeek-V4-Pro(有术语+无别名)_norm_list
1    48
2    98
Name: count, dtype: int64

 DeepSeek-V4-Pro(无术语+有别名)
DeepSeek-V4-Pro(无术语+有别名)_norm_list
1      4
2    142
Name: count, dtype: int64

 DeepSeek-V4-Pro(无术语+无别名)
DeepSeek-V4-Pro(无术语+无别名)_norm_list
1      3
2    143
Name: count, dtype: int64

 ChatGPT-5.4(有术语+有别名)
ChatGPT-5.4(有术语+有别名)_norm_list
1    85
2    61
Name: count, dtype: int64

 ChatGPT-5.4(有术语+无别名)
ChatGPT-5.4(有术语+无别名)_norm_list
1      1
2    145
Name: count, dtype: int64

 ChatGPT-5.4(无术语+有别名)
ChatGPT-5.4(无术语+有别名)_norm_list
1     21
2    125
Name: count, dtype: int64

 ChatGPT-5.4(无术语+无别名)
ChatGPT-5.4(无术语+无别名)_norm_list
1     30
2    116
Name: count, dtype: int64

标准化治则数量统计完成:
H:\LAB\out-data\模型填补验证(out)\治则治法\治则\治则填补结果_标准化数量统计.xlsx

完成
H:\LAB\out-data\模型填补验证(out)\治则治法\治则\06逐医案严格匹配结果.xlsx
H:\LAB\out-data\模型填补验证(out)\治则治法\治则\06模型严格评价指标统计.xlsx

'''