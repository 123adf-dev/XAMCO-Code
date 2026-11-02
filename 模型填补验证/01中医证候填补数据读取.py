import pandas as pd
# 1. 设置Excel路径
input_file = r"H:\LAB\pri-data\中医专家填补\证候1\模型与中医专家(证候).xlsx"
# 2. 读取Excel文件
df = pd.read_excel(input_file)
# 3. 查看数据基本信息
print("========== 数据前5行 ==========")
print(df.head())
print("\n========== 数据维度 ==========")
print(df.shape)
print("\n========== 数据列名 ==========")
for i, col in enumerate(df.columns):
    print(i, col)
# 4. 查看缺失情况
print("\n========== 各列缺失数量 ==========")
print(df.isnull().sum())
# 5. 查看数据类型
print("\n========== 数据类型 ==========")
print(df.dtypes)
#6 输出结果
'''
   ID    专家3  ... ChatGPT-5.4(无术语+有别名) ChatGPT-5.4(无术语+无别名)
0   1  肺肾气虚证  ...                肾不纳气证                 肾不纳气
1   2  肾不纳气证  ...                肾不纳气证                肾不纳气证
2   3  肺阴亏虚证  ...                肺肾阴虚证                 肺肾阴虚
3   4  痰瘀阻肺证  ...                热毒酿脓证                痰瘀蕴肺证
4   5  肺郁水停证  ...                水气射肺证                肺郁水气证

[5 rows x 10 columns]

========== 数据维度 ==========
(249, 10)

========== 数据列名 ==========
0 ID
1 专家3
2 DeepSeek-V4-Pro(有术语+有别名)
3 DeepSeek-V4-Pro(有术语+无别名)
4 DeepSeek-V4-Pro(无术语+有别名)
5 DeepSeek-V4-Pro(无术语+无别名)
6 ChatGPT-5.4(有术语+有别名)
7 ChatGPT-5.4(有术语+无别名)
8 ChatGPT-5.4(无术语+有别名)
9 ChatGPT-5.4(无术语+无别名)

========== 各列缺失数量 ==========
ID                              0
专家3                            0
DeepSeek-V4-Pro(有术语+有别名)    36
DeepSeek-V4-Pro(有术语+无别名)    48
DeepSeek-V4-Pro(无术语+有别名)     3
DeepSeek-V4-Pro(无术语+无别名)     5
ChatGPT-5.4(有术语+有别名)         6
ChatGPT-5.4(有术语+无别名)         5
ChatGPT-5.4(无术语+有别名)         8
ChatGPT-5.4(无术语+无别名)         1
dtype: int64

========== 数据类型 ==========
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

'''

