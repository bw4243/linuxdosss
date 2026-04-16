# 后台任务模块使用指南

## 概述

后台任务模块提供了三个主要的定时任务：

1. **自动已读任务** - 自动标记超过48小时的未读消息为已读
2. **站点健康检查任务** - 定期检查所有站点的健康状态
3. **统计数据更新任务** - 定期清理过期的统计缓存数据

## 快速开始

### 启动所有后台任务

```python
from linuxdo.background_tasks import start_background_tasks

# 使用默认配置启动所有后台任务
start_background_tasks()
```

### 停止所有后台任务

```python
from linuxdo.background_tasks import stop_background_tasks

# 停止所有后台任务
stop_background_tasks()
```

## 任务详细说明

### 1. 自动已读任务 (AutoReadTask)

自动标记超过指定时间的未读消息为已读状态。

#### 功能特性

- 定期扫描数据库中的未读消息
- 标记超过指定小时数（默认48小时）的消息为已读
- 记录任务执行日志

#### 使用示例

```python
from linuxdo.background_tasks import AutoReadTask

# 创建任务实例（48小时阈值）
task = AutoReadTask(hours_threshold=48)

# 手动执行一次
affected = task.run()
print(f"标记了 {affected} 条消息为已读")

# 启动定时任务（每小时执行一次）
task.start_scheduled(interval_hours=1)

# 停止定时任务
task.stop()
```

#### 配置参数

- `hours_threshold`: 消息超过多少小时后自动标记为已读（默认：48）
- `interval_hours`: 任务执行间隔（小时）（默认：1）

### 2. 站点健康检查任务 (SiteHealthCheckTask)

定期检查所有活跃站点的健康状态，并在连续失败时发送告警。

#### 功能特性

- 检查所有活跃站点的HTTP连接状态
- 记录响应时间和状态码
- 连续失败达到阈值时发送告警
- 将健康检查结果存储到数据库

#### 使用示例

```python
from linuxdo.background_tasks import SiteHealthCheckTask

# 创建任务实例（连续失败3次后告警）
task = SiteHealthCheckTask(failure_threshold=3)

# 手动执行一次
results = task.run()
print(f"检查了 {results['total_sites']} 个站点")
print(f"在线: {results['online']}, 离线: {results['offline']}, 错误: {results['error']}")

# 启动定时任务（每5分钟执行一次）
task.start_scheduled(interval_minutes=5)

# 停止定时任务
task.stop()
```

#### 配置参数

- `failure_threshold`: 连续失败多少次后发送告警（默认：3）
- `interval_minutes`: 任务执行间隔（分钟）（默认：5）

#### 健康状态

- `online`: 站点正常访问（HTTP 2xx-3xx）
- `offline`: 站点无法连接或超时
- `error`: 其他错误（HTTP 4xx-5xx等）

### 3. 统计数据更新任务 (StatisticsUpdateTask)

定期清理过期的统计缓存数据，保持数据库整洁。

#### 功能特性

- 清理过期的统计缓存条目
- 释放数据库空间
- 确保缓存数据的时效性

#### 使用示例

```python
from linuxdo.background_tasks import StatisticsUpdateTask

# 创建任务实例
task = StatisticsUpdateTask()

# 手动执行一次
deleted = task.run()
print(f"清理了 {deleted} 条过期缓存")

# 启动定时任务（每10分钟执行一次）
task.start_scheduled(interval_minutes=10)

# 停止定时任务
task.stop()
```

#### 配置参数

- `interval_minutes`: 任务执行间隔（分钟）（默认：10）

## 任务调度器 (TaskScheduler)

任务调度器统一管理所有后台任务的启动和停止。

### 基本使用

```python
from linuxdo.background_tasks import TaskScheduler

# 创建调度器实例
scheduler = TaskScheduler(
    auto_read_enabled=True,
    auto_read_interval_hours=1,
    auto_read_threshold_hours=48,
    health_check_enabled=True,
    health_check_interval_minutes=5,
    health_check_failure_threshold=3,
    statistics_enabled=True,
    statistics_interval_minutes=10
)

# 启动所有任务
scheduler.start()

# 检查运行状态
status = scheduler.get_status()
print(status)

# 停止所有任务
scheduler.stop()
```

### 配置参数

#### 自动已读任务配置

- `auto_read_enabled`: 是否启用自动已读任务（默认：True）
- `auto_read_interval_hours`: 任务执行间隔（小时）（默认：1）
- `auto_read_threshold_hours`: 消息超过多少小时后自动标记为已读（默认：48）

#### 站点健康检查配置

- `health_check_enabled`: 是否启用站点健康检查任务（默认：True）
- `health_check_interval_minutes`: 任务执行间隔（分钟）（默认：5）
- `health_check_failure_threshold`: 连续失败多少次后发送告警（默认：3）

#### 统计数据更新配置

- `statistics_enabled`: 是否启用统计数据更新任务（默认：True）
- `statistics_interval_minutes`: 任务执行间隔（分钟）（默认：10）

### 获取任务状态

```python
status = scheduler.get_status()

# 输出示例：
# {
#     'scheduler_running': True,
#     'auto_read': {
#         'enabled': True,
#         'interval_hours': 1,
#         'running': True
#     },
#     'health_check': {
#         'enabled': True,
#         'interval_minutes': 5,
#         'running': True
#     },
#     'statistics': {
#         'enabled': True,
#         'interval_minutes': 10,
#         'running': True
#     }
# }
```

## 集成到Web服务器

在Web服务器启动时自动启动后台任务：

```python
from linuxdo.background_tasks import get_global_scheduler

# 在服务器启动时
def start_server():
    # ... 其他初始化代码 ...
    
    # 启动后台任务
    scheduler = get_global_scheduler()
    scheduler.start()
    
    # 启动Web服务器
    # ...

# 在服务器关闭时
def stop_server():
    # 停止后台任务
    scheduler = get_global_scheduler()
    scheduler.stop()
    
    # ... 其他清理代码 ...
```

## 日志记录

所有后台任务都会记录详细的日志信息：

- **INFO级别**: 任务启动、停止、执行结果
- **DEBUG级别**: 详细的执行过程
- **WARNING级别**: 告警信息（如站点连续失败）
- **ERROR级别**: 错误信息

### 日志示例

```
2025-10-12 01:10:11 [info] Running auto-read task for messages older than 2025-10-10 01:10:11
2025-10-12 01:10:11 [info] Auto-marked 5 old messages as read (older than 48 hours)

2025-10-12 01:10:13 [info] Running site health check task
2025-10-12 01:10:13 [debug] Health check for linuxdo: online (125.50ms)
2025-10-12 01:10:13 [debug] Health check for zuanke8: online (230.75ms)
2025-10-12 01:10:13 [info] Site health check completed: {'total_sites': 2, 'online': 2, 'offline': 0, 'error': 0, 'alerts_sent': []}

2025-10-12 01:10:13 [info] Running statistics update task
2025-10-12 01:10:13 [info] Cleared 3 expired cache entries
```

## 性能考虑

### 资源使用

- 每个任务运行在独立的守护线程中
- 任务执行时会短暂占用数据库连接
- 站点健康检查会产生HTTP请求

### 优化建议

1. **调整执行间隔**: 根据实际需求调整任务执行频率
2. **数据库索引**: 确保相关表有适当的索引
3. **监控日志**: 定期检查日志以发现潜在问题

## 故障排查

### 任务未执行

1. 检查任务是否已启动：`scheduler.get_status()`
2. 检查日志中是否有错误信息
3. 确认数据库连接正常

### 站点健康检查失败

1. 检查站点URL是否正确
2. 检查网络连接
3. 检查站点是否真的不可用
4. 查看`site_health_logs`表中的错误信息

### 自动已读任务不工作

1. 确认`user_post_status`表中有未读记录
2. 检查消息的`created_at`时间是否超过阈值
3. 查看任务执行日志

## 最佳实践

1. **生产环境配置**
   - 自动已读任务：每小时执行一次
   - 站点健康检查：每5分钟执行一次
   - 统计数据更新：每10分钟执行一次

2. **开发环境配置**
   - 可以禁用某些任务以减少资源占用
   - 使用更长的执行间隔

3. **监控和告警**
   - 定期检查任务执行日志
   - 设置告警通知（邮件、Webhook等）
   - 监控数据库大小和性能

4. **数据维护**
   - 定期清理旧的健康检查日志
   - 监控缓存表大小
   - 定期备份数据库

## API参考

### AutoReadTask

```python
class AutoReadTask:
    def __init__(self, hours_threshold: int = 48)
    def run(self) -> int
    def start_scheduled(self, interval_hours: int = 1)
    def stop(self)
```

### SiteHealthCheckTask

```python
class SiteHealthCheckTask:
    def __init__(self, failure_threshold: int = 3)
    def run(self) -> dict
    def start_scheduled(self, interval_minutes: int = 5)
    def stop(self)
```

### StatisticsUpdateTask

```python
class StatisticsUpdateTask:
    def __init__(self)
    def run(self) -> int
    def start_scheduled(self, interval_minutes: int = 10)
    def stop(self)
```

### TaskScheduler

```python
class TaskScheduler:
    def __init__(
        self,
        auto_read_enabled: bool = True,
        auto_read_interval_hours: int = 1,
        auto_read_threshold_hours: int = 48,
        health_check_enabled: bool = True,
        health_check_interval_minutes: int = 5,
        health_check_failure_threshold: int = 3,
        statistics_enabled: bool = True,
        statistics_interval_minutes: int = 10
    )
    def start(self)
    def stop(self)
    def is_running(self) -> bool
    def get_status(self) -> dict
```

## 相关文档

- [数据库迁移指南](DATABASE_MIGRATIONS.md)
- [站点管理使用指南](SITE_MANAGEMENT_USAGE.md)
- [统计分析使用指南](ANALYTICS_USAGE.md)
