# 比较列数据差异
import openpyxl
import os
from collections import defaultdict

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
INPUT_FILE = os.path.join(SCRIPT_DIR, "..", "service", "mobile_prices_out.xlsx")
OUTPUT_FILE = os.path.join(SCRIPT_DIR, "mapping_foxway_diff_report.xlsx")

def normalize_sku(sku):
    """标准化 SKU，去除空格并转小写"""
    if not sku:
        return ""
    return str(sku).strip().replace(" ", "").lower()

def extract_brand(sku_text):
    """从 SKU 文本提取品牌（按首个单词）"""
    text = (sku_text or "").strip()
    if not text:
        return "未知品牌"
    return text.split()[0]


def compare_mapping_and_foxway():
    """对比 Mapping SKU (Message) 与 Foxway SKU 的差异（无序集合匹配）"""
    print(f"读取爬取文件: {INPUT_FILE}")
    
    if not os.path.exists(INPUT_FILE):
        print(f"错误: 文件不存在 - {INPUT_FILE}")
        return
    
    wb = openpyxl.load_workbook(INPUT_FILE)
    ws = wb.active
    
    header_row = list(ws.iter_rows(min_row=1, max_row=1, values_only=True))[0]
    print(f"列名: {header_row}")
    
    col_indices = {}
    target_cols = ["Mapping SKU (Message)", "Foxway SKU"]
    
    for idx, col_name in enumerate(header_row):
        if col_name in target_cols:
            col_indices[col_name] = idx
    
    print(f"找到的列索引: {col_indices}")
    
    if len(col_indices) != 2:
        print(f"错误: 未找到所有目标列。需要: {target_cols}, 找到: {list(col_indices.keys())}")
        return
    
    mapping_index = defaultdict(list)
    foxway_index = defaultdict(list)
    missing_by_brand = defaultdict(int)

    total_rows = 0
    
    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), 2):
        if not row or all(cell is None or str(cell).strip() == "" for cell in row):
            continue
        
        total_rows += 1

        mapping_sku = row[col_indices["Mapping SKU (Message)"]] if col_indices["Mapping SKU (Message)"] < len(row) else None
        foxway_sku = row[col_indices["Foxway SKU"]] if col_indices["Foxway SKU"] < len(row) else None

        mapping_text = (mapping_sku or "").strip()
        foxway_text = (foxway_sku or "").strip()

        mapping_norm = normalize_sku(mapping_text)
        foxway_norm = normalize_sku(foxway_text)

        if mapping_norm:
            mapping_index[mapping_norm].append({
                "row": row_idx,
                "text": mapping_text,
                "brand": extract_brand(mapping_text),
            })

        if foxway_norm:
            foxway_index[foxway_norm].append({
                "row": row_idx,
                "text": foxway_text,
                "brand": extract_brand(foxway_text),
            })

    mapping_keys = set(mapping_index.keys())
    foxway_keys = set(foxway_index.keys())

    matched_keys = mapping_keys & foxway_keys
    missing_in_foxway_keys = mapping_keys - foxway_keys
    only_in_foxway_keys = foxway_keys - mapping_keys

    missing_foxway_rows = []
    for key in sorted(missing_in_foxway_keys):
        for item in mapping_index[key]:
            missing_by_brand[item["brand"]] += 1
            missing_foxway_rows.append({
                "row": item["row"],
                "Mapping SKU (Message)": item["text"],
                "Foxway SKU": "",
                "品牌": item["brand"],
                "状态": "Mapping存在但Foxway集合中缺失（未爬取）",
            })

    only_foxway_rows = []
    for key in sorted(only_in_foxway_keys):
        for item in foxway_index[key]:
            only_foxway_rows.append({
                "row": item["row"],
                "Mapping SKU (Message)": "",
                "Foxway SKU": item["text"],
                "品牌": item["brand"],
                "状态": "Foxway存在但Mapping集合中缺失",
            })

    matched_sample_rows = []
    for key in sorted(matched_keys):
        mapping_item = mapping_index[key][0]
        foxway_item = foxway_index[key][0]
        matched_sample_rows.append({
            "row": mapping_item["row"],
            "Mapping SKU (Message)": mapping_item["text"],
            "Foxway SKU": foxway_item["text"],
            "品牌": mapping_item["brand"],
            "状态": "字符串一致（集合匹配）",
        })
    
    print(f"\n=== 统计结果 ===")
    print(f"总数据行数: {total_rows}")
    print(f"Mapping 唯一字符串数: {len(mapping_keys)}")
    print(f"Foxway 唯一字符串数: {len(foxway_keys)}")
    print(f"字符串一致（交集）: {len(matched_keys)}")
    print(f"Mapping存在但Foxway缺失（未爬取）: {len(missing_in_foxway_keys)}")
    print(f"Foxway存在但Mapping缺失: {len(only_in_foxway_keys)}")

    print("\nMapping存在但Foxway缺失 - 按品牌统计：")
    if missing_by_brand:
        for brand, count in sorted(missing_by_brand.items(), key=lambda x: (-x[1], x[0].lower())):
            print(f"- {brand}: {count} 条")
    else:
        print("- 无")

    generate_report(
        total_rows,
        matched_sample_rows,
        missing_foxway_rows,
        only_foxway_rows,
        len(mapping_keys),
        len(foxway_keys),
        len(matched_keys),
        len(missing_in_foxway_keys),
        len(only_in_foxway_keys),
        missing_by_brand,
    )
    
    return {
        "total": total_rows,
        "mapping_unique": len(mapping_keys),
        "foxway_unique": len(foxway_keys),
        "matched_keys": len(matched_keys),
        "missing_in_foxway_keys": len(missing_in_foxway_keys),
        "only_in_foxway_keys": len(only_in_foxway_keys),
    }

def generate_report(total_rows, matched_rows, missing_foxway_rows, only_foxway_rows, mapping_unique, foxway_unique, matched_keys_count, missing_in_foxway_count, only_in_foxway_count, missing_by_brand):
    """生成差异报告"""
    print(f"\n生成比较报告: {OUTPUT_FILE}")
    
    wb = openpyxl.Workbook()
    
    ws_summary = wb.active
    ws_summary.title = "汇总统计"
    ws_summary.append(["统计项", "数量", "占比"])
    ws_summary.append(["总数据行数", total_rows, "100%"])
    ws_summary.append(["Mapping唯一字符串数", mapping_unique, "-"])
    ws_summary.append(["Foxway唯一字符串数", foxway_unique, "-"])
    ws_summary.append(["字符串一致（交集）", matched_keys_count, f"{(matched_keys_count / mapping_unique * 100):.2f}%" if mapping_unique else "0.00%"])
    ws_summary.append(["Mapping存在但Foxway缺失（未爬取）", missing_in_foxway_count, f"{(missing_in_foxway_count / mapping_unique * 100):.2f}%" if mapping_unique else "0.00%"])
    ws_summary.append(["Foxway存在但Mapping缺失", only_in_foxway_count, f"{(only_in_foxway_count / foxway_unique * 100):.2f}%" if foxway_unique else "0.00%"])

    ws_brand = wb.create_sheet("品牌缺失统计")
    ws_brand.append(["品牌", "缺失条数"])
    for brand, count in sorted(missing_by_brand.items(), key=lambda x: (-x[1], x[0].lower())):
        ws_brand.append([brand, count])

    ws_missing_foxway = wb.create_sheet("Mapping有_Foxway缺失")
    ws_missing_foxway.append(["行号", "品牌", "Mapping SKU (Message)", "Foxway SKU", "状态"])
    for item in missing_foxway_rows:
        ws_missing_foxway.append([
            item["row"],
            item["品牌"],
            item["Mapping SKU (Message)"],
            item["Foxway SKU"],
            item["状态"],
        ])

    ws_matched = wb.create_sheet("字符串一致样本")
    ws_matched.append(["行号", "品牌", "Mapping SKU (Message)", "Foxway SKU", "状态"])
    for item in matched_rows:
        ws_matched.append([
            item["row"],
            item["品牌"],
            item["Mapping SKU (Message)"],
            item["Foxway SKU"],
            item["状态"],
        ])

    ws_only_foxway = wb.create_sheet("Foxway有_Mapping缺失")
    ws_only_foxway.append(["行号", "品牌", "Mapping SKU (Message)", "Foxway SKU", "状态"])
    for item in only_foxway_rows:
        ws_only_foxway.append([
            item["row"],
            item["品牌"],
            item["Mapping SKU (Message)"],
            item["Foxway SKU"],
            item["状态"],
        ])
    
    wb.save(OUTPUT_FILE)
    print(f"比较报告已生成: {OUTPUT_FILE}")

if __name__ == "__main__":
    try:
        result = compare_mapping_and_foxway()
        print("\n完成！")
    except Exception as e:
        print(f"\n错误: {e}")
        import traceback
        traceback.print_exc()
