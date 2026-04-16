# 配置管理API文档

## 概述

`MultiSiteManager` 类提供了一套完整的配置管理API，用于程序化地管理站点配置。这些API为Web界面配置管理提供了基础支持。

## API方法

### 1. get_all_site_configs()

获取所有站点的配置（包括未启用的站点）。

**签名**：
```python
def get_all_site_configs(self) -> Dict[str, Any]
```

**返回值**：
```python
{
  "linuxdo": {
    "enabled": False,
    "base_url": "https://linux.do/",
    "ai_keywords": [...],
    "interest_prompt": "...",
    # ... 其他配置
  },
  "zuanke8": {...},
  "xianbao": {...}
}
```

**用途**：
- 显示所有可用站点列表
- 构建站点配置管理界面
- 导出完整配置

**示例**：
```python
from linuxdo.multi_site_manager import MultiSiteManager

manager = MultiSiteManager()
all_configs = manager.get_all_site_configs()

print(f"可用站点: {list(all_configs.keys())}")
for site_name, config in all_configs.items():
    print(f"{site_name}: {'启用' if config.get('enabled') else '禁用'}")
```

---

### 2. get_site_config()

获取指定站点的配置。

**签名**：
```python
def get_site_config(self, site_name: str) -> Optional[Dict[str, Any]]
```

**参数**：
- `site_name`: 站点名称（如 'xianbao', 'linuxdo', 'zuanke8'）

**返回值**：
- 站点配置字典，如果站点不存在则返回 `None`

**用途**：
- 查看单个站点的详细配置
- 编辑站点配置前获取当前值
- 配置验证和检查

**示例**：
```python
config = manager.get_site_config('xianbao')
if config:
    print(f"启用状态: {config.get('enabled')}")
    print(f"基础URL: {config.get('base_url')}")
    print(f"AI提示词: {config.get('interest_prompt')}")
    print(f"最大帖子数: {config.get('max_posts_per_run')}")
else:
    print("站点不存在")
```

---

### 3. update_site_config()

更新指定站点的配置。

**签名**：
```python
def update_site_config(self, site_name: str, config_updates: Dict[str, Any]) -> bool
```

**参数**：
- `site_name`: 站点名称
- `config_updates`: 要更新的配置项字典（只需包含要更新的字段）

**返回值**：
- `True`: 更新成功
- `False`: 更新失败

**行为**：
- 使用深度合并策略（只更新指定的字段，保留其他字段）
- 自动保存到配置文件
- 不会自动重新加载配置（需要手动调用 `reload_configs()`）

**用途**：
- 修改站点配置
- 启用/禁用站点
- 更新AI提示词等配置项

**示例**：
```python
# 只更新AI提示词，不影响其他配置
success = manager.update_site_config('xianbao', {
    'interest_prompt': '新的筛选条件'
})

if success:
    print("配置更新成功")
    # 重新加载配置使其生效
    manager.reload_configs()
else:
    print("配置更新失败")

# 同时更新多个配置项
manager.update_site_config('xianbao', {
    'enabled': True,
    'max_posts_per_run': 20,
    'request_delay_min': 2.0
})
```

---

### 4. save_all_site_configs()

保存所有站点配置到文件。

**签名**：
```python
def save_all_site_configs(self, configs: Dict[str, Any]) -> bool
```

**参数**：
- `configs`: 完整的站点配置字典

**返回值**：
- `True`: 保存成功
- `False`: 保存失败

**行为**：
- 完全覆盖现有配置文件
- 自动创建配置文件目录（如果不存在）
- 使用UTF-8编码和JSON格式化

**用途**：
- 批量更新配置
- 从备份恢复配置
- 配置导入功能

**示例**：
```python
# 获取当前配置
all_configs = manager.get_all_site_configs()

# 批量修改
all_configs['xianbao']['enabled'] = True
all_configs['linuxdo']['enabled'] = False

# 保存
if manager.save_all_site_configs(all_configs):
    print("配置保存成功")
    manager.reload_configs()
```

---

### 5. reload_configs()

重新加载配置（重新初始化所有站点）。

**签名**：
```python
def reload_configs(self) -> bool
```

**返回值**：
- `True`: 重新加载成功
- `False`: 重新加载失败

**行为**：
- 清除当前所有已初始化的站点
- 从配置文件重新加载配置
- 重新初始化启用的站点

**用途**：
- 使配置更新生效（无需重启程序）
- 配置修改后立即应用
- 错误恢复（重新初始化站点）

**示例**：
```python
# 更新配置后重新加载
manager.update_site_config('xianbao', {'enabled': True})
manager.reload_configs()

# 检查站点是否已启用
if 'xianbao' in manager.sites:
    print("线报屋已启用并初始化")
else:
    print("线报屋未启用")
```

---

## 完整示例

### 示例1：启用/禁用站点

```python
from linuxdo.multi_site_manager import MultiSiteManager

def toggle_site(site_name: str, enable: bool):
    """启用或禁用站点."""
    manager = MultiSiteManager()

    # 更新配置
    success = manager.update_site_config(site_name, {
        'enabled': enable
    })

    if success:
        # 重新加载配置
        manager.reload_configs()

        # 验证
        if enable:
            if site_name in manager.sites:
                print(f"✓ {site_name} 已启用")
                return True
            else:
                print(f"✗ {site_name} 启用失败")
                return False
        else:
            if site_name not in manager.sites:
                print(f"✓ {site_name} 已禁用")
                return True
            else:
                print(f"✗ {site_name} 禁用失败")
                return False
    else:
        print(f"✗ 配置更新失败")
        return False

# 使用示例
toggle_site('xianbao', True)  # 启用线报屋
toggle_site('linuxdo', False)  # 禁用linuxdo
```

### 示例2：更新AI筛选条件

```python
def update_interest_prompt(site_name: str, new_prompt: str):
    """更新站点的AI筛选提示词."""
    manager = MultiSiteManager()

    # 获取当前配置
    current_config = manager.get_site_config(site_name)
    if not current_config:
        print(f"站点 {site_name} 不存在")
        return False

    print(f"当前提示词: {current_config.get('interest_prompt', '未设置')}")

    # 更新提示词
    success = manager.update_site_config(site_name, {
        'interest_prompt': new_prompt
    })

    if success:
        print(f"✓ 提示词已更新为: {new_prompt}")

        # 重新加载配置
        manager.reload_configs()

        # 验证更新
        new_config = manager.get_site_config(site_name)
        if new_config.get('interest_prompt') == new_prompt:
            print("✓ 配置验证成功")
            return True
        else:
            print("✗ 配置验证失败")
            return False
    else:
        print("✗ 配置更新失败")
        return False

# 使用示例
update_interest_prompt('xianbao', '只关注江苏地区优惠，金额不少于10元')
```

### 示例3：批量配置管理

```python
def batch_update_sites(updates: Dict[str, Dict[str, Any]]):
    """批量更新多个站点的配置."""
    manager = MultiSiteManager()

    # 获取所有配置
    all_configs = manager.get_all_site_configs()

    # 应用更新
    for site_name, config_updates in updates.items():
        if site_name in all_configs:
            all_configs[site_name].update(config_updates)
            print(f"✓ {site_name}: 配置已更新")
        else:
            print(f"✗ {site_name}: 站点不存在")

    # 保存所有配置
    if manager.save_all_site_configs(all_configs):
        print("✓ 配置文件已保存")

        # 重新加载
        manager.reload_configs()
        print("✓ 配置已重新加载")

        # 显示启用的站点
        print(f"\n当前启用的站点: {list(manager.sites.keys())}")
        return True
    else:
        print("✗ 保存配置失败")
        return False

# 使用示例
batch_update_sites({
    'xianbao': {
        'enabled': True,
        'max_posts_per_run': 20
    },
    'linuxdo': {
        'enabled': False
    },
    'zuanke8': {
        'enabled': True,
        'max_posts_per_run': 30
    }
})
```

### 示例4：配置备份与恢复

```python
import json
import shutil
from datetime import datetime

def backup_config():
    """备份当前配置."""
    config_file = './data/sites_config.json'
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_file = f'./data/sites_config.{timestamp}.bak'

    shutil.copy(config_file, backup_file)
    print(f"✓ 配置已备份到: {backup_file}")
    return backup_file

def restore_config(backup_file: str):
    """从备份恢复配置."""
    config_file = './data/sites_config.json'

    if not os.path.exists(backup_file):
        print(f"✗ 备份文件不存在: {backup_file}")
        return False

    try:
        # 恢复备份
        shutil.copy(backup_file, config_file)
        print(f"✓ 配置已从 {backup_file} 恢复")

        # 重新加载
        manager = MultiSiteManager()
        manager.reload_configs()
        print("✓ 配置已重新加载")

        return True
    except Exception as e:
        print(f"✗ 恢复失败: {e}")
        return False

# 使用示例
backup_file = backup_config()
# ... 进行配置修改 ...
# 如果出错，恢复备份
restore_config(backup_file)
```

---

## Web API集成示例

基于配置管理API，可以轻松构建RESTful Web API：

```python
from flask import Flask, request, jsonify
from linuxdo.multi_site_manager import MultiSiteManager

app = Flask(__name__)

@app.route('/api/sites/configs', methods=['GET'])
def get_all_configs():
    """获取所有站点配置."""
    manager = MultiSiteManager()
    configs = manager.get_all_site_configs()
    return jsonify(configs)

@app.route('/api/sites/<site_name>/config', methods=['GET'])
def get_site_config(site_name):
    """获取单个站点配置."""
    manager = MultiSiteManager()
    config = manager.get_site_config(site_name)

    if config:
        return jsonify(config)
    else:
        return jsonify({'error': 'Site not found'}), 404

@app.route('/api/sites/<site_name>/config', methods=['PUT'])
def update_site_config(site_name):
    """更新站点配置."""
    manager = MultiSiteManager()
    config_updates = request.json

    success = manager.update_site_config(site_name, config_updates)

    if success:
        manager.reload_configs()
        return jsonify({'success': True, 'message': 'Configuration updated'})
    else:
        return jsonify({'success': False, 'error': 'Failed to update configuration'}), 500

@app.route('/api/sites/configs', methods=['POST'])
def save_all_configs():
    """保存所有站点配置."""
    manager = MultiSiteManager()
    configs = request.json

    success = manager.save_all_site_configs(configs)

    if success:
        manager.reload_configs()
        return jsonify({'success': True, 'message': 'Configuration saved'})
    else:
        return jsonify({'success': False, 'error': 'Failed to save configuration'}), 500

@app.route('/api/sites/reload', methods=['POST'])
def reload_configs():
    """重新加载配置."""
    manager = MultiSiteManager()
    success = manager.reload_configs()

    if success:
        return jsonify({
            'success': True,
            'message': 'Configuration reloaded',
            'enabled_sites': list(manager.sites.keys())
        })
    else:
        return jsonify({'success': False, 'error': 'Failed to reload configuration'}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080)
```

---

## 注意事项

### 1. 线程安全

当前实现不是线程安全的。如果在多线程环境中使用，需要添加锁机制：

```python
import threading

class MultiSiteManager:
    def __init__(self):
        self._lock = threading.Lock()
        # ... 其他初始化代码

    def update_site_config(self, site_name: str, config_updates: Dict[str, Any]) -> bool:
        with self._lock:
            # ... 更新逻辑
```

### 2. 配置验证

建议在更新配置前添加验证逻辑：

```python
def validate_config(config: Dict[str, Any]) -> Tuple[bool, str]:
    """验证配置的有效性."""
    if 'enabled' not in config:
        return False, "Missing required field: enabled"

    if 'base_url' in config:
        if not config['base_url'].startswith('http'):
            return False, "Invalid base_url format"

    return True, "Valid"
```

### 3. 错误处理

所有API方法都有基本的错误处理，但建议在调用时添加try-except：

```python
try:
    success = manager.update_site_config('xianbao', {...})
except Exception as e:
    print(f"Error updating config: {e}")
    # 错误恢复逻辑
```

### 4. 配置持久化

所有配置更新都会立即保存到文件，但不会自动重新加载。记得在更新后调用 `reload_configs()`：

```python
# 正确的使用方式
manager.update_site_config('xianbao', {'enabled': True})
manager.reload_configs()  # 重要！使配置生效

# 错误的使用方式
manager.update_site_config('xianbao', {'enabled': True})
# 忘记调用 reload_configs()，配置不会生效
```

---

## 相关文档

- [配置重构总结](./CONFIG_REFACTORING_SUMMARY.md)
- [多站点快速开始指南](./QUICK_START_MULTISITE.md)
- [线报屋配置指南](./XIANBAO_CONFIG_GUIDE.md)
