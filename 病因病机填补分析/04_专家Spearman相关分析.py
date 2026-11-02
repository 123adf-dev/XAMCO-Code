"""
功能：
计算两位中医专家评分的Spearman秩相关系数
分析：
1. 初始专家评价：专家1初始评分 vs 专家2初始评分
2. 专家3仲裁后：专家1复评分 vs 专家2复评分
输出：
Spearman相关分析结果.xlsx
"""
import os
import pandas as pd
from scipy.stats import spearmanr
# 1. 路径
input_file = r"H:\LAB\pri-data\中医专家填补\021_病因病机推理合理性专家评价\分析表（病因病机）.xlsx"
output_dir = r"H:\LAB\out-data\病因病机填补分析"
os.makedirs(output_dir, exist_ok=True)
output_file = os.path.join(output_dir, "专家Spearman相关分析.xlsx")
# 2. 读取数据
df = pd.read_excel(input_file)
df = df.dropna(how="all")
# 3. 数据类型转换
score_columns = [
    "专家1初始评分",
    "专家2初始评分",
    "专家1复评分",
    "专家2复评分"
]
for col in score_columns:
    df[col] = pd.to_numeric(df[col], errors="coerce")
# 4. 初始评价 Spearman
initial_df = df.dropna(subset=["专家1初始评分", "专家2初始评分"])
rho_initial, p_initial = spearmanr(
    initial_df["专家1初始评分"],
    initial_df["专家2初始评分"]
)
# 5. 仲裁后 Spearman
final_df = df.dropna(subset=["专家1复评分", "专家2复评分"])
rho_final, p_final = spearmanr(
    final_df["专家1复评分"],
    final_df["专家2复评分"]
)
# 6. 输出结果
result = pd.DataFrame({
    "评价阶段": ["初始专家评价", "专家3仲裁后评价"],
    "样本数量": [len(initial_df), len(final_df)],
    "Spearman相关系数": [round(rho_initial, 4), round(rho_final, 4)],
    "P值": [round(p_initial, 6), round(p_final, 6)]
})
with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
    result.to_excel(writer, sheet_name="Spearman结果", index=False)
# 7. 输出
print("=" * 60)
print("Spearman相关分析完成")
print("=" * 60)
print(f"初始评价 Spearman: {round(rho_initial, 4)}, P={round(p_initial, 6)}")
print(f"专家3后 Spearman: {round(rho_final, 4)}, P={round(p_final, 6)}")
print("\n输出文件：")
print(output_file)
'''
============================================================
Spearman相关分析完成
============================================================
初始评价 Spearman: 0.3569 P= 4.4e-05
专家3后 Spearman: 0.3403 P= 0.000103
输出文件：
H:\LAB\out-data\病因病机填补分析\专家Spearman相关分析.xlsx
'''