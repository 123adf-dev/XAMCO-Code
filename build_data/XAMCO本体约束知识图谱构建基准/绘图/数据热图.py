"""
用途：读取 XAMCO_V4_四模型正式评价指标汇总.xlsx
仅生成 Figure 2: 补充指标的 12行 × 7列 分区矩阵 (统一采用 Times New Roman 字体)
"""
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path
# 1. 路径全局配置
excel_path = Path(
    r"H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\003_XAMCO本体Schema约束知识图谱构建基准_V4_自动Gold\关键字段核查\XAMCO_V4_四模型正式评价指标汇总.xlsx"
)
if not excel_path.exists():
    raise FileNotFoundError(f"找不到指定的 Excel 文件，请确认路径：{excel_path}")
# 统一使用 Times New Roman 字体
plt.rcParams['font.family'] = 'Times New Roman'
plt.rcParams['axes.unicode_minus'] = False
sns.set_theme(style="white", font="Times New Roman")
#  2. 数据读取与预处理 
df_core = pd.read_excel(excel_path, sheet_name="01_核心评价指标")
df_supp = pd.read_excel(excel_path, sheet_name="02_补充评价指标")
model_order = ["GPT-5.5", "Qwen3.8-Max", "DeepSeek-V4-Pro", "Gemini 3.8 Flash"]
cond_order = ["C0_VOCABULARY", "C1_FLAT_SCHEMA", "C2_HIERARCHICAL_SCHEMA"]
cond_short = {"C0_VOCABULARY": "C0", "C1_FLAT_SCHEMA": "C1", "C2_HIERARCHICAL_SCHEMA": "C2"}
df_core['Condition_Short'] = df_core['Schema条件'].map(cond_short)
#  3. 绘制 Figure 2: 补充指标 12行 × 7列 分区矩阵 
fig2, ax_supp = plt.subplots(figsize=(10, 6), dpi=300)
supp_cols = [
    "Entity Precision", "Entity Recall", "Entity Micro-F1",
    "Fact Triple Precision", "Fact Triple Recall", "Fact Triple Micro-F1",
    "Relation Macro-F1"
]
# 严格按 ['模型', 'Schema条件', '条件说明'] 进行联合匹配
merged_supp = pd.merge(
    df_supp,
    df_core[['模型', 'Schema条件', '条件说明', 'Condition_Short']],
    on=['模型', 'Schema条件', '条件说明'],
    how='inner'
)
merged_supp['Model_Cond'] = merged_supp['模型'] + " (" + merged_supp['Condition_Short'] + ")"
supp_pivot = merged_supp.set_index('Model_Cond')[supp_cols]
sns.heatmap(
    supp_pivot,
    annot=True,
    fmt=".4f",
    cmap="Blues",
    cbar_kws={'label': 'Score / Rate Value', 'shrink': 0.8},
    linewidths=0.8,
    linecolor='white',
    ax=ax_supp,
    vmin=0.4, vmax=0.8
)
ax_supp.set_xlabel("Evaluation Dimensions", fontsize=10, fontweight='bold')
ax_supp.set_ylabel("Evaluated Models & Conditions", fontsize=10, fontweight='bold')
plt.xticks(rotation=25, ha='right', fontsize=9)
plt.yticks(fontsize=9)
plt.tight_layout()
output_fig2 = excel_path.parent / "Figure_2_Supplementary_Partitioned_Matrix.pdf"
plt.savefig(output_fig2, format='pdf', bbox_inches='tight')
plt.savefig(output_fig2.with_suffix('.png'), format='png', bbox_inches='tight', dpi=300)
print(f"\n✅ Figure 2 已成功生成并保存至:\nPDF: {output_fig2}\nPNG: {output_fig2.with_suffix('.png')}")
plt.show()

'''
评价指标图2
✅ Figure 2 已成功生成并保存至:
PDF: H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\003_XAMCO本体Schema约束知识图谱构建基准_V4_自动Gold\关键字段核查\Figure_2_Supplementary_Partitioned_Matrix.pdf
PNG: H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\003_XAMCO本体Schema约束知识图谱构建基准_V4_自动Gold\关键字段核查\Figure_2_Supplementary_Partitioned_Matrix.png
'''