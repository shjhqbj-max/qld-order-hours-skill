# QLD Order Hours Skill

## Description
订单并发数统计工具，从API直接拉取含章园订单数据，生成每小时并发数统计报告和Excel

## Triggers
- "统计并发数"
- "订单并发统计"
- "qld-order-hours"
- "并发数分析"
- "订单统计"

## Usage
```
python3 qld-order-hours-skill.py -b <YYYY-MM-DD> [-e <YYYY-MM-DD>] [-t <token>] [--json] [--save-raw]
```

## Examples
```bash
# 统计最近7天（默认）
python3 qld-order-hours-skill.py -b 2026-03-23

# 指定日期范围
python3 qld-order-hours-skill.py -b 2026-03-23 -e 2026-03-29

# JSON输出
python3 qld-order-hours-skill.py -b 2026-03-23 --json

# 同时保存原始数据
python3 qld-order-hours-skill.py -b 2026-03-23 --save-raw
```

## Parameters
- `-b, --begin`: 开始日期 (YYYY-MM-DD)，必需
- `-e, --end`: 结束日期 (YYYY-MM-DD)，可选，默认开始日期+6天
- `-t, --token`: 接口Token，可选
- `--json`: 输出JSON格式
- `--save-raw`: 同时保存原始数据Excel

## Output
- 报告保存在 `result/{今天日期}/` 目录
- `并发统计_{开始}_{结束}.xlsx` 包含:
  - `每小时并发`: 每小时的并发数明细
  - `每日统计`: 每天的平均/最大/最小并发
  - `统计摘要`: 关键指标汇总
  - `工作日vs周末`: 前5天 vs 后2天对比（7天数据时）

## Notes
- 需要安装 requests, pandas, openpyxl
- 接口限制：单次请求间隔必须 <10天，脚本自动分段
- 串行请求，等前一次返回后再请求下一次
- Token有效期有限，需定期从浏览器调试模式更新
