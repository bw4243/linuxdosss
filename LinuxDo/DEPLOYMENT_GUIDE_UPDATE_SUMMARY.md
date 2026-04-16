# 部署文档更新总结

## 更新内容

已将监控脚本执行相关内容补充到 `docs/DEPLOYMENT_GUIDE.md` 文档中。

## 新增章节

### 1. 运行监控脚本

详细说明了4种运行方式：

#### 方式 1: 单次执行
```bash
python -m linuxdo.cli run
```
适用于测试或手动触发。

#### 方式 2: 使用监控脚本（推荐用于 Cron）
```bash
./run_monitor.sh
```
自动处理环境激活和日志记录。

#### 方式 3: 定时任务（Cron）
```bash
# 每10分钟执行一次
*/10 * * * * /path/to/linuxdo-monitor/run_monitor.sh
```
适用于 Linux/Unix 系统。

#### 方式 4: Web 服务模式
```bash
python -m linuxdo.cli web
```
启动 Web UI 和后台任务。

### 2. 可用的 CLI 命令

完整列出了所有可用命令：
- `run` - 运行一次监控
- `web` - 启动 Web UI
- `login` - 交互式登录
- `migrate` - 数据库迁移
- `db optimize/analyze/cleanup` - 数据库维护
- `health` - 健康检查
- `preflight` - 环境检查
- `metrics` - Prometheus metrics

### 3. 生产环境部署增强

#### Systemd 两种模式

**选项 A: Web 服务模式**（推荐）
- 适用于需要 Web UI 和后台任务的场景
- 持续运行的服务

**选项 B: 定时监控模式**
- 使用 systemd timer 定时执行
- 适用于只需要定时监控的场景
- 更节省资源

#### Windows 任务计划程序

提供了完整的 Windows 平台配置步骤：
- 创建 `run_monitor.bat` 批处理脚本
- 配置任务计划程序
- 设置重试策略

#### Docker 部署增强

新增了两种 Docker 部署模式：
- Web 服务模式（持续运行）
- 定时监控模式（配合 Cron）

### 4. 监控脚本最佳实践

#### 日志管理
- 日志轮转配置（logrotate）
- 日志查看命令
- 错误日志过滤

#### 监控执行状态
- 检查 Cron 运行状态
- 检查锁文件
- 查看进程状态

#### 性能监控
- 监控执行时间
- 监控数据库大小
- 统计分析命令

#### 告警配置
- 监控脚本失败告警
- 监控错误率
- 自动告警脚本示例

#### 时间限制配置
- 环境变量配置方式
- Cron 表达式配置方式
- 灵活的时间控制

## 文档结构优化

更新后的文档结构更加清晰：

```
1. 系统要求
2. 安装步骤
3. 配置说明
4. 数据库迁移
5. 后台任务配置
6. 缓存配置
7. 性能优化
8. 运行监控脚本 ⭐ 新增
   - 单次执行
   - 监控脚本
   - 定时任务（Cron）
   - Web 服务模式
   - CLI 命令列表
9. 生产环境部署 ⭐ 增强
   - Systemd（两种模式）
   - Windows 任务计划程序 ⭐ 新增
   - Docker（两种模式）
   - Docker Compose
   - Nginx 反向代理
10. 监控脚本最佳实践 ⭐ 新增
    - 日志管理
    - 执行状态监控
    - 性能监控
    - 告警配置
    - 时间限制
11. 故障排除
12. 安全建议
13. 监控和告警 ⭐ 增强
```

## 主要改进

### 1. 完整性
- 补充了监控脚本执行的所有方式
- 涵盖 Linux、Windows、Docker 等多种平台
- 提供了从开发到生产的完整部署路径

### 2. 实用性
- 提供了可直接使用的脚本和配置
- 包含实际的命令示例
- 添加了故障排查和监控方法

### 3. 灵活性
- 支持多种部署模式（Web 服务 vs 定时任务）
- 提供多种定时执行方案（Cron、Systemd Timer、Windows 任务计划）
- 支持时间限制和灵活调度

### 4. 可维护性
- 详细的日志管理方案
- 完整的监控和告警配置
- 性能监控和优化建议

## 使用建议

### 开发/测试环境
推荐使用：
- 单次执行：`python -m linuxdo.cli run`
- Web 服务：`python -m linuxdo.cli web`

### 生产环境（需要 Web UI）
推荐使用：
- Systemd Web 服务模式
- Docker Web 服务模式
- 配合 Nginx 反向代理

### 生产环境（仅需监控）
推荐使用：
- Systemd Timer 模式
- Cron + run_monitor.sh
- Docker + Cron

### Windows 环境
推荐使用：
- Windows 任务计划程序 + run_monitor.bat
- Docker Desktop

## 相关文件

- `docs/DEPLOYMENT_GUIDE.md` - 主要更新文件
- `run_monitor.sh` - Linux/Unix 监控脚本
- `run_monitor.bat` - Windows 监控脚本（需创建）
- `.env.example` - 配置示例

## 后续建议

1. 创建 `run_monitor.bat` Windows 批处理脚本
2. 添加 Docker 相关文件（Dockerfile、docker-compose.yml）
3. 创建示例 systemd 服务文件到 `examples/` 目录
4. 添加监控告警脚本示例到 `scripts/` 目录
5. 补充更多平台的部署示例（如 Supervisor、PM2 等）

## 总结

此次更新大幅增强了部署文档的完整性和实用性，特别是补充了监控脚本执行的详细说明。用户现在可以根据自己的需求和环境，选择最合适的部署和运行方式。
