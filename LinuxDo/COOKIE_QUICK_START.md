# 🍪 Cookie 导入快速指南

## 1分钟快速开始

### 步骤 1: 从浏览器复制 Cookies

**Chrome/Edge:**
1. 访问 https://linux.do 并登录
2. 按 `F12` → `Application` → `Cookies` → `https://linux.do`
3. 找到 `_t` 和 `_forum_session`,右键复制值

**Firefox:**
1. 访问 https://linux.do 并登录
2. 按 `F12` → `Storage` → `Cookies` → `https://linux.do`
3. 找到 `_t` 和 `_forum_session`,复制值

### 步骤 2: 运行导入工具

```bash
python cookie_import.py
```

### 步骤 3: 选择导入方式

```
请选择 (1/2/3): 3  # 选择手动输入
```

### 步骤 4: 粘贴 Cookie 值

```
1. _t - 必需
   请输入值: [粘贴 _t 的值]

2. _forum_session - 必需
   请输入值: [粘贴 _forum_session 的值]

3. cf_clearance - 可选
   请输入值: [直接回车跳过]
```

### 步骤 5: 完成!

```
✅ 成功导入到 Linux.do
🎉 导入完成!
```

## 验证导入

```bash
python -m linuxdo.cli cookie status
python -m linuxdo.cli run
```

## 其他站点

### 赚客吧

```bash
python cookie_import.py --site zuanke8
```

需要的 cookies:
- `htVD_2132_saltkey`
- `htVD_2132_auth`

### 线报屋

```bash
python cookie_import.py --site xianbao
```

需要的 cookies:
- `PHPSESSID`
- `user_token`

## 常见格式

### 粘贴 JSON 格式

```bash
python cookie_import.py

请选择 (1/2/3): 1  # 粘贴模式

# 粘贴以下内容:
{"_t": "your_token", "_forum_session": "your_session"}
END  # 输入 END 结束
```

### 从文件导入

```bash
# 1. 创建 cookies.json
echo '{"_t": "token", "_forum_session": "session"}' > cookies.json

# 2. 导入
python cookie_import.py --file cookies.json
```

## 需要帮助?

查看完整文档:
```bash
python cookie_import.py --help
cat COOKIE_IMPORT_TOOL_README.md
```

## 视频教程

1. 打开浏览器 → 登录站点
2. F12 → Application/Storage → Cookies
3. 复制 `_t` 和 `_forum_session` 的值
4. 运行 `python cookie_import.py`
5. 选择方式 3 (手动输入)
6. 粘贴复制的值
7. 完成!

总耗时: **< 2 分钟**
