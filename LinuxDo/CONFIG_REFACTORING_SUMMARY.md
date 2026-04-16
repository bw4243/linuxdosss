# 配置重构总结

## 概述

按照用户要求，将所有站点相关配置（包括AI prompt等）从 `.env` 文件中剥离，集中存储到 `data/sites_config.json` 配置文件中，并为后续设计Web页面配置管理做好准备。

## 主要变更

### 1. 配置架构调整

**之前的设计**：
- 环境变量 > JSON配置文件 > 代码默认值
- 每个站点需要设置多个环境变量（如 `XIANBAO_ENABLED`, `XIANBAO_INTEREST_PROMPT` 等）
- 配置分散在 `.env` 和 JSON 文件中

**新的设计**：
- JSON配置文件 > 代码默认值（环境变量不再用于站点特定配置）
- 所有站点配置集中在 `data/sites_config.json` 中
- `.env` 只保留全局配置（如 `GOOGLE_API_KEY`, `WECHAT_WEBHOOK`, `MULTI_SITE_ENABLED` 等）

### 2. 代码变更

#### `linuxdo/multi_site_manager.py`

**新增方法**：

```python
def _get_default_site_configs(self) -> Dict[str, Any]:
    """获取默认站点配置（内置默认值，不依赖环境变量）."""
    # 返回所有站点的默认配置字典
```

**重构方法**：

```python
def _load_site_configs(self):
    """从配置文件加载站点配置（优先级：配置文件 > 默认值）."""
    # 不再从环境变量读取站点特定配置
    # 只从 JSON 文件和默认值加载
```

**新增配置管理API**（为Web界面准备）：

```python
def get_all_site_configs(self) -> Dict[str, Any]:
    """获取所有站点的配置（包括未启用的）."""

def get_site_config(self, site_name: str) -> Optional[Dict[str, Any]]:
    """获取指定站点的配置."""

def update_site_config(self, site_name: str, config_updates: Dict[str, Any]) -> bool:
    """更新指定站点的配置."""

def save_all_site_configs(self, configs: Dict[str, Any]) -> bool:
    """保存所有站点配置."""

def reload_configs(self) -> bool:
    """重新加载配置（重新初始化站点）."""
```

### 3. 配置文件结构

#### `data/sites_config.json`

```json
{
  "linuxdo": {
    "enabled": false
  },
  "zuanke8": {
    "enabled": false
  },
  "xianbao": {
    "enabled": true,
    "interest_prompt": "如果有区域限制的优惠，地区必须是江苏，优惠、立减金额不少于5元",
    "max_posts_per_run": 30
  }
}
```

**支持的配置项**（每个站点）：
- `enabled`: 是否启用（必需）
- `base_url`: 基础URL
- `ai_keywords`: AI关键词列表
- `interest_prompt`: AI筛选提示词
- `ai_reply_enabled`: 是否启用AI自动回复
- `max_posts_per_run`: 每次处理的最大帖子数
- `request_delay_min`: 最小请求延迟（秒）
- `request_delay_max`: 最大请求延迟（秒）
- 站点特定配置项（如 `target_url`, `target_forums`, `cookie_file` 等）

#### `.env` 文件简化

**移除**：
- ~~`XIANBAO_ENABLED`~~
- ~~`XIANBAO_INTEREST_PROMPT`~~
- ~~`XIANBAO_MAX_POSTS_PER_RUN`~~
- ~~`ZUANKE8_ENABLED`~~
- ~~其他站点特定配置~~

**保留**：
```bash
# 全局配置
GOOGLE_API_KEY=your_google_api_key_here
WECHAT_WEBHOOK=your_webhook_url_here
MULTI_SITE_ENABLED=true
SITES_CONFIG_FILE=./data/sites_config.json

# 通用设置
ENABLE_SUMMARY_NOTIFICATION=true
WEB_UI_PORT=8080
DB_PATH=./data/posts.db
AI_MODEL_NAME=gemini-1.5-flash
RELEVANCE_THRESHOLD=0.7
```

### 4. 测试更新

修改了 `test_multisite_config.py`：
- 移除了环境变量覆盖测试（`test_env_override`）
- 新增了配置管理API测试（`test_config_management_api`）

测试结果：**5/5 通过** ✓

## 使用方式

### 方式1：修改配置文件

直接编辑 `data/sites_config.json`：

```bash
# 启用线报屋
{
  "xianbao": {
    "enabled": true,
    "interest_prompt": "你的筛选条件"
  }
}
```

然后运行：
```bash
python -m linuxdo.cli run
```

### 方式2：通过配置管理API（程序化）

```python
from linuxdo.multi_site_manager import MultiSiteManager

manager = MultiSiteManager()

# 更新配置
manager.update_site_config('xianbao', {
    'enabled': True,
    'interest_prompt': '新的筛选条件',
    'max_posts_per_run': 20
})

# 重新加载配置
manager.reload_configs()

# 运行监控
manager.run_all_sites()
```

### 方式3：未来的Web界面（待开发）

配置管理API已经准备就绪，可以直接用于构建Web界面：

**后端API端点**（待实现）：
- `GET /api/sites/configs` - 获取所有站点配置
- `GET /api/sites/{site_name}/config` - 获取单个站点配置
- `PUT /api/sites/{site_name}/config` - 更新站点配置
- `POST /api/sites/reload` - 重新加载配置

**前端功能**（待实现）：
- 站点列表展示（启用/禁用状态）
- 站点配置编辑表单
- AI筛选提示词编辑器
- 配置验证和保存
- 实时配置重载

## 优势

### 1. 配置集中管理
- 所有站点配置集中在一个JSON文件中
- 易于维护和版本控制
- 清晰的配置结构

### 2. 简化环境变量
- `.env` 文件只需要少量全局配置
- 减少配置冗余和错误
- 更容易理解和设置

### 3. 支持动态配置
- 无需重启即可修改配置（通过 `reload_configs()`）
- 适合Web界面集成
- 支持程序化配置管理

### 4. 更好的扩展性
- 新增站点只需在JSON中添加配置
- 不需要修改代码或环境变量
- 支持多环境配置（dev/staging/prod）

### 5. 类型安全
- 配置有明确的默认值
- 代码中有完整的配置结构定义
- 易于添加配置验证

## 后续工作建议

### 1. Web配置管理界面（高优先级）

基于已有的配置管理API，开发Web界面：

**功能清单**：
- [ ] 站点配置列表页面
- [ ] 站点配置编辑表单
- [ ] AI提示词编辑器（支持多行文本）
- [ ] 配置验证（必填字段、格式检查）
- [ ] 配置预览和保存
- [ ] 实时配置重载按钮
- [ ] 配置历史记录（可选）
- [ ] 配置导入/导出（可选）

**技术栈建议**：
- 后端：已有的Flask应用（`linuxdo/web_admin_page.py`）
- 前端：原生JavaScript或轻量级框架（Vue.js/React）
- API：RESTful API基于已有的配置管理方法

### 2. 配置验证（中优先级）

添加配置验证逻辑：

```python
def validate_site_config(self, site_name: str, config: Dict[str, Any]) -> Tuple[bool, str]:
    """验证站点配置的有效性."""
    # 必填字段检查
    if 'enabled' not in config:
        return False, "Missing required field: enabled"

    # URL格式验证
    if 'base_url' in config:
        if not config['base_url'].startswith('http'):
            return False, "Invalid base_url format"

    # 数值范围验证
    if 'max_posts_per_run' in config:
        if not 1 <= config['max_posts_per_run'] <= 100:
            return False, "max_posts_per_run must be between 1 and 100"

    return True, "Valid"
```

### 3. 配置热更新通知（低优先级）

当配置更新时，通知用户或发送日志：

```python
def update_site_config(self, site_name: str, config_updates: Dict[str, Any]) -> bool:
    """更新指定站点的配置."""
    # ... 现有代码 ...

    # 发送通知
    if success:
        send_notification(f"Configuration updated for {site_name}")
        log_config_change(site_name, config_updates)

    return success
```

### 4. 配置备份与恢复（低优先级）

自动备份配置文件：

```python
def backup_config(self):
    """备份当前配置文件."""
    import shutil
    from datetime import datetime

    config_file = os.getenv('SITES_CONFIG_FILE', './data/sites_config.json')
    backup_file = f"{config_file}.{datetime.now().strftime('%Y%m%d_%H%M%S')}.bak"

    shutil.copy(config_file, backup_file)
    print(f"Configuration backed up to {backup_file}")
```

## 测试验证

所有测试已通过：

```
✓ 通过: 配置文件加载
✓ 通过: 配置优先级
✓ 通过: 多站点运行
✓ 通过: 站点状态查询
✓ 通过: 配置管理API

总计: 5/5 个测试通过
```

## 文档更新

已更新以下文档：
- `QUICK_START_MULTISITE.md` - 多站点快速开始指南
- `.env.multisite.example` - 环境变量示例（已简化）
- `data/sites_config.example.json` - 配置文件示例

## 总结

本次重构成功实现了配置分离的目标：
1. ✅ 站点配置从 `.env` 完全迁移到 `data/sites_config.json`
2. ✅ 环境变量大幅简化，只保留全局配置
3. ✅ 添加了完整的配置管理API
4. ✅ 为Web界面配置管理做好了准备
5. ✅ 所有测试通过，功能正常

**下一步**：根据用户需求，可以开始开发Web配置管理界面。
