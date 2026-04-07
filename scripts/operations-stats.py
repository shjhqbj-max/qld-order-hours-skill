#!/usr/bin/env python3
"""
运营统计表格处理工具
- 读取本地Excel
- 在园区名称后插入"区域"列（映射从外部JSON配置读取）
- 仅保留指定列，删除其余
"""

import pandas as pd
import argparse
import json
import os
import sys

DEFAULT_REGION_MAP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "region_map.json")


def parse_arguments():
    parser = argparse.ArgumentParser(description='运营统计表格处理')
    parser.add_argument('file', help='输入Excel文件路径')
    parser.add_argument('-o', '--output', help='输出文件路径（默认覆盖原文件）')
    parser.add_argument('-m', '--map', default=DEFAULT_REGION_MAP, help='区域映射JSON文件路径')
    parser.add_argument('--keep-columns', nargs='+', default=None,
                        help='要保留的列名（默认 C F AO，即除序号和园区外的第1、4、39列）')
    return parser.parse_args()


def load_region_map(map_path: str) -> dict:
    """加载园区名称→区域映射"""
    if not os.path.exists(map_path):
        print(f"警告: 区域映射文件不存在 {map_path}，区域列将为空")
        return {}
    with open(map_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def process_excel(file_path: str, region_map: dict, output_path: str, keep_columns: list):
    """处理Excel"""
    df = pd.read_excel(file_path)

    # 找到园区名称列（B列，即第2列）
    col_b_name = df.columns[1]  # B列名称

    # 确定要保留的列
    if keep_columns:
        keep_cols = keep_columns
    else:
        all_cols = list(df.columns)
        # 默认保留: C(2), F(5), AO(40) 对应的列名
        keep_indices = []
        for idx in [2, 5, 40]:
            if idx < len(all_cols):
                keep_indices.append(all_cols[idx])
        keep_cols = keep_indices

    # 在B列后面插入区域列
    region_col_pos = 2  # 第3列位置（B后面）
    region_values = df[col_b_name].map(region_map).fillna('')
    df.insert(region_col_pos, '区域', region_values)

    # 只保留需要的列（序号、园区名称、区域 + 用户指定的列）
    final_cols = [df.columns[0], df.columns[1], '区域']  # A列序号, B列园区, 区域
    for col in keep_cols:
        if col in df.columns and col not in final_cols:
            final_cols.append(col)
    df = df[final_cols]

    # 在"日均充电量（度）"后插入"日均使用时长"
    charge_col = '日均充电量（度）'
    if charge_col in df.columns:
        col_pos = df.columns.get_loc(charge_col) + 1
        df.insert(col_pos, '日均使用时长', (df[charge_col] / 3.5).round(1))

    # 输出
    df.to_excel(output_path, index=False)
    print(f"处理完成，共 {len(df)} 行")
    print(f"保留列: {list(df.columns)}")
    print(f"输出文件: {output_path}")


def main():
    args = parse_arguments()

    if not os.path.exists(args.file):
        print(f"错误: 文件不存在 {args.file}")
        sys.exit(1)

    output_path = args.output or args.file
    region_map = load_region_map(args.map)
    process_excel(args.file, region_map, output_path, args.keep_columns)


if __name__ == '__main__':
    main()
