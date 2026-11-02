import pandas as pd
import os
# 1. 文件路径
input_file = r"H:\LAB\pri-data\中医专家填补\证候1\模型与中医专家(证候).xlsx"
output_dir = r"H:\LAB\out-data\模型填补验证(out)\证候"
os.makedirs(output_dir, exist_ok=True)
# 2. 读取数据
df_raw = pd.read_excel(input_file)
print("原始数据量：", df_raw.shape)
# 3. 模型列
model_columns = [
    "DeepSeek-V4-Pro(有术语+有别名)",
    "DeepSeek-V4-Pro(有术语+无别名)",
    "DeepSeek-V4-Pro(无术语+有别名)",
    "DeepSeek-V4-Pro(无术语+无别名)",

    "ChatGPT-5.4(有术语+有别名)",
    "ChatGPT-5.4(有术语+无别名)",
    "ChatGPT-5.4(无术语+有别名)",
    "ChatGPT-5.4(无术语+无别名)"
]
# 4. 转换函数
def 转换证候为列表(value):

    if pd.isna(value):
        return []
    value = str(value).strip()
    if value == "":
        return []
    for sep in ["、", "；", ";"]:

        value = value.replace(
            sep,
            "，"
        )
    result = [
        x.strip()
        for x in value.split("，")
        if x.strip() != ""
    ]
    return result
# 5. 创建list结果数据
df = pd.DataFrame()
# 保留ID
df["ID"] = df_raw["ID"]
# 专家
df["专家3_list"] = df_raw["专家3"].apply(转换证候为列表)
# 模型
for col in model_columns:
    df[col+"_list"] = df_raw[col].apply(转换证候为列表)
print("\n========== list转换示例 ==========")
print(df.head())
# 6. 数量统计
distribution = []
source_columns = {

    "专家3":
    "专家3_list"

}
for col in model_columns:
    source_columns[col] = col+"_list"
for name,col in source_columns.items():
    count = (
        df[col]
        .apply(len)
        .value_counts()
        .sort_index()
    )
    print("\n",name)
    print(count)
    total = (
        df[col]
        .apply(len)
        .sum()
    )
    for num, cases in count.items():

        distribution.append(

            {

                "来源":name,

                "证候数量":num,

                "医案数量":cases,

                "证候总数量":total

            }

        )
distribution_df = pd.DataFrame(distribution)
# 7. 保存list数据
output_file1 = os.path.join(output_dir,"中医证候填补_list结果.xlsx")
df.to_excel(output_file1,index=False)
# 8. 保存统计
output_file2 = os.path.join(output_dir,"中医证候数量分布统计.xlsx")
distribution_df.to_excel(output_file2,index=False)
print("\n==============================")
print("list结果：")
print(output_file1)
print("\n统计结果：")
print(output_file2)
#输出结果
'''
原始数据量： (249, 10)

========== list转换示例 ==========
   ID 专家3_list  ... ChatGPT-5.4(无术语+有别名)_list ChatGPT-5.4(无术语+无别名)_list
0   1  [肺肾气虚证]  ...                   [肾不纳气证]                    [肾不纳气]
1   2  [肾不纳气证]  ...                   [肾不纳气证]                   [肾不纳气证]
2   3  [肺阴亏虚证]  ...                   [肺肾阴虚证]                    [肺肾阴虚]
3   4  [痰瘀阻肺证]  ...                   [热毒酿脓证]                   [痰瘀蕴肺证]
4   5  [肺郁水停证]  ...                   [水气射肺证]                   [肺郁水气证]

[5 rows x 10 columns]

 专家3
专家3_list
1    148
2     87
3     14
Name: count, dtype: int64

 DeepSeek-V4-Pro(有术语+有别名)
DeepSeek-V4-Pro(有术语+有别名)_list
0     36
1    213
Name: count, dtype: int64

 DeepSeek-V4-Pro(有术语+无别名)
DeepSeek-V4-Pro(有术语+无别名)_list
0     48
1    201
Name: count, dtype: int64

 DeepSeek-V4-Pro(无术语+有别名)
DeepSeek-V4-Pro(无术语+有别名)_list
0      3
1    193
2     50
3      3
Name: count, dtype: int64

 DeepSeek-V4-Pro(无术语+无别名)
DeepSeek-V4-Pro(无术语+无别名)_list
0      5
1    165
2     76
3      3
Name: count, dtype: int64

 ChatGPT-5.4(有术语+有别名)
ChatGPT-5.4(有术语+有别名)_list
0      6
1    243
Name: count, dtype: int64

 ChatGPT-5.4(有术语+无别名)
ChatGPT-5.4(有术语+无别名)_list
0      5
1    244
Name: count, dtype: int64

 ChatGPT-5.4(无术语+有别名)
ChatGPT-5.4(无术语+有别名)_list
0      8
1    241
Name: count, dtype: int64

 ChatGPT-5.4(无术语+无别名)
ChatGPT-5.4(无术语+无别名)_list
0      1
1    244
2      4
Name: count, dtype: int64

==============================
list结果：
H:\LAB\out-data\模型填补验证(out)\证候\中医证候填补_list结果.xlsx

统计结果：
H:\LAB\out-data\模型填补验证(out)\证候\中医证候数量分布统计.xlsx


'''