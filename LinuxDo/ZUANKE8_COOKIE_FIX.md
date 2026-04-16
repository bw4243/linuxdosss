# 赚客吧 Cookie 前缀问题修复

## 问题描述

用户从浏览器导入的赚客吧 cookies 前缀是 `ki1e_2132_*`,但工具中硬编码的是 `htVD_2132_*`,导致无法正确识别和验证。

### 实际 Cookie 前缀
```
从浏览器获取的实际 cookies:
- ki1e_2132_saltkey
- ki1e_2132_auth
- ki1e_2132_lastvisit
- ...
```

### 原代码问题
```python
'important_cookies': ['htVD_2132_saltkey', 'htVD_2132_auth'],  # ❌ 硬编码前缀
```

## 根本原因

赚客吧使用 Discuz 论坛系统,cookie 前缀由以下因素决定:
1. **COOKIE_PRE** 配置 (在 config.inc.php 中)
2. **安装ID** (2132 是固定的数据库标识)
3. 不同服务器/安装实例可能有不同前缀:
   - `htVD_2132_*`
   - `ki1e_2132_*`
   - `xxx_2132_*` (其他可能的前缀)

## 解决方案

### 修改内容

使用**正则表达式模式匹配**代替硬编码前缀:

```python
'zuanke8': {
    'name': '赚客吧',
    'domains': ['zuanke8.com', '.zuanke8.com'],
    'important_cookies': ['_saltkey', '_auth'],  # ✅ 使用后缀
    'cookie_patterns': [r'.*_2132_saltkey$', r'.*_2132_auth$'],  # ✅ 正则匹配
    'manager_class': Zuanke8CookieManager,
    'cookie_file': './user_data/zuanke8_cookies.json'
}
```

### 匹配逻辑

1. **站点检测** (`detect_site`):
   - 优先使用 `cookie_patterns` 正则匹配
   - 回退到后缀匹配 (`endswith('_saltkey')`)
   - 支持任意前缀: `ki1e_2132_saltkey`, `htVD_2132_saltkey`, 等

2. **Cookie 验证** (`validate_cookies`):
   - 对赚客吧使用正则模式匹配
   - 显示匹配到的实际 cookie 名称
   - 其他站点使用精确匹配或后缀匹配

### 代码变更

#### 1. 更新站点配置
```python
# 文件: cookie_import.py, 行 42-48

'zuanke8': {
    'name': '赚客吧',
    'domains': ['zuanke8.com', '.zuanke8.com'],
    'important_cookies': ['_saltkey', '_auth'],  # 改为后缀
    'cookie_patterns': [r'.*_2132_saltkey$', r'.*_2132_auth$'],  # 新增正则
    'manager_class': Zuanke8CookieManager,
    'cookie_file': './user_data/zuanke8_cookies.json'
}
```

#### 2. 增强站点检测
```python
# 文件: cookie_import.py, 方法: detect_site

import re

for site_key, site_info in self.SITES.items():
    # 优先使用正则模式匹配
    if 'cookie_patterns' in site_info:
        patterns = site_info['cookie_patterns']
        for pattern in patterns:
            if any(re.match(pattern, cookie_name) for cookie_name in cookies.keys()):
                return site_key

    # 回退到后缀匹配
    important = site_info['important_cookies']
    for cookie_name in cookies.keys():
        for important_cookie in important:
            if cookie_name.endswith(important_cookie):
                return site_key
```

#### 3. 增强验证逻辑
```python
# 文件: cookie_import.py, 方法: validate_cookies

if 'cookie_patterns' in site_info:
    patterns = site_info['cookie_patterns']
    for i, pattern in enumerate(patterns):
        matched = [name for name in cookies.keys() if re.match(pattern, name)]
        if matched:
            found.append(f"{important[i]} (匹配: {matched[0]})")
        else:
            missing.append(important[i])
```

## 测试验证

### 测试 1: ki1e 前缀 (用户实际情况)
```bash
$ python -c "
from cookie_import import UnifiedCookieImporter
importer = UnifiedCookieImporter()
cookies = {'ki1e_2132_saltkey': 'test', 'ki1e_2132_auth': 'test'}
print('检测结果:', importer.detect_site(cookies))
is_valid, found, missing = importer.validate_cookies(cookies, 'zuanke8')
print('验证:', is_valid, found, missing)
"

检测结果: zuanke8
验证: True ['_saltkey (匹配: ki1e_2132_saltkey)', '_auth (匹配: ki1e_2132_auth)'] []
```

### 测试 2: htVD 前缀 (原代码支持的)
```bash
$ python -c "
from cookie_import import UnifiedCookieImporter
importer = UnifiedCookieImporter()
cookies = {'htVD_2132_saltkey': 'test', 'htVD_2132_auth': 'test'}
print('检测结果:', importer.detect_site(cookies))
is_valid, found, missing = importer.validate_cookies(cookies, 'zuanke8')
print('验证:', is_valid, found, missing)
"

检测结果: zuanke8
验证: True ['_saltkey (匹配: htVD_2132_saltkey)', '_auth (匹配: htVD_2132_auth)'] []
```

### 测试 3: 完整导入流程
```bash
$ cat > test_zuanke8_cookies.json << 'EOF'
{
  "ki1e_2132_saltkey": "test_saltkey_value",
  "ki1e_2132_auth": "test_auth_value",
  "ki1e_2132_lastvisit": "1737123456"
}
EOF

$ python cookie_import.py --site zuanke8 --file test_zuanke8_cookies.json

✅ 成功解析 3 个 cookies

📊 Cookie 验证结果:
站点: 赚客吧
总数: 3
✅ 找到重要 cookies: _saltkey (匹配: ki1e_2132_saltkey), _auth (匹配: ki1e_2132_auth)

✅ 成功导入到 赚客吧
📁 保存位置: ./user_data/zuanke8_cookies.json
✅ 导入成功
```

## 兼容性

### 支持的前缀格式
- ✅ `ki1e_2132_*` (用户实际情况)
- ✅ `htVD_2132_*` (原代码支持)
- ✅ `xxxx_2132_*` (任意4字符前缀 + _2132_)
- ✅ 未来其他前缀变化

### 正则模式说明
```python
r'.*_2132_saltkey$'
  ↑   ↑     ↑      ↑
  |   |     |      |
  |   |     |      必须以 saltkey 结尾
  |   |     固定的数据库ID
  |   下划线分隔符
  任意前缀 (ki1e, htVD, 等)
```

## 使用示例

### 方式 1: 自动检测 (推荐)
```bash
# 工具会自动识别赚客吧 cookies
python cookie_import.py

请选择 (1/2/3): 1  # 粘贴模式

# 粘贴你的 cookies (任意前缀都可以)
{"ki1e_2132_saltkey": "xxx", "ki1e_2132_auth": "yyy"}
END

🔍 自动检测到站点: 赚客吧
✅ 找到重要 cookies: _saltkey (匹配: ki1e_2132_saltkey), _auth (匹配: ki1e_2132_auth)
✅ 成功导入!
```

### 方式 2: 指定站点
```bash
python cookie_import.py --site zuanke8

请选择 (1/2/3): 1
# 粘贴 cookies...
```

### 方式 3: 从浏览器直接复制
```bash
python cookie_import.py --site zuanke8

请选择 (1/2/3): 1

# 从浏览器 DevTools 复制的格式也可以:
ki1e_2132_saltkey=abc123; ki1e_2132_auth=xyz789
END
```

## 验证导入结果

```bash
# 查看状态
python -m linuxdo.cli cookie status --site zuanke8

# 应该看到:
# Total cookies: X
# Has auth cookies: Yes
# Cookie names: ki1e_2132_saltkey, ki1e_2132_auth, ...
```

## 常见问题

### Q: 我的前缀既不是 ki1e 也不是 htVD?

A: 没关系! 只要符合 `xxxx_2132_saltkey` 格式就可以识别。正则表达式 `.*_2132_saltkey$` 会匹配任意前缀。

### Q: 如何查看我的实际 cookie 前缀?

A:
1. 打开浏览器 DevTools (F12)
2. 进入 Application > Cookies > www.zuanke8.com
3. 查找包含 `_2132_` 的 cookies
4. 前缀就是 `_2132_` 之前的部分

### Q: 为什么不同用户前缀不同?

A: Discuz 论坛的 cookie 前缀由 `COOKIE_PRE` 配置决定,赚客吧可能:
- 使用负载均衡,不同服务器有不同前缀
- 进行过服务器迁移
- 使用 CDN 导致前缀变化

### Q: 导入后显示登录失败?

A: 检查:
1. Cookies 是否过期 (重新从浏览器获取)
2. 是否包含所有必要的 cookies (不只是 saltkey 和 auth)
3. Domain 设置是否正确 (应该是 `.zuanke8.com`)

## 技术细节

### Discuz Cookie 命名规则
```
格式: {COOKIE_PRE}_{TABLEID}_{NAME}

示例:
- ki1e_2132_saltkey
  ↑    ↑    ↑
  |    |    Cookie 用途
  |    数据库表ID (固定)
  Cookie 前缀 (可变)
```

### 为什么使用正则而不是字符串操作?
- ✅ 更灵活,支持未知前缀
- ✅ 性能好,单次匹配
- ✅ 可读性强,意图明确
- ✅ 易于扩展其他模式

## 更新日志

### v1.0.1 (2025-01-17)
- 🐛 修复赚客吧 cookie 前缀硬编码问题
- ✅ 支持任意前缀的 `*_2132_saltkey` 和 `*_2132_auth`
- ✅ 使用正则表达式模式匹配
- ✅ 兼容 ki1e, htVD 等所有前缀
- ✅ 增强验证信息显示

## 影响范围

### 修改文件
- `cookie_import.py` - 主导入工具

### 不影响
- `linuxdo.cli cookie` 命令 (使用独立的 CookieManager)
- 已导入的 cookies (只影响新导入)
- 其他站点 (LinuxDo, 线报屋)

## 建议

1. **重新导入 cookies**: 如果之前导入失败,使用新版本重新导入
2. **使用自动检测**: 不需要手动指定站点,工具会自动识别
3. **完整导入**: 建议导入所有 `*_2132_*` 开头的 cookies,不只是 saltkey 和 auth
4. **定期更新**: Cookies 会过期,建议定期从浏览器重新导入

## 总结

通过引入正则表达式模式匹配,`cookie_import.py` 现在可以:
- ✅ 支持任意前缀的赚客吧 cookies
- ✅ 自动检测站点类型
- ✅ 准确验证必要 cookies
- ✅ 兼容历史版本和未来变化

用户无需关心前缀是什么,直接从浏览器复制粘贴即可!
