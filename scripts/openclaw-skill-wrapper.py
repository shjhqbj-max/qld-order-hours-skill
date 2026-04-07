#!/usr/bin/env python3
"""
OpenClaw技能包装器 - QLD Order Hours Skill
在OpenClaw中调用的订单并发数统计工具
"""

import subprocess
import sys
import json

def main():
    # 获取命令行参数
    args = sys.argv[1:]
    
    # 构建命令
    cmd = [
        'python3',
        '/Users/hj/.openclaw/workspace/skills/qld-order-hours-skill/scripts/qld-order-hours-skill.py'
    ] + args
    
    try:
        # 执行命令
        result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8')
        
        if result.returncode == 0:
            # 成功执行
            print(result.stdout)
        else:
            # 执行失败
            print(f"错误: {result.stderr}")
            print(f"用法: qld-order-hours <excel-file> --start-date <YYYY-MM-DD>")
            
    except Exception as e:
        print(f"执行错误: {e}")

if __name__ == '__main__':
    main()