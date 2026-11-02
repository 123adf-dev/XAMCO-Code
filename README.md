# XAMCO Code

**新安医学古籍医案数据处理、本体构建与大语言模型评价代码**

**Code version:** 1.0

## 1. 项目简介

本代码仓库用于支持新安医学古籍医案结构化数据处理、医学属性填补、领域本体构建、知识图谱构建及大语言模型相关实验评价。

主要包括以下研究模块：

- 中医证候、治则与治法填补及评价；
- 病因病机检索增强生成（RAG）与上下文学习（ICL）填补及评价；
- 新安医学结构化医案数据集构建与大语言模型多任务评价；
- 新安医学领域本体（Xin'an Medical Case Ontology，XAMCO）构建及实例数据处理；
- XAMCO本体约束知识图谱构建基准及大语言模型评价。

本仓库提供相关Python代码、运行环境配置及部分配套数据与实验结果。

## 2. 配套数据集

本代码仓库对应的数据集为 **XAMCO Dataset v1.0**，存储于Figshare。

- **DOI：** https://doi.org/10.6084/m9.figshare.34867071
- **Private Link：** https://figshare.com/s/9ab77fe76d58f6cee4fb

数据集已预留DOI。同行评审期间，编辑和审稿人可通过Figshare私有审阅链接（Private Link）匿名访问并下载数据集及相关文件。

数据集包含新安医学结构化医案数据、证候数据、治则与治法数据、病因病机数据，以及XAMCO本体约束知识图谱数据集。具体文件内容及字段说明见Figshare数据记录及相关数据说明文件。

**数据集引用信息：**

Teng, Zhaohang (2026). XAMCO Dataset v1.0. figshare. Dataset. https://doi.org/10.6084/m9.figshare.34867071

论文中的数据集引用见参考文献[28]。

## 3. 代码目录与功能

```text
XAMCO-Code/
│
├── README.md
├── XAMCO Code.md
├── .gitignore
│
├── 模型填补/
│   ├── 证候/
│   └── 治则治法/
│
├── 模型填补验证/
│   ├── 证候填补与评价/
│   └── 治则治法/
│       ├── 治则/
│       ├── 治法/
│       └── 中医评价/
│
├── 病因病机填补/
│   └── 病因病机推理、检索及评价程序
│
├── 病因病机填补分析/
│   └── 专家评分、一致性及仲裁分析程序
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
│   ├── 新安医学结构化数据集/
│   └── XAMCO本体约束知识图谱数据集/
│
└── environment/
    └── environment-linux.yml
```

### 3.1 模型填补与结果评价

`模型填补/`包含中医证候、治则与治法的模型填补脚本，设置不同专业术语及别名条件，涉及ChatGPT-5.4和DeepSeek-V4-Pro。

`模型填补验证/`包含填补结果读取、列表格式转换、医学术语归一化、标准化处理、严格标准匹配评价及逐医案Precision、Recall和F1值计算等脚本，并包括中医专家评分与裁决统计。

### 3.2 病因病机RAG-ICL填补与分析

`病因病机填补/`包含完整案例库构建、五折检索任务构建、Embedding向量生成、检索索引构建、相似案例检索、模型推理、RAG-ICL生成及结果评价等脚本。

`病因病机填补分析/`包含专家评分统计、专家一致性分析、第三位专家仲裁效果分析及Spearman相关分析脚本。

### 3.3 新安医学结构化数据与多任务评价

`build_data/XAMCO_Instruction_Dataset/`包含基础Instruction数据集构建、数据结构检查、任务数量统计、输入输出泄漏检查、模型输入与Schema预检查、正式模型推理、结果整理及语义相似度评价脚本。

相关正式评价涉及GPT-5.5、Qwen3.8-Max、DeepSeek-V4-Pro和Gemini 3.8 Flash。

### 3.4 XAMCO本体与知识图谱构建及评价

`文档处理/`包含医案数据读取、字段映射、数据质量检查、XAMCO实例生成、实例与本体一致性验证及OWL文件构建脚本。

`build_data/XAMCO本体约束知识图谱构建基准/`包含本体Schema与Gold核验、自动参考Gold构建、模型输入生成、模型推理评价及结果可视化脚本。

相关正式评价涉及GPT-5.5、Qwen3.8-Max、DeepSeek-V4-Pro和Gemini 3.8 Flash。

### 3.5 数据与模型说明文件

`data(input&output)/` 按照研究任务组织输入数据、处理中间文件、模型输出及评价结果。相关数据说明见对应子目录中的 `README.md` 文件。

`model/` 存放检索与语义相似度评价所使用的 Embedding 模型说明文档，包括：

- Qwen3-Embedding-8B
- multilingual-e5-large
- text2vec-large-chinese
- bge-large-zh-v1.5
- bge-m3

该目录仅提供模型说明文档，不包含模型权重文件。模型的具体调用与配置以各脚本中的设置为准。模型权重需根据对应说明文档获取。

## 4. 运行环境

本项目主要在Linux服务器的Conda虚拟环境中运行。

| 环境项目 | 配置信息 |
|---|---|
| 操作系统 | Linux |
| Python | 3.10.20 |
| PyTorch | 2.11.0+cu126 |
| CUDA构建版本 | 12.6 |
| 环境管理工具 | Conda |

依赖包及版本配置见`environment/environment-linux.yml`。

创建环境：

```bash
conda env create -f environment/environment-linux.yml
```

激活环境：

```bash
conda activate HD
```

上述配置主要对应Linux服务器运行环境。本地Windows环境可能存在差异，运行前需根据实际情况检查依赖、文件路径及模型配置。

## 5. 运行注意事项

1. **数据文件：** 根据脚本要求，从Figshare获取相应数据，并配置本地输入和输出路径。
2. **Embedding模型：** 使用相关脚本前，应准备对应模型权重，并配置模型存储路径。
3. **API调用：** 涉及大语言模型API的脚本需要自行配置相应服务及访问凭证，不应在公开代码中保存真实API Key。
4. **脚本版本：** 部分目录保留预实验、诊断及修订版本，复现正式实验时应根据对应实验配置和结果文件选择脚本。
5. **Gold数据：** XAMCO本体约束知识图谱评价中的Gold参考数据仅用于模型输出的离线评价，不应作为模型推理输入。
6. **结果差异：** 外部模型API的版本及服务端配置变化可能影响重新运行结果。

## 6. 版本与引用

**代码名称：** XAMCO Code  
**代码版本：** 1.0  
**配套数据集：** XAMCO Dataset v1.0  
**数据集DOI：** https://doi.org/10.6084/m9.figshare.34867071

使用本仓库及配套数据集开展研究时，请引用相应的数据集及研究论文。
数据集引用信息见参考文献： 
[28]Teng, Zhaohang (2026). XAMCO Dataset v1.0. figshare. Dataset. https://doi.org/10.6084/m9.figshare.34867071 。