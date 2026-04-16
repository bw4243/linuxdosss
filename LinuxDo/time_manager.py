#!/usr/bin/env python3
"""
时间管理工具 - 配置和测试运行时间限制
"""

import sys
import os
from datetime import datetime, time, timedelta

# Add the project root to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from linuxdo.time_checker import check_time_restriction, format_time_restriction_info, get_next_allowed_time
from linuxdo.config import cfg


def show_current_config():
    """显示当前时间配置"""
    print("⚙️  当前时间限制配置")
    print("=" * 40)
    print(f"启用时间限制: {'是' if cfg.enable_time_restriction else '否'}")
    print(f"开始时间: {cfg.start_time}")
    print(f"结束时间: {cfg.end_time}")
    print(f"时区: {cfg.timezone}")
    print()


def test_time_ranges():
    """测试不同时间点的运行状态"""
    print("🧪 测试不同时间点")
    print("=" * 40)
    
    if not cfg.enable_time_restriction:
        print("时间限制已禁用，所有时间都允许运行")
        return
    
    # 测试关键时间点
    test_times = [
        "06:00", "08:00", "08:30", "09:00", 
        "12:00", "18:00", "22:00", "23:59", "00:00", "02:00"
    ]
    
    from linuxdo.time_checker import parse_time_string, is_time_in_range
    
    try:
        start_time = parse_time_string(cfg.start_time)
        end_time = parse_time_string(cfg.end_time)
        
        print(f"允许时间范围: {cfg.start_time} - {cfg.end_time}")
        print()
        
        for test_time_str in test_times:
            test_time = parse_time_string(test_time_str)
            
            # 创建一个假的 datetime 对象用于测试
            fake_dt = datetime.now().replace(
                hour=test_time.hour, 
                minute=test_time.minute, 
                second=0, 
                microsecond=0
            )
            
            is_allowed = is_time_in_range(fake_dt, start_time, end_time)
            status = "✅ 允许" if is_allowed else "❌ 禁止"
            print(f"   {test_time_str}: {status}")
            
    except Exception as e:
        print(f"测试失败: {e}")


def show_schedule_suggestion():
    """显示定时任务建议"""
    print("\n📅 定时任务配置建议")
    print("=" * 40)
    
    if not cfg.enable_time_restriction:
        print("时间限制已禁用，可以使用标准的定时任务配置:")
        print("# 每10分钟运行一次")
        print("*/10 * * * * cd /path/to/LinuxDo && python -m linuxdo.cli run")
        return
    
    print(f"基于您的时间设置 ({cfg.start_time} - {cfg.end_time})，建议的 crontab 配置:")
    print()
    
    # 解析开始和结束时间
    try:
        from linuxdo.time_checker import parse_time_string
        start_time = parse_time_string(cfg.start_time)
        end_time = parse_time_string(cfg.end_time)
        
        if start_time <= end_time:
            # 同一天内的时间范围
            print(f"# 每10分钟运行一次，仅在 {cfg.start_time}-{cfg.end_time} 之间")
            print(f"*/10 {start_time.hour}-{end_time.hour} * * * cd /path/to/LinuxDo && python -m linuxdo.cli run")
            print()
            print(f"# 每5分钟运行一次（更频繁）")
            print(f"*/5 {start_time.hour}-{end_time.hour} * * * cd /path/to/LinuxDo && python -m linuxdo.cli run")
        else:
            # 跨日的时间范围
            print(f"# 跨日时间范围，需要两个 cron 任务:")
            print(f"# 1. 从开始时间到午夜")
            print(f"*/10 {start_time.hour}-23 * * * cd /path/to/LinuxDo && python -m linuxdo.cli run")
            print(f"# 2. 从午夜到结束时间")
            print(f"*/10 0-{end_time.hour} * * * cd /path/to/LinuxDo && python -m linuxdo.cli run")
        
        print()
        print("💡 提示:")
        print("- 程序内置时间检查，即使 cron 在禁止时间触发也会自动跳过")
        print("- 可以使用更简单的 cron 配置，让程序自己判断时间")
        print("- 推荐配置: */10 * * * * cd /path/to/LinuxDo && python -m linuxdo.cli run")
        
    except Exception as e:
        print(f"解析时间配置失败: {e}")


def interactive_config():
    """交互式配置时间限制"""
    print("\n⚙️  交互式时间配置")
    print("=" * 40)
    
    print("当前配置文件: .env.development")
    print("要修改时间限制，请编辑配置文件中的以下项目:")
    print()
    print("# 运行时间控制")
    print("ENABLE_TIME_RESTRICTION=true")
    print("START_TIME=08:30")
    print("END_TIME=00:00") 
    print("TIMEZONE=Asia/Shanghai")
    print()
    
    print("配置说明:")
    print("- ENABLE_TIME_RESTRICTION: true/false，是否启用时间限制")
    print("- START_TIME: 开始时间，格式 HH:MM (24小时制)")
    print("- END_TIME: 结束时间，格式 HH:MM (24小时制)")
    print("- TIMEZONE: 时区，如 Asia/Shanghai, UTC, America/New_York")
    print()
    
    print("示例配置:")
    examples = [
        ("工作时间", "START_TIME=09:00, END_TIME=18:00"),
        ("早晚时段", "START_TIME=08:30, END_TIME=00:00"),
        ("夜间运行", "START_TIME=22:00, END_TIME=06:00"),
        ("全天运行", "ENABLE_TIME_RESTRICTION=false")
    ]
    
    for name, config in examples:
        print(f"- {name}: {config}")


def main():
    """主函数"""
    print("⏰ LinuxDo 时间管理工具")
    print("=" * 50)
    
    # 显示当前配置
    show_current_config()
    
    # 显示当前状态
    print(format_time_restriction_info())
    print()
    
    # 测试时间范围
    test_time_ranges()
    
    # 显示定时任务建议
    show_schedule_suggestion()
    
    # 交互式配置说明
    interactive_config()
    
    print("\n🔧 相关命令:")
    print("python -m linuxdo.cli time status    # 查看时间状态")
    print("python -m linuxdo.cli time check     # 检查当前时间")
    print("python -m linuxdo.cli time next      # 下次运行时间")
    print("python -m linuxdo.cli health         # 系统健康检查")
    print("python -m linuxdo.cli run            # 运行监控（会自动检查时间）")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n\n❌ 操作已取消")
    except Exception as e:
        print(f"\n❌ 发生错误: {e}")
        import traceback
        traceback.print_exc()