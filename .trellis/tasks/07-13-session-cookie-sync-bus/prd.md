# PRD: Cookie 同步总线

## Goal

把 Browser Worker profile / CDP / 遗留 profile 的有效 cookie 安全导出到 API `cookies.json`，并让「刷新 Cookie」走统一总线。

## Requirements

1. 统一 export 接口（模块级），输入源优先级：
   1. Worker profile（或 worker RPC）
   2. CDP endpoint
   3. legacy UC profile refresh
2. 导出写入现有 API cookie path（`USER_DATA_DIR_PATH` / `dev_data/user_data/cookies.json`）。
3. 写 meta：source、exported_at、cookie **names**、cf present/auth present。
4. `/session/refresh` 调用总线并返回是否在线验证通过。
5. 禁止日志/API 响应输出 cookie 值。

## Acceptance Criteria

- [ ] 单元测试：mock 源导出 → cookies 文件含 auth+cf names
- [ ] refresh 在源可用时更新 mtime 与 names
- [ ] 源无 auth 时不假装成功
- [ ] 不破坏现有 refresh 脚本可调用性（可薄封装）
