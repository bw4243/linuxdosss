# 后台任务集成指南

## 快速集成

### 方法1: 使用便捷函数（推荐）

最简单的方式是使用提供的便捷函数：

```python
# 在 web_api.py 或 web_frontend.py 中

from linuxdo.background_tasks import start_background_tasks, stop_background_tasks
import atexit

def main():
    # 启动后台任务
    start_background_tasks()
    
    # 注册退出时停止任务
    atexit.register(stop_background_tasks)
    
    # 启动Web服务器
    # ...
```

### 方法2: 使用全局调度器

如果需要更多控制，可以使用全局调度器：

```python
from linuxdo.background_tasks import get_global_scheduler
import atexit

def main():
    # 获取全局调度器
    scheduler = get_global_scheduler()
    
    # 启动任务
    scheduler.start()
    
    # 注册退出时停止任务
    atexit.register(scheduler.stop)
    
    # 启动Web服务器
    # ...
```

### 方法3: 自定义配置

如果需要自定义任务配置：

```python
from linuxdo.background_tasks import TaskScheduler
import atexit

def main():
    # 创建自定义调度器
    scheduler = TaskScheduler(
        auto_read_enabled=True,
        auto_read_interval_hours=2,  # 每2小时执行一次
        auto_read_threshold_hours=72,  # 72小时后自动已读
        health_check_enabled=True,
        health_check_interval_minutes=10,  # 每10分钟检查一次
        health_check_failure_threshold=5,  # 连续失败5次后告警
        statistics_enabled=True,
        statistics_interval_minutes=15  # 每15分钟清理缓存
    )
    
    # 启动任务
    scheduler.start()
    
    # 注册退出时停止任务
    atexit.register(scheduler.stop)
    
    # 启动Web服务器
    # ...
```

## 完整示例

### 集成到现有的 web_frontend.py

```python
# web_frontend.py

import atexit
from http.server import HTTPServer
from linuxdo.background_tasks import start_background_tasks, stop_background_tasks

def run_server(port=8080):
    """启动Web服务器"""
    
    # 启动后台任务
    print("Starting background tasks...")
    start_background_tasks()
    
    # 注册退出处理
    atexit.register(stop_background_tasks)
    
    # 创建并启动HTTP服务器
    server = HTTPServer(('0.0.0.0', port), YourRequestHandler)
    print(f"Server running on port {port}")
    
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        server.shutdown()
        stop_background_tasks()

if __name__ == '__main__':
    run_server()
```

### 集成到 web_api.py

```python
# web_api.py

import atexit
from flask import Flask
from linuxdo.background_tasks import get_global_scheduler

app = Flask(__name__)

# 启动后台任务
scheduler = get_global_scheduler()
scheduler.start()

# 注册退出处理
atexit.register(scheduler.stop)

@app.route('/api/tasks/status')
def get_tasks_status():
    """获取后台任务状态的API端点"""
    status = scheduler.get_status()
    return jsonify(status)

if __name__ == '__main__':
    try:
        app.run(host='0.0.0.0', port=5000)
    finally:
        scheduler.stop()
```

## 环境变量配置

可以通过环境变量配置后台任务：

```python
import os
from linuxdo.background_tasks import TaskScheduler

def create_scheduler_from_env():
    """从环境变量创建调度器"""
    return TaskScheduler(
        auto_read_enabled=os.getenv('AUTO_READ_ENABLED', 'true').lower() == 'true',
        auto_read_interval_hours=int(os.getenv('AUTO_READ_INTERVAL_HOURS', '1')),
        auto_read_threshold_hours=int(os.getenv('AUTO_READ_THRESHOLD_HOURS', '48')),
        health_check_enabled=os.getenv('HEALTH_CHECK_ENABLED', 'true').lower() == 'true',
        health_check_interval_minutes=int(os.getenv('HEALTH_CHECK_INTERVAL_MINUTES', '5')),
        health_check_failure_threshold=int(os.getenv('HEALTH_CHECK_FAILURE_THRESHOLD', '3')),
        statistics_enabled=os.getenv('STATISTICS_ENABLED', 'true').lower() == 'true',
        statistics_interval_minutes=int(os.getenv('STATISTICS_INTERVAL_MINUTES', '10'))
    )

# 使用
scheduler = create_scheduler_from_env()
scheduler.start()
```

### .env 文件示例

```bash
# 后台任务配置
AUTO_READ_ENABLED=true
AUTO_READ_INTERVAL_HOURS=1
AUTO_READ_THRESHOLD_HOURS=48

HEALTH_CHECK_ENABLED=true
HEALTH_CHECK_INTERVAL_MINUTES=5
HEALTH_CHECK_FAILURE_THRESHOLD=3

STATISTICS_ENABLED=true
STATISTICS_INTERVAL_MINUTES=10
```

## 监控和管理

### 添加管理API端点

```python
from flask import Flask, jsonify
from linuxdo.background_tasks import get_global_scheduler

app = Flask(__name__)

@app.route('/api/admin/tasks/status')
def get_tasks_status():
    """获取所有任务的状态"""
    scheduler = get_global_scheduler()
    return jsonify(scheduler.get_status())

@app.route('/api/admin/tasks/start', methods=['POST'])
def start_tasks():
    """启动后台任务"""
    scheduler = get_global_scheduler()
    if not scheduler.is_running():
        scheduler.start()
        return jsonify({'status': 'started'})
    return jsonify({'status': 'already_running'})

@app.route('/api/admin/tasks/stop', methods=['POST'])
def stop_tasks():
    """停止后台任务"""
    scheduler = get_global_scheduler()
    if scheduler.is_running():
        scheduler.stop()
        return jsonify({'status': 'stopped'})
    return jsonify({'status': 'not_running'})

@app.route('/api/admin/tasks/auto-read/run', methods=['POST'])
def run_auto_read():
    """手动执行一次自动已读任务"""
    scheduler = get_global_scheduler()
    affected = scheduler.auto_read_task.run()
    return jsonify({'affected': affected})

@app.route('/api/admin/tasks/health-check/run', methods=['POST'])
def run_health_check():
    """手动执行一次健康检查"""
    scheduler = get_global_scheduler()
    results = scheduler.health_check_task.run()
    return jsonify(results)

@app.route('/api/admin/tasks/statistics/run', methods=['POST'])
def run_statistics():
    """手动执行一次统计更新"""
    scheduler = get_global_scheduler()
    deleted = scheduler.statistics_task.run()
    return jsonify({'deleted': deleted})
```

## Docker 集成

### Dockerfile 示例

```dockerfile
FROM python:3.9-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# 启动脚本
CMD ["python", "web_frontend.py"]
```

### docker-compose.yml 示例

```yaml
version: '3.8'

services:
  web:
    build: .
    ports:
      - "8080:8080"
    environment:
      - AUTO_READ_ENABLED=true
      - AUTO_READ_INTERVAL_HOURS=1
      - HEALTH_CHECK_ENABLED=true
      - HEALTH_CHECK_INTERVAL_MINUTES=5
      - STATISTICS_ENABLED=true
    volumes:
      - ./data:/app/data
    restart: unless-stopped
```

## 生产环境建议

### 1. 日志配置

```python
import logging
from linuxdo.background_tasks import start_background_tasks

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    handlers=[
        logging.FileHandler('background_tasks.log'),
        logging.StreamHandler()
    ]
)

# 启动任务
start_background_tasks()
```

### 2. 健康检查端点

```python
@app.route('/health')
def health_check():
    """健康检查端点"""
    scheduler = get_global_scheduler()
    status = scheduler.get_status()
    
    # 检查所有任务是否正常运行
    all_running = (
        status['auto_read']['running'] if status['auto_read']['enabled'] else True
    ) and (
        status['health_check']['running'] if status['health_check']['enabled'] else True
    ) and (
        status['statistics']['running'] if status['statistics']['enabled'] else True
    )
    
    if all_running:
        return jsonify({'status': 'healthy'}), 200
    else:
        return jsonify({'status': 'unhealthy', 'details': status}), 503
```

### 3. 优雅关闭

```python
import signal
import sys
from linuxdo.background_tasks import get_global_scheduler

def signal_handler(sig, frame):
    """处理关闭信号"""
    print('\nReceived shutdown signal, stopping tasks...')
    scheduler = get_global_scheduler()
    scheduler.stop()
    sys.exit(0)

# 注册信号处理器
signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)

# 启动任务
scheduler = get_global_scheduler()
scheduler.start()
```

## 故障排查

### 检查任务是否运行

```python
from linuxdo.background_tasks import get_global_scheduler

scheduler = get_global_scheduler()
status = scheduler.get_status()

print(f"Scheduler running: {status['scheduler_running']}")
print(f"Auto-read running: {status['auto_read']['running']}")
print(f"Health check running: {status['health_check']['running']}")
print(f"Statistics running: {status['statistics']['running']}")
```

### 查看任务日志

```bash
# 查看最近的日志
tail -f background_tasks.log

# 搜索特定任务的日志
grep "auto-read" background_tasks.log
grep "health check" background_tasks.log
grep "statistics" background_tasks.log
```

### 手动执行任务

```python
from linuxdo.background_tasks import AutoReadTask, SiteHealthCheckTask, StatisticsUpdateTask

# 手动执行自动已读任务
auto_read = AutoReadTask()
affected = auto_read.run()
print(f"Marked {affected} messages as read")

# 手动执行健康检查
health_check = SiteHealthCheckTask()
results = health_check.run()
print(f"Checked {results['total_sites']} sites")

# 手动执行统计更新
statistics = StatisticsUpdateTask()
deleted = statistics.run()
print(f"Deleted {deleted} expired cache entries")
```

## 性能优化

### 1. 调整执行间隔

根据实际负载调整任务执行间隔：

```python
# 低负载环境
scheduler = TaskScheduler(
    auto_read_interval_hours=6,  # 每6小时
    health_check_interval_minutes=15,  # 每15分钟
    statistics_interval_minutes=30  # 每30分钟
)

# 高负载环境
scheduler = TaskScheduler(
    auto_read_interval_hours=1,  # 每小时
    health_check_interval_minutes=5,  # 每5分钟
    statistics_interval_minutes=10  # 每10分钟
)
```

### 2. 禁用不需要的任务

```python
# 开发环境：禁用健康检查
scheduler = TaskScheduler(
    auto_read_enabled=True,
    health_check_enabled=False,  # 禁用
    statistics_enabled=True
)
```

### 3. 数据库优化

确保相关表有适当的索引：

```sql
-- 自动已读任务优化
CREATE INDEX IF NOT EXISTS idx_user_post_status_unread 
ON user_post_status(is_read, post_id) WHERE is_read = 0;

-- 健康检查任务优化
CREATE INDEX IF NOT EXISTS idx_site_health_logs_site_time 
ON site_health_logs(site_id, checked_at DESC);

-- 统计缓存优化
CREATE INDEX IF NOT EXISTS idx_statistics_cache_expires 
ON statistics_cache(expires_at) WHERE datetime(expires_at) <= datetime('now');
```

## 相关文档

- [后台任务使用指南](BACKGROUND_TASKS_USAGE.md)
- [站点管理使用指南](SITE_MANAGEMENT_USAGE.md)
- [统计分析使用指南](ANALYTICS_USAGE.md)
