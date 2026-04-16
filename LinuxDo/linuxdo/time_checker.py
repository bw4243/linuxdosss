"""
时间范围检查工具
"""

import logging
from datetime import datetime, time
from typing import Tuple
import pytz

from .config import cfg

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


def parse_time_string(time_str: str) -> time:
    """解析时间字符串为 time 对象"""
    try:
        hour, minute = map(int, time_str.split(':'))
        return time(hour, minute)
    except (ValueError, AttributeError) as e:
        raise ValueError(f"Invalid time format '{time_str}'. Expected HH:MM format") from e


def get_current_time_in_timezone(timezone_str: str) -> datetime:
    """获取指定时区的当前时间"""
    try:
        tz = pytz.timezone(timezone_str)
        return datetime.now(tz)
    except pytz.exceptions.UnknownTimeZoneError:
        log.warning(f"Unknown timezone '{timezone_str}', using system local time")
        return datetime.now()


def is_time_in_range(current_time: datetime, start_time: time, end_time: time) -> bool:
    """检查当前时间是否在指定范围内"""
    current_time_only = current_time.time()
    
    # 处理跨日情况（如 22:00 到 02:00）
    if start_time <= end_time:
        # 同一天内的时间范围（如 08:30 到 18:00）
        return start_time <= current_time_only <= end_time
    else:
        # 跨日的时间范围（如 22:00 到 02:00）
        return current_time_only >= start_time or current_time_only <= end_time


def check_time_restriction() -> Tuple[bool, str]:
    """
    检查当前时间是否允许运行
    
    Returns:
        Tuple[bool, str]: (是否允许运行, 说明信息)
    """
    if not cfg.enable_time_restriction:
        return True, "时间限制已禁用"
    
    try:
        # 解析配置的时间
        start_time = parse_time_string(cfg.start_time)
        end_time = parse_time_string(cfg.end_time)
        
        # 获取当前时间
        current_dt = get_current_time_in_timezone(cfg.timezone)
        
        # 检查是否在允许的时间范围内
        is_allowed = is_time_in_range(current_dt, start_time, end_time)
        
        current_time_str = current_dt.strftime("%H:%M:%S")
        timezone_str = current_dt.strftime("%Z") if current_dt.tzinfo else "Local"
        
        if is_allowed:
            message = f"当前时间 {current_time_str} ({timezone_str}) 在允许范围内 ({cfg.start_time}-{cfg.end_time})"
            log.debug(message)
            return True, message
        else:
            message = f"当前时间 {current_time_str} ({timezone_str}) 不在允许范围内 ({cfg.start_time}-{cfg.end_time})"
            log.info(message)
            return False, message
            
    except Exception as e:
        error_msg = f"时间检查失败: {e}"
        log.error(error_msg)
        # 出错时默认允许运行，避免因配置错误导致系统完全停止
        return True, error_msg


def get_next_allowed_time() -> str:
    """获取下一次允许运行的时间"""
    if not cfg.enable_time_restriction:
        return "立即（时间限制已禁用）"
    
    try:
        start_time = parse_time_string(cfg.start_time)
        current_dt = get_current_time_in_timezone(cfg.timezone)
        current_time_only = current_dt.time()
        
        # 计算下一次允许运行的时间
        if current_time_only < start_time:
            # 今天还没到开始时间
            next_run = current_dt.replace(
                hour=start_time.hour, 
                minute=start_time.minute, 
                second=0, 
                microsecond=0
            )
        else:
            # 今天已过开始时间，等明天
            from datetime import timedelta
            next_run = (current_dt + timedelta(days=1)).replace(
                hour=start_time.hour, 
                minute=start_time.minute, 
                second=0, 
                microsecond=0
            )
        
        return next_run.strftime("%Y-%m-%d %H:%M:%S %Z")
        
    except Exception as e:
        return f"计算失败: {e}"


def format_time_restriction_info() -> str:
    """格式化时间限制信息"""
    if not cfg.enable_time_restriction:
        return "⏰ 时间限制: 已禁用（24小时运行）"
    
    try:
        current_dt = get_current_time_in_timezone(cfg.timezone)
        is_allowed, message = check_time_restriction()
        next_time = get_next_allowed_time()
        
        status = "✅ 允许运行" if is_allowed else "❌ 暂停运行"
        
        info = f"""⏰ 时间限制信息:
   状态: {status}
   允许时间: {cfg.start_time} - {cfg.end_time}
   时区: {cfg.timezone}
   当前时间: {current_dt.strftime('%H:%M:%S %Z')}
   说明: {message}"""
        
        if not is_allowed:
            info += f"\n   下次运行: {next_time}"
            
        return info
        
    except Exception as e:
        return f"⏰ 时间限制信息获取失败: {e}"