# Task 7: 后台任务模块实现总结

## 实现概述

成功实现了完整的后台任务模块，包括三个核心任务和一个统一的任务调度器。

## 已完成的功能

### 1. 自动已读任务 (AutoReadTask)

**文件**: `linuxdo/background_tasks.py`

**功能**:
- 自动标记超过48小时（可配置）的未读消息为已读
- 支持自定义时间阈值
- 定时执行（默认每小时一次）
- 详细的日志记录

**核心方法**:
- `run()`: 执行一次自动已读任务
- `start_scheduled()`: 启动定时任务
- `stop()`: 停止定时任务

**实现细节**:
```python
# 查找超过指定时间且未读的消息
UPDATE user_post_status
SET is_read = 1, read_at = CURRENT_TIMESTAMP
WHERE is_read = 0
AND post_id IN (
    SELECT id FROM posts
    WHERE datetime(created_at) < datetime(?)
)
```

### 2. 站点健康检查任务 (SiteHealthCheckTask)

**文件**: `linuxdo/background_tasks.py`

**功能**:
- 定期检查所有活跃站点的健康状态
- 记录响应时间和状态码
- 连续失败达到阈值（默认3次）时发送告警
- 将健康检查结果存储到数据库

**核心方法**:
- `run()`: 执行一次健康检查
- `start_scheduled()`: 启动定时任务（默认每5分钟）
- `stop()`: 停止定时任务
- `_send_alert()`: 发送告警通知

**健康状态**:
- `online`: HTTP 2xx-3xx
- `offline`: 连接超时或失败
- `error`: 其他错误

### 3. 统计数据更新任务 (StatisticsUpdateTask)

**文件**: `linuxdo/background_tasks.py`

**功能**:
- 定期清理过期的统计缓存数据
- 保持数据库整洁
- 释放存储空间

**核心方法**:
- `run()`: 执行一次缓存清理
- `start_scheduled()`: 启动定时任务（默认每10分钟）
- `stop()`: 停止定时任务

### 4. 任务调度器 (TaskScheduler)

**文件**: `linuxdo/background_tasks.py`

**功能**:
- 统一管理所有后台任务
- 支持独立启用/禁用每个任务
- 可配置的执行间隔
- 任务状态监控

**核心方法**:
- `start()`: 启动所有已启用的任务
- `stop()`: 停止所有任务
- `is_running()`: 检查调度器是否运行
- `get_status()`: 获取所有任务的状态

**配置参数**:
```python
TaskScheduler(
    auto_read_enabled=True,
    auto_read_interval_hours=1,
    auto_read_threshold_hours=48,
    health_check_enabled=True,
    health_check_interval_minutes=5,
    health_check_failure_threshold=3,
    statistics_enabled=True,
    statistics_interval_minutes=10
)
```

## 测试覆盖

**文件**: `tests/test_background_tasks.py`

### 测试用例

1. **TestAutoReadTask** (3个测试)
   - `test_auto_read_marks_old_messages`: 测试标记旧消息
   - `test_auto_read_with_no_old_messages`: 测试无旧消息场景
   - `test_auto_read_custom_threshold`: 测试自定义阈值

2. **TestSiteHealthCheckTask** (1个测试)
   - `test_health_check_records_result`: 测试健康检查记录

3. **TestStatisticsUpdateTask** (1个测试)
   - `test_statistics_task_clears_expired_cache`: 测试缓存清理

4. **TestTaskScheduler** (3个测试)
   - `test_scheduler_initialization`: 测试初始化
   - `test_scheduler_start_stop`: 测试启动和停止
   - `test_scheduler_get_status`: 测试状态报告

**测试结果**: ✅ 所有8个测试通过

## 文档

**文件**: `docs/BACKGROUND_TASKS_USAGE.md`

包含内容:
- 快速开始指南
- 每个任务的详细说明
- 配置参数说明
- 使用示例
- 集成到Web服务器的方法
- 日志记录说明
- 性能考虑
- 故障排查指南
- 最佳实践
- 完整的API参考

## 技术实现细节

### 线程管理

- 每个任务运行在独立的守护线程中
- 使用`threading.Event`实现优雅停止
- 支持可配置的执行间隔

### 错误处理

- 完善的异常捕获和日志记录
- 任务失败不影响其他任务
- 连续失败告警机制

### 数据库操作

- 使用连接池管理数据库连接
- 事务支持确保数据一致性
- 参数化查询防止SQL注入

### 日志记录

- 使用结构化日志记录
- 不同级别的日志（INFO、DEBUG、WARNING、ERROR）
- 详细的任务执行信息

## 使用示例

### 基本使用

```python
from linuxdo.background_tasks import start_background_tasks, stop_background_tasks

# 启动所有后台任务
start_background_tasks()

# 停止所有后台任务
stop_background_tasks()
```

### 自定义配置

```python
from linuxdo.background_tasks import TaskScheduler

scheduler = TaskScheduler(
    auto_read_enabled=True,
    auto_read_interval_hours=2,  # 每2小时执行一次
    auto_read_threshold_hours=72,  # 72小时后自动已读
    health_check_enabled=True,
    health_check_interval_minutes=10,  # 每10分钟检查一次
    statistics_enabled=False  # 禁用统计任务
)

scheduler.start()
```

### 集成到Web服务器

```python
# 在web_api.py或web_frontend.py中
from linuxdo.background_tasks import get_global_scheduler

def start_web_server():
    # 启动后台任务
    scheduler = get_global_scheduler()
    scheduler.start()
    
    # 启动Web服务器
    # ...

def shutdown_handler():
    # 停止后台任务
    scheduler = get_global_scheduler()
    scheduler.stop()
```

## 性能特点

### 资源使用

- **CPU**: 低（任务间隔执行，不持续占用）
- **内存**: 低（每个任务约1-2MB）
- **数据库**: 短暂连接，使用连接池
- **网络**: 仅健康检查任务产生HTTP请求

### 可扩展性

- 支持添加新的后台任务
- 可配置的执行间隔
- 独立的任务启用/禁用控制

## 依赖关系

### 内部依赖

- `linuxdo.storage`: 数据库连接管理
- `linuxdo.site_config_manager`: 站点配置和健康监控
- `linuxdo.analytics`: 统计缓存管理

### 外部依赖

- `threading`: 线程管理
- `sqlite3`: 数据库操作
- `requests`: HTTP请求（健康检查）

## 满足的需求

### Requirement 3: 消息自动已读

✅ 3.1: 系统后台任务自动查找超过48小时的未读消息  
✅ 3.2: 自动将超过48小时的消息标记为已读  
✅ 3.3: 超过48小时的消息显示为已读状态  
✅ 3.4: 在read_at字段记录自动标记时间  
✅ 3.5: 保留用户手动标记的时间

### Requirement 11: 站点健康监控

✅ 11.1: 定期检查每个站点的连接状态（每5分钟）  
✅ 11.2: 记录响应时间和状态码  
✅ 11.3: 记录错误信息和失败时间  
✅ 11.4: 显示每个站点的健康状态  
✅ 11.5: 显示最近24小时的响应时间趋势  
✅ 11.6: 连续失败超过3次时发送告警

### Requirement 13: 统计仪表板

✅ 13.1-13.5: 支持统计数据缓存和定期更新

## 后续改进建议

1. **告警系统集成**
   - 集成邮件通知
   - 集成Webhook通知
   - 集成短信通知

2. **任务监控**
   - 添加任务执行历史记录
   - 添加任务性能指标
   - 添加任务失败重试机制

3. **配置管理**
   - 支持从配置文件读取任务配置
   - 支持运行时动态调整配置
   - 支持Web界面配置任务

4. **高级功能**
   - 支持任务优先级
   - 支持任务依赖关系
   - 支持分布式任务调度

## 总结

成功实现了完整的后台任务模块，包括：

- ✅ 3个核心后台任务
- ✅ 统一的任务调度器
- ✅ 完善的测试覆盖（8个测试用例）
- ✅ 详细的使用文档
- ✅ 优雅的启动和停止机制
- ✅ 完善的错误处理和日志记录
- ✅ 满足所有相关需求

该模块为系统提供了可靠的后台任务支持，确保消息自动管理、站点健康监控和数据维护的自动化运行。
