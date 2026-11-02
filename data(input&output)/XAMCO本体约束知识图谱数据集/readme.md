# XAMCO-SCKG: XAMCO Schema-Constrained Knowledge Graph Construction Dataset

**XAMCO 本体 Schema 约束的新安医学古籍医案知识图谱构建基准**

## 1. 数据集概述（Dataset Overview）

本数据集旨在提供一个高质量、透明且可复现的医学知识图谱构建与大语言模型（Large Language Model, LLM）评价基准。数据集基于新安医学领域的 312 则核心古籍医案，以专家构建的 XAMCO 领域本体（OWL 2）为模式依据，通过严格的实例对齐与证据分类管线，自动生成了 7,325 条结构化参考三元组。

本数据集采用物理隔离的方式，严格区分了完整知识图谱、模型评价输入（无答案）与评分密钥（自动参考 Gold），并提供了 GPT-5.5、DeepSeek-V4-Pro、Qwen3.8-Max 和 Gemini-3.8-Flash 四个大语言模型的完整生成图谱记录及相应评价结果。

## 2. 目录结构与内容（Directory Structure and Contents）

本仓库包含 7 个核心文件夹，完整覆盖了从原始数据、领域本体、参考知识图谱到模型输入、输出及正式评价的全生命周期数据组织过程：

### 📁 01_初始数据（Initial Data）

* **内容**：本基准测试的数据来源。
* **说明**：包含 312 则新安医学古籍医案的原始文本及其标准化的结构化医学属性，涉及疾病、证候、病因病机、处方及药物组成等核心信息。

### 📁 02_新安医学领域本体（Xin'an Medical Domain Ontology）

* **内容**：`XAMCO_complete_v2.owl` 及 `XAMCO_v2_ontology_schema.json`。
* **说明**：包含采用 OWL 2 构建的新安医学古籍医案本体 XAMCO。配套 JSON 文件提取了 32 个概念类（含类层次结构与祖先闭包）及 13 个对象属性的显式定义域（Domain）和值域（Range）约束。特别强调，`Herb` 与 `Prescription` 作为独立顶层类进行约束建模。

### 📁 03_自动证据对齐（Automatic Evidence Alignment）

* **内容**：`XAMCO_v2_自动Gold三元组证据词面与字段对齐.csv`。
* **说明**：提供全部 7,325 条自动参考三元组的溯源证据快照。本基准采用 **A1 和 A2 两级证据分类机制**，明确记录参考三元组与原始医案文本及结构化字段之间的证据对应关系。其中，**A1** 表示该三元组同时具有原文词面证据和对应的结构化字段双重证据；**A2** 表示该三元组具有结构化字段证据，但未匹配到对应的原文词面。

### 📁 04_完整知识图谱全量数据（Complete Knowledge Graph Full Data）

* **内容**：`all_312_cases_auto_reference_gold.jsonl`。
* **说明**：提供覆盖全部 312 则医案的完整自动参考知识图谱文件，包含全部实体及关系三元组。适用于知识图谱工程师和中医药信息学研究者直接进行图数据库导入、知识网络分析及数据挖掘。

### 📁 05_模型输入无Gold（Model Inputs - No Gold）

* **内容**：按照 Train、Validation 和 Test 划分的 `_model_input.jsonl` 文件。
* **说明**：用于大语言模型评价的输入数据。仅包含医案原始文本及相应的 XAMCO Schema 规则提示信息，**绝不包含参考知识图谱答案**，以严格避免模型评价过程中的数据泄露（Data Leakage）。

### 📁 06_Gold评分密钥不得提交模型（Gold Scoring Keys - Not for Model Input）

* **内容**：按照 Train、Validation 和 Test 划分的 `_auto_reference_gold.jsonl` 文件。
* **说明**：提供与 05 文件夹模型输入严格对应的自动参考 Gold 数据，作为模型输出评价的评分依据，用于通过评测脚本自动计算 Typed Triple Micro-F1 等核心评价指标。**注意：该文件夹中的参考数据绝不应作为模型输入提交。**

### 📁 07_模型输出与正式评价（Model Outputs and Official Evaluation）

* **内容**：四个大语言模型的原始输出记录（`*_test_full_results.jsonl`）及评价指标汇总表（`.xlsx`）。
* **说明**：
* **大语言模型生成的图谱数据**：完整保存在各 JSONL 文件的 `parsed_output` 字段中。
* **评价结果汇总**：Excel 表格汇总了四个模型在 C0、C1 和 C2 三种 Schema 消融条件下的类型化三元组 Micro-F1、Schema 合规率等评价指标，为论文图表提供核心数据源。



## 3. 任务范式与数据集划分（Task Paradigm and Data Splits）

**任务范式：**
`Medical Case Text + XAMCO Schema → Medical Entity and Relation Triplets (with Type-level Schema Constraints)`
即以新安医学古籍医案文本及相应的 XAMCO Schema 信息为输入，生成符合实体类型与关系类型约束的医学实体及关系三元组。

**Schema 信息消融条件：**
本基准设置 C0、C1 和 C2 三种 Schema 信息条件，以考察不同本体模式信息对大语言模型知识图谱构建表现的影响：

* **C0（标识信息条件，Identifier-only Condition）**：仅提供 32 个规范类标识和 12 个目标关系标识。
* **C1（定义约束条件，Definition and Domain/Range Constraint Condition）**：在 C0 基础上，增加概念类定义及 12 个目标关系的显式定义域（Domain）和值域（Range），不提供概念类之间的层级关系。
* **C2（层级结构条件，Class-hierarchy Condition）**：在 C1 基础上，进一步增加本体中实际定义的完整概念类上下级关系（祖先闭包）。

**数据集划分：**
为避免同一医案的相关关系跨集划分造成信息泄漏，本基准采用**固定随机种子（Seed = 42）**，在医案级别（Case-level）进行了严格划分：

* **Train**：218 则医案（约 70%）。
* **Validation**：31 则医案（约 10%）。
* **Test**：63 则医案（约 20%），用于最终模型评价。

三个数据子集共对应 7,325 条自动参考三元组，分别为 5,104 条、778 条和 1,443 条。

## 4. 使用指南（Usage Guidelines）

1. **知识图谱与医学信息学研究者**：建议直接使用 `02` 文件夹（本体）及 `04` 文件夹（全量图谱数据），开展本体建模、知识图谱导入、知识组织和网络分析等研究。
2. **大语言模型与自然语言处理研究者**：建议使用 `05` 文件夹中的模型输入开展知识图谱构建评测，并将模型的预测结果与 `06` 文件夹中的评分密钥进行指标对比。`07` 文件夹提供了基线模型（Baselines）的输出记录及评价结果，可供对比分析与后续研究参考。

## 5. 许可证与引用（License and Citation）

本数据集采用 [CC BY 4.0 许可证](https://creativecommons.org/licenses/by/4.0/) 发布。

当您在研究中使用了本数据集或相关基准测试管线时，请引用本数据集对应的正式出版物。
*(Citation details to be updated upon publication)*