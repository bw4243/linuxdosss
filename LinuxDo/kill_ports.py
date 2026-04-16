#!/usr/bin/env python3
"""
跨平台端口清理脚本
自动检测并关闭占用指定端口的进程
支持 Windows 和 Linux/macOS
"""

import os
import sys
import platform
import subprocess
import argparse
from typing import List, Optional


def get_process_using_port_windows(port: int) -> Optional[int]:
    """Windows: 获取占用端口的进程ID"""
    try:
        cmd = f'netstat -ano | findstr :{port}'
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        
        if result.returncode == 0 and result.stdout:
            lines = result.stdout.strip().split('\n')
            for line in lines:
                if f':{port}' in line and 'LISTENING' in line:
                    parts = line.split()
                    pid = parts[-1]
                    return int(pid)
        return None
    except Exception as e:
        print(f"❌ 获取进程信息失败: {e}")
        return None


def get_process_using_port_unix(port: int) -> Optional[int]:
    """Linux/macOS: 获取占用端口的进程ID"""
    try:
        # 尝试使用 lsof
        cmd = f'lsof -ti:{port}'
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        
        if result.returncode == 0 and result.stdout:
            pid = result.stdout.strip().split('\n')[0]
            return int(pid)
        
        # 如果 lsof 不可用，尝试使用 netstat
        cmd = f'netstat -tulpn 2>/dev/null | grep :{port}'
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        
        if result.returncode == 0 and result.stdout:
            parts = result.stdout.split()
            for part in parts:
                if '/' in part:
                    pid = part.split('/')[0]
                    return int(pid)
        
        return None
    except Exception as e:
        print(f"❌ 获取进程信息失败: {e}")
        return None


def kill_process_windows(pid: int) -> bool:
    """Windows: 强制终止进程"""
    try:
        cmd = f'taskkill /F /PID {pid}'
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        return result.returncode == 0
    except Exception as e:
        print(f"❌ 终止进程失败: {e}")
        return False


def kill_process_unix(pid: int) -> bool:
    """Linux/macOS: 强制终止进程"""
    try:
        cmd = f'kill -9 {pid}'
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        return result.returncode == 0
    except Exception as e:
        print(f"❌ 终止进程失败: {e}")
        return False


def get_process_name(pid: int) -> str:
    """获取进程名称"""
    try:
        if platform.system() == 'Windows':
            cmd = f'tasklist /FI "PID eq {pid}" /FO CSV /NH'
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
            if result.returncode == 0 and result.stdout:
                name = result.stdout.split(',')[0].strip('"')
                return name
        else:
            cmd = f'ps -p {pid} -o comm='
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
            if result.returncode == 0 and result.stdout:
                return result.stdout.strip()
    except:
        pass
    return "Unknown"


def kill_port(port: int, force: bool = False) -> bool:
    """清理指定端口"""
    system = platform.system()
    
    print(f"🔍 检查端口 {port}...")
    
    # 获取占用端口的进程ID
    if system == 'Windows':
        pid = get_process_using_port_windows(port)
    else:
        pid = get_process_using_port_unix(port)
    
    if pid is None:
        print(f"✅ 端口 {port} 未被占用")
        return True
    
    # 获取进程名称
    process_name = get_process_name(pid)
    print(f"⚠️  端口 {port} 被进程占用: PID={pid}, 进程名={process_name}")
    
    # 如果不是强制模式，询问用户
    if not force:
        response = input(f"是否终止该进程? (y/n): ").lower()
        if response != 'y':
            print("❌ 已取消")
            return False
    
    # 终止进程
    print(f"🔨 正在终止进程 {pid}...")
    if system == 'Windows':
        success = kill_process_windows(pid)
    else:
        success = kill_process_unix(pid)
    
    if success:
        print(f"✅ 成功终止进程 {pid}")
        return True
    else:
        print(f"❌ 终止进程 {pid} 失败")
        return False


def main():
    parser = argparse.ArgumentParser(
        description='跨平台端口清理工具',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python kill_ports.py                    # 清理默认端口 (8080, 8082)
  python kill_ports.py -p 8080            # 清理指定端口
  python kill_ports.py -p 8080 8082 3000  # 清理多个端口
  python kill_ports.py -f                 # 强制清理，不询问
        """
    )
    
    parser.add_argument(
        '-p', '--ports',
        type=int,
        nargs='+',
        default=[8080, 8082],
        help='要清理的端口号 (默认: 8080 8082)'
    )
    
    parser.add_argument(
        '-f', '--force',
        action='store_true',
        help='强制终止进程，不询问确认'
    )
    
    args = parser.parse_args()
    
    print(f"🚀 端口清理工具 - {platform.system()}")
    print(f"📋 目标端口: {', '.join(map(str, args.ports))}")
    print("-" * 50)
    
    success_count = 0
    for port in args.ports:
        if kill_port(port, args.force):
            success_count += 1
        print()
    
    print("-" * 50)
    print(f"✨ 完成! 成功清理 {success_count}/{len(args.ports)} 个端口")
    
    return 0 if success_count == len(args.ports) else 1


if __name__ == '__main__':
    sys.exit(main())
