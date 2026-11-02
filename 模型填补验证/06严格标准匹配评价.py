import pandas as pd
import os
import ast
# 1. 路径
base_dir = r"H:\LAB\out-data\模型填补验证(out)\证候"
input_file = os.path.join(
    base_dir,
    "中医证候填补_标准化结果.xlsx"
)
output_detail = os.path.join(
    base_dir,
    "06逐医案严格匹配结果.xlsx"
)
output_summary = os.path.join(
    base_dir,
    "06模型严格评价指标统计.xlsx"
)
# 2. 读取
df = pd.read_excel(input_file)
print("数据规模:", df.shape)
# 3. 模型列
models = {

"DeepSeek-V4-Pro(有术语+有别名)":
"DeepSeek-V4-Pro(有术语+有别名)_norm_list",

"DeepSeek-V4-Pro(有术语+无别名)":
"DeepSeek-V4-Pro(有术语+无别名)_norm_list",

"DeepSeek-V4-Pro(无术语+有别名)":
"DeepSeek-V4-Pro(无术语+有别名)_norm_list",

"DeepSeek-V4-Pro(无术语+无别名)":
"DeepSeek-V4-Pro(无术语+无别名)_norm_list",


"ChatGPT-5.4(有术语+有别名)":
"ChatGPT-5.4(有术语+有别名)_norm_list",

"ChatGPT-5.4(有术语+无别名)":
"ChatGPT-5.4(有术语+无别名)_norm_list",

"ChatGPT-5.4(无术语+有别名)":
"ChatGPT-5.4(无术语+有别名)_norm_list",

"ChatGPT-5.4(无术语+无别名)":
"ChatGPT-5.4(无术语+无别名)_norm_list"

}
# 4. list恢复
def restore_list(x):

    if isinstance(x,list):
        return x

    try:
        return ast.literal_eval(x)

    except:
        return []

for col in ["专家3_norm_list"] + list(models.values()):

    df[col] = df[col].apply(
        restore_list
    )
# 5. 单医案评价
records=[]
def evaluate(gold,pred):

    gold=set(gold)
    pred=set(pred)
    TP=len(
        gold & pred
    )
    FP=len(
        pred-gold
    )
    FN=len(
        gold-pred
    )
    if pred==gold:
        status="完全匹配"
    elif TP>0:
        status="部分匹配"
    else:
        status="不匹配"
    return TP,FP,FN,status
for model, col in models.items():
    for idx,row in df.iterrows():

        gold=row["专家3_norm_list"]

        pred=row[col]


        TP,FP,FN,status=evaluate(
            gold,
            pred
        )
        records.append({

            "ID":row["ID"],

            "模型":model,

            "专家证候":gold,

            "模型预测":pred,

            "匹配状态":status,

            "TP":TP,

            "FP":FP,

            "FN":FN

        })
detail=pd.DataFrame(records)
detail.to_excel(
    output_detail,
    index=False
)
# 6. 汇总指标
summary=[]
for model in models.keys():

    temp=detail[
        detail["模型"]==model
    ]
    TP=temp["TP"].sum()
    FP=temp["FP"].sum()
    FN=temp["FN"].sum()
    precision=TP/(TP+FP) if TP+FP else 0

    recall=TP/(TP+FN) if TP+FN else 0
    micro_f1=(
        2*precision*recall/
        (precision+recall)
        if precision+recall else 0
    )
    # Macro-F1
    f1_each=[]
    for _,r in temp.iterrows():

        p=r["TP"]/(r["TP"]+r["FP"]) if r["TP"]+r["FP"] else 0

        rec=r["TP"]/(r["TP"]+r["FN"]) if r["TP"]+r["FN"] else 0

        f1=(
            2*p*rec/(p+rec)
            if p+rec else 0
        )
        f1_each.append(f1)
    macro_f1=sum(f1_each)/len(f1_each)
    # 匹配数量
    complete=sum(
        temp["匹配状态"]=="完全匹配"
    )
    partial=sum(
        temp["匹配状态"]=="部分匹配"
    )
    mismatch=sum(
        temp["匹配状态"]=="不匹配"
    )
    # 输出数量
    model_col=models[model]
    output_num=sum(
        df[model_col].apply(len)
    )
    expert_num=sum(
        df["专家3_norm_list"].apply(len)
    )
    avg_output=output_num/len(df)
    bias=(output_num-expert_num)/expert_num
    summary.append({
        "模型":model,
        "完全匹配医案数":complete,
        "部分匹配医案数":partial,
        "不匹配医案数":mismatch,
        "Micro-Precision":precision,
        "Micro-Recall":recall,
        "Micro-F1":micro_f1,
        "Macro-F1":macro_f1,
        "平均输出证候数量":avg_output,
        "输出数量偏差":bias
    })
summary_df=pd.DataFrame(summary)
summary_df.to_excel(
    output_summary,
    index=False
)
# 7. 标准化证候数量统计
output_num_file = os.path.join(
    base_dir,
    "证候填补结果_标准化数量统计.xlsx"
)
print("\n========== 标准化证候数量统计 ==========")
statistics = []
for model, col in models.items():
    counts = (
        df[col]
        .apply(len)
    )
    print("\n", model)
    print(
        counts.value_counts()
        .sort_index()
    )
    statistics.append({
        "来源":
        model,
        "平均证候数量":
        counts.mean(),
        "最小数量":
        counts.min(),
        "最大数量":
        counts.max(),
        "1个证候数量":
        (counts == 1).sum(),
        "2个证候数量":
        (counts == 2).sum(),
        "3个证候数量":
        (counts == 3).sum(),
        "医案总数":
        len(df),
        "证候总数量":
        counts.sum()

    })
stat_df = pd.DataFrame(
    statistics
)
stat_df.to_excel(
    output_num_file,
    index=False
)
print("\n标准化证候数量统计完成:")
print(output_num_file)
print("\n完成")
print(output_detail)
print(output_summary)
#输出结果
'''
数据规模: (249, 28)

========== 标准化证候数量统计 ==========

 DeepSeek-V4-Pro(有术语+有别名)
DeepSeek-V4-Pro(有术语+有别名)_norm_list
0     36
1    213
Name: count, dtype: int64

 DeepSeek-V4-Pro(有术语+无别名)
DeepSeek-V4-Pro(有术语+无别名)_norm_list
0     48
1    201
Name: count, dtype: int64

 DeepSeek-V4-Pro(无术语+有别名)
DeepSeek-V4-Pro(无术语+有别名)_norm_list
0      3
1    193
2     50
3      3
Name: count, dtype: int64

 DeepSeek-V4-Pro(无术语+无别名)
DeepSeek-V4-Pro(无术语+无别名)_norm_list
0      5
1    165
2     76
3      3
Name: count, dtype: int64

 ChatGPT-5.4(有术语+有别名)
ChatGPT-5.4(有术语+有别名)_norm_list
0      6
1    243
Name: count, dtype: int64

 ChatGPT-5.4(有术语+无别名)
ChatGPT-5.4(有术语+无别名)_norm_list
0      5
1    244
Name: count, dtype: int64

 ChatGPT-5.4(无术语+有别名)
ChatGPT-5.4(无术语+有别名)_norm_list
0      8
1    241
Name: count, dtype: int64

 ChatGPT-5.4(无术语+无别名)
ChatGPT-5.4(无术语+无别名)_norm_list
0      1
1    244
2      4
Name: count, dtype: int64

标准化证候数量统计完成:
H:\LAB\out-data\模型填补验证(out)\证候\证候填补结果_标准化数量统计.xlsx

完成
H:\LAB\out-data\模型填补验证(out)\证候\06逐医案严格匹配结果.xlsx
H:\LAB\out-data\模型填补验证(out)\证候\06模型严格评价指标统计.xlsx
'''