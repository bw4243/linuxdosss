#!/bin/bash
# Linux/macOS 端口清理脚本
# 使用方法: ./kill_ports.sh [端口1] [端口2] ...

set -e

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# 默认端口
DEFAULT_PORTS=(8080 8082)

# 清理指定端口
kill_port() {
    local port=$1
    echo -e "\n${BLUE}🔍 检查端口 ${port}...${NC}"
    
    # 尝试使用 lsof 查找进程
    local pid=$(lsof -ti:${port} 2>/dev/null | head -n 1)
    
    # 如果 lsof 不可用，尝试使用 netstat
    if [ -z "$pid" ]; then
        pid=$(netstat -tulpn 2>/dev/null | grep ":${port}" | awk '{print $7}' | cut -d'/' -f1 | head -n 1)
    fi
    
    # 如果还是找不到，尝试使用 ss
    if [ -z "$pid" ]; then
        pid=$(ss -tulpn 2>/dev/null | grep ":${port}" | grep -oP 'pid=\K[0-9]+' | head -n 1)
    fi
    
    if [ -z "$pid" ]; then
        echo -e "${GREEN}✅ 端口 ${port} 未被占用${NC}"
        return 0
    fi
    
    # 获取进程名称
    local process_name=$(ps -p ${pid} -o comm= 2>/dev/null || echo "Unknown")
    
    echo -e "${YELLOW}⚠️  端口 ${port} 被进程占用: PID=${pid}, 进程名=${process_name}${NC}"
    echo -e "${BLUE}🔨 正在终止进程 ${pid}...${NC}"
    
    # 终止进程
    if kill -9 ${pid} 2>/dev/null; then
        echo -e "${GREEN}✅ 成功终止进程 ${pid}${NC}"
        return 0
    else
        echo -e "${RED}❌ 终止进程 ${pid} 失败 (可能需要 sudo 权限)${NC}"
        return 1
    fi
}

# 主函数
main() {
    echo -e "${BLUE}🚀 端口清理工具 - $(uname -s)${NC}"
    
    # 确定要清理的端口
    local ports=("$@")
    if [ ${#ports[@]} -eq 0 ]; then
        ports=("${DEFAULT_PORTS[@]}")
        echo -e "${BLUE}📋 清理默认端口: ${ports[*]}${NC}"
    else
        echo -e "${BLUE}📋 清理指定端口: ${ports[*]}${NC}"
    fi
    
    echo "$(printf '%.0s-' {1..50})"
    
    # 清理所有端口
    local success_count=0
    local total_count=${#ports[@]}
    
    for port in "${ports[@]}"; do
        if kill_port "$port"; then
            ((success_count++))
        fi
    done
    
    echo ""
    echo "$(printf '%.0s-' {1..50})"
    echo -e "${GREEN}✨ 完成! 成功清理 ${success_count}/${total_count} 个端口${NC}"
    
    if [ $success_count -eq $total_count ]; then
        return 0
    else
        return 1
    fi
}

# 运行主函数
main "$@"
