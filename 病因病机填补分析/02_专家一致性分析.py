"""
功能：
计算病因病机推理结果专家评价一致性
分析内容：
1. 初始专家评分一致性：Expert1初始评分 vs Expert2初始评分
2. 专家3仲裁后评分一致性：Expert1复评分 vs Expert2复评分
评价指标：
Weighted Cohen's Kappa
输入：
分析表（病因病机）.xlsx
输出：
专家一致性分析结果.xlsx
"""
import os
import pandas as pd
from sklearn.metrics import cohen_kappa_score
# 1. 文件路径
input_file = r"H:\LAB\pri-data\中医专家填补\021_病因病机推理合理性专家评价\分析表（病因病机）.xlsx"
output_dir = r"H:\LAB\out-data\病因病机填补分析"
os.makedirs(output_dir, exist_ok=True)
output_file = os.path.join(output_dir, "专家一致性分析结果.xlsx")
# 2. 读取数据
print("=" * 60)
print("读取专家评分数据")
print("=" * 60)
df = pd.read_excel(input_file)
df = df.dropna(how="all")
print("病例数量：", len(df))
# 3. 转换评分格式
score_columns = [
    "专家1初始评分",
    "专家2初始评分",
    "专家1复评分",
    "专家2复评分"
]
for col in score_columns:
    df[col] = pd.to_numeric(df[col], errors="coerce")

# 删除评分缺失病例
initial_df = df.dropna(subset=["专家1初始评分", "专家2初始评分"])
final_df = df.dropna(subset=["专家1复评分", "专家2复评分"])
# 4. 初始阶段 Weighted Kappa
kappa_initial = cohen_kappa_score(
    initial_df["专家1初始评分"],
    initial_df["专家2初始评分"],
    weights="quadratic"
)
# 5. 仲裁后 Weighted Kappa
kappa_final = cohen_kappa_score(
    final_df["专家1复评分"],
    final_df["专家2复评分"],
    weights="quadratic"
)
# 6. 评分差异统计
initial_difference = (initial_df["专家1初始评分"] - initial_df["专家2初始评分"]).abs()
final_difference = (final_df["专家1复评分"] - final_df["专家2复评分"]).abs()

difference_summary = pd.DataFrame({
    "阶段": ["初始评价", "专家3仲裁后评价"],
    "平均绝对评分差": [
        round(initial_difference.mean(), 4),
        round(final_difference.mean(), 4)
    ],
    "评分差≥2数量": [
        (initial_difference >= 2).sum(),
        (final_difference >= 2).sum()
    ]
})
# 7. 输出结果
kappa_result = pd.DataFrame({
    "评价阶段": ["初始专家评价", "专家3仲裁后评价"],
    "样本数量": [len(initial_df), len(final_df)],
    "Weighted Cohen's Kappa": [
        round(kappa_initial, 4),
        round(kappa_final, 4)
    ]
})
with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
    kappa_result.to_excel(writer, sheet_name="Kappa结果", index=False)
    difference_summary.to_excel(writer, sheet_name="评分差异统计", index=False)
# 8. 输出结果
print("一致性分析完成")
print("\n初始评价 Weighted Kappa:")
print(round(kappa_initial, 4))
print("\n专家3后 Weighted Kappa:")
print(round(kappa_final, 4))
print("\n结果文件：")
print(output_file)

'''
读取专家评分数据
病例数量： 125
一致性分析完成
初始评价 Weighted Kappa:
0.3545
专家3后 Weighted Kappa:
0.3802
结果文件：
H:\LAB\out-data\病因病机填补分析\专家一致性分析结果.xlsx
'''