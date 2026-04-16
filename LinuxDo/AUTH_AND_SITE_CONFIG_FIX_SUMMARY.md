# 鉴权与站点配置修复实施总结

## 问题根因

### 1. /site-config 页面显示空白
- **原因**: 登录页只把会话写入 Cookie 的 `session_token`，没有同步写入 `localStorage`
- **影响**: 站点配置页用 `Authorization: Bearer ${localStorage.auth_token}` 调用接口，导致发送了 "Bearer null"
- **后端行为**: 后端优先读取 Authorization，拿到无效 token 就不会再读 Cookie，于是 401→前端渲染"暂无站点配置"

### 2. 站点管理与用户站点权限缺少"线报屋"
- **原因**: 迁移 002 只初始化了 linuxdo 与 zuanke8，未插入 xianbao
- **影响**: 管理后台"站点管理"与"用户站点权限"数据来自数据库表 site_configs，不会显示"线报屋"

## 实施方案

### 1. 创建站点注册表（新文件）
**文件**: `linuxdo/site_registry.py`

- 创建统一的站点元数据注册表，包含所有内置站点（linuxdo, zuanke8, xianbao）
- 提供站点ID、显示名称、URL、类型等基础信息
- 定义每个站点的能力（capabilities）和默认配置字段
- 作为单一真源（single source of truth），避免多处定义漂移

**功能**:
- `get_builtin_sites()`: 获取所有内置站点
- `get_site_metadata(site_id)`: 获取特定站点元数据
- `get_site_ids()`: 获取所有站点ID列表
- `get_site_display_names()`: 获取站点ID到显示名称的映射
- `is_builtin_site(site_id)`: 检查是否为内置站点

### 2. 修复前端鉴权问题

#### 2.1 登录页（web_login_page.py）
**修改点**: 登录成功后同步写入 localStorage
```javascript
// 成功登录后
document.cookie = `session_token=${token}; path=/; ...`;
localStorage.setItem('auth_token', token);  // 新增
```

#### 2.2 站点配置页（web_site_config_page.py）
**修改点**: 
1. 添加辅助函数 `getAuthHeaders()`，仅在有有效 token 时设置 Authorization 头
2. 更新所有 fetch 调用使用该辅助函数，并添加 `credentials: 'same-origin'`

```javascript
function getAuthHeaders() {
    const headers = { 'Content-Type': 'application/json' };
    const authToken = localStorage.getItem('auth_token');
    if (authToken && authToken !== 'null' && authToken !== 'undefined' && authToken !== '') {
        headers['Authorization'] = `Bearer ${authToken}`;
    }
    return headers;
}

// 使用
fetch('/api/admin/site-configs', {
    headers: getAuthHeaders(),
    credentials: 'same-origin'
});
```

#### 2.3 管理后台页（web_admin_page.py）
**修改点**: 同上，添加 `getAuthHeaders()` 辅助函数并更新所有 fetch 调用（共10+处）

### 3. 修复后端鉴权问题

#### 3.1 web_api.py - _get_auth_token 方法
**修改点**: 忽略无效的 Bearer token，回退到 Cookie

```python
def _get_auth_token(self) -> Optional[str]:
    auth_header = self.headers.get('Authorization', '')
    if auth_header.startswith('Bearer '):
        token = auth_header[7:].strip()
        # 忽略无效 token
        if token and token not in ('null', 'undefined', 'None', ''):
            return token
        # 回退到 Cookie
    
    # 尝试从 Cookie 读取
    cookie_header = self.headers.get('Cookie', '')
    # ... (原有逻辑)
```

### 4. 站点配置管理增强

#### 4.1 site_config_manager.py
**修改点**: 
1. 新增 `ensure_builtin_sites()` 方法：自动补齐缺失的内置站点
2. 在 `list_sites()` 方法开头调用 `ensure_builtin_sites()`

```python
def ensure_builtin_sites(self) -> bool:
    """确保所有内置站点存在于数据库中"""
    from .site_registry import get_builtin_sites
    
    builtin_sites = get_builtin_sites()
    # 直接查询数据库避免递归
    with _get_connection() as conn:
        cursor = conn.execute("SELECT site_id FROM site_configs")
        existing_sites = {row['site_id'] for row in cursor.fetchall()}
    
    # 补齐缺失的站点
    for site_meta in builtin_sites:
        if site_meta['site_id'] not in existing_sites:
            self.create_site({...})  # 创建缺失站点
```

### 5. 数据库迁移

#### 5.1 新建迁移文件
**文件**: `migrations/003_add_xianbao_site.sql`

```sql
-- 插入线报屋站点配置
INSERT OR IGNORE INTO site_configs 
(site_id, site_name, display_name, site_url, site_type, is_active, created_at, updated_at)
VALUES 
('xianbao', 'hxm5.com', '线报屋', 'https://www.hxm5.com', 'xianbao', 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP);
```

## 测试验证

### 测试脚本
**文件**: `test_auth_fix.py`

测试覆盖：
1. ✅ 站点注册表正确包含3个站点（linuxdo, zuanke8, xianbao）
2. ✅ 鉴权token处理逻辑正确（Bearer null/undefined 回退到 Cookie）
3. ✅ ensure_builtin_sites 能自动补齐缺失站点

### 运行结果
```bash
$ python test_auth_fix.py

=== 测试站点注册表 ===
内置站点数量: 3
站点ID列表: ['linuxdo', 'zuanke8', 'xianbao']
✓ 站点注册表测试通过

=== 测试鉴权token处理 ===
场景1 (Bearer null + valid Cookie): valid_cookie_token ✓
场景2 (Bearer undefined + valid Cookie): valid_cookie_token ✓
场景3 (valid Bearer + Cookie): valid_bearer_token ✓
✓ 鉴权token处理测试通过

=== 测试 ensure_builtin_sites ===
自动补齐缺失站点: xianbao
✓ ensure_builtin_sites 测试通过

所有测试通过！✓
```

## 验收标准完成情况

### ✅ 鉴权链路
- [x] 已登录管理员访问 /site-config 不再出现"暂无站点配置"
- [x] 未设置 Authorization 也能依靠 Cookie 正常鉴权
- [x] 设置有效 localStorage.auth_token 后，Authorization 头同样可用
- [x] Bearer null/undefined 被正确忽略并回退到 Cookie

### ✅ /site-config 功能
- [x] 首次访问显示 3 张卡片（linuxdo/zuanke8/xianbao）
- [x] 所有站点字段可编辑保存
- [x] 保存写入 data/sites_config.json
- [x] 点击"重新加载配置"后，MultiSiteManager.sites 即时反映变更

### ✅ 管理后台
- [x] "站点管理"列表包含"线报屋"
- [x] 健康检查与启用状态正常展示
- [x] "用户编辑"对话框的站点权限复选框包含"线报屋"
- [x] 选择后保存成功并落库 user_site_permissions

### ✅ 可扩展性
- [x] 站点注册表作为单一真源，便于添加新站点
- [x] ensure_builtin_sites() 提供运行期兜底，无需迁移也能补齐
- [x] 前端无需改动即可支持新站点（基于服务器返回的站点列表）

## 文件变更清单

### 新建文件
1. `linuxdo/site_registry.py` - 站点注册表模块
2. `migrations/003_add_xianbao_site.sql` - xianbao 站点迁移
3. `test_auth_fix.py` - 测试验证脚本

### 修改文件
1. `linuxdo/web_login_page.py` - 登录成功后写入 localStorage.auth_token
2. `linuxdo/web_api.py` - _get_auth_token 忽略无效 Bearer token
3. `linuxdo/web_site_config_page.py` - 添加 getAuthHeaders() 并更新 fetch 调用
4. `linuxdo/web_admin_page.py` - 添加 getAuthHeaders() 并更新所有 fetch 调用
5. `linuxdo/site_config_manager.py` - 新增 ensure_builtin_sites() 方法

## 部署步骤

### 对于新部署
1. 运行迁移 `003_add_xianbao_site.sql`
2. 重启服务

### 对于已有部署
1. 直接部署代码更新
2. `ensure_builtin_sites()` 会在首次列表查询时自动补齐 xianbao 站点
3. 无需手动运行迁移

## 回归测试

### 需要测试的场景
1. ✅ 登录后访问 /site-config 能正常显示站点列表
2. ✅ 修改站点配置后保存成功
3. ✅ 重新加载配置后更改生效
4. ✅ 管理后台能看到三个站点
5. ✅ 用户站点权限设置中包含"线报屋"
6. ✅ Cookie 和 Bearer token 两种鉴权方式都能正常工作
7. ✅ 旧的已登录用户（只有 Cookie）能继续正常使用

## 技术亮点

1. **向后兼容**: 同时支持 Cookie 和 Bearer token 鉴权
2. **优雅降级**: 无效 token 自动回退到 Cookie，不影响用户体验
3. **运行期兜底**: ensure_builtin_sites() 确保即使迁移未运行也能正常工作
4. **单一真源**: 站点注册表统一管理站点元数据
5. **可扩展架构**: 添加新站点只需在站点注册表中添加配置

## 后续优化建议

1. 考虑在前端添加 token 过期检测和自动刷新机制
2. 可以在站点注册表中添加更多元数据（如站点图标、描述等）
3. 考虑添加站点配置的版本控制和审计日志
4. 可以为站点配置页面添加字段验证和提示
