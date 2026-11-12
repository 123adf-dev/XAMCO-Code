# XAMC Structured LLM Evaluation Benchmark Dataset (XAMC-SLEB)

**XAMC 大语言模型结构化评测基准数据集**

## 1. 项目概述 (Project Overview)

本数据集源自 312 则新安医学古籍医案，旨在提供一个高质量的 XAMC 大语言模型结构化评测基准数据集（XAMC-SLEB），并评估大语言模型（LLMs）在传统医学古籍文本中的信息抽取与推理能力。数据集共计 936 条指令记录，全面覆盖了从底层源数据、格式化输入到多模型推理输出与评价结果的完整学术链路。

在项目代码仓库中，本数据集对应的目录名称为 `XAMCO_Instruction_Dataset`，即 **XAMC 大语言模型结构化评测基准数据集（XAMC Structured LLM Evaluation Benchmark Dataset，XAMC-SLEB）**。两者指向同一数据资源，目录内文件沿用项目开发阶段的原始命名。

## 2. 任务编号映射 (Task Identifier Mapping)

为保证数据链路的可追溯性，公开的数据文件保留了实验代码阶段使用的原始任务标识。阅读论文及使用本数据集时，请参考以下映射关系：

| 原始任务标识 (数据文件) | 论文任务编号 (正文) | 任务名称 (Task Name)                             |
| --- | --- |----------------------------------------------|
| `task2` | **Task1** | 临床表现信息抽取 (Clinical Manifestation Extraction) |
| `task3` | **Task2** | 疾病识别 (Disease Identification)                |
| `task8` | **Task3** | 医案溯源识别 (Medical Case Provenance Recognition) |

## 3. 目录结构与文件说明 (Directory Structure and File Details)

本数据集包含 2 个核心文件夹，数据与模型输出严格分离：

### 📁 数据随机与格式准备 (Data Randomization and Format Preparation)

本文件夹包含底层结构化医案数据、任务输入模板及抽样清单，用于数据整理、评价样本提取及输出格式规范。

- **`pri_data.xlsx`**
  - **说明**：基础医案数据源。包含 312 则新安医学古籍医案的原始文本及其清洗后的全套结构化字段。

- **`55则病例随机抽样清单.xlsx`**
  - **说明**：使用**固定随机种子 (Random Seed = 42)** 抽取的 55 则医案清单，用于支撑针对性评价与多维度误差分析，确保抽样过程的绝对可复现性。

- **`三任务待推理输入不含GroundTruth.jsonl`**
  - **说明**：模型评测的“考卷”。包含 Task1、Task2、Task3 的标准化指令输入（共 936 条），**不包含金标准（Ground Truth）**，严格防止评测过程中的数据泄露。

- **`三任务正式输出Schema.json`**
  - **说明**：约束文件。严格定义了三个任务大模型必须遵守的 JSON 输出结构及字段规范。

### 📁 模型输出结果与汇总 (Model Outputs and Summary)

本文件夹记录了 4 个主流大语言模型在上述 936 条指令上的真实推理输出，以及最终的字段级评价汇总数据。

- **大模型原始输出记录 (Raw Model Outputs)**
  - `001_05_deepseek-v4-pro_最终结果.jsonl`
  - `001_05_gemini-3.8-flash_最终结果.jsonl`
  - `001_05_gpt-5.5_最终结果.jsonl`
  - `001_05_qwen3.8-max最终结果.jsonl`
  - **说明**：包含四个模型对三项任务的完整生成内容及 JSON 解析结果，是分析模型抽取能力与幻觉现象的直接依据。

- **`三任务四模型结果评价.xlsx`**
  - **说明**：核心评价总表。汇总了四模型在三项任务上的逐字段评价成绩，为论文正文中的统计分析与可视化图表提供直接的数据支撑。

## 4. 使用指南 (Usage Guidelines)

1. **模型评测与微调**：研究者可直接读取 `三任务待推理输入不含GroundTruth.jsonl` 作为输入，结合 `三任务正式输出Schema.json` 设计 Prompt，用于测试其他大语言模型在 XAMC 结构化数据上的表现。
2. **结果复现与对比**：可直接解析 `模型输出结果与汇总` 文件夹中的 `.jsonl` 文件，提取大语言模型的生成文本进行细粒度错误分析（Error Analysis）或基线性能对比。

## 5. 许可证与引用 (License and Citation)

本数据集采用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 国际许可协议发布。

如在您的研究中使用了本数据集，请引用相关发表论文及本数据仓库。