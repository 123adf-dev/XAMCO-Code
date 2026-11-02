"""
功能：
分析专家3仲裁流程对病因病机推理结果的影响
规则：
根据专家评价表中“是否进入专家3”字段筛选病例
统计：
1. 专家3介入病例数量
2. 仲裁前平均评分
3. 仲裁后平均评分
4. 平均评分提升
输入：
H:\\LAB\\pri-data\\中医专家填补\\021_病因病机推理合理性专家评价\\分析表（病因病机）.xlsx
输出：
H:\\LAB\\out-data\\病因病机填补分析\\专家3仲裁效果分析.xlsx
"""
import os
import pandas as pd
# 1. 路径
input_file = r"H:\LAB\pri-data\中医专家填补\021_病因病机推理合理性专家评价\分析表（病因病机）.xlsx"
output_dir = r"H:\LAB\out-data\病因病机填补分析"
os.makedirs(output_dir, exist_ok=True)
output_file = os.path.join(output_dir, "专家3仲裁效果分析.xlsx")
# 2. 读取数据
df = pd.read_excel(input_file)
df = df.dropna(how="all")
# 3. 类型转换
score_columns = [
    "专家1初始评分",
    "专家2初始评分",
    "专家1复评分",
    "专家2复评分"
]
for col in score_columns:
    df[col] = pd.to_numeric(df[col], errors="coerce")
# 4. 根据人工确认字段筛选专家3病例
df["是否进入专家3"] = df["是否进入专家3"].astype(str).str.strip()
expert3_df = df[df["是否进入专家3"] == "是"].copy()
# 5. 计算评分变化
expert3_df["初始评分差"] = (expert3_df["专家1初始评分"] - expert3_df["专家2初始评分"]).abs()
expert3_df["仲裁前平均评分"] = (expert3_df["专家1初始评分"] + expert3_df["专家2初始评分"]) / 2
expert3_df["仲裁后平均评分"] = (expert3_df["专家1复评分"] + expert3_df["专家2复评分"]) / 2
expert3_df["评分提升"] = expert3_df["仲裁后平均评分"] - expert3_df["仲裁前平均评分"]
# 6. 汇总
summary = pd.DataFrame({
    "统计指标": [
        "总病例数",
        "进入专家3病例数",
        "专家3介入比例",
        "仲裁前平均评分",
        "仲裁后平均评分",
        "平均评分提升"
    ],
    "结果": [
        len(df),
        len(expert3_df),
        f"{len(expert3_df) / len(df) * 100:.2f}%",
        round(expert3_df["仲裁前平均评分"].mean(), 4),
        round(expert3_df["仲裁后平均评分"].mean(), 4),
        round(expert3_df["评分提升"].mean(), 4)
    ]
})
# 7. 明细
detail_columns = [
    "ID",
    "LLM生成病因病机",
    "专家1初始评分",
    "专家2初始评分",
    "初始评分差",
    "专家3修订结果",
    "专家1复评分",
    "专家2复评分",
    "仲裁前平均评分",
    "仲裁后平均评分",
    "评分提升"
]
detail = expert3_df[detail_columns]
# 8. 输出Excel
with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
    summary.to_excel(writer, sheet_name="专家3仲裁效果统计", index=False)
    detail.to_excel(writer, sheet_name="专家3病例明细", index=False)
print("=" * 60)
print("专家3仲裁效果分析完成")
print("=" * 60)
print("进入专家3病例数：", len(expert3_df))
print("专家3介入比例：", f"{len(expert3_df) / len(df) * 100:.2f}%")
print("仲裁前平均评分：", round(expert3_df["仲裁前平均评分"].mean(), 4))
print("仲裁后平均评分：", round(expert3_df["仲裁后平均评分"].mean(), 4))
print("平均提升值：", round(expert3_df["评分提升"].mean(), 4))
print("\n输出文件：")
print(output_file)

'''
============================================================
专家3仲裁效果分析完成
============================================================
进入专家3病例数： 11
专家3介入比例： 8.80%
仲裁前平均评分： 3.455
仲裁后平均评分： 4.5
平均提升值： 1.045

输出文件：
H:\LAB\out-data\病因病机填补分析\专家3仲裁效果分析.xlsx
'''