# 赚客吧监控功能完整文档

## 文档概览

本文档集提供了赚客吧监控功能的完整使用指南，包括配置、部署、使用和故障排除等各个方面。

## 文档结构

### 📚 核心文档

1. **[快速开始指南](ZUANKE8_QUICK_START.md)**
   - 功能概述和前置条件
   - 基础配置步骤
   - 快速部署和验证
   - 适合：初次使用者

2. **[Cookie导入详细指南](ZUANKE8_COOKIE_GUIDE.md)**
   - Cookie获取的多种方法
   - 详细的导入步骤
   - 安全建议和最佳实践
   - 适合：需要配置登录状态的用户

3. **[常见问题解答](ZUANKE8_FAQ.md)**
   - 配置、Cookie、采集等常见问题
   - 性能优化建议
   - 多站点配置指导
   - 适合：遇到具体问题的用户

4. **[故障排除指南](ZUANKE8_TROUBLESHOOTING.md)**
   - 系统诊断方法
   - 详细的故障分析步骤
   - 高级调试技巧
   - 适合：需要深度排查问题的用户

### 📋 配置文件

5. **[环境变量配置](.env.example)**
   - 完整的配置示例
   - 参数说明和默认值
   - 适合：参考配置格式

## 使用流程

### 新用户入门流程

```mermaid
graph TD
    A[开始] --> B[阅读快速开始指南]
    B --> C[配置环境变量]
    C --> D[导入Cookie]
    D --> E[验证配置]
    E --> F[测试运行]
    F --> G[部署生产环境]
    
    D --> H[Cookie导入失败?]
    H --> I[查看Cookie导入指南]
    I --> D
    
    E --> J[配置验证失败?]
    J --> K[查看FAQ]
    K --> C
    
    F --> L[运行出错?]
    L --> M[查看故障排除指南]
    M --> F
```

### 问题解决流程

```mermaid
graph TD
    A[遇到问题] --> B[查看FAQ]
    B --> C[问题解决?]
    C -->|是| D[继续使用]
    C -->|否| E[查看故障排除指南]
    E --> F[按步骤诊断]
    F --> G[问题解决?]
    G -->|是| D
    G -->|否| H[收集诊断信息]
    H --> I[联系技术支持]
```

## 配置参数速查

### 必需配置

| 参数 | 说明 | 示例值 |
|------|------|--------|
| `ZUANKE8_ENABLED` | 启用赚客吧监控 | `true` |
| `ZUANKE8_BASE_URL` | 赚客吧基础URL | `https://www.zuanke8.com/` |
| `ZUANKE8_TARGET_FORUM` | 目标板块 | `forum-2-1.html` |

### 可选配置

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `ZUANKE8_MAX_POSTS_PER_RUN` | 每次最多采集帖子数 | `30` |
| `ZUANKE8_REQUEST_DELAY_MIN` | 最小请求延迟（秒） | `2.0` |
| `ZUANKE8_REQUEST_DELAY_MAX` | 最大请求延迟（秒） | `5.0` |

### AI分析配置

| 参数 | 说明 | 默认值 |
|------|------|--------|
| `ZUANKE8_AI_KEYWORDS` | AI分析关键词 | `薅羊毛,立减金,优惠券...` |
| `ZUANKE8_INTEREST_PROMPT` | 兴趣提示词 | `对薅羊毛线报...感兴趣` |

## 常用命令速查

### Cookie管理
```bash
# 导入Cookie
python -m linuxdo.cli cookie import --site zuanke8

# 验证Cookie
python -m linuxdo.cli cookie validate --site zuanke8
```

### 配置验证
```bash
# 验证配置
python -m linuxdo.cli validate --site zuanke8

# 测试运行
python -m linuxdo.cli sites run --site zuanke8 --dry-run
```

### 监控运行
```bash
# 单次运行
python -m linuxdo.cli sites run --site zuanke8

# 多站点运行
python -m linuxdo.cli sites run --all

# 后台运行
nohup python -m linuxdo.cli sites run --all > zuanke8.log 2>&1 &
```

### 调试命令
```bash
# 详细日志
LOG_LEVEL=DEBUG python -m linuxdo.cli sites run --site zuanke8

# 显示分析结果
SHOW_ANALYSIS_RESULTS=true python -m linuxdo.cli sites run --site zuanke8
```

## 故障排除速查

### 快速诊断
```bash
# 系统状态检查
python -c "from linuxdo.config import Config; c = Config(); print('Zuanke8 enabled:', c.zuanke8_enabled)"

# Cookie状态检查
python -m linuxdo.cli cookie validate --site zuanke8

# 网络连接检查
curl -I https://www.zuanke8.com/
```

### 常见错误

| 错误信息 | 可能原因 | 解决方案 |
|----------|----------|----------|
| `Zuanke8 not enabled` | 未启用功能 | 设置 `ZUANKE8_ENABLED=true` |
| `Cookie expired` | Cookie过期 | 重新导入Cookie |
| `Connection timeout` | 网络问题 | 检查网络连接或配置代理 |
| `No new posts found` | 采集配置问题 | 检查板块URL和去重逻辑 |

## 最佳实践

### 安全建议
- 定期更新Cookie（建议每周）
- 使用强密码保护赚客吧账号
- 不要分享Cookie文件
- 定期检查登录记录

### 性能优化
- 合理设置请求延迟（2-5秒）
- 控制每次采集数量（20-50个）
- 定期清理旧数据
- 监控系统资源使用

### 运维建议
- 设置定时任务自动运行
- 配置监控告警
- 定期备份数据库
- 记录配置变更

## 版本更新

### 当前版本特性
- ✅ 多板块监控支持
- ✅ AI智能分析
- ✅ 企业微信推送
- ✅ 自动去重机制
- ✅ 错误重试机制

### 计划功能
- 🔄 多账号支持
- 🔄 实时监控模式
- 🔄 Web管理界面
- 🔄 更多推送渠道

## 技术支持

### 自助服务
1. 查阅相关文档
2. 搜索常见问题
3. 运行诊断命令
4. 查看系统日志

### 联系支持
- **GitHub Issues**: 报告Bug和功能请求
- **技术论坛**: 社区讨论和经验分享
- **邮件支持**: 紧急问题和商业支持

### 报告问题时请提供
- 系统环境信息
- 配置文件（隐藏敏感信息）
- 完整错误日志
- 详细重现步骤

## 相关资源

### 项目文档
- [主要README](README.md)
- [多站点配置指南](MULTI_SITE_GUIDE.md)
- [AI回复功能指南](AI_REPLY_GUIDE.md)

### 外部资源
- [赚客吧官网](https://www.zuanke8.com/)
- [企业微信开发文档](https://developer.work.weixin.qq.com/)
- [Google AI API文档](https://ai.google.dev/)

---

**注意**: 本文档会随着功能更新而持续维护，建议定期查看最新版本。

最后更新时间: 2024年1月