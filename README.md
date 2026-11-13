# XAMCO Code

**新安医学古籍医案数据处理、本体构建与大语言模型评价代码**

**Code version:** 1.0

## 1. 项目简介

本代码仓库用于支持新安医学古籍医案结构化数据处理、XAMCO 领域本体构建、数据填补与质量评价，以及面向大语言模型的结构化任务评测和本体模式约束知识图谱构建评价。

代码主要涵盖以下研究模块：

- 新安医学古籍医案数据处理与本体实例构建；
- 中医证候、治则和治法的模型填补及标准化评价；
- 病因病机的检索增强生成（retrieval-augmented generation，RAG）与上下文学习（in-context learning，ICL）；
- XAMC 大语言模型结构化评测基准数据集（XAMC Structured LLM Evaluation Benchmark Dataset，XAMC-SLEB）的构建与评价；
- XAMCO 本体模式约束知识图谱构建数据集（XAMCO Schema-Constrained Knowledge Graph Construction Dataset，XAMCO-SCKG）的构建与评价；
- 文本嵌入模型说明及运行环境配置。

其中，XAMC-SLEB 与 XAMCO-SCKG 是两个不同的评测数据集。前者面向新安医学古籍医案相关结构化信息抽取与识别任务，后者面向本体模式约束下的知识图谱构建任务。二者分别对应不同的研究任务、数据资源和评价程序。

## 2. 项目目录结构

```text
XAMCO Code/
│
├── README.md
├── .gitignore
│
├── 模型填补/
│   ├── 证候/
│   │   ├── 无专业术语-有别名/
│   │   ├── 无专业术语_无别名/
│   │   ├── 有专业术语-无别名/
│   │   └── 有专业术语_有别名/
│   │
│   └── 治则治法/
│       ├── 无专业术语-无别名/
│       ├── 无专业术语-有别名/
│       ├── 有专业术语-无别名/
│       └── 有专业术语-有别名/
│
├── 模型填补验证/
│   ├── 01中医证候填补数据读取.py
│   ├── 001_中医专家评分与裁决统计.py
│   ├── 02中医证候填补数据预处理（证候结果list转换）.py
│   ├── 03-04证候术语归一化.py
│   ├── 05证候填补结果标准化处理.py
│   ├── 06严格标准匹配评价.py
│   ├── 07逐医案P-R-F1计算.py
│   └── 治则治法/
│       ├── 治则/
│       ├── 治法/
│       └── 中医评价/
│
├── 病因病机填补/
│   └── 004_API病因病机LLM推理/
│
├── 病因病机填补分析/
│
├── build_data/
│   ├── XAMCO_Instruction_Dataset/
│   │   └── evaulate_data/
│   │
│   └── XAMCO本体约束知识图谱构建基准/
│       ├── 01_本体Schema与Gold核验/
│       ├── 001/
│       └── 绘图/
│
├── 文档处理/
│
├── model/
│   ├── bge-large-zh-v1.5-README.md
│   ├── bge-m3-README.md
│   ├── multilingual-e5-large-README.md
│   ├── Qwen3-Embedding-8B-README.md
│   └── text2vec-large-chinese-main-README.md
│
├── data(input&output)/
│   ├── 治则治法/
│   ├── 中医证侯/
│   │
│   ├── XAMC 大语言模型结构化评测基准数据集/
│   │   ├── readme.md
│   │   ├── 数据随机与格式准备/
│   │   ├── 模型输出结果与汇总/
│   │   └── results/
│   │       ├── 001_基础Instruction数据集检查/
│   │       └── 001_构建基础Instruction数据集/
│   │
│   └── XAMCO本体约束知识图谱数据集/
│       ├── readme.md
│       ├── 01_初始数据/
│       ├── 02_新安医学领域本体/
│       ├── 03_自动证据对齐/
│       ├── 04_完整知识图谱_全量数据/
│       ├── 05_模型输入_无Gold/
│       ├── 06_自动参考金标准/
│       ├── 07_模型输出与正式评价/
│       └── results/
│
└── environment/
    └── environment-linux.yml
```

## 3. 代码模块说明

### 3.1 模型填补与结果评价

`模型填补/` 包含中医证候、治则与治法的模型填补脚本，设置不同专业术语及别名条件，涉及 GPT-5.4 和 DeepSeek-V4-Pro。

`模型填补验证/` 包含填补结果读取、列表格式转换、医学术语归一化、标准化处理、严格标准匹配评价及逐医案 Precision、Recall 和 F1 值计算等脚本，并包括中医专家评分与裁决统计。

### 3.2 病因病机 RAG-ICL 填补与分析

`病因病机填补/` 包含完整案例库构建、五折检索任务构建、Embedding 向量生成、检索索引构建、相似案例检索、模型推理、RAG-ICL 生成及结果评价等脚本。

`病因病机填补分析/` 包含专家评分统计、专家一致性分析、第三位专家仲裁效果分析及 Spearman 相关分析脚本。

### 3.3 XAMC-SLEB：大语言模型结构化评测基准数据集

**XAMC 大语言模型结构化评测基准数据集（XAMC Structured LLM Evaluation Benchmark Dataset，XAMC-SLEB）** 是基于312则新安医学古籍医案结构化数据构建的大语言模型评测基准数据集，用于评价大语言模型在新安医学古籍医案相关结构化任务中的表现。数据集包含三个评价任务：

1. 临床表现信息抽取（Clinical Manifestation Information Extraction）；
2. 疾病识别（Disease Identification）；
3. 医案来源识别（Medical Case Source Identification）。

对应的代码存储于：

`build_data/XAMCO_Instruction_Dataset/`

该目录包含基础Instruction数据集构建、数据结构检查、任务数量统计、输入输出泄漏检查、模型输入与Schema预检查、正式模型推理、结果整理及语义相似度评价等脚本。该目录名称沿用项目开发阶段的原始命名，实际对应XAMC-SLEB的构建与评价程序。

对应的数据及模型实验结果存储于：

`data(input&output)/XAMC 大语言模型结构化评测基准数据集/`

该目录存放XAMC-SLEB的数据文件，包括数据随机与格式准备文件、基础Instruction数据集、模型输入输出结果、结果汇总及数据质量检查结果。其中，`results/`下的`001_构建基础Instruction数据集/`和`001_基础Instruction数据集检查/`分别存储基础Instruction数据集构建结果和数据质量检查结果。

正式评价涉及GPT-5.5、Qwen3.8-Max、DeepSeek-V4-Pro和Gemini 3.8 Flash。具体数据文件说明、原始任务标识与论文任务编号的对应关系及任务定义见该数据目录下的`readme.md`。

### 3.4 XAMCO-SCKG：本体模式约束知识图谱构建数据集

**XAMCO 本体模式约束知识图谱构建数据集（XAMCO Schema-Constrained Knowledge Graph Construction Dataset，XAMCO-SCKG）** 是基于新安医学领域本体 XAMCO 及参考知识图谱构建的数据集，用于评价大语言模型在不同本体 Schema 信息条件下构建知识图谱的能力。

该数据集以参考知识图谱（Reference Knowledge Graph，RKG）及其参考三元组为评价依据，围绕不同 Schema 信息条件组织模型输入与输出数据，支持对模型生成知识图谱的实体类型、关系抽取及 Schema 符合情况进行评价。

对应的代码存储于：

`build_data/XAMCO本体约束知识图谱构建基准/`

该目录包含本体 Schema 与 Gold 核验、自动参考 Gold 构建、模型输入生成、模型推理评价及结果可视化等脚本，用于 XAMCO-SCKG 相关数据的构建与正式评价。

对应的数据及模型实验结果存储于：

`data(input&output)/XAMCO本体约束知识图谱数据集/`

该目录按照知识图谱构建与评价流程组织数据，主要包括初始数据、XAMCO 领域本体、自动证据对齐结果、完整知识图谱、模型输入、自动参考金标准、模型输出与正式评价结果，以及相关实验结果文件。具体数据文件说明见该数据目录下的 `readme.md`。

正式评价涉及 GPT-5.5、Qwen3.8-Max、DeepSeek-V4-Pro 和 Gemini 3.8 Flash。

### 3.5 数据与模型说明文件

`data(input&output)/` 按照研究任务组织输入数据、中间处理文件、模型输出及评价结果，主要包括治则与治法、中医证候、XAMC-SLEB 以及 XAMCO-SCKG 相关数据。各数据目录分别对应不同的研究任务和数据资源，具体文件说明见对应子目录中的 `readme.md` 文件。

两个评测数据集的代码与数据目录对应关系如下：

| 评测数据集 | 配套代码目录 | 数据及结果目录 |
|---|---|---|
| XAMC-SLEB | `build_data/XAMCO_Instruction_Dataset/` | `data(input&output)/XAMC 大语言模型结构化评测基准数据集/` |
| XAMCO-SCKG | `build_data/XAMCO本体约束知识图谱构建基准/` | `data(input&output)/XAMCO本体约束知识图谱数据集/` |

上述两个数据集分别服务于大语言模型结构化任务评测（XAMC-SLEB）与模式约束知识图谱构建（XAMCO-SCKG）。两者在数据组织、构建程序及评测流程上相互独立，分别在对应代码目录与数据目录下进行归档与管理。

`model/` 存放检索与语义相似度评价所使用的 Embedding 模型说明文档，包括：

- Qwen3-Embedding-8B
- multilingual-e5-large
- text2vec-large-chinese
- bge-large-zh-v1.5
- bge-m3

该目录仅提供模型说明文档，不包含模型权重文件。

## 4. 运行环境

本项目主要在 Linux 服务器的 Conda 虚拟环境中运行。

| 环境项目 | 配置信息 |
|---|---|
| 操作系统 | Linux |
| Python | 3.10.20 |
| PyTorch | 2.11.0+cu126 |
| CUDA 构建版本 | 12.6 |
| 环境管理工具 | Conda |

依赖包及版本配置见 `environment/environment-linux.yml`。

创建环境：

```bash
conda env create -f environment/environment-linux.yml
```

激活环境：

```bash
conda activate HD
```

上述配置主要对应 Linux 服务器运行环境。本地 Windows 环境可能存在差异，运行前需根据实际情况检查依赖、文件路径及模型配置。

## 5. 运行注意事项

1. **数据文件：** 根据脚本要求，从 Figshare 获取相应数据，并配置本地输入和输出路径。
2. **Embedding 模型：** 使用相关脚本前，应准备对应模型权重，并配置模型存储路径。
3. **API 调用：** 涉及大语言模型 API 的脚本需要自行配置相应服务及访问凭证，不应在公开代码中保存真实 API Key。
4. **脚本版本：** 部分目录保留预实验(测试)、修订等版本，复现正式实验时应根据对应实验配置和结果文件选择脚本。
5. **Gold 数据：** XAMCO-SCKG 评价中的 Gold 参考数据仅用于模型输出的离线评价，不应作为模型推理输入。
6. **结果差异：** 外部模型 API 的版本及服务端配置变化可能影响重新运行结果。

## 6. 版本与引用

**代码名称：** XAMCO Code  
**代码版本：** 1.0  
**配套数据集：** XAMCO Dataset v1.0  
**数据集 DOI：** [https://doi.org/10.6084/m9.figshare.34867071](https://doi.org/10.6084/m9.figshare.34867071)  
**私密链接：** [https://figshare.com/s/9ab77fe76d58f6cee4fb](https://figshare.com/s/9ab77fe76d58f6cee4fb)（仅供评审使用，正式发布后请使用 DOI 链接）  
**领域本体：** Xin'an Medical Case Ontology (XAMCO)  
**本体访问链接：** [NCBO BioPortal - XAMCO](https://bioportal.bioontology.org/ontologies/XAMCO)

使用本仓库及配套数据集开展研究时，请引用相应的数据集及研究论文。

数据集引用信息见参考文献：

[27] Teng, Zhaohang (2026). XAMCO Dataset v1.0. figshare. Dataset. https://doi.org/10.6084/m9.figshare.34867071