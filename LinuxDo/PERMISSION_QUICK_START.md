# 用户权限管理快速入门

## 🚀 快速开始

### 1. 配置用户站点权限 (管理员)

#### 通过Web管理界面
```bash
# 1. 启动Web服务
python -m linuxdo.cli run

# 2. 打开浏览器访问管理后台
http://localhost:8080/admin

# 3. 使用管理员账号登录
用户名: admin
密码: admin123

# 4. 配置用户权限
- 点击用户列表中的"编辑"按钮
- 滚动到"站点权限"区域
- 勾选该用户可以访问的站点
- 点击"保存"
```

#### 通过命令行工具
```bash
# 查看所有用户及其权限
python admin_cli.py
# 选择: 1. 查看用户列表
```

### 2. 验证权限配置

#### 方法1: 运行测试脚本
```bash
python test_permission_filtering.py
```

测试脚本会验证:
- ✅ 权限管理器基本功能
- ✅ 权限过滤逻辑
- ✅ 数据库查询过滤
- ✅ API端点权限检查
- ✅ 用户列表权限显示

#### 方法2: 手动测试
```bash
# 1. 创建一个测试用户
# 在管理后台创建用户,只授予部分站点权限

# 2. 使用测试用户登录
# 访问 http://localhost:8080/login

# 3. 验证功能
# - 站点选择器只显示有权限的站点
# - 消息列表只显示有权限站点的内容
# - 尝试访问无权限站点会返回403错误
```

## 📖 使用场景

### 场景1: 部门隔离
```
场景: 公司有多个部门,每个部门只需要监控特定的论坛站点

配置步骤:
1. 为技术部门创建用户,授予 linuxdo 权限
2. 为运营部门创建用户,授予 zuanke8 权限
3. 各部门用户登录后只能看到各自权限范围内的数据
```

### 场景2: 外部合作方
```
场景: 有外部合作方需要访问系统,但只能看到特定站点的数据

配置步骤:
1. 创建外部用户账号 (role: user)
2. 只授予必要的站点访问权限
3. 外部用户登录后自动受限于配置的权限
```

### 场景3: 测试环境
```
场景: 测试人员需要模拟不同权限的用户进行测试

配置步骤:
1. 创建多个测试账号
2. 为每个账号配置不同的站点权限组合
3. 用于测试各种权限场景
```

## 🎯 权限配置最佳实践

### 1. 最小权限原则
```
✅ 推荐: 只授予用户完成工作所需的最小权限
❌ 避免: 默认给所有用户全部站点权限
```

### 2. 定期审查
```
建议每季度审查一次用户权限配置:
- 检查是否有不活跃用户
- 验证权限配置是否仍然合理
- 更新权限以反映最新的业务需求
```

### 3. 权限文档化
```
建议记录每个用户的权限配置原因:
- 用户名: test_user
- 授予权限: linuxdo, zuanke8
- 原因: 负责监控技术论坛和赚客社区
- 配置日期: 2025-01-15
- 审查日期: 2025-04-15
```

## 🔍 常见问题

### Q1: 如何给用户授予所有站点权限?
**A:** 编辑用户时,不要勾选任何站点复选框。空选择 = 全部权限。

### Q2: 管理员账号需要配置权限吗?
**A:** 不需要。管理员账号 (role=admin) 默认拥有所有权限,不受站点权限配置限制。

### Q3: 权限配置后何时生效?
**A:** 立即生效。用户刷新页面或重新请求API后,新权限即刻应用。

### Q4: 如何查看某个用户的当前权限?
**A:** 在管理后台的用户列表中,每个用户的"站点权限"列会显示其权限配置。

### Q5: 用户能看到自己的权限配置吗?
**A:** 目前用户看到的是经过过滤后的结果 (如站点选择器只显示有权限的站点)。未来版本可能会在个人设置页面显示详细权限信息。

## 🛠️ 开发者信息

### 相关代码文件
```
linuxdo/permission_manager.py    - 权限管理核心逻辑
linuxdo/web_api.py                - API权限过滤实现
linuxdo/web_admin_page.py         - 管理界面权限配置UI
linuxdo/user_manager.py           - 用户管理与权限关联
```

### 数据库表
```sql
-- 站点权限配置表
CREATE TABLE user_site_permissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    site_id TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, site_id)
);
```

### API接口
```
GET  /api/sites              - 获取站点列表 (自动过滤)
GET  /api/notifications      - 获取消息列表 (自动过滤)
GET  /api/stats              - 获取统计数据 (自动过滤)
GET  /api/analytics/*        - 获取分析数据 (自动过滤)
PUT  /api/admin/users/:id/sites  - 更新用户站点权限 (管理员)
```

## 📚 更多文档

- [权限过滤功能详细指南](./PERMISSION_FILTERING_GUIDE.md)
- [优化总结](./USER_PERMISSION_OPTIMIZATION_SUMMARY.md)
- [项目主文档](./CLAUDE.md)

## 🐛 故障排查

### 问题: 用户看不到任何站点
```bash
# 1. 检查用户是否被禁用
python admin_cli.py
# 选择: 1. 查看用户列表
# 查看用户的"状态"列

# 2. 检查数据库中的权限配置
sqlite3 监控数据.db
SELECT * FROM user_site_permissions WHERE user_id = <USER_ID>;

# 3. 检查站点配置
SELECT * FROM site_configs WHERE is_active = 1;
```

### 问题: 权限配置不生效
```bash
# 1. 确认用户已重新登录或刷新页面

# 2. 检查浏览器控制台是否有错误

# 3. 查看服务器日志
tail -f logs/linuxdo.log

# 4. 运行测试脚本验证
python test_permission_filtering.py
```

### 问题: API返回403错误
```bash
# 这是正常的权限拒绝响应
# 表示用户尝试访问无权限的站点

# 检查方法:
# 1. 确认用户是否真的有该站点权限
# 2. 检查请求的site参数是否正确
# 3. 查看API日志获取详细错误信息
```

## 💡 提示与技巧

### 技巧1: 快速配置多个用户
```python
# 使用Python脚本批量配置
from linuxdo.permission_manager import PermissionManager

perm_manager = PermissionManager()

# 为用户ID 2-10 授予 linuxdo 权限
for user_id in range(2, 11):
    perm_manager.set_user_sites(user_id, ['linuxdo'])
```

### 技巧2: 备份权限配置
```bash
# 导出权限配置
sqlite3 监控数据.db "SELECT * FROM user_site_permissions;" > permissions_backup.csv

# 恢复权限配置
# (需要手动编写导入脚本)
```

### 技巧3: 监控权限使用情况
```sql
-- 查看各站点的用户权限分布
SELECT
    site_id,
    COUNT(*) as user_count
FROM user_site_permissions
GROUP BY site_id
ORDER BY user_count DESC;

-- 查看未配置权限限制的用户
SELECT u.id, u.username
FROM users u
LEFT JOIN user_site_permissions usp ON u.id = usp.user_id
WHERE u.role = 'user'
AND usp.user_id IS NULL;
```

---

**最后更新**: 2025-01-15
**版本**: v1.0
