"""
功能：
1. 统计病因病机推理结果初始专家评价
2. 统计专家3仲裁后专家复评分
3. 统计专家3介入数量及比例
输入：
H:\\LAB\\pri-data\\中医专家填补\\021_病因病机推理合理性专家评价\\分析表（病因病机）.xlsx
输出：
H:\\LAB\\out-data\\病因病机填补分析\\专家评分统计结果.xlsx
"""
import os
import pandas as pd
# 1. 文件路径
input_file = r"H:\LAB\pri-data\中医专家填补\021_病因病机推理合理性专家评价\分析表（病因病机）.xlsx"
output_dir = r"H:\LAB\out-data\病因病机填补分析"
os.makedirs(output_dir, exist_ok=True)
output_file = os.path.join(output_dir, "专家评分统计结果.xlsx")
# 2. 读取数据
print("开始读取专家评价数据")
df = pd.read_excel(input_file)
df = df.dropna(how="all")
print("有效病例数量：", len(df))
# 3. 检查字段
required_columns = [
    "ID",
    "LLM生成病因病机",
    "专家1初始评分",
    "专家2初始评分",
    "是否进入专家3",
    "专家3修订结果",
    "专家1复评分",
    "专家2复评分"
]
missing_columns = [col for col in required_columns if col not in df.columns]
if missing_columns:
    raise ValueError(f"缺少以下字段，请检查Excel表头：{missing_columns}")
print("字段检查通过")
# 4. 评分字段转换
score_columns = [
    "专家1初始评分",
    "专家2初始评分",
    "专家1复评分",
    "专家2复评分"
]
for col in score_columns:
    df[col] = pd.to_numeric(df[col], errors="coerce")
# 5. 初始专家评分统计
expert1_before_mean = df["专家1初始评分"].mean()
expert2_before_mean = df["专家2初始评分"].mean()
before_mean = (expert1_before_mean + expert2_before_mean) / 2
# 6. 专家3仲裁后评分统计
expert1_after_mean = df["专家1复评分"].mean()
expert2_after_mean = df["专家2复评分"].mean()
after_mean = (expert1_after_mean + expert2_after_mean) / 2
# 7. 专家3介入统计
total_cases = len(df)
expert3_cases = df["是否进入专家3"].astype(str).str.strip().eq("是").sum()
expert3_ratio = expert3_cases / total_cases * 100
# 8. 生成统计结果
score_summary = pd.DataFrame({
    "评价阶段": ["初始专家评价", "专家3仲裁后评价"],
    "专家1平均评分": [round(expert1_before_mean, 4), round(expert1_after_mean, 4)],
    "专家2平均评分": [round(expert2_before_mean, 4), round(expert2_after_mean, 4)],
    "总体平均评分": [round(before_mean, 4), round(after_mean, 4)]
})
expert3_summary = pd.DataFrame({
    "统计项目": ["总病例数", "进入专家3病例数", "专家3介入比例"],
    "结果": [total_cases, expert3_cases, f"{expert3_ratio:.2f}%"]
})
# 9. 输出Excel
with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
    score_summary.to_excel(writer, sheet_name="专家评分统计", index=False)
    expert3_summary.to_excel(writer, sheet_name="专家3统计", index=False)
# 10. 输出运行结果
print("分析完成")
print("\n【初始专家评价】")
print(f"专家1平均评分：{expert1_before_mean:.4f}")
print(f"专家2平均评分：{expert2_before_mean:.4f}")
print(f"总体平均评分：{before_mean:.4f}")
print("\n【专家3仲裁后评价】")
print(f"专家1复评分平均：{expert1_after_mean:.4f}")
print(f"专家2复评分平均：{expert2_after_mean:.4f}")
print(f"总体平均评分：{after_mean:.4f}")
print("\n【专家3流程】")
print(f"总病例数：{total_cases}")
print(f"进入专家3病例数：{expert3_cases}")
print(f"专家3介入比例：{expert3_ratio:.4f}%")
print("\n结果文件：")
print(output_file)

'''
开始读取专家评价数据
有效病例数量： 125
字段检查通过
分析完成
【初始专家评价】
专家1平均评分：4.808
专家2平均评分：4.608
总体平均评分：4.708
【专家3仲裁后评价】
专家1复评分平均：4.840
专家2复评分平均：4.760
总体平均评分：4.800
【专家3流程】
总病例数：125
进入专家3病例数：11
专家3介入比例：8.80%
结果文件：
H:\LAB\out-data\病因病机填补分析\专家评分统计结果.xlsx
'''