# 🚀 赚客吧监控 - 3分钟快速开始

## 第一步：导入Cookie

运行导入工具：

```bash
python simple_cookie_import.py
```

按提示操作：
1. 选择 `1` (赚客吧)
2. 在浏览器登录 https://www.zuanke8.com/
3. 按 `F12` → 切换到 `Console` 标签
4. 输入：`document.cookie`
5. 复制输出的Cookie字符串
6. 粘贴到命令行，按回车

✅ 完成！工具会自动验证Cookie是否有效。

---

## 第二步：配置环境

确保 `.env` 文件包含以下配置：

```bash
# 启用赚客吧
ZUANKE8_ENABLED=true

# 基础配置
ZUANKE8_BASE_URL=https://www.zuanke8.com/
ZUANKE8_TARGET_FORUM=forum-2-1.html

# AI分析（可选）
ZUANKE8_AI_KEYWORDS=薅羊毛,立减金,优惠券,返现
ZUANKE8_INTEREST_PROMPT=对薅羊毛线报、立减金活动感兴趣

# 企业微信推送（可选）
WECOM_WEBHOOK_URL=你的webhook地址
```

---

## 第三步：启动监控

### 测试运行（推荐先测试）

```bash
python -m linuxdo.cli sites run --site zuanke8 --dry-run
```

### 正式运行

```bash
# 只监控赚客吧
python -m linuxdo.cli sites run --site zuanke8

# 同时监控赚客吧和LinuxDo
python -m linuxdo.cli sites run --all
```

### Windows后台运行

```cmd
start /B python -m linuxdo.cli sites run --all
```

---

## 常用命令

```bash
# 验证Cookie
python simple_cookie_import.py validate zuanke8

# 验证配置
python -m linuxdo.cli validate --site zuanke8

# 查看帮助
python -m linuxdo.cli --help
```

---

## 故障排除

### Cookie无效？

重新导入：
```bash
python simple_cookie_import.py
```

### 无法连接？

检查网络和配置：
```bash
python -m linuxdo.cli validate --site zuanke8
```

### 没有推送？

检查 `.env` 中的 `WECOM_WEBHOOK_URL` 是否配置正确。

---

## 完成！

现在你的赚客吧监控已经运行了。系统会：
- 🔍 自动采集薅羊毛线报
- 🤖 AI分析识别有价值内容
- 📱 推送到企业微信群

建议设置定时任务，每小时运行一次。
