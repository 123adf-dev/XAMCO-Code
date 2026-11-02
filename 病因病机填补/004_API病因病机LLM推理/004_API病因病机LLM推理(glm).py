"""
004_API病因病机LLM推理.py
功能：
读取003生成的Top3 RAG-ICL任务：003_Top3_LLM任务.json
实验流程：
187例完整病因病机医案 -> Qwen3-Embedding-8B病例检索 -> Top-3相似案例 -> LLM RAG-ICL推理 -> 病因病机生成
任务规模：
187病例 × Top3检索任务 = 561条任务
LLM数量：
561 × 5 LLM = 2805条推理结果
当前Retriever：
Qwen3-Embedding-8B
"""
import os
import json
import time
import re
import pandas as pd
from openai import OpenAI

# 1. 路径
BASE_DIR = "/home/tengzhaohang/HQD"
TASK_JSON = os.path.join(BASE_DIR, "out_data", "out(病因病机填补)", "003_五折案例检索结果", "003_Top3_LLM任务.json")
GOLD_FILE = os.path.join(BASE_DIR, "out_data", "out(病因病机填补)", "003_五折案例检索结果", "003_Gold_病因病机.xlsx")
OUTPUT_DIR = os.path.join(BASE_DIR, "out_data", "out(病因病机填补)", "004_API_LLM结果")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# 2. API配置
API_KEY = "xxxxxxxxxxxxxx"
client = OpenAI(
    api_key=API_KEY,
    base_url="https://ai.amaxsmp.com/v1"
)

# LLM模型
MODELS = [
    # "gpt-5.5",
    # "qwen3.8-max",
    # "gemini-3.8-flash",
    "glm-5.3-flash",
    # "deepseek-v4-pro"
]

# 调试模式
TEST_MODE = False
TEST_NUM = 561


# 3. 读取任务
def load_tasks():
    with open(TASK_JSON, "r", encoding="utf-8") as f:
        data = json.load(f)
    print("任务数量:", len(data))
    return data


def load_gold():
    df = pd.read_excel(GOLD_FILE)
    gold = {}
    for _, row in df.iterrows():
        gold[str(row["ID"])] = str(row["真实病因病机"])
    print("Gold数量:", len(gold))
    return gold


# 4. prompt构建
def build_prompt(item):
    target = item["目标病例信息"]
    prompt = f"""
你是一名中医古籍医案分析专家。
请根据目标医案信息，参考相似完整医案，推断目标医案的核心病因病机。

====================
目标医案
====================
疾病：
{target.get("疾病")}

症状：
{target.get("症状")}

证候：
{target.get("证候")}

治则治法：
{target.get("治则治法")}

处方：
{target.get("处方")}

药物：
{target.get("药物")}

====================
参考案例
====================
"""
    for i, case in enumerate(item["Top3示范案例"], 1):
        prompt += f"""
【参考案例{i}】
疾病：
{case.get("疾病")}

症状：
{case.get("症状")}

证候：
{case.get("证候")}

治则治法：
{case.get("治则治法")}

处方：
{case.get("处方")}

药物：
{case.get("药物")}

病因病机：
{case.get("病因病机")}
"""

    prompt += """
====================
要求：
1. 综合疾病、症状、证候、治法、方药之间关系。
2. 不机械复制参考案例。
3. 推断目标医案最可能的核心病因病机。
4. 只输出：
病因病机：xxx
"""
    return prompt


# 5. API调用
def call_llm(model, prompt):
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "user", "content": prompt}
            ],
            temperature=0
        )
        return response.choices[0].message.content
    except Exception as e:
        print("API错误:", e)
        return ""


# 6. 结果提取
def extract(text):
    if not text:
        return ""
    text = text.strip()
    match = re.search(r"病因病机[：:](.*)", text)
    if match:
        return match.group(1).strip()
    return text.split("\n")[0].strip()


# 7. 主程序
def main():
    tasks = load_tasks()
    gold = load_gold()

    if TEST_MODE:
        tasks = tasks[:TEST_NUM]

    print("实际运行任务:", len(tasks))

    for model in MODELS:
        print("\n" + "=" * 60)
        print("当前模型:", model)
        print("=" * 60)

        results = []
        for idx, item in enumerate(tasks):
            prompt = build_prompt(item)
            output = call_llm(model, prompt)
            pred = extract(output)
            case_id = str(item["目标ID"])

            result = {
                "模型": model,
                "Fold": item["Fold"],
                "Retriever": item["Retriever"],
                "目标ID": case_id,
                "目标医案名": item["目标医案名"],
                "预测病因病机": pred,
                "真实病因病机": gold.get(case_id, ""),
                "原始输出": output,
                "输出长度": len(output),
                "任务状态": "成功" if pred.strip() else "空输出"
            }
            results.append(result)
            print(idx + 1, "/", len(tasks), pred)
            time.sleep(0.2)

        df = pd.DataFrame(results)
        safe_name = model.replace("/", "_")
        outfile = os.path.join(OUTPUT_DIR, f"004_{safe_name}_病因病机推理结果.xlsx")
        df.to_excel(outfile, index=False)
        print("保存:", outfile)

    print("\n" + "=" * 60)
    print("004全部完成")
    print("=" * 60)


if __name__ == "__main__":
    main()