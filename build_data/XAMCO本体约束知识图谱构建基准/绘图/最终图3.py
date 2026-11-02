"""XAMCO V4 补充评价指标：Pearson 相关矩阵综合可视化及统计表自动导出（左上角补齐与整体右移完美版）"""
import warnings
from pathlib import Path
import numpy as np
import pandas as pd
import scipy.stats as stats
import statsmodels.api as sm
import matplotlib.pyplot as plt
import matplotlib as mpl
import seaborn as sns
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator, FormatStrFormatter
from scipy.stats import gaussian_kde, pearsonr
from statsmodels.stats.multitest import multipletests
warnings.filterwarnings("ignore")
# 1. 字体与全局学术风格配置（基础字体放大至 10.0）
plt.rcParams.update({
    "font.family": "Times New Roman",
    "font.size": 10.0,
    "axes.unicode_minus": False,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
    "savefig.facecolor": "white",
    "figure.facecolor": "white",
})
SUPP_CMAP = mpl.colors.LinearSegmentedColormap.from_list(
    "XAMCO_academic_blue",
    [
        "#F7FAFD",  # 浅冰蓝
        "#EAF1F8",  # 极浅蓝
        "#D8E5F1",  # 浅蓝
        "#C0D5E7",  # 柔和蓝灰
        "#A3C2DC",  # 中浅蓝
        "#80A9CB",  # 学术蓝
        "#5E8FB7",  # 柔和中蓝
    ],
)
corr_norm = mpl.colors.Normalize(vmin=-1, vmax=1)
# 2. 数据读取与容错处理
excel_path = Path(
    r"H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\003_XAMCO本体Schema约束知识图谱构建基准_V4_自动Gold\关键字段核查\XAMCO_V4_四模型正式评价指标汇总.xlsx"
)
output_dir = excel_path.parent if excel_path.exists() else Path(".")
feature_cols = [
    "Entity Precision",
    "Entity Recall",
    "Entity Micro-F1",
    "Fact Triple Precision",
    "Fact Triple Recall",
    "Fact Triple Micro-F1",
    "Relation Macro-F1",
]
try:
    df = pd.read_excel(excel_path, sheet_name="02_补充评价指标")
    print("✅ 成功从本地 Excel 读取正式评测数据。")
except Exception as e:
    print(f"⚠️ 未能读取本地文件（{e}），正在载入标准内置测试数据以确保成功出图……")
    mock_records = [
        ["DeepSeek-V4-Pro", "C0_VOCABULARY", 0.7203, 0.6240, 0.6687, 0.7028, 0.6112, 0.6538, 0.4490],
        ["DeepSeek-V4-Pro", "C1_FLAT_SCHEMA", 0.7412, 0.6302, 0.6812, 0.6995, 0.5953, 0.6432, 0.4634],
        ["DeepSeek-V4-Pro", "C2_HIERARCHICAL_SCHEMA", 0.7397, 0.6253, 0.6777, 0.6967, 0.5891, 0.6384, 0.4419],
        ["Gemini 3.8 Flash", "C0_VOCABULARY", 0.7276, 0.6344, 0.6778, 0.7164, 0.6251, 0.6677, 0.4378],
        ["Gemini 3.8 Flash", "C1_FLAT_SCHEMA", 0.7330, 0.6386, 0.6825, 0.6690, 0.5884, 0.6261, 0.4438],
        ["Gemini 3.8 Flash", "C2_HIERARCHICAL_SCHEMA", 0.7522, 0.6469, 0.6956, 0.7139, 0.6140, 0.6602, 0.4635],
        ["GPT-5.5", "C0_VOCABULARY", 0.7426, 0.6790, 0.7093, 0.7411, 0.6784, 0.7084, 0.5183],
        ["GPT-5.5", "C1_FLAT_SCHEMA", 0.7514, 0.6692, 0.7079, 0.7047, 0.6286, 0.6645, 0.5120],
        ["GPT-5.5", "C2_HIERARCHICAL_SCHEMA", 0.7436, 0.6504, 0.6939, 0.7044, 0.6161, 0.6573, 0.4766],
        ["Qwen3.8-Max", "C0_VOCABULARY", 0.7466, 0.6567, 0.6988, 0.7273, 0.6396, 0.6807, 0.5035],
        ["Qwen3.8-Max", "C1_FLAT_SCHEMA", 0.7463, 0.6636, 0.7025, 0.7124, 0.6403, 0.6745, 0.5055],
        ["Qwen3.8-Max", "C2_HIERARCHICAL_SCHEMA", 0.7554, 0.6539, 0.7010, 0.6983, 0.6112, 0.6519, 0.4947],
    ]
    cols = ["模型", "Schema条件"] + feature_cols
    df = pd.DataFrame(mock_records, columns=cols)
if "模型" in df.columns:
    df["Model"] = df["模型"]
if "Schema条件" in df.columns:
    df["Schema"] = df["Schema条件"].apply(lambda x: "C0" if "C0" in str(x) else ("C1" if "C1" in str(x) else "C2"))
else:
    df["Model"] = ["DeepSeek-V4-Pro"] * 3 + ["Gemini 3.8 Flash"] * 3 + ["GPT-5.5"] * 3 + ["Qwen3.8-Max"] * 3
    df["Schema"] = ["C0", "C1", "C2"] * 4
n_features = len(feature_cols)
model_colors = {
    "DeepSeek-V4-Pro": "#0072B2",
    "Gemini 3.8 Flash": "#E69F00",
    "GPT-5.5": "#009E73",
    "Qwen3.8-Max": "#CC79A7",
}
schema_markers = {
    "C0": "o",
    "C1": "s",
    "C2": "^",
}
schema_labels = {
    "C0": "C0 Vocabulary",
    "C1": "C1 Flat Schema",
    "C2": "C2 Hierarchical Schema",
}
# 3. 计算 Pearson 相关系数及 BH 校正结果，并自动导出 CSV
corr_matrix = pd.DataFrame(np.eye(n_features), index=feature_cols, columns=feature_cols)
p_matrix = pd.DataFrame(np.ones((n_features, n_features)), index=feature_cols, columns=feature_cols)
q_matrix = pd.DataFrame(np.ones((n_features, n_features)), index=feature_cols, columns=feature_cols)
pairs = []
raw_p_values = []
csv_rows = []
for i in range(n_features):
    for j in range(i + 1, n_features):
        m1 = feature_cols[i]
        m2 = feature_cols[j]
        x = df[m1].astype(float).to_numpy()
        y = df[m2].astype(float).to_numpy()
        r_val, p_val = pearsonr(x, y)

        corr_matrix.loc[m2, m1] = corr_matrix.loc[m1, m2] = r_val
        p_matrix.loc[m2, m1] = p_matrix.loc[m1, m2] = p_val
        pairs.append((i, j, m1, m2, r_val, p_val))
        raw_p_values.append(p_val)
q_values = multipletests(raw_p_values, method="fdr_bh")[1]
for idx, (i, j, m1, m2, r_val, p_val) in enumerate(pairs):
    q_val = q_values[idx]
    q_matrix.loc[m2, m1] = q_matrix.loc[m1, m2] = q_val

    if q_val < 0.001:
        sig = "***"
    elif q_val < 0.01:
        sig = "**"
    elif q_val < 0.05:
        sig = "*"
    else:
        sig = ""
    csv_rows.append({
        "Metric 1": m1, "Metric 2": m2, "n": len(df),
        "Pearson r": r_val, "p_value_raw": p_val, "q_value_BH": q_val, "Significance": sig
    })
csv_path = output_dir / "XAMCO_V4_补充评价指标_Pearson相关系数与显著性.csv"
pd.DataFrame(csv_rows).to_csv(csv_path, index=False, encoding="utf-8-sig")
print(f"✅ 统计数据表格已成功导出至：\n{csv_path}")
def get_stars(q):
    if q < 0.001:
        return "***"
    elif q < 0.01:
        return "**"
    elif q < 0.05:
        return "*"
    return ""
def axis_limits(values):
    vmin, vmax = float(np.min(values)), float(np.max(values))
    span = vmax - vmin
    padding = max(abs(vmin) * 0.05, 0.02) if span <= 0 else span * 0.13
    return vmin - padding, vmax + padding
metric_limits = {m: axis_limits(df[m].astype(float)) for m in feature_cols}
# 4. 绘制 7x7 组合矩阵图
fig, axes = plt.subplots(n_features, n_features, figsize=(17, 17), dpi=300)
fig.subplots_adjust(left=0.18, right=0.91, top=0.80, bottom=0.11, wspace=0.20, hspace=0.20)
# 5. 顶部的图例与说明
fig.text(0.5, 0.84, "* q < 0.05     ** q < 0.01     *** q < 0.001", ha="center", va="center", fontsize=12.5,
         fontweight="bold", color="#333333", fontfamily="Times New Roman")
combined_handles = [Line2D([], [], linestyle="None", marker=None, color="none", label="Model (color):")]
for m, col in model_colors.items():
    combined_handles.append(
        Line2D([0], [0], marker='o', color='w', markerfacecolor=col, markeredgecolor="white", markersize=9.0, label=m))
combined_handles.append(Line2D([], [], linestyle="None", marker=None, color="none", label="   |   "))
combined_handles.append(Line2D([], [], linestyle="None", marker=None, color="none", label="Schema (marker):"))
for sc, mk in schema_markers.items():
    combined_handles.append(
        Line2D([0], [0], marker=mk, color='#7C8995', markerfacecolor='#7C8995', markeredgecolor="white", markersize=8.5,
               linestyle='None', label=schema_labels[sc]))
combined_legend = fig.legend(
    handles=combined_handles, loc="center", bbox_to_anchor=(0.515, 0.82),
    ncol=len(combined_handles), frameon=False,
    prop={"family": "Times New Roman", "size": 11.5},
    handlelength=0.5, handletextpad=0.3, columnspacing=0.9, borderaxespad=0
)
fig.add_artist(combined_legend)
# 6. 遍历 49 个子图进行绘制
for i in range(n_features):
    for j in range(n_features):
        ax = axes[i, j]
        x_col = feature_cols[j]
        y_col = feature_cols[i]
        x_data = df[x_col].astype(float)
        y_data = df[y_col].astype(float)
        if i == j:
            sns.histplot(
                x_data, ax=ax, kde=True,
                color="#5E8FB7", edgecolor="white",
                alpha=0.6, stat="density", linewidth=0.5
            )
            ax.set_xlim(metric_limits[x_col])
            ax.set_ylabel("")
            ax.set_title("")
            ax.set_xlabel("")
            ax.tick_params(labelbottom=True, labelleft=True)
            ax.xaxis.set_major_locator(MaxNLocator(nbins=4, prune="both"))
            ax.yaxis.set_major_locator(MaxNLocator(nbins=5, prune="both"))
            ax.xaxis.set_major_formatter(FormatStrFormatter("%.2f"))
            ax.yaxis.set_major_formatter(FormatStrFormatter("%.1f"))
            ax.grid(axis="y", color="#DADADA", linewidth=0.45, alpha=0.5, zorder=0)
        elif i > j:
            if x_data.nunique() > 1 and y_data.nunique() > 1:
                X_const = sm.add_constant(x_data)
                ols_model = sm.OLS(y_data, X_const).fit()
                x_sorted = np.linspace(x_data.min(), x_data.max(), 50)
                pred_summary = ols_model.get_prediction(sm.add_constant(x_sorted)).summary_frame(alpha=0.05)
                ax.plot(x_sorted, pred_summary["mean"], color="#1A365D", linewidth=1.2, zorder=3)
                ax.fill_between(
                    x_sorted,
                    pred_summary["mean_ci_lower"],
                    pred_summary["mean_ci_upper"],
                    color="#A3C2DC",
                    alpha=0.3,
                    zorder=1
                )
            for model_name, m_color in model_colors.items():
                for schema_type, s_marker in schema_markers.items():
                    subset = df[(df["Model"] == model_name) & (df["Schema"] == schema_type)]
                    if not subset.empty:
                        ax.scatter(
                            subset[x_col], subset[y_col],
                            color=m_color,
                            marker=s_marker,
                            s=36,
                            edgecolors="white",
                            linewidths=0.6,
                            alpha=0.95,
                            zorder=4
                        )
            ax.set_xlim(metric_limits[x_col])
            ax.set_ylim(metric_limits[y_col])
            ax.set_ylabel("")
            ax.set_xlabel("")
            ax.tick_params(labelbottom=True, labelleft=True)
            ax.xaxis.set_major_locator(MaxNLocator(nbins=4, prune="both"))
            ax.yaxis.set_major_locator(MaxNLocator(nbins=4, prune="both"))
            ax.xaxis.set_major_formatter(FormatStrFormatter("%.2f"))
            ax.yaxis.set_major_formatter(FormatStrFormatter("%.2f"))
            ax.grid(color="#D9DDE1", linewidth=0.45, alpha=0.65, zorder=0)
        else:
            r_val = float(corr_matrix.loc[y_col, x_col])
            q_val = float(q_matrix.loc[y_col, x_col])
            norm_val = (r_val + 1) / 2
            bg_color = SUPP_CMAP(norm_val)
            lum = 0.2126 * bg_color[0] + 0.7152 * bg_color[1] + 0.0722 * bg_color[2]
            text_color = "white" if lum < 0.49 else "#202830"
            stars = get_stars(q_val)
            cell_text = f"{stars if stars else ' '}\nr = {r_val:.2f}"
            ax.text(
                0.5, 0.5, cell_text,
                transform=ax.transAxes,
                ha="center", va="center",
                fontsize=11.5,
                fontweight="medium",
                color=text_color,
                linespacing=1.2,
                fontfamily="Times New Roman"
            )
            ax.set_xticks([])
            ax.set_yticks([])
            ax.set_ylabel("")
            ax.set_xlabel("")
            for spine in ax.spines.values():
                spine.set_visible(False)
        if i == n_features - 1:
            raw_x = feature_cols[j]
            if raw_x.startswith("Fact Triple "):
                formatted_x = raw_x.replace("Fact Triple ", "Fact Triple\n")
            elif raw_x.startswith("Entity "):
                formatted_x = raw_x.replace("Entity ", "Entity\n")
            elif raw_x.startswith("Relation "):
                formatted_x = raw_x.replace("Relation ", "Relation\n")
            else:
                formatted_x = raw_x

            ax.set_xlabel(formatted_x, fontsize=9.5, fontweight="bold", labelpad=12, fontfamily="Times New Roman",
                          ha="center")
        else:
            ax.set_xlabel("")
        if j == 0 and i >= j:
            raw_y = feature_cols[i]
            if raw_y.startswith("Fact Triple "):
                formatted_y = raw_y.replace("Fact Triple ", "Fact Triple\n")
            elif raw_y.startswith("Entity "):
                formatted_y = raw_y.replace("Entity ", "Entity\n")
            elif raw_y.startswith("Relation "):
                formatted_y = raw_y.replace("Relation ", "Relation\n")
            else:
                formatted_y = raw_y
            ax.set_ylabel(formatted_y, rotation=0, ha="right", va="center", multialignment="center", fontsize=9.5,
                          fontweight="bold", labelpad=20, fontfamily="Times New Roman")
        else:
            ax.set_ylabel("")
        ax.tick_params(axis="both", labelsize=8.0, direction="out", pad=2.5)
        if i >= j:
            for spine in ax.spines.values():
                spine.set_color("#B9C1C8")
                spine.set_linewidth(0.6)
# 7. 相关系数色条
colorbar_ax = fig.add_axes([0.932, 0.15, 0.012, 0.50])
scalar_mappable = mpl.cm.ScalarMappable(norm=corr_norm, cmap=SUPP_CMAP)
scalar_mappable.set_array([])
colorbar = fig.colorbar(scalar_mappable, cax=colorbar_ax, orientation="vertical")
colorbar.set_label("Pearson correlation (r)", fontsize=10.0, labelpad=8, fontfamily="Times New Roman")
colorbar.ax.tick_params(labelsize=9.0, width=0.6, length=2.5)
colorbar.outline.set_linewidth(0.6)
# 8. 保存高分辨率出版级文件
output_pdf = output_dir / "XAMCO_V4_Advanced_Correlation_Matrix.pdf"
output_png = output_dir / "XAMCO_V4_Advanced_Correlation_Matrix.png"
plt.savefig(output_pdf, format='pdf', bbox_inches='tight', dpi=1200)
plt.savefig(output_png, format='png', dpi=600, bbox_inches='tight')
print(f"\n✅ 图表与统计表已全部生成完毕！\nPDF 图: {output_pdf}\nCSV 表: {csv_path}")
plt.show()
'''
✅ 成功从本地 Excel 读取正式评测数据。
✅ 统计数据表格已成功导出至：
H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\003_XAMCO本体Schema约束知识图谱构建基准_V4_自动Gold\关键字段核查\XAMCO_V4_补充评价指标_Pearson相关系数与显著性.csv
findfont: Failed to find font weight medium for Times New Roman, now using 400.

✅ 图表与统计表已全部生成完毕！
PDF 图: H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\003_XAMCO本体Schema约束知识图谱构建基准_V4_自动Gold\关键字段核查\XAMCO_V4_Advanced_Correlation_Matrix.pdf
CSV 表: H:\LAB\out-data\out(build_data)\XAMCO_Instruction_Dataset\003_XAMCO本体Schema约束知识图谱构建基准_V4_自动Gold\关键字段核查\XAMCO_V4_补充评价指标_Pearson相关系数与显著性.csv
'''