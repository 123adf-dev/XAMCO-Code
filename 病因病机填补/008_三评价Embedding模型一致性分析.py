"""
功能：
基于三个独立评价Embedding模型：
1. multilingual-e5-large
2. text2vec-large-chinese
3. m3e-large
完成：
1. 三评价模型结果严格对齐
2. 评价模型两两相关性分析：Spearman、Kendall
3. 汇总5个LLM在三个评价模型下的语义相似度
4. 基于评价模型内部标准化结果，计算LLM综合语义一致性评分
实验背景：
固定检索Embedding模型：Qwen3-Embedding-8B
5个LLM：deepseek-v4-pro、gemini-3.8-flash、glm-5.3-flash、gpt-5.5、qwen3.8-max
"""
import os
import pandas as pd

from scipy.stats import spearmanr, kendalltau

# 一、路径
BASE_DIR = "/home/tengzhaohang/HQD/out_data/out(病因病机填补)"
INPUT_DIRS = {
    "multilingual-e5-large": os.path.join(BASE_DIR, "007-1_multilingual-e5-large语义一致性评价"),
    "text2vec-large-chinese": os.path.join(BASE_DIR, "007-2_text2vec-large-chinese语义一致性评价"),
    "m3e-large": os.path.join(BASE_DIR, "007-3_m3e-large语义一致性评价")
}

FILES = {
    "multilingual-e5-large": "007-1_multilingual-e5-large_病因病机语义一致性评价结果.xlsx",
    "text2vec-large-chinese": "007-2_text2vec-large-chinese_病因病机语义一致性评价结果.xlsx",
    "m3e-large": "007-3_m3e-large_病因病机语义一致性评价结果.xlsx"
}

OUTPUT_DIR = os.path.join(BASE_DIR, "008_三评价Embedding模型一致性分析")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# 二、字段
KEY_COLUMNS = [
    "模型",
    "检索Embedding模型",
    "目标ID",
    "目标医案名",
    "真实病因病机",
    "预测病因病机"
]

# 三、读取评价结果
def load_results():
    results = {}
    for evaluator, filename in FILES.items():
        path = os.path.join(INPUT_DIRS[evaluator], filename)
        print("=" * 80)
        print("读取：", evaluator)
        print(path)

        df = pd.read_excel(path)
        print("记录数：", len(df))

        df = df[KEY_COLUMNS + ["语义相似度"]].copy()
        df = df.rename(columns={"语义相似度": evaluator})
        results[evaluator] = df
    return results

# 四、任务对齐
def merge_results(results):
    names = list(results.keys())
    base = results[names[0]]
    for name in names[1:]:
        base = base.merge(results[name], on=KEY_COLUMNS, how="inner")

    print("\n成功对齐任务：", len(base))
    return base

# 五、相关性分析
def correlation_analysis(df):
    models = [
        "multilingual-e5-large",
        "text2vec-large-chinese",
        "m3e-large"
    ]
    rows = []
    for i in range(len(models)):
        for j in range(i + 1, len(models)):
            a = models[i]
            b = models[j]
            rho, _ = spearmanr(df[a], df[b])
            tau, _ = kendalltau(df[a], df[b])
            rows.append({
                "评价模型A": a,
                "评价模型B": b,
                "Spearman_rho": rho,
                "Kendall_tau": tau
            })
    return pd.DataFrame(rows)

# 六、LLM条件汇总
def llm_summary(df):
    result = df.groupby([
        "模型",
        "检索Embedding模型"
    ])[[
        "multilingual-e5-large",
        "text2vec-large-chinese",
        "m3e-large"
    ]].mean().reset_index()
    return result

# 七、LLM综合评分
def llm_composite_score(df):
    temp = df.copy()
    evaluator_columns = [
        "multilingual-e5-large",
        "text2vec-large-chinese",
        "m3e-large"
    ]

    # 每个评价模型内部Z标准化
    for col in evaluator_columns:
        mean = temp[col].mean()
        std = temp[col].std()
        temp[col + "_Z"] = (temp[col] - mean) / std

    temp["综合语义一致性评分"] = temp[[
        "multilingual-e5-large_Z",
        "text2vec-large-chinese_Z",
        "m3e-large_Z"
    ]].mean(axis=1)

    output = temp.groupby("模型")["综合语义一致性评分"].mean().reset_index().sort_values("综合语义一致性评分", ascending=False)
    return output

# 八、保存
def save_results(aligned, corr, llm, composite):
    outfile = os.path.join(OUTPUT_DIR, "008_三评价Embedding模型一致性分析结果.xlsx")
    with pd.ExcelWriter(outfile, engine="openpyxl") as writer:
        aligned.to_excel(writer, sheet_name="评价模型评分对齐", index=False)
        corr.to_excel(writer, sheet_name="评价模型相关性", index=False)
        llm.to_excel(writer, sheet_name="LLM条件汇总", index=False)
        composite.to_excel(writer, sheet_name="LLM综合评分", index=False)
    return outfile

# 九、主程序
def main():
    print("=" * 80)
    print("008 三评价Embedding模型一致性分析")
    print("=" * 80)

    results = load_results()
    aligned = merge_results(results)
    corr = correlation_analysis(aligned)
    llm = llm_summary(aligned)
    composite = llm_composite_score(aligned)
    outfile = save_results(aligned, corr, llm, composite)

    print("\n" + "=" * 80)
    print("008完成")
    print(outfile)
    print("=" * 80)

    print("\nLLM综合评分")
    print(composite.to_string(index=False))

if __name__ == "__main__":
    main()

'''
================================================================================
008 三评价Embedding模型一致性分析
================================================================================
================================================================================
读取： multilingual-e5-large
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/007-1_multilingual-e5-large语义一致性评价/007-1_multilingual-e5-large_病因病机语义一致性评价结果.xlsx
记录数： 935
================================================================================
读取： text2vec-large-chinese
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/007-2_text2vec-large-chinese语义一致性评价/007-2_text2vec-large-chinese_病因病机语义一致性评价结果.xlsx
记录数： 935
================================================================================
读取： m3e-large
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/007-3_m3e-large语义一致性评价/007-3_m3e-large_病因病机语义一致性评价结果.xlsx
记录数： 935

成功对齐任务： 935

================================================================================
008完成
/home/tengzhaohang/HQD/out_data/out(病因病机填补)/008_三评价Embedding模型一致性分析/008_三评价Embedding模型一致性分析结果.xlsx
================================================================================

LLM综合评分
              模型  综合语义一致性评分
gemini-3.8-flash   0.175795
     qwen3.8-max   0.062706
 deepseek-v4-pro   0.015718
   glm-5.3-flash  -0.106851
   glm-5.3-flash  -0.106851
         gpt-5.5  -0.147368

'''