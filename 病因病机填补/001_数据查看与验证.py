"""
功能：
新安医学古籍医案病因病机推理补全实验
数据读取与质量验证
输入：
H:\LAB\pri-data\病因病机data.xlsx
Sheet:
1. 完整病因病机
2. 缺失病因病机
输出：
数据结构、字段完整性、处方药物对应关系检查结果
"""
import pandas as pd
# 1. 文件路径
file_path = r"H:\LAB\pri-data\病因病机data.xlsx"
# 2. 读取数据
complete_df = pd.read_excel(file_path, sheet_name="完整病因病机")
missing_df = pd.read_excel(file_path, sheet_name="缺失病因病机")
# 3. 基本信息检查
def print_basic_info(df, name):
    print(name)
    print("样本数量：", len(df))
    print("字段数量：", len(df.columns))
    print("\n字段列表：")
    for i, col in enumerate(df.columns, 1):
        print(i, col)
print_basic_info(complete_df, "完整病因病机数据")
print_basic_info(missing_df, "缺失病因病机数据")
# 4. 字段一致性检查
print("字段一致性检查")
if list(complete_df.columns) == list(missing_df.columns):
    print("两个Sheet字段完全一致")
else:
    print("两个Sheet字段存在差异")
    print("\n完整数据字段：")
    print(complete_df.columns.tolist())
    print("\n缺失数据字段：")
    print(missing_df.columns.tolist())
# 5. 空值判断函数
def has_value(x):
    if pd.isna(x):
        return False
    if str(x).strip() == "":
        return False
    return True
# 6. 医学属性完整性统计
def attribute_statistics(df, name):
    print(name)
    print("医学属性完整性统计")
    results = []
    # 直接字段
    direct_fields = ["疾病", "症状", "舌象", "脉象", "处方", "药物", "原始医案"]
    for field in direct_fields:
        exist_num = df[field].apply(has_value).sum()
        results.append([field, exist_num, len(df) - exist_num, round(exist_num / len(df) * 100, 2)])
    # 证候合并
    syndrome_num = (df["原始证候"].apply(has_value) | df["证候"].apply(has_value)).sum()
    results.append(
        ["证候(原始证候/规范证候)", syndrome_num, len(df) - syndrome_num, round(syndrome_num / len(df) * 100, 2)])

    # 治则治法合并
    treatment_num = (df["治则治法"].apply(has_value) | df["治则"].apply(has_value) | df["治法"].apply(has_value)).sum()
    results.append(
        ["治则治法(整体/拆分)", treatment_num, len(df) - treatment_num, round(treatment_num / len(df) * 100, 2)])

    result_df = pd.DataFrame(results, columns=["属性", "存在数量", "缺失数量", "完整率(%)"])
    print(result_df)
    return result_df
complete_stat = attribute_statistics(complete_df, "完整病因病机")
missing_stat = attribute_statistics(missing_df, "缺失病因病机")
# 7. 病因病机检查
print("病因病机字段检查")
print("完整病因病机为空数量：", complete_df["病因病机"].apply(lambda x: not has_value(x)).sum())
print("缺失病因病机为空数量：", missing_df["病因病机"].apply(lambda x: not has_value(x)).sum())
# 8. 处方-药物对应关系检查
def check_prescription_relation(df, name):
    print(name)
    print("处方-药物分组检查")
    mismatch = []

    for idx, row in df.iterrows():
        prescription = row["处方"]
        herbs = row["药物"]
        if not has_value(prescription):
            continue
        prescription_num = len(str(prescription).split(";"))
        herb_num = len(str(herbs).split(";"))
        if prescription_num != herb_num:
            mismatch.append({
                "ID": row["ID"],
                "处方": prescription,
                "处方数量": prescription_num,
                "药物组数量": herb_num
            })

    print("处方-药物数量不一致案例：", len(mismatch))
    if len(mismatch) > 0:
        print("\n前10条：")
        for item in mismatch[:10]:
            print(item)
check_prescription_relation(complete_df, "完整病因病机")
check_prescription_relation(missing_df, "缺失病因病机")
print("\n数据检查完成")