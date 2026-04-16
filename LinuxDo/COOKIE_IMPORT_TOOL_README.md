# 🍪 统一 Cookie 导入工具使用指南

## 概述

`cookie_import.py` 是整合了之前三个 Cookie 导入工具优点的统一导入工具:

- ✅ **多站点支持**: LinuxDo, 赚客吧, 线报屋
- ✅ **多格式支持**: JSON, Netscape, 键值对等
- ✅ **智能检测**: 自动识别站点类型
- ✅ **友好交互**: END 标记结束输入
- ✅ **完整验证**: 检查关键 cookies

## 快速开始

### 方法 1: 交互模式 (推荐)

```bash
python cookie_import.py
```

按提示选择:
1. 粘贴 cookies (输入 END 结束)
2. 从文件导入
3. 手动输入关键信息

### 方法 2: 指定站点

```bash
# LinuxDo
python cookie_import.py --site linuxdo

# 赚客吧
python cookie_import.py --site zuanke8

# 线报屋
python cookie_import.py --site xianbao
```

### 方法 3: 从文件导入

```bash
python cookie_import.py --site linuxdo --file cookies.json
```

## 支持的格式

### 1. JSON 对象格式
```json
{
  "_t": "your_token_here",
  "_forum_session": "your_session_here",
  "cf_clearance": "your_cf_token_here"
}
```

### 2. JSON 数组格式 (浏览器扩展导出)
```json
[
  {
    "name": "_t",
    "value": "your_token_here",
    "domain": "linux.do"
  },
  {
    "name": "_forum_session",
    "value": "your_session_here",
    "domain": "linux.do"
  }
]
```

### 3. 键值对格式 (分号分隔)
```
_t=your_token; _forum_session=your_session; cf_clearance=your_cf_token
```

### 4. 键值对格式 (换行分隔)
```
_t=your_token
_forum_session=your_session
cf_clearance=your_cf_token
```

### 5. Netscape 格式
```
# Netscape HTTP Cookie File
.linux.do	TRUE	/	FALSE	0	_t	your_token
.linux.do	TRUE	/	FALSE	0	_forum_session	your_session
```

## 站点配置

### LinuxDo

**重要 Cookies**:
- `_t` - 认证令牌 (必需)
- `_forum_session` - 会话信息 (必需)
- `cf_clearance` - Cloudflare 令牌 (推荐)

**存储位置**: `./user_data/cookies.json`

### 赚客吧 (Zuanke8)

**重要 Cookies**:
- `htVD_2132_saltkey` - Salt 密钥 (必需)
- `htVD_2132_auth` - 认证信息 (必需)

**存储位置**: `./user_data/zuanke8_cookies.json`

### 线报屋 (Xianbao)

**重要 Cookies**:
- `PHPSESSID` - PHP 会话 (必需)
- `user_token` - 用户令牌 (必需)

**存储位置**: `./user_data/xianbao_cookies.json`

## 使用示例

### 示例 1: LinuxDo Cookie 导入

```bash
$ python cookie_import.py --site linuxdo
🍪 统一 Cookie 导入工具
==================================================
目标站点: Linux.do
==================================================

📋 请选择导入方式:
1. 粘贴 cookies (输入 END 结束)
2. 从文件导入
3. 手动输入关键 cookies

请选择 (1/2/3): 1

📝 请粘贴您的 cookies:
粘贴完成后,在新行输入 END 并按回车:
--------------------------------------------------
{"_t": "abc123", "_forum_session": "xyz789"}
END

✅ 成功解析 2 个 cookies

📊 Cookie 验证结果:
站点: Linux.do
总数: 2
✅ 找到重要 cookies: _t, _forum_session
⚠️  缺失重要 cookies: cf_clearance

✅ 成功导入到 Linux.do
📁 保存位置: ./user_data/cookies.json

🎉 导入完成!
```

### 示例 2: 自动检测站点

```bash
$ python cookie_import.py
🍪 统一 Cookie 导入工具
==================================================
模式: 自动检测站点
==================================================

📋 请选择导入方式:
1. 粘贴 cookies (输入 END 结束)
2. 从文件导入
3. 手动输入关键 cookies

请选择 (1/2/3): 1

📝 请粘贴您的 cookies:
[{"name": "htVD_2132_saltkey", "value": "xxx", "domain": ".zuanke8.com"}]
END

✅ 成功解析 1 个 cookies
🔍 自动检测到站点: 赚客吧

📊 Cookie 验证结果:
站点: 赚客吧
总数: 1
✅ 找到重要 cookies: htVD_2132_saltkey

✅ 成功导入到 赚客吧
📁 保存位置: ./user_data/zuanke8_cookies.json

🎉 导入完成!
```

### 示例 3: 手动输入关键信息

```bash
$ python cookie_import.py --site linuxdo

请选择 (1/2/3): 3

✋ 手动输入 Linux.do 关键 cookies:
1. _t - 必需
   请输入值: abc123token
2. _forum_session - 必需
   请输入值: xyz789session
3. cf_clearance - 可选
   请输入值: cf_token_here

✅ 成功导入到 Linux.do
📁 保存位置: ./user_data/cookies.json

🎉 导入完成!
```

### 示例 4: 从文件导入

```bash
# 1. 创建 cookies.json 文件
cat > cookies.json << 'EOF'
{
  "_t": "your_token",
  "_forum_session": "your_session",
  "cf_clearance": "your_cf_token"
}
EOF

# 2. 导入
$ python cookie_import.py --site linuxdo --file cookies.json
✅ 成功解析 3 个 cookies

📊 Cookie 验证结果:
站点: Linux.do
总数: 3
✅ 找到重要 cookies: _t, _forum_session, cf_clearance

✅ 成功导入到 Linux.do
📁 保存位置: ./user_data/cookies.json

✅ 导入成功
```

## 从浏览器获取 Cookies

### Chrome/Edge

1. 访问目标站点并登录
2. 按 `F12` 打开开发者工具
3. 进入 `Application` > `Storage` > `Cookies`
4. 选择对应域名
5. 复制需要的 cookies

### Firefox

1. 访问目标站点并登录
2. 按 `F12` 打开开发者工具
3. 进入 `Storage` > `Cookies`
4. 选择对应域名
5. 复制需要的 cookies

### 使用浏览器扩展

推荐扩展:
- **Cookie Editor** (Chrome/Firefox)
- **EditThisCookie** (Chrome)
- **Cookie-Editor** (Firefox)

导出步骤:
1. 安装扩展
2. 访问目标站点
3. 点击扩展图标
4. 选择 "Export" 或 "导出"
5. 选择 JSON 格式
6. 复制导出内容

## 验证导入结果

### 使用 CLI 命令

```bash
# 查看 LinuxDo cookies 状态
python -m linuxdo.cli cookie status --site linuxdo

# 查看赚客吧 cookies 状态
python -m linuxdo.cli cookie status --site zuanke8

# 运行监控测试登录状态
python -m linuxdo.cli run
```

### 手动验证

```bash
# 检查文件是否存在
ls -la user_data/cookies.json
ls -la user_data/zuanke8_cookies.json

# 查看文件内容
cat user_data/cookies.json
```

## 常见问题

### Q: 导入后提示"未找到重要 cookies"?

A: 确保复制了关键的认证 cookies:
- LinuxDo: `_t`, `_forum_session`
- 赚客吧: `htVD_2132_saltkey`, `htVD_2132_auth`

### Q: 支持哪些格式?

A: 支持所有主流格式:
- JSON 对象/数组
- Netscape 格式
- 键值对 (分号或换行分隔)

### Q: 如何导入多个站点?

A: 分别为每个站点导入:
```bash
python cookie_import.py --site linuxdo
python cookie_import.py --site zuanke8
python cookie_import.py --site xianbao
```

### Q: 导入失败怎么办?

A: 检查步骤:
1. 确认 cookies 格式正确
2. 确认 cookies 包含必需字段
3. 查看详细错误信息
4. 尝试其他导入方式

### Q: 与 CLI 命令的区别?

A:
- `cookie_import.py`: 独立工具,功能更全面,交互更友好
- `python -m linuxdo.cli cookie import`: 内置命令,更简洁

推荐使用 `cookie_import.py` 进行首次导入。

## 高级功能

### 批量导入

创建配置文件 `batch_import.sh`:
```bash
#!/bin/bash

# LinuxDo
python cookie_import.py --site linuxdo --file linuxdo_cookies.json

# 赚客吧
python cookie_import.py --site zuanke8 --file zuanke8_cookies.json

# 线报屋
python cookie_import.py --site xianbao --file xianbao_cookies.json
```

运行:
```bash
chmod +x batch_import.sh
./batch_import.sh
```

### 定时更新

添加到 crontab (每天更新):
```bash
0 0 * * * cd /path/to/LinuxDo && python cookie_import.py --site linuxdo --file cookies.json
```

## 对比旧工具

| 功能 | 旧工具 | 新工具 (cookie_import.py) |
|------|--------|---------------------------|
| 多站点支持 | ❌ | ✅ 3个站点 |
| 自动检测 | ❌ | ✅ |
| 格式支持 | 3种 | 5种+ |
| 交互体验 | 一般 | ✅ 优秀 |
| 错误提示 | 简单 | ✅ 详细 |
| 文件导入 | 部分 | ✅ 完整 |
| 手动输入 | 仅 simple | ✅ 所有站点 |

## 贡献

欢迎贡献代码:
1. Fork 项目
2. 创建功能分支
3. 提交 Pull Request

## 许可证

与主项目相同

## 更新日志

### v1.0.0 (2025-01-17)
- 🎉 初始版本
- ✅ 整合三个旧工具的功能
- ✅ 支持 LinuxDo, 赚客吧, 线报屋
- ✅ 5种+ Cookie 格式支持
- ✅ 自动站点检测
- ✅ 友好的错误提示
