import os
import numpy as np
import pandas as pd
from sklearn.metrics import cohen_kappa_score
from scipy.stats import ttest_rel
import warnings
warnings.filterwarnings('ignore')
def calculate_icc_consistency(y1, y2):
    """
    计算两评价者间的组内相关系数 ICC (Two-way mixed, consistency / ICC(3,1))
    """
    try:
        y1 = np.asarray(y1, dtype=float)
        y2 = np.asarray(y2, dtype=float)
        mask = ~np.isnan(y1) & ~np.isnan(y2)
        y1, y2 = y1[mask], y2[mask]
        n = len(y1)
        if n <= 1:
            return np.nan

        data = np.vstack([y1, y2])  # shape (2, n)
        mean_per_subject = np.mean(data, axis=0)
        grand_mean = np.mean(data)

        # 变异平方和
        ss_total = np.sum((data - grand_mean) ** 2)
        ss_rows = 2 * np.sum((mean_per_subject - grand_mean) ** 2)

        # 残差平方和
        ss_cols = np.sum((y1 - mean_per_subject) ** 2 + (y2 - mean_per_subject) ** 2)

        ms_rows = ss_rows / (n - 1)
        ms_cols = ss_cols / (n - 1)
        ms_error = ss_cols / (n - 1)  # 简化估计

        # ICC(3,1) 公式
        icc = (ms_rows - ms_error) / (ms_rows + (2 - 1) * ms_error) if (ms_rows + ms_error) > 0 else 0.0
        return float(icc)
    except Exception:
        return np.nan
def run_tcm_metrics_analysis(file_path, output_dir, model_local_path):
    print("==================================================")
    print("  中医医案多维评分与裁决指标定量计算系统启动")
    print("==================================================")

    if not os.path.exists(file_path):
        print(f"[错误] 未找到文件: {file_path}")
        return

    if not os.path.exists(output_dir):
        os.makedirs(output_dir, exist_ok=True)

    try:
        df_syndrome = pd.read_excel(file_path, sheet_name='证候')
        df_treatment = pd.read_excel(file_path, sheet_name='治则治法')
        print(f"[成功] 加载成功. 证候表: {len(df_syndrome)}行, 治则治法表: {len(df_treatment)}行")
    except Exception as e:
        print(f"[错误] 读取子表失败: {e}")
        return
    # 1. 证候子表核心指标计算
    valid_s = df_syndrome.dropna(subset=['证候（专家1）', '证候（专家2）']).copy()
    exact_match_s = (valid_s['证候（专家1）'].str.strip() == valid_s['证候（专家2）'].str.strip()).sum()
    total_s = len(valid_s)
    raw_agr_s = (exact_match_s / total_s) * 100 if total_s > 0 else 0
    kappa_s = cohen_kappa_score(valid_s['证候（专家1）'].astype(str), valid_s['证候（专家2）'].astype(str))

    # 总分与 ICC、t 检验
    valid_scores_s = df_syndrome.dropna(subset=['A_total', 'B_total']).copy()
    mean_a_s, std_a_s = valid_scores_s['A_total'].mean(), valid_scores_s['A_total'].std()
    mean_b_s, std_b_s = valid_scores_s['B_total'].mean(), valid_scores_s['B_total'].std()
    t_stat_s, p_val_s = ttest_rel(valid_scores_s['A_total'], valid_scores_s['B_total'])
    icc_s = calculate_icc_consistency(valid_scores_s['A_total'], valid_scores_s['B_total'])

    # 裁决规则流向模拟统计（根据你的十、裁决结果判定说明）
    # 规则：若 A_total < 6 且 B_total < 6 -> 双低交由C或Uncertain
    # 若 abs(A_total - B_total) >= 2 -> 自动选择高分者
    # 其他 -> 专家C综合裁决
    def classify_adjudication_route(row):
        at, bt = row.get('A_total', np.nan), row.get('B_total', np.nan)
        if pd.isna(at) or pd.isna(bt):
            return '数据缺失'
        if at < 6 and bt < 6:
            return '双低判定 (<6，交由C裁决/Uncertain)'
        elif abs(at - bt) >= 2:
            return '大分差自动采纳 (分差≥2)'
        else:
            return '综合裁决区 (分差<2，专家C盲审)'

    df_syndrome['裁决流向分类'] = df_syndrome.apply(classify_adjudication_route, axis=1)
    route_counts = df_syndrome['裁决流向分类'].value_counts()
    route_pct = df_syndrome['裁决流向分类'].value_counts(normalize=True) * 100
    df_route_summary = pd.DataFrame({'样本数 (Count)': route_counts, '占比 (%)': route_pct.round(2)})

    # 主分歧原因统计
    div_counts = df_syndrome['主分歧原因代码'].value_counts(dropna=False)
    div_pct = df_syndrome['主分歧原因代码'].value_counts(normalize=True, dropna=False) * 100
    df_div_summary = pd.DataFrame({'频数 (Count)': div_counts, '占比 (%)': div_pct.round(2)})
    # 2. 治则治法子表指标计算
    valid_t = df_treatment.dropna(subset=['候选A 治则', '候选B 治则'])
    exact_match_t = (valid_t['候选A 治则'].str.strip() == valid_t['候选B 治则'].str.strip()).sum()
    total_t = len(valid_t)
    raw_agr_t = (exact_match_t / total_t) * 100 if total_t > 0 else 0
    kappa_t = cohen_kappa_score(valid_t['候选A 治则'].astype(str), valid_t['候选B 治则'].astype(str))

    valid_scores_t = df_treatment.dropna(subset=['A_治法（总）', 'B_治法（总）'])
    icc_t = calculate_icc_consistency(valid_scores_t['A_治法（总）'], valid_scores_t['B_治法（总）'])
    # 3. 本地 BGE-M3 语义相似度计算
    mean_sim, std_sim = 0.0, 0.0
    if os.path.exists(model_local_path):
        try:
            from sentence_transformers import SentenceTransformer
            print(f"-> 正在加载本地 BGE-M3 模型: {model_local_path}")
            model = SentenceTransformer(model_local_path, local_files_only=True)

            texts1 = valid_s['证候（专家1）'].astype(str).tolist()
            texts2 = valid_s['证候（专家2）'].astype(str).tolist()

            embeddings1 = model.encode(texts1, normalize_embeddings=True, show_progress_bar=False)
            embeddings2 = model.encode(texts2, normalize_embeddings=True, show_progress_bar=False)
            cosine_scores = np.sum(embeddings1 * embeddings2, axis=1)
            mean_sim = float(np.mean(cosine_scores))
            std_sim = float(np.std(cosine_scores))
            print(f"-> BGE-M3 语义相似度计算完成: Mean={mean_sim:.4f}, SD={std_sim:.4f}")
        except Exception as e:
            print(f"[警告] BGE-M3 计算出错: {e}")
    # 4. 导出结构化分析报告
    output_file_path = os.path.join(output_dir, "中医专家填补多维量化与裁决指标定量报告.xlsx")

    df_core_metrics = pd.DataFrame({
        "指标维度": [
            "证候样本总数", "证候原始字面一致率 (%)", "证候 Cohen's Kappa", "证候 BGE-M3 余弦相似度 (Mean±SD)",
            "专家A证候总分 (Mean±SD)", "专家B证候总分 (Mean±SD)", "证候总分 ICC", "证候总分配对t检验 p值",
            "治则样本总数", "治则原始字面一致率 (%)", "治则 Cohen's Kappa", "治则总分 ICC"
        ],
        "数值结果": [
            total_s, f"{raw_agr_s:.2f}%", f"{kappa_s:.4f}", f"{mean_sim:.4f} ± {std_sim:.4f}",
            f"{mean_a_s:.2f} ± {std_a_s:.2f}", f"{mean_b_s:.2f} ± {std_b_s:.2f}", f"{icc_s:.4f}", f"{p_val_s:.4e}",
            total_t, f"{raw_agr_t:.2f}%", f"{kappa_t:.4f}", f"{icc_t:.4f}"
        ]
    })
    try:
        with pd.ExcelWriter(output_file_path, engine='openpyxl') as writer:
            df_core_metrics.to_excel(writer, sheet_name='核心量化指标汇总', index=False)
            df_route_summary.reset_index().rename(columns={'index': '裁决流向路径'}).to_excel(writer,sheet_name='裁决机制流向统计',index=False)
            df_div_summary.reset_index().rename(columns={'index': '主分歧原因代码'}).to_excel(writer,sheet_name='证候分歧归因统计',index=False)
        print(f"\n[成功] 专业量化指标报告已保存至:\n-> {output_file_path}")
    except Exception as e:
        print(f"[错误] 导出 Excel 失败: {e}")
    print("==================================================")
    print("  计算全部完成！")
    print("==================================================")
if __name__ == '__main__':
    excel_path = r"H:\LAB\pri-data\中医专家填补\大表.xls"
    out_dir = r"H:\LAB\pri-data\中医专家填补"
    model_path = r"H:\LAB\model\bge-m3"

    run_tcm_metrics_analysis(excel_path, out_dir, model_path)