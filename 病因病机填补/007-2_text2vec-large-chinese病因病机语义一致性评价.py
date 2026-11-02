"""
功能：
    使用Secondary Evaluator 1：
        text2vec-large-chinese

    对006阶段935条病因病机推理结果进行语义一致性评价。

实验设计：
    5个LLM
    ×
    1个检索Embedding模型（Qwen3-Embedding-8B）
    ×
    187个完整病因病机医案
    =
    935条推理结果

评价内容：
    预测病因病机 vs 真实病因病机（Gold）

模型加载方式：
    AutoTokenizer
    AutoModel

权重：
    pytorch_model.bin

句向量：
    Mean Pooling
    +
    L2 Normalization

本程序不进行：
- Precision / Recall / F1
- 专家评价
- LLM性能排序
- 检索Embedding模型排序
- 评价Embedding模型排序
"""
import os
import gc

import pandas as pd
import torch
import torch.nn.functional as F

from transformers import (
    AutoTokenizer,
    AutoModel
)

# 一、路径配置
BASE_PATH = "/home/tengzhaohang/HQD/out_data/out(病因病机填补)"
INPUT_FILE = os.path.join(
    BASE_PATH,
    "006_LLM与检索Embedding模型",
    "006_LLM与检索Embedding模型病因病机推理结果整理.xlsx"
)
OUTPUT_DIR = os.path.join(
    BASE_PATH,
    "007-2_text2vec-large-chinese语义一致性评价"
)
os.makedirs(OUTPUT_DIR, exist_ok=True)

# 二、实验参数
EVAL_MODEL_NAME = "text2vec-large-chinese"
EVAL_MODEL_ROLE = "Secondary Evaluator 1"
EVAL_MODEL_DESCRIPTION = "中文语义一致性验证"
EVAL_MODEL_PATH = "/home/tengzhaohang/HQD/model/text2vec-large-chinese-main"

EXPECTED_ROWS = 935
EXPECTED_CASES = 187
EXPECTED_LLM_COUNT = 5
EXPECTED_RETRIEVAL_MODEL = "Qwen3-Embedding-8B"
EXPECTED_LLM_MODELS = [
    "deepseek-v4-pro",
    "gemini-3.8-flash",
    "glm-5.3-flash",
    "gpt-5.5",
    "qwen3.8-max"
]


# 三、辅助函数
def safe_text(value):
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


# 四、读取006
def load_data():
    print("=" * 80)
    print("读取006结果")
    print("=" * 80)
    if not os.path.exists(INPUT_FILE):
        raise FileNotFoundError(f"输入文件不存在：{INPUT_FILE}")
    df = pd.read_excel(INPUT_FILE, sheet_name="935条推理结果")
    print(f"记录数：{len(df)}")
    return df


# 五、输入数据检查
def check_input(df):
    print("\n" + "=" * 80)
    print("输入数据检查")
    print("=" * 80)

    required_columns = [
        "模型", "检索Embedding模型", "Fold", "目标ID", "目标医案名",
        "预测病因病机", "真实病因病机", "原始输出", "输出长度", "任务状态"
    ]
    missing = [c for c in required_columns if c not in df.columns]
    if missing:
        raise ValueError(f"缺少字段：{missing}")
    if len(df) != EXPECTED_ROWS:
        raise ValueError(f"记录数异常：{len(df)}")

    models = sorted(df["模型"].astype(str).str.strip().unique().tolist())
    if len(models) != EXPECTED_LLM_COUNT or set(models) != set(EXPECTED_LLM_MODELS):
        raise ValueError(f"LLM异常：{models}")

    retrieval_models = sorted(df["检索Embedding模型"].astype(str).str.strip().unique().tolist())
    if retrieval_models != [EXPECTED_RETRIEVAL_MODEL]:
        raise ValueError(f"检索Embedding模型异常：{retrieval_models}")

    case_count = df["目标ID"].nunique()
    if case_count != EXPECTED_CASES:
        raise ValueError(f"目标病例数量异常：{case_count}")

    success_count = df["任务状态"].astype(str).str.strip().eq("成功").sum()
    if success_count != EXPECTED_ROWS:
        raise ValueError(f"成功任务数量异常：{success_count}")

    if df["预测病因病机"].apply(safe_text).eq("").any():
        raise ValueError("存在缺失预测病因病机")
    if df["真实病因病机"].apply(safe_text).eq("").any():
        raise ValueError("存在缺失真实病因病机")

    print("输入数据检查通过。")


# 六、Mean Pooling
def mean_pooling(model_output, attention_mask):
    """Mean Pooling：对有效token进行平均，使用attention_mask排除padding。"""
    token_embeddings = model_output.last_hidden_state
    input_mask_expanded = attention_mask.unsqueeze(-1).expand(token_embeddings.size()).float()
    sum_embeddings = torch.sum(token_embeddings * input_mask_expanded, dim=1)
    sum_mask = torch.clamp(input_mask_expanded.sum(dim=1), min=1e-9)
    return sum_embeddings / sum_mask


# 七、加载text2vec模型
def load_evaluator():
    print("\n" + "=" * 80)
    print("加载评价模型")
    print("=" * 80)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"评价模型：{EVAL_MODEL_NAME}")
    print(f"角色：{EVAL_MODEL_ROLE}")
    print(f"用途：{EVAL_MODEL_DESCRIPTION}")
    print(f"模型路径：{EVAL_MODEL_PATH}")
    print(f"设备：{device}")

    if not os.path.exists(EVAL_MODEL_PATH):
        raise FileNotFoundError(f"评价模型不存在：{EVAL_MODEL_PATH}")

    pytorch_weight_file = os.path.join(EVAL_MODEL_PATH, "pytorch_model.bin")
    if not os.path.exists(pytorch_weight_file):
        raise FileNotFoundError(f"未找到pytorch_model.bin：{pytorch_weight_file}")
    print(f"权重文件：{pytorch_weight_file}")

    tokenizer = AutoTokenizer.from_pretrained(EVAL_MODEL_PATH, local_files_only=True)
    model = AutoModel.from_pretrained(EVAL_MODEL_PATH, local_files_only=True, use_safetensors=False)
    model = model.to(device)
    model.eval()

    print("评价模型加载完成。")
    return tokenizer, model, device


# 八、生成Embedding
def encode_texts(texts, tokenizer, model, device, batch_size=32, max_length=256):
    all_embeddings = []
    for start in range(0, len(texts), batch_size):
        batch_texts = texts[start:start + batch_size]
        encoded = tokenizer(
            batch_texts,
            padding=True,
            truncation=True,
            max_length=max_length,
            return_tensors="pt"
        )
        encoded = {key: value.to(device) for key, value in encoded.items()}
        with torch.no_grad():
            output = model(**encoded)
        embeddings = mean_pooling(output, encoded["attention_mask"])
        embeddings = F.normalize(embeddings, p=2, dim=1)
        all_embeddings.append(embeddings.cpu())
    return torch.cat(all_embeddings, dim=0).numpy()


# 九、计算语义相似度
def calculate_similarity(df, tokenizer, model, device):
    print("\n" + "=" * 80)
    print("生成Embedding并计算语义相似度")
    print("=" * 80)

    prediction_texts = [safe_text(x) for x in df["预测病因病机"]]
    gold_texts = [safe_text(x) for x in df["真实病因病机"]]

    print("生成预测病因病机Embedding")
    pred_embeddings = encode_texts(prediction_texts, tokenizer, model, device, batch_size=32, max_length=256)

    print("生成真实病因病机Embedding")
    gold_embeddings = encode_texts(gold_texts, tokenizer, model, device, batch_size=32, max_length=256)

    print("计算余弦相似度")
    similarities = (pred_embeddings * gold_embeddings).sum(axis=1)

    result = df.copy()
    result["评价Embedding模型"] = EVAL_MODEL_NAME
    result["评价角色"] = EVAL_MODEL_ROLE
    result["评价用途"] = EVAL_MODEL_DESCRIPTION
    result["语义相似度"] = similarities
    return result


# 十、5组条件汇总
def build_summary(df):
    summary = df.groupby([
        "模型",
        "检索Embedding模型",
        "评价Embedding模型"
    ])["语义相似度"].agg([
        "count",
        "mean",
        "median",
        "min",
        "max"
    ]).reset_index()

    summary.rename(columns={
        "count": "评价数量",
        "mean": "平均语义相似度",
        "median": "中位数",
        "min": "最小值",
        "max": "最大值"
    }, inplace=True)

    summary["评价角色"] = EVAL_MODEL_ROLE
    summary["评价用途"] = EVAL_MODEL_DESCRIPTION

    return summary[[
        "评价Embedding模型", "评价角色", "评价用途", "模型", "检索Embedding模型",
        "评价数量", "平均语义相似度", "中位数", "最小值", "最大值"
    ]]


# 十一、最终检查
def check_result(result, summary):
    print("\n" + "=" * 80)
    print("最终结果检查")
    print("=" * 80)

    if len(result) != EXPECTED_ROWS:
        raise ValueError(f"结果数量异常：{len(result)}")
    if result["语义相似度"].isna().any():
        raise ValueError("存在缺失语义相似度")
    if (result["语义相似度"] < -1).any() or (result["语义相似度"] > 1).any():
        raise ValueError("语义相似度超出[-1,1]范围")
    if len(summary) != 5:
        raise ValueError(f"条件数量异常：{len(summary)}")
    if (summary["评价数量"] != EXPECTED_CASES).any():
        raise ValueError("存在条件评价数量异常")

    print(f"逐病例结果：{len(result)}")
    print(f"5组条件：{len(summary)}")
    print("最终结果检查通过。")


# 十二、保存
def save_results(result, summary):
    output_file = os.path.join(
        OUTPUT_DIR,
        "007-2_text2vec-large-chinese_病因病机语义一致性评价结果.xlsx"
    )
    with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
        result.to_excel(writer, sheet_name="935条逐病例结果", index=False)
        summary.to_excel(writer, sheet_name="5组条件汇总", index=False)
    return output_file


# 十三、主程序
def main():
    print("\n" + "=" * 80)
    print("007-2：text2vec-large-chinese病因病机语义一致性评价")
    print("=" * 80)

    df = load_data()
    check_input(df)
    tokenizer, model, device = load_evaluator()
    result = calculate_similarity(df, tokenizer, model, device)
    summary = build_summary(result)
    check_result(result, summary)
    output_file = save_results(result, summary)

    del tokenizer
    del model
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    print("\n" + "=" * 80)
    print("007-2完成")
    print("=" * 80)
    print(f"评价Embedding模型：{EVAL_MODEL_NAME}")
    print(f"评价数量：{len(result)}")
    print(f"LLM数量：{result['模型'].nunique()}")
    print(f"检索Embedding模型：{result['检索Embedding模型'].unique().tolist()}")
    print("\n" + summary.to_string(index=False))
    print(f"\n输出文件：{output_file}")


if __name__ == "__main__":
    main()


'''
================================================================================
007-2：text2vec-large-chinese病因病机语义一致性评价
================================================================================
================================================================================
读取006结果
================================================================================
记录数：935

================================================================================
输入数据检查
================================================================================
输入数据检查通过。

================================================================================
加载评价模型
================================================================================
评价模型：text2vec-large-chinese
角色：Secondary Evaluator 1
用途：中文语义一致性验证
模型路径：/home/tengzhaohang/HQD/model/text2vec-large-chinese-main
设备：cuda
权重文件：/home/tengzhaohang/HQD/model/text2vec-large-chinese-main/pytorch_model.bin
Loading weights: 100%|██████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████████| 391/391 [00:00<00:00, 27535.73it/s]
评价模型加载完成。

================================================================================
生成Embedding并计算语义相似度
================================================================================
生成预测病因病机Embedding
生成真实病因病机Embedding
计算余弦相似度

================================================================================
最终结果检查
================================================================================
逐病例结果：935
5组条件：5
最终结果检查通过。

================================================================================
007-2完成
================================================================================
评价Embedding模型：text2vec-large-chinese
评价数量：935
LLM数量：5
检索Embedding模型：['Qwen3-Embedding-8B']

         评价Embedding模型                  评价角色      评价用途               模型      检索Embedding模型  评价数量  平均语义相似度      中位数      最小值      最大值
text2vec-large-chinese Secondary Evaluator 1 中文语义一致性验证  deepseek-v4-pro Qwen3-Embedding-8B   187 0.538169 0.550953 0.151218 0.875337
text2vec-large-chinese Secondary Evaluator 1 中文语义一致性验证 gemini-3.8-flash Qwen3-Embedding-8B   187 0.530939 0.547391 0.144651 0.932562
text2vec-large-chinese Secondary Evaluator 1 中文语义一致性验证    glm-5.3-flash Qwen3-Embedding-8B   187 0.540851 0.543904 0.165561 0.854866
text2vec-large-chinese Secondary Evaluator 1 中文语义一致性验证          gpt-5.5 Qwen3-Embedding-8B   187 0.538873 0.544901 0.162577 0.872073
text2vec-large-chinese Secondary Evaluator 1 中文语义一致性验证      qwen3.8-max Qwen3-Embedding-8B   187 0.546916 0.551739 0.158042 0.907571

输出文件：/home/tengzhaohang/HQD/out_data/out(病因病机填补)/007-2_text2vec-large-chinese语义一致性评价/007-2_text2vec-large-chinese_病因病机语义一致性评价结果.xlsx

'''