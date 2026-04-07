#!/usr/bin/env python3
"""
QLD Order Hours Skill - 订单并发数统计工具
从API直接拉取数据，生成每小时并发数统计报告
"""

import requests
import pandas as pd
from datetime import datetime, timedelta
import argparse
import sys
import os
import json
import time

# ================= 默认配置 =================
API_URL = "https://dev.power-www.com/qld2Integrated_admin_services/api/admin/v1/project_manager_area/hanzhangyuan"
DEFAULT_TOKEN = "JcD3LfjQSVK7RVJn3tq5y5h8uBZPJmiL"
# ============================================


def parse_arguments():
    parser = argparse.ArgumentParser(description='QLD Order Hours Skill - 订单并发数统计')
    parser.add_argument('-b', '--begin', required=True, help='开始日期 (YYYY-MM-DD)')
    parser.add_argument('-e', '--end', help='结束日期 (YYYY-MM-DD, 默认开始日期+6天)')
    parser.add_argument('-t', '--token', default=DEFAULT_TOKEN, help='接口 Token')
    parser.add_argument('--json', action='store_true', help='输出JSON格式')
    parser.add_argument('--save-raw', action='store_true', help='同时保存原始数据Excel')
    return parser.parse_args()


# ==================== API 数据拉取 ====================

def fetch_api_chunk(begin_date: str, end_date: str, token: str) -> list:
    """拉取单个时间段的数据（接口限制间隔 <10天）"""
    headers = {
        "Content-Type": "application/json",
        "X-Nideshop-Token": token
    }
    payload = {"beginTime": begin_date, "endTime": end_date}

    print(f"  请求: {begin_date} ~ {end_date} ...", end=" ")
    resp = requests.post(API_URL, headers=headers, json=payload, timeout=60)
    resp.raise_for_status()
    res_json = resp.json()

    if res_json.get("code") != 1:
        raise RuntimeError(f"接口业务报错: {res_json.get('msg', '未知错误')}")

    info_list = res_json.get("data", {}).get("infoList", [])
    total = res_json.get("data", {}).get("totalRecords", 0)
    print(f"{len(info_list)} 条 (接口总数: {total})")
    return info_list


CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache")


def _cache_path(begin_date: str, end_date: str) -> str:
    """缓存文件路径: .cache/{begin}_{end}.json"""
    os.makedirs(CACHE_DIR, exist_ok=True)
    return os.path.join(CACHE_DIR, f"{begin_date}_{end_date}.json")


def fetch_all_data(begin_date: str, end_date: str, token: str, use_cache: bool = True) -> pd.DataFrame:
    """自动按 <=9 天分段拉取，串行请求避免接口卡死"""
    fmt = "%Y-%m-%d"
    start = datetime.strptime(begin_date, fmt)
    end = datetime.strptime(end_date, fmt)

    if end < start:
        raise ValueError("结束日期不能早于开始日期")

    cache_file = _cache_path(begin_date, end_date)

    # 尝试读缓存
    if use_cache and os.path.exists(cache_file):
        print(f"使用缓存: {cache_file}")
        with open(cache_file, 'r', encoding='utf-8') as f:
            all_records = json.load(f)
    else:
        all_records = []
        chunk_start = start
        chunk_index = 0

        while chunk_start <= end:
            chunk_end = min(chunk_start + timedelta(days=9), end)
            b = chunk_start.strftime(fmt)
            e = chunk_end.strftime(fmt)

            chunk_index += 1
            print(f"[第{chunk_index}段]")
            records = fetch_api_chunk(b, e, token)
            all_records.extend(records)

            chunk_start = chunk_end + timedelta(days=1)
            if chunk_start <= end:
                time.sleep(0.5)

        if not all_records:
            raise ValueError("接口未返回任何数据")

        # 保存缓存
        with open(cache_file, 'w', encoding='utf-8') as f:
            json.dump(all_records, f, ensure_ascii=False)
        print(f"原始数据已缓存: {cache_file}")

    df = pd.DataFrame(all_records)
    df.rename(columns={"name": "园区名称", "order_sn": "订单编号"}, inplace=True)
    df['start_time'] = pd.to_datetime(df['begin_time'], errors='coerce')
    df['end_time'] = pd.to_datetime(df['end_time'], errors='coerce')
    # 去掉时区信息，统一为 naive datetime
    if df['start_time'].dt.tz is not None:
        df['start_time'] = df['start_time'].dt.tz_convert(None)
    if df['end_time'].dt.tz is not None:
        df['end_time'] = df['end_time'].dt.tz_convert(None)
    # end_time 为空的订单，默认填为当天 23:59:59
    na_mask = df['end_time'].isna()
    df.loc[na_mask, 'end_time'] = df.loc[na_mask, 'start_time'].dt.normalize() + pd.Timedelta(hours=23, minutes=59, seconds=59)

    print(f"数据加载完成，共 {len(df)} 条订单")
    return df


# ==================== 并发计算 ====================

def calculate_hourly_concurrency(df, start_date, end_date):
    """计算每小时并发数"""
    df_valid = df[df['end_time'].notna() & df['start_time'].notna()].copy()
    sd = pd.to_datetime(start_date)
    ed = pd.to_datetime(end_date)
    hours = pd.date_range(start=sd, end=ed + timedelta(hours=23), freq='h')

    concurrency_data = []
    for hour_start in hours:
        hour_end = hour_start + timedelta(hours=1)
        active = df_valid[
            (df_valid['start_time'] < hour_end) &
            (df_valid['end_time'] > hour_start)
        ]
        concurrency_data.append({
            'hour': hour_start,
            'concurrency': len(active)
        })

    return pd.DataFrame(concurrency_data)


# ==================== 报告生成 ====================

def generate_report(concurrency_df):
    """生成统计报告"""
    cd = concurrency_df.copy()
    cd['date'] = cd['hour'].dt.date

    daily_stats = cd.groupby('date').agg({
        'concurrency': ['mean', 'max', 'min', 'std']
    }).round(2)
    daily_stats.columns = ['平均并发', '最大并发', '最小并发', '标准差']

    daily_stats_dict = {}
    for date, row in daily_stats.iterrows():
        date_str = date.strftime('%Y-%m-%d')
        daily_stats_dict[date_str] = {
            '平均并发': float(row['平均并发']),
            '最大并发': int(row['最大并发']),
            '最小并发': int(row['最小并发']),
            '标准差': float(row['标准差']) if not pd.isna(row['标准差']) else 0
        }

    peak_idx = cd['concurrency'].idxmax()
    result = {
        'daily_stats': daily_stats_dict,
        'hourly_stats': {
            'total_hours': len(cd),
            'average': round(cd['concurrency'].mean(), 2),
            'max': int(cd['concurrency'].max()),
            'min': int(cd['concurrency'].min()),
            'peak_hour': cd.loc[peak_idx, 'hour'].strftime('%Y-%m-%d %H:%M')
        }
    }

    if len(daily_stats) >= 7:
        first_5_dates = list(daily_stats.index[:5])
        last_2_dates = list(daily_stats.index[-2:])

        cd['hour_of_day'] = cd['hour'].dt.hour
        first_5_hourly = cd[cd['date'].isin(first_5_dates)].groupby('hour_of_day')['concurrency'].mean().round(2)
        last_2_hourly = cd[cd['date'].isin(last_2_dates)].groupby('hour_of_day')['concurrency'].mean().round(2)

        comparison_hourly = []
        for h in range(24):
            f5_val = float(first_5_hourly.get(h, 0))
            l2_val = float(last_2_hourly.get(h, 0))
            comparison_hourly.append({
                '时间': f'{h:02d}:00',
                '工作日均值': f5_val,
                '周末均值': l2_val,
                '差异': round(f5_val - l2_val, 2)
            })
        result['comparison_hourly'] = comparison_hourly

    return result


# ==================== 输出 ====================

def print_report(result, begin_date, end_date):
    """输出人类可读报告"""
    print("\n" + "=" * 50)
    print("  订单并发数统计报告")
    print("=" * 50)
    print(f"数据范围: {begin_date} ~ {end_date}")
    print(f"总小时数: {result['hourly_stats']['total_hours']}")
    print(f"平均并发: {result['hourly_stats']['average']}")
    print(f"最大并发: {result['hourly_stats']['max']} (峰值时刻: {result['hourly_stats']['peak_hour']})")
    print(f"最小并发: {result['hourly_stats']['min']}")

    print(f"\n{'日期':<14} {'平均':>6} {'最大':>6} {'最小':>6} {'标准差':>8}")
    print("-" * 46)
    for date_str, stats in result['daily_stats'].items():
        print(f"{date_str:<14} {stats['平均并发']:>6.1f} {stats['最大并发']:>6} {stats['最小并发']:>6} {stats['标准差']:>8.2f}")

    if 'comparison_hourly' in result:
        print(f"\n--- 工作日 vs 周末 (每小时) ---")
        print(f"{'时间':<8} {'工作日':>8} {'周末':>8} {'差异':>8}")
        print("-" * 34)
        for row in result['comparison_hourly']:
            print(f"{row['时间']:<8} {row['工作日均值']:>8.2f} {row['周末均值']:>8.2f} {row['差异']:>8.2f}")


def save_excel_report(concurrency_df, result, begin_date, end_date):
    """保存Excel报告"""
    today_str = datetime.now().strftime("%Y-%m-%d")
    output_dir = os.path.join("result", today_str)
    os.makedirs(output_dir, exist_ok=True)

    report_path = os.path.join(output_dir, f"并发统计_{begin_date}_{end_date}.xlsx")

    with pd.ExcelWriter(report_path, engine='openpyxl') as writer:
        # 每小时并发（行=时间，列=日期）
        pivot = concurrency_df.copy()
        pivot['date'] = pivot['hour'].dt.strftime('%Y-%m-%d')
        pivot['time'] = pivot['hour'].dt.strftime('%H:%M')
        pivot = pivot.pivot(index='time', columns='date', values='concurrency')
        pivot.index.name = '时间'
        pivot.to_excel(writer, sheet_name='每小时并发')

        # 每日统计
        daily_df = pd.DataFrame(result['daily_stats']).T
        daily_df.index.name = '日期'
        daily_df.to_excel(writer, sheet_name='每日统计')

        # 统计摘要
        hs = result['hourly_stats']
        summary = pd.DataFrame({
            '指标': ['总小时数', '平均并发', '最大并发', '峰值时刻', '最小并发'],
            '值': [hs['total_hours'], hs['average'], hs['max'], hs['peak_hour'], hs['min']]
        })
        summary.to_excel(writer, sheet_name='统计摘要', index=False)

        # 工作日vs周末（每小时对比表）
        if 'comparison_hourly' in result:
            comp_df = pd.DataFrame(result['comparison_hourly'])
            comp_df.to_excel(writer, sheet_name='工作日vs周末', index=False)

    print(f"\n报告已保存: {report_path}")
    return report_path


def save_raw_data(df, begin_date, end_date):
    """保存原始数据"""
    today_str = datetime.now().strftime("%Y-%m-%d")
    output_dir = os.path.join("result", today_str)
    os.makedirs(output_dir, exist_ok=True)

    raw_path = os.path.join(output_dir, f"原始数据_{begin_date}_{end_date}.xlsx")
    cols = [c for c in ['园区名称', '订单编号', 'start_time', 'end_time'] if c in df.columns]
    df[cols].to_excel(raw_path, index=False)
    print(f"原始数据已保存: {raw_path}")


# ==================== 主流程 ====================

def main():
    args = parse_arguments()

    # 默认结束日期 = 开始日期 + 6天
    if not args.end:
        sd = datetime.strptime(args.begin, "%Y-%m-%d")
        args.end = (sd + timedelta(days=6)).strftime("%Y-%m-%d")

    # 日期校验
    for d in (args.begin, args.end):
        try:
            datetime.strptime(d, "%Y-%m-%d")
        except ValueError:
            print(f"日期格式错误: {d}，请使用 YYYY-MM-DD")
            sys.exit(1)

    # 拉取数据时多拉一天，覆盖最后一天跨天订单
    fetch_end = (datetime.strptime(args.end, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
    print(f"拉取数据: {args.begin} ~ {fetch_end} (多拉一天覆盖跨天订单)")
    df = fetch_all_data(args.begin, fetch_end, args.token)

    # 计算并发
    print("计算每小时并发数 ...")
    concurrency_df = calculate_hourly_concurrency(df, args.begin, args.end)

    # 生成报告
    result = generate_report(concurrency_df)

    # 输出
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print_report(result, args.begin, args.end)

    # 保存Excel
    save_excel_report(concurrency_df, result, args.begin, args.end)

    if args.save_raw:
        save_raw_data(df, args.begin, args.end)


if __name__ == '__main__':
    main()
