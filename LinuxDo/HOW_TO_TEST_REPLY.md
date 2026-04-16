# 如何测试正式评论 - 快速指南

> ⚡ 5分钟快速上手

---

## 🎯 测试前准备

### 1. 创建测试主题

在 https://linux.do 创建一个测试主题：
- 标题：`[测试] 回复功能测试 - 请勿回复`
- 内容：`本主题用于测试AI回复功能，测试完成后会删除。`
- 记录主题ID（如 https://linux.do/t/123456 中的 `123456`）

### 2. 确认登录状态

```bash
python -c "from linuxdo.api_scraper import LinuxDoAPIClient; print('已登录' if LinuxDoAPIClient().check_login_status() else '未登录')"
```

---

## 🚀 测试步骤

### 步骤1: Dry Run（推荐第一步）

**只准备数据，不实际发送**

```bash
python test_real_reply.py --topic-id 123456 --content "测试内容" --dry-run
```

**成功标志**:
```
✅ Login verified
📊 Request Data Preview:
  - typing_duration_msecs: 1080ms    # ✅ 动态计算
  - image_sizes: {}                   # ✅ 新字段
  - meta_data: {}                     # ✅ 新字段
🏁 Dry run completed
```

---

### 步骤2: 实际发送一条回复

```bash
python test_real_reply.py --topic-id 123456 --content "🧪 测试优化版本"
```

**成功标志**:
```
✅ Reply published successfully!
  - Post ID: 789012
  - Topic URL: https://linux.do/t/123456
  - Post URL: https://linux.do/t/123456?post_id=789012
```

**验证**:
1. 访问返回的 Post URL
2. 确认回复可见
3. 检查内容正确

---

### 步骤3: 查看详细信息（可选）

```bash
python test_real_reply.py --topic-id 123456 --content "详细测试" --mode detailed
```

**查看内容**:
- 完整配置信息
- 时长计算分析
- 请求和响应详情

---

## 📊 常用测试命令

### 测试不同长度内容

```bash
# 短内容（1秒打字）
python test_real_reply.py --topic-id 123456 --content "短" --dry-run

# 中等内容（3秒打字）
python test_real_reply.py --topic-id 123456 --content "这是一段中等长度的测试内容。" --dry-run

# 长内容（10秒打字）
python test_real_reply.py --topic-id 123456 --content "$(python -c 'print(\"测试\" * 100)')" --dry-run
```

---

### 对比优化前后

```bash
python test_real_reply.py --topic-id 123456 --content "对比测试" --mode comparison
```

**查看差异**:
- ✅ 优化版本：动态打字时长 + 新字段
- 📝 原版本：固定2秒 + 旧字段

---

### 连续发送测试

```bash
# 发送3条测试回复（自动间隔3秒）
python test_real_reply.py --topic-id 123456 --mode multiple --count 3
```

---

## ⚠️ 安全提示

### ✅ 做到这些

- ✅ 先使用 `--dry-run` 测试
- ✅ 使用自己创建的测试主题
- ✅ 控制测试频率（避免触发速率限制）
- ✅ 测试完成后删除测试回复
- ✅ 观察日志输出

### ❌ 避免这些

- ❌ 不要在他人主题测试
- ❌ 不要短时间大量发送
- ❌ 不要发送敏感内容
- ❌ 不要忽略错误信息
- ❌ 不要保留测试数据

---

## 🐛 常见问题

### Q: 提示未登录？

```bash
# 重新登录
python -m linuxdo.cli login
```

---

### Q: CSRF Token错误？

**自动处理**: 优化版本会自动刷新Token并重试

**手动检查**:
```bash
python -c "from linuxdo.api_scraper import LinuxDoAPIClient; c = LinuxDoAPIClient(); print(c.csrf_token)"
```

---

### Q: 速率限制？

**症状**: `HTTP 429 Rate limited`

**解决**: 
- 等待提示的时间（通常60秒）
- 减少测试频率
- 使用 `--count` 时设置合理数量

---

### Q: 如何验证优化版本？

```bash
# 运行验证脚本
python verify_optimization.py

# 查看这一行
# ✅ AIReplyManager integration - Using optimized version
```

---

## 📈 预期结果

### 打字时长对照表

| 内容长度 | 预期时长 | 公式 |
|---------|---------|------|
| 10字符 | 1.2秒 | 10*20+1000 = 1200ms |
| 50字符 | 2.0秒 | 50*20+1000 = 2000ms |
| 100字符 | 3.0秒 | 100*20+1000 = 3000ms |
| 500字符 | 11秒 | 500*20+1000 = 11000ms |

### 成功率

- 单次发送: **100%**
- 连续3次: **≥90%**
- 连续10次: **≥80%**（受速率限制影响）

---

## 🧹 清理测试数据

### 删除测试回复

1. 访问测试主题
2. 点击回复右上角 "..." 菜单
3. 选择 "删除"
4. 确认删除

### 删除测试主题

1. 打开测试主题
2. 点击主题底部 "删除"
3. 确认删除

---

## 📚 更多帮助

查看详细文档：
```bash
# 完整测试指南
cat TESTING_GUIDE.md

# 优化技术细节
cat AI_REPLY_OPTIMIZATION_GUIDE.md

# 快速参考
cat QUICK_REFERENCE.md
```

查看命令帮助：
```bash
python test_real_reply.py --help
```

---

## ✅ 测试检查清单

完成以下测试即可确认功能正常：

- [ ] Dry run 测试通过
- [ ] 单次发送成功
- [ ] 回复在论坛可见
- [ ] 打字时长动态计算
- [ ] 包含新字段（image_sizes, meta_data）
- [ ] 不包含旧字段（category, draft_key等）

---

## 🎉 测试完成

当所有检查项通过后，优化版本已成功部署并可正常使用！

---

**快速指南版本**: 1.0  
**最后更新**: 2025-10-24  
**预计测试时间**: 5-10分钟
