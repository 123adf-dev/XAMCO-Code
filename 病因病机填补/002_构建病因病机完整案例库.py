"""
功能：
将187条完整病因病机医案整理为LLM推理实验案例库。
用途：
1. 作为LLM案例学习数据来源；
2. 后续用于相似案例检索；
3. 后续用于Baseline与XAMCO增强实验。
输入：H:\LAB\pri-data\病因病机data.xlsx
Sheet:完整病因病机
输出：
H:\LAB\pri-data\病因病机实验数据\完整病因病机案例库.xlsx
"""
import os
import pandas as pd
# 1. 文件路径
input_file = r"H:\LAB\pri-data\病因病机data.xlsx"
output_dir = (r"H:\LAB\pri-data\病因病机实验数据")
output_file = os.path.join(output_dir,r"H:\LAB\out-data\out(病因病机填补)\完整病因病机案例库.xlsx")
# 创建输出目录
os.makedirs(output_dir,exist_ok=True)
# 2. 读取完整病因病机数据
print("="*60)
print("读取完整病因病机数据")
print("="*60)
df = pd.read_excel(input_file,sheet_name="完整病因病机")
print("病例数量：", len(df))
print("字段数量：", len(df.columns))
# 3. 基础检查
required_columns = [
    "序号",
    "ID",
    "医案名",
    "医家",
    "出处",
    "疾病",
    "药物",
    "症状",
    "治则治法",
    "治则",
    "治法",
    "脉象",
    "处方",
    "原始证候",
    "证候",
    "病因病机",
    "舌象",
    "原始医案"
]
missing_columns = set(
    required_columns
) - set(
    df.columns
)
if missing_columns:
    raise ValueError(
        f"缺少字段：{missing_columns}"
    )
print("字段检查通过")
# 4. 病因病机完整性检查
missing_pathogenesis = (
    df["病因病机"]
    .isna()
    .sum()
)
if missing_pathogenesis > 0:
    raise ValueError(
        f"存在{missing_pathogenesis}条病因病机为空"
    )
print("病因病机字段完整")
# 5. 添加案例编号
df.insert(
    0,
    "案例编号",
    [
        f"Case_{i:03d}"
        for i in range(1, len(df)+1)
    ])
# 6. 构建LLM案例文本
def build_case_text(row):
    text = f"""
【医案信息】
医案名：{row['医案名']}
医家：{row['医家']}
出处：{row['出处']}

【疾病】
{row['疾病']}

【症状】
{row['症状']}

【舌象】
{row['舌象']}

【脉象】
{row['脉象']}

【证候】
{row['原始证候'] if pd.notna(row['原始证候']) else row['证候']}

【治则治法】
{row['治则治法'] if pd.notna(row['治则治法']) else (str(row['治则']) + "；" + str(row['治法']))}

【处方】
{row['处方']}

【药物】
{row['药物']}

【病因病机】
{row['病因病机']}

【原始医案】
{row['原始医案']}
"""
    return text.strip()
df["案例文本"] = df.apply(build_case_text,axis=1)
# 7. 调整字段顺序
new_columns = [
    "案例编号"
] + required_columns + [
    "案例文本"
]
df = df[new_columns]
# 8. 保存案例库
df.to_excel(
    output_file,
    index=False
)
# 9. 输出检查
print("\n"+"="*60)
print("案例库构建完成")
print("="*60)
print("输出文件：")
print(output_file)
print("\n案例数量：")
print(len(df))
print("\n字段数量：")
print(len(df.columns))
print("\n新增字段：")
print(
    [
        "案例编号",
        "案例文本"
    ]
)
print("\n前1条案例文本预览：")
print("-"*60)
print(
    df.loc[0,"案例文本"]
)
print("\n程序运行结束")
#输出
'''
============================================================
读取完整病因病机数据
============================================================
病例数量： 187
字段数量： 18
字段检查通过
病因病机字段完整

============================================================
案例库构建完成
============================================================
输出文件：
H:\LAB\out-data\out(病因病机填补)\完整病因病机案例库.xlsx

案例数量：
187

字段数量：
20

新增字段：
['案例编号', '案例文本']

前1条案例文本预览：
------------------------------------------------------------
【医案信息】
医案名：刘君 七月初九日
医家：程六如
出处：《程六如医案》

【疾病】
咳嗽

【症状】
咳嗽气逆

【舌象】
nan

【脉象】
nan

【证候】
肺肾气虚证

【治则治法】
标本兼治、祛邪扶正；降逆平喘、化痰止咳、补肾纳气

【处方】
旋覆代赭汤;金匱肾气丸

【药物】
旋覆花,姜半夏,大熟地,生二抽芪,代赭石,制南星,地骨皮,沉香曲,玉苏子,广橘红,生白芍,炙甘草,煨白豆蔻仁,枳壳,浮小麦;地黄,山药,山茱萸,茯苓,泽泻,牡丹皮,桂枝,附子,牛膝,车前子

【病因病机】
肾气不纳,肺气不降

【原始医案】
咳嗽
4-1-338
刘君 七月初九日
近代·程六如
《程六如医案》
旋覆花、姜半夏、大熟地、生二抽芪、代赭石、制南星、地骨皮、沉香曲、玉苏子、广橘红、生白芍、炙甘草、煨白豆蔻仁、枳壳、金匱肾气丸、浮小麦。
肾气不纳，肺气不降，咳嗽气逆，前用旋覆代赭汤加减主治已见小效，当再以前法主治。旋覆花、姜半夏、大熟地、生二抽芪、代赭石、制南星、地骨皮、沉香曲、玉苏子、广橘红、生白芍、炙甘草、煨白豆蔻仁、枳壳、金匱肾气丸、浮小麦。
'''