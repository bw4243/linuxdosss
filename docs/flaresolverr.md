# FlareSolverr 可选旁路（Linux.do CF clearance）

本项目 **主抓取路径是 Browser Worker**。FlareSolverr 仅作为 **可选 cookie 旁路**：在开启时尝试获取/刷新 `cf_clearance`，合并进 API `cookies.json`，**不会**替换 Worker 抓取。

相关代码：`web_admin/services/session_sync.py` → `export_from_flaresolverr()`。

## 何时启用

- 希望给 `curl_cffi` / API 旁路短时补 `cf_clearance`
- Worker 暂时不可用，仍想刷新 CF cookie

**不必启用** 的情况：

- Watch 已默认 Worker 且抓取正常
- 只是状态页曾被 API 5 秒盾误报（现已 Worker 优先探针）

## 环境变量

| 变量 | 默认 | 说明 |
|------|------|------|
| `FLARESOLVERR_ENABLED` | 关闭 | `true` / `1` / `yes` 开启 |
| `FLARESOLVERR_URL` | `http://127.0.0.1:8191/v1` | FlareSolverr HTTP API |
| `FLARESOLVERR_TIMEOUT` | `90` | 单次求解超时（秒） |
| `FLARESOLVERR_PROXY` | 空 | 可选，如 `http://172.17.0.1:7890`（容器访问宿主机代理） |
| `FLARESOLVERR_FALLBACK_WORKER` | `true` | 有可用 Worker socket 时优先用 `ensure_cf`；Worker 不可用/失败后才尝试 FS。设为 `false` 强制纯 FS |

写入的 API cookies 路径仍由项目既有配置决定（如 `USER_DATA_DIR_PATH` / `dev_data/user_data/cookies.json`）。

### 关于 linux.do 超时

实测 **FlareSolverr 3.5.0** 对 `https://linux.do/` 常出现：

`Error solving the challenge. Timeout after N seconds`

原因是站点 Cloudflare 策略（含 5 秒盾/Turnstile）对 FS 内置 Chrome 不友好，**不是 Web Admin 没接到 FS**。  
因此默认启用 **Worker 优先恢复**：有已配置的 Browser Worker 时，先用它过盾并 `export_cookies`；Worker 不可用或失败后才尝试 FS。
刷新 Cookie 的 `source` 可能是 `worker_cf`，业务上仍算 CF 恢复成功。

## Docker 启动（推荐 compose）

仓库内示例：`docs/docker-compose.flaresolverr.yml`。

```bash
# 在项目根或 docs 旁
cd /path/to/linuxdosss-web-admin-production

docker compose -f docs/docker-compose.flaresolverr.yml up -d

# 健康检查（容器就绪后）
curl -s http://127.0.0.1:8191/health
```

仅用 `docker run`：

```bash
docker run -d --name flaresolverr \
  -p 8191:8191 \
  -e LOG_LEVEL=info \
  --restart unless-stopped \
  ghcr.io/flaresolverr/flaresolverr:latest
```

## 接到 Web Admin

```bash
export FLARESOLVERR_ENABLED=true
export FLARESOLVERR_URL=http://127.0.0.1:8191/v1

# 重启 web_admin 使环境变量生效后：
# 状态页点击「刷新 Cookie」
# 或调用 POST /session/refresh（operator+）
```

同步顺序（开启 FlareSolverr 时）：

1. Browser Worker `export_cookies`（优先，且要求论坛登录 cookie）
2. Browser Worker `ensure_cf` + `export_cookies`（socket 存在且 `FLARESOLVERR_FALLBACK_WORKER=true` 时；最长等待 600 秒）
3. **FlareSolverr**（仅 Worker 不可用/失败时；合并 CF 并保留已有 `_t` / `_forum_session`）
4. CDP
5. legacy `refresh_api_cookies.py`

## 手动探测 FlareSolverr

```bash
curl -s -X POST http://127.0.0.1:8191/v1 \
  -H 'Content-Type: application/json' \
  -d '{"cmd":"request.get","url":"https://linux.do/","maxTimeout":60000}' \
  | head -c 500
```

成功时 JSON 中 `status` 为 `ok`，`solution.cookies` 含 `cf_clearance`。  
**不要**把完整 cookie 值贴到日志或工单。

## 限制与注意

1. FlareSolverr 解决的是 **浏览器侧 challenge / clearance**，不是论坛登录本身。  
2. 对 **Turnstile 强交互** 仍可能失败；人工 VNC / 桌面登录仍是兜底。  
3. `cf_clearance` 会过期；API/`curl_cffi` 仍可能再被盾，**监控以 Worker 为准**。  
4. 默认 **关闭**；开启后有 Worker socket 会优先走 Worker 恢复，Worker 失败才尝试 FS（可设 `FLARESOLVERR_FALLBACK_WORKER=false` 强制纯 FS）。
5. 仅监听本机 `127.0.0.1:8191`，勿对公网暴露。  
6. 若坚持让 **纯 FS** 成功：可尝试 `network_mode: host`、给容器可用代理、或换维护活跃的 fork；本仓库不保证 stock FS 一定能过 linux.do。

## 验证清单

1. `docker compose ... up -d` 且 `curl :8191/health` 正常  
2. `FLARESOLVERR_ENABLED=true` 后重启 Web Admin  
3. 点「刷新 Cookie」，响应 `source` 可能为 `flaresolverr`（在 Worker 未提供完整登录 cookie 时更常见）  
4. `cookies.json` 的 meta / names 含 `cf_clearance`（不要打印值）  
5. 状态页「完整健康检查」以 **Worker 探针** 为准显示是否可用  

Cookie 写入会以同目录原子替换完成，`cookies.json` 和 `cookies.json.meta.json` 均为 owner-only（`0600`）；CF 恢复只有在导出结果实际包含 `cf_clearance` 时才会覆盖现有快照。
