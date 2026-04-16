# ARM 无图形服务器登录与部署指南

本文档介绍在无图形界面的 ARM Ubuntu 服务器上使用本项目的两种可行登录与部署方式。优先推荐“本地登录后迁移会话”的方案，无需在服务器上打开浏览器，也能规避 Cloudflare 挑战。

## 场景说明
- 服务器：ARM（如 aarch64/arm64）Ubuntu，无桌面环境
- 目标：在服务器上以 headless 方式稳定运行抓取 + 分析 + 推送
- 难点：首次登录需要浏览器交互（包括可能的 Cloudflare 验证）

---

## 方案一：本地登录后迁移会话（推荐）
将本地已登录的浏览器用户数据目录迁移到服务器，服务器无需打开浏览器。

### 步骤 1：本地完成一次登录
1) 在本地开发机准备环境并登录：
```
.\.venv\Scripts\python -m linuxdo.cli login
```
2) 在弹出的浏览器中完成 Cloudflare 验证与 LinuxDo 登录。
3) 关闭浏览器后，会话保存在 `USER_DATA_DIR_PATH`（开发默认 `./dev_data/user_data`）。

### 步骤 2：打包用户目录
- Windows PowerShell：
```
Compress-Archive -Path dev_data\user_data\* -DestinationPath user_data.zip
```
- Linux/macOS：
```
zip -r user_data.zip dev_data/user_data/
```

### 步骤 3：上传到服务器并解压
```
scp user_data.zip ubuntu@<server-ip>:/opt/linuxdo/
ssh ubuntu@<server-ip>
mkdir -p /opt/linuxdo/user_data
unzip /opt/linuxdo/user_data.zip -d /opt/linuxdo/user_data
```

### 步骤 4：服务器端运行（Docker Compose ARM）
1) 在服务器上进入项目目录（或将 `/opt/linuxdo/user_data` 挂载到容器的 `/app/user_data`）。
2) 启动：
```
docker compose -f docker-compose.arm.yml up -d
```
3) 查看日志与健康检查：
```
docker compose -f docker-compose.arm.yml logs -f

# 健康检查（容器内）
docker compose -f docker-compose.arm.yml exec linuxdo-monitor-arm \
  python -m linuxdo.cli health
```
4) 若出现权限问题，可在容器内修复：
```
docker compose -f docker-compose.arm.yml exec linuxdo-monitor-arm \
  sh -c 'chown -R appuser:appuser /app/user_data'
```

### 会话过期如何处理
- 仅需在本地重新 `login` 并按上述步骤再次覆盖服务器的 `user_data` 目录，无需在服务器打开浏览器。

---

## 方案二：远程 DevTools + 本地浏览器辅助登录（可选）
通过远程调试端口在服务器上运行浏览器进程，再用本地 Chrome 连接进行人工登录。

### 步骤（概览）
1) 在服务器（或容器）中以固定用户目录启动带 DevTools 端口的浏览器（示例：9222），并指向 `/app/user_data`。
2) 从本地建立 SSH 端口转发：
```
ssh -L 9222:127.0.0.1:9222 ubuntu@<server-ip>
```
3) 本地 Chrome 访问 `chrome://inspect` 或 `http://127.0.0.1:9222`，连接到远程浏览器，打开 `https://linux.do/login` 完成验证与登录。
4) 断开转发后，服务器上 `/app/user_data` 中即保留了会话，后续可 headless 运行。

> 注：该方案需要临时拉起浏览器进程与端口转发，复杂度略高。若网络/CF 策略严格，建议使用“方案一”。

---

## 生产环境与 ARM 部署注意事项
- 关键环境变量（容器内）：
  - `HEADLESS=true`（生产默认）
  - `USER_DATA_DIR_PATH=/app/user_data`
  - `DB_PATH=/app/data/posts.db`
  - `GOOGLE_API_KEY`（用于分析）
  - 推送通道二选一：
    - 群机器人：`NOTIFY_CHANNEL=webhook` + `WECHAT_WEBHOOK=<完整URL>`
    - 应用消息：`NOTIFY_CHANNEL=wecom_app` + `WECOM_CORP_ID`、`WECOM_CORP_SECRET`、`WECOM_AGENT_ID`、`WECOM_TO_USER/TO_PARTY/TO_TAG`
- 常用命令：
```
# 启动
docker compose -f docker-compose.arm.yml up -d

# 日志
docker compose -f docker-compose.arm.yml logs -f

# 健康检查
docker compose -f docker-compose.arm.yml exec linuxdo-monitor-arm \
  python -m linuxdo.cli health
```

---

## 故障排查
- 登录失效/抓取为空：
  - 确认 `user_data` 会话是否为最新；尝试按“方案一”重新迁移会话
  - 适当增大 `NAV_TIMEOUT_MS`（例如 `60000`）
- 推送失败：
  - 群机器人：检查 `WECHAT_WEBHOOK` 是否正确，是否开启“加签”（当前未支持加签）
  - 应用消息：确认 `WECOM_CORP_ID/SECRET/AGENT_ID` 与投递对象（用户/部门/标签）配置正确
- ARM 浏览器依赖：
  - 使用提供的 `Dockerfile.arm` 与 `docker-compose.arm.yml`，已包含 Playwright Chromium 与依赖

---

## 快速校验清单
- 本地成功登录并确认生成 `dev_data/user_data`
- 将 `user_data` 迁移到服务器对应路径并挂载给容器
- 服务器上设置好 `GOOGLE_API_KEY` 与推送通道
- `docker compose -f docker-compose.arm.yml up -d` 成功，健康检查通过
- 运行过程中仅推送命中的主题（满足 is_relevant 且 score ≥ 阈值）

