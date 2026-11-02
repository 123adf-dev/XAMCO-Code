---
pipeline_tag: sentence-similarity
tasks:
- text-to-Vector
- word-embedding
license: Apache License 2.0
tags:
- Sentence Similarity
- Transformers
- PyTorch
- Safetensors
- Chinese
- bert
- feature-extraction
- text2vec
- Inference Endpoints
language:
- zh
metrics:
- spearmanr
library_name: transformers
---

**以下内容同HuggingFace，仅用于方便国内用户下载使用，仅个人出于方便使用目的上传，如有侵权立刻删除。[官方地址](https://huggingface.co/GanymedeNil/text2vec-large-chinese)**

特别鸣谢：`感谢不愿透露姓名的李某提供网费下载模型。`

Based on the derivative model of https://huggingface.co/shibing624/text2vec-base-chinese, replace MacBERT with LERT, and keep other training conditions unchanged。

Refer to the following items for usage:

https://github.com/shibing624/text2vec

Talk to me: https://twitter.com/GanymedeNil