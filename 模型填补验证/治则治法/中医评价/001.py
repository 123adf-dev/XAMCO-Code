import os
import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer, util
# 1. 环境与离线配置（避免联网及警告）
os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
os.environ["HF_HUB_OFFLINE"] = "1"

# 2. 路径配置
MODEL_PATH = r"H:\LAB\model\bge-m3"
EXCEL_PATH = r"H:\LAB\pri-data\中医专家填补\大表.xls"
OUTPUT_DIR = r"H:\LAB\pri-data\中医专家填补"


def calculate_diff_ratios(series):
    """计算分差比例：分差=0, 1, 2, >=3, >=2合计"""
    total = len(series)
    if total == 0:
        return 0, 0, 0, 0, 0
    c0 = (series == 0).sum() / total * 100
    c1 = (series == 1).sum() / total * 100
    c2 = (series == 2).sum() / total * 100
    c3_plus = (series >= 3).sum() / total * 100
    c_ge2 = (series >= 2).sum() / total * 100
    return c0, c1, c2, c3_plus, c_ge2
def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    print(f"正在从本地加载模型: {MODEL_PATH} ...")
    model = SentenceTransformer(MODEL_PATH)
    df_syn = pd.read_excel(EXCEL_PATH, sheet_name="证候")
    df_tre = pd.read_excel(EXCEL_PATH, sheet_name="治则治法")
    # ==========================================
    # 一、生成 附表S1_完整评分统计
    # ==========================================
    print("正在生成【附表S1_完整评分统计】...")
    s1_rows = []

    # 证候模块
    syn_tasks = [
        ('证候术语规范', 3, 'A_术语规范', 'B_术语规范'),
        ('证候症状支持', 3, 'A_症状支持', 'B_症状支持'),
        ('证候证据充分', 3, 'A_证据充分', 'B_证据充分'),
        ('证候辨证一致', 3, 'A_辨证一致', 'B_辨证一致'),
        ('证候综合总分', 12, 'A_total', 'B_total')
    ]
    for task_name, max_score, col_a, col_b in syn_tasks:
        n = len(df_syn)
        mean_a, std_a = df_syn[col_a].mean(), df_syn[col_a].std(ddof=1)
        mean_b, std_b = df_syn[col_b].mean(), df_syn[col_b].std(ddof=1)
        diff = df_syn[col_a] - df_syn[col_b]
        abs_diff = diff.abs()

        s1_rows.append({
            '所属模块': '证候',
            '任务及评分项目': task_name,
            '满分': max_score,
            '有效样本数 (N)': n,
            '候选A平均分 (Mean±SD)': f"{mean_a:.3f} ± {std_a:.3f}",
            '候选B平均分 (Mean±SD)': f"{mean_b:.3f} ± {std_b:.3f}",
            '平均有符号分差 (A-B)': f"{diff.mean():.3f}",
            '平均绝对分差 (MAD)': f"{abs_diff.mean():.3f}",
            '分差=0比例': f"{calculate_diff_ratios(abs_diff)[0]:.2f}%",
            '分差=1比例': f"{calculate_diff_ratios(abs_diff)[1]:.2f}%",
            '分差=2比例': f"{calculate_diff_ratios(abs_diff)[2]:.2f}%",
            '分差≥3比例': f"{calculate_diff_ratios(abs_diff)[3]:.2f}%",
            '分差≥2合计比例': f"{calculate_diff_ratios(abs_diff)[4]:.2f}%"
        })

    # 治则治法模块
    tre_tasks = [
        ('治则一致性', 3, 'A_治则一致性', 'B_治则一致性'),
        ('治法匹配', 3, 'A_治法匹配', 'B_治法匹配'),
        ('治法合理性', 3, 'A_治法合理性', 'B_治法合理性'),
        ('治法证据', 3, 'A_治法证据', 'B_治法证据'),
        ('治法总分', 9, 'A_治法（总）', 'B_治法（总）'),
        ('治则治法综合总分', 12, 'A_total', 'B_total')
    ]
    for task_name, max_score, col_a, col_b in tre_tasks:
        n = len(df_tre)
        mean_a, std_a = df_tre[col_a].mean(), df_tre[col_a].std(ddof=1)
        mean_b, std_b = df_tre[col_b].mean(), df_tre[col_b].std(ddof=1)
        diff = df_tre[col_a] - df_tre[col_b]
        abs_diff = diff.abs()

        s1_rows.append({
            '所属模块': '治则治法',
            '任务及评分项目': task_name,
            '满分': max_score,
            '有效样本数 (N)': n,
            '候选A平均分 (Mean±SD)': f"{mean_a:.3f} ± {std_a:.3f}",
            '候选B平均分 (Mean±SD)': f"{mean_b:.3f} ± {std_b:.3f}",
            '平均有符号分差 (A-B)': f"{diff.mean():.3f}",
            '平均绝对分差 (MAD)': f"{abs_diff.mean():.3f}",
            '分差=0比例': f"{calculate_diff_ratios(abs_diff)[0]:.2f}%",
            '分差=1比例': f"{calculate_diff_ratios(abs_diff)[1]:.2f}%",
            '分差=2比例': f"{calculate_diff_ratios(abs_diff)[2]:.2f}%",
            '分差≥3比例': f"{calculate_diff_ratios(abs_diff)[3]:.2f}%",
            '分差≥2合计比例': f"{calculate_diff_ratios(abs_diff)[4]:.2f}%"
        })

    df_s1 = pd.DataFrame(s1_rows)
    s1_path = os.path.join(OUTPUT_DIR, "附表S1_完整评分统计.csv")
    df_s1.to_csv(s1_path, index=False, encoding='utf-8-sig')

    # ==========================================
    # 二、计算文本语义相似度
    # ==========================================
    print("正在调用本地模型计算向量余弦相似度...")

    # 1. 证候相似度
    texts_a_syn = df_syn['证候（专家1）'].astype(str).tolist()
    texts_b_syn = df_syn['证候（专家2）'].astype(str).tolist()
    vecs_a_syn = model.encode(texts_a_syn, convert_to_tensor=True, normalize_embeddings=True)
    vecs_b_syn = model.encode(texts_b_syn, convert_to_tensor=True, normalize_embeddings=True)
    df_syn['cosine_similarity'] = util.cos_sim(vecs_a_syn, vecs_b_syn).diagonal().cpu().numpy()

    # 2. 治则相似度
    texts_a_rule = df_tre['候选A 治则'].astype(str).tolist()
    texts_b_rule = df_tre['候选B 治则'].astype(str).tolist()
    vecs_a_rule = model.encode(texts_a_rule, convert_to_tensor=True, normalize_embeddings=True)
    vecs_b_rule = model.encode(texts_b_rule, convert_to_tensor=True, normalize_embeddings=True)
    df_tre['rule_similarity'] = util.cos_sim(vecs_a_rule, vecs_b_rule).diagonal().cpu().numpy()

    # 3. 治法相似度
    texts_a_method = df_tre['候选A 治法'].astype(str).tolist()
    texts_b_method = df_tre['候选B 治法'].astype(str).tolist()
    vecs_a_method = model.encode(texts_a_method, convert_to_tensor=True, normalize_embeddings=True)
    vecs_b_method = model.encode(texts_b_method, convert_to_tensor=True, normalize_embeddings=True)
    df_tre['method_similarity'] = util.cos_sim(vecs_a_method, vecs_b_method).diagonal().cpu().numpy()

    # ==========================================
    # 三、生成 附表S2A_两专家填补结果总体语义相似度
    # ==========================================
    print("正在生成【附表S2A_两专家总体语义相似度】...")
    s2a_rows = []

    for attr_name, sims in [('证候', df_syn['cosine_similarity']), ('治则', df_tre['rule_similarity']),
                            ('治法', df_tre['method_similarity'])]:
        s2a_rows.append({
            '评估属性': attr_name,
            '有效配对数 (N)': len(sims),
            '相似度均值': round(sims.mean(), 3),
            '标准差': round(sims.std(ddof=1) if len(sims) > 1 else 0.0, 3),
            '中位数': round(sims.median(), 3),
            'Q25': round(sims.quantile(0.25), 3),
            'Q75': round(sims.quantile(0.75), 3),
            '四分位数 [Q25, Q75]': f"[{sims.quantile(0.25):.3f}, {sims.quantile(0.75):.3f}]"
        })

    df_s2a = pd.DataFrame(s2a_rows)
    s2a_path = os.path.join(OUTPUT_DIR, "附表S2A_两专家总体语义相似度.csv")
    df_s2a.to_csv(s2a_path, index=False, encoding='utf-8-sig')

    # ==========================================
    # 四、生成 附表S2B_语义按分歧原因分组
    # ==========================================
    print("正在生成【附表S2B_语义按分歧原因分组】...")
    s2b_rows = []

    def append_group_stats(attribute_name, sub_df, sim_col):
        for code, group in sub_df.groupby('主分歧原因代码'):
            sims = group[sim_col]
            q25, q75 = sims.quantile(0.25), sims.quantile(0.75)
            s2b_rows.append({
                '属性': attribute_name,
                '主分歧原因代码': str(code),
                '有效配对数': len(group),
                '相似度均值': round(sims.mean(), 3),
                '标准差': round(sims.std(ddof=1) if len(sims) > 1 else 0.0, 3),
                '中位数': round(sims.median(), 3),
                '四分位数 [Q25, Q75]': f"[{q25:.3f}, {q75:.3f}]"
            })

    append_group_stats('证候', df_syn, 'cosine_similarity')
    append_group_stats('治则', df_tre, 'rule_similarity')
    append_group_stats('治法', df_tre, 'method_similarity')

    df_s2b = pd.DataFrame(s2b_rows).sort_values(by=['属性', '主分歧原因代码']).reset_index(drop=True)
    s2b_path = os.path.join(OUTPUT_DIR, "附表S2B_语义按分歧原因分组.csv")
    df_s2b.to_csv(s2b_path, index=False, encoding='utf-8-sig')

    print(f"\n全部计算与导出成功完成！保存在目录: {OUTPUT_DIR}")
    print(f"1. {s1_path}")
    print(f"2. {s2a_path}")
    print(f"3. {s2b_path}")

if __name__ == '__main__':
    main()

'''
正在从本地加载模型: H:\LAB\model\bge-m3 ...
Loading weights: 100%|██████████| 391/391 [00:00<00:00, 33857.85it/s]
正在生成【附表S1_完整评分统计】...
正在调用本地模型计算向量余弦相似度...
正在生成【附表S2A_两专家总体语义相似度】...
正在生成【附表S2B_语义按分歧原因分组】...

全部计算与导出成功完成！保存在目录: H:\LAB\pri-data\中医专家填补
1. H:\LAB\pri-data\中医专家填补\附表S1_完整评分统计.csv
2. H:\LAB\pri-data\中医专家填补\附表S2A_两专家总体语义相似度.csv
3. H:\LAB\pri-data\中医专家填补\附表S2B_语义按分歧原因分组.csv
'''