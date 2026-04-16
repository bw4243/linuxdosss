# 赚客吧监控常见问题解答

## 基础配置问题

### Q: 如何启用赚客吧监控功能？

**A:** 在 `.env` 文件中设置：
```bash
ZUANKE8_ENABLED=true
```

然后重启监控服务。

### Q: 配置文件在哪里？

**A:** 配置文件位置：
- 主配置文件：`.env`
- 示例配置：`.env.example`
- 站点配置：`data/sites_config.json`（可选）

### Q: 如何验证配置是否正确？

**A:** 使用验证命令：
```bash
python -m linuxdo.cli validate --site zuanke8
```

## Cookie相关问题

### Q: Cookie导入失败怎么办？

**A:** 按以下步骤排查：

1. **检查登录状态**
   ```bash
   # 在浏览器中确认已登录赚客吧
   # 访问 https://www.zuanke8.com/home.php?mod=space
   ```

2. **重新获取Cookie**
   ```javascript
   // 在浏览器Console中执行
   document.cookie
   ```

3. **检查Cookie格式**
   ```bash
   # Cookie应该是 name=value; name2=value2 格式
   # 不应包含换行符或多余空格
   ```

4. **重新导入**
   ```bash
   rm user_data/zuanke8_cookies.json
   python -m linuxdo.cli cookie import --site zuanke8
   ```

### Q: Cookie多久过期？

**A:** 
- 赚客吧Cookie通常7-30天过期
- 系统会自动检测过期状态
- 建议每周检查一次

### Q: 如何检查Cookie是否有效？

**A:** 
```bash
# 快速检查
python -m linuxdo.cli cookie validate --site zuanke8

# 详细检查
python -m linuxdo.cli cookie validate --site zuanke8 --verbose
```

## 采集问题

### Q: 为什么采集不到帖子？

**A:** 可能的原因和解决方案：

1. **网络连接问题**
   ```bash
   # 测试网络连接
   curl -I https://www.zuanke8.com/
   ```

2. **Cookie过期**
   ```bash
   # 检查登录状态
   python -m linuxdo.cli cookie validate --site zuanke8
   ```

3. **板块配置错误**
   ```bash
   # 检查目标板块配置
   echo $ZUANKE8_TARGET_FORUM
   ```

4. **请求频率过快**
   ```bash
   # 增加请求延迟
   ZUANKE8_REQUEST_DELAY_MIN=3.0
   ZUANKE8_REQUEST_DELAY_MAX=8.0
   ```

### Q: 采集的帖子数量很少？

**A:** 检查以下配置：

1. **增加采集数量**
   ```bash
   ZUANKE8_MAX_POSTS_PER_RUN=50
   ```

2. **检查去重逻辑**
   ```bash
   # 查看数据库中已有的帖子
   sqlite3 data/posts.db "SELECT COUNT(*) FROM posts WHERE site='zuanke8';"
   ```

3. **检查时间过滤**
   ```bash
   # 确认没有启用时间限制
   ENABLE_TIME_RESTRICTION=false
   ```

### Q: 如何监控多个板块？

**A:** 在配置文件中设置多个板块：

```json
{
  "zuanke8": {
    "target_forums": [
      "forum-2-1.html",
      "forum-36-1.html", 
      "forum-37-1.html"
    ]
  }
}
```

## AI分析问题

### Q: AI分析不准确怎么办？

**A:** 优化AI配置：

1. **调整关键词**
   ```bash
   ZUANKE8_AI_KEYWORDS=薅羊毛,立减金,优惠券,返现,免费,福利,京东,淘宝,拼多多
   ```

2. **优化提示词**
   ```bash
   ZUANKE8_INTEREST_PROMPT=专注识别薅羊毛线报、立减金活动、优惠券信息、返现活动，特别关注电商平台的优惠活动
   ```

3. **调整阈值**
   ```bash
   RELEVANCE_THRESHOLD=0.6  # 降低阈值以包含更多内容
   ```

### Q: AI分析太慢怎么办？

**A:** 优化性能：

1. **使用更快的模型**
   ```bash
   AI_MODEL_NAME=gemini-1.5-flash  # 而不是 gemini-pro
   ```

2. **减少分析数量**
   ```bash
   ZUANKE8_MAX_POSTS_PER_RUN=20
   ```

3. **批量分析**
   ```bash
   # 系统已支持批量分析，无需额外配置
   ```

## 推送问题

### Q: 企业微信推送失败？

**A:** 检查推送配置：

1. **验证Webhook地址**
   ```bash
   curl -X POST $WECHAT_WEBHOOK -d '{"msgtype":"text","text":{"content":"测试消息"}}'
   ```

2. **检查消息格式**
   ```bash
   NOTIFY_CHANNEL=webhook
   WECOM_MESSAGE_TYPE=markdown
   ```

3. **查看错误日志**
   ```bash
   LOG_LEVEL=DEBUG python -m linuxdo.cli sites run --site zuanke8
   ```

### Q: 推送消息格式不对？

**A:** 自定义消息格式：

```python
# 在配置中自定义消息模板
{
  "zuanke8": {
    "message_template": "🔥 {category} 线报\n\n标题: {title}\n作者: {author}\n链接: {url}"
  }
}
```

## 性能问题

### Q: 系统运行很慢？

**A:** 性能优化：

1. **增加请求延迟**
   ```bash
   ZUANKE8_REQUEST_DELAY_MIN=3.0
   ZUANKE8_REQUEST_DELAY_MAX=6.0
   ```

2. **减少并发**
   ```bash
   # 避免同时运行多个站点
   python -m linuxdo.cli sites run --site zuanke8
   ```

3. **优化数据库**
   ```bash
   # 清理旧数据
   sqlite3 data/posts.db "DELETE FROM posts WHERE created_at < date('now', '-30 days');"
   ```

### Q: 内存占用过高？

**A:** 内存优化：

1. **减少批处理大小**
   ```bash
   ZUANKE8_MAX_POSTS_PER_RUN=20
   ```

2. **启用垃圾回收**
   ```python
   import gc
   gc.collect()  # 系统已自动处理
   ```

## 多站点问题

### Q: 如何同时运行多个站点？

**A:** 使用多站点命令：

```bash
# 运行所有启用的站点
python -m linuxdo.cli sites run --all

# 运行特定站点
python -m linuxdo.cli sites run --site linuxdo,zuanke8
```

### Q: 不同站点的配置冲突？

**A:** 使用站点特定配置：

```json
{
  "linuxdo": {
    "max_posts_per_run": 50,
    "ai_keywords": ["AI", "技术"]
  },
  "zuanke8": {
    "max_posts_per_run": 30,
    "ai_keywords": ["薅羊毛", "立减金"]
  }
}
```

## 部署问题

### Q: 如何设置定时任务？

**A:** 使用crontab：

```bash
# 编辑crontab
crontab -e

# 添加定时任务（每10分钟运行一次）
*/10 * * * * cd /path/to/project && python -m linuxdo.cli sites run --all >> logs/cron.log 2>&1
```

### Q: 如何后台运行？

**A:** 使用不同方法：

```bash
# 方法1：nohup
nohup python -m linuxdo.cli sites run --all > zuanke8.log 2>&1 &

# 方法2：screen
screen -S zuanke8
python -m linuxdo.cli sites run --all
# Ctrl+A, D 分离会话

# 方法3：systemd服务
sudo systemctl start zuanke8-monitor
```

### Q: 如何监控运行状态？

**A:** 监控方法：

```bash
# 查看日志
tail -f logs/zuanke8.log

# 检查进程
ps aux | grep python

# 查看数据库统计
sqlite3 data/posts.db "SELECT site, COUNT(*) FROM posts GROUP BY site;"
```

## 错误处理

### Q: 遇到网络错误怎么办？

**A:** 网络错误处理：

1. **检查网络连接**
   ```bash
   ping www.zuanke8.com
   ```

2. **配置代理**
   ```bash
   PROXY_SERVER=http://proxy:8080
   PROXY_USERNAME=user
   PROXY_PASSWORD=pass
   ```

3. **增加重试次数**
   ```bash
   MAX_RETRIES=5
   BASE_BACKOFF_SECONDS=2.0
   ```

### Q: 解析错误怎么处理？

**A:** 解析错误通常是网站结构变化：

1. **更新选择器**
   ```json
   {
     "zuanke8": {
       "selectors": {
         "post_list": "新的选择器",
         "title_link": "新的选择器"
       }
     }
   }
   ```

2. **查看页面源码**
   ```bash
   curl -s https://www.zuanke8.com/forum-2-1.html | head -100
   ```

3. **联系维护人员**

## 日志和调试

### Q: 如何开启详细日志？

**A:** 设置日志级别：

```bash
LOG_LEVEL=DEBUG python -m linuxdo.cli sites run --site zuanke8
```

### Q: 日志文件在哪里？

**A:** 日志位置：
- 控制台输出：实时显示
- 文件日志：`logs/` 目录（如果配置）
- 系统日志：`/var/log/` （Linux系统）

### Q: 如何调试特定问题？

**A:** 调试步骤：

1. **启用调试模式**
   ```bash
   LOG_LEVEL=DEBUG
   SHOW_ANALYSIS_RESULTS=true
   ```

2. **单步测试**
   ```bash
   # 测试Cookie
   python -m linuxdo.cli cookie validate --site zuanke8 --verbose
   
   # 测试采集
   python -m linuxdo.cli sites run --site zuanke8 --dry-run
   
   # 测试推送
   python -m linuxdo.cli notify test --site zuanke8
   ```

3. **查看详细错误**
   ```python
   import traceback
   try:
       # 问题代码
       pass
   except Exception as e:
       traceback.print_exc()
   ```

## 获取帮助

### Q: 如何获取更多帮助？

**A:** 帮助资源：

1. **查看帮助文档**
   ```bash
   python -m linuxdo.cli --help
   python -m linuxdo.cli sites --help
   ```

2. **查看示例配置**
   ```bash
   cat .env.example
   ```

3. **相关文档**
   - [快速开始指南](ZUANKE8_QUICK_START.md)
   - [Cookie导入指南](ZUANKE8_COOKIE_GUIDE.md)
   - [故障排除指南](ZUANKE8_TROUBLESHOOTING.md)

4. **社区支持**
   - GitHub Issues
   - 技术论坛
   - 用户群组

### Q: 如何报告问题？

**A:** 报告问题时请提供：

1. **系统信息**
   ```bash
   python --version
   pip list | grep -E "(requests|beautifulsoup4|selenium)"
   ```

2. **配置信息**（隐藏敏感信息）
   ```bash
   env | grep ZUANKE8 | sed 's/=.*/=***/'
   ```

3. **错误日志**
   ```bash
   LOG_LEVEL=DEBUG python -m linuxdo.cli sites run --site zuanke8 2>&1 | tail -50
   ```

4. **重现步骤**
   - 详细的操作步骤
   - 预期结果和实际结果
   - 错误截图（如有）