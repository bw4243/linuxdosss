# 移动端交互优化

LinuxDo监控系统的移动端交互增强功能。

## 文件说明

### 核心文件

- **mobile-interactions.js** - 移动交互管理器（主文件）
  - 下拉刷新
  - 无限滚动
  - 移动导航
  - 输入优化
  - 触摸优化

### 测试和示例

- **mobile-interactions-test.html** - 功能测试页面
  - 展示所有功能
  - 交互式演示
  - 配置示例

- **mobile-complete-example.html** - 完整集成示例
  - 实际应用场景
  - 搜索功能
  - 数据加载
  - 主题切换

### 样式文件

- **responsive.css** - 响应式样式
  - 移动端布局
  - 触摸优化
  - 安全区域支持

## 快速开始

### 1. 基本集成

```html
<!DOCTYPE html>
<html>
<head>
    <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
    <link rel="stylesheet" href="/static/responsive.css">
</head>
<body>
    <!-- 你的内容 -->
    
    <script src="/static/mobile-interactions.js"></script>
    <script>
        window.loadNotifications = async function(reset = false) {
            // 你的加载逻辑
        };
    </script>
</body>
</html>
```

### 2. 查看示例

- 功能测试: `/static/mobile-interactions-test.html`
- 完整示例: `/static/mobile-complete-example.html`

## 功能特性

### ✅ 下拉刷新
- 在页面顶部下拉触发刷新
- 视觉反馈指示器
- 可配置阈值

### ✅ 无限滚动
- 滚动到底部自动加载
- 加载指示器
- 防止重复加载

### ✅ 移动导航
- 自适应导航方式
- 汉堡菜单（平板）
- 底部导航（手机）

### ✅ 输入优化
- 防止iOS缩放
- 自动滚动到可见区域
- Enter键隐藏键盘

### ✅ 触摸优化
- 44x44px最小触摸区域
- 触摸反馈
- 滑动手势

## API参考

### 全局对象

```javascript
window.mobileInteractions
```

### 主要方法

```javascript
// 刷新
window.mobileInteractions.triggerRefresh()

// 加载更多
window.mobileInteractions.loadMore()

// 设置是否还有更多
window.mobileInteractions.setHasMore(hasMore)

// 打开/关闭菜单
window.mobileInteractions.openMobileMenu()
window.mobileInteractions.closeMobileMenu()
```

### 回调函数

```javascript
// 必须定义此函数
window.loadNotifications = async function(reset = false) {
    // reset = true: 刷新
    // reset = false: 加载更多
}
```

## 配置选项

```javascript
// 下拉刷新
window.mobileInteractions.pullToRefresh.enabled = true
window.mobileInteractions.pullToRefresh.threshold = 80

// 无限滚动
window.mobileInteractions.infiniteScroll.enabled = true
window.mobileInteractions.infiniteScroll.threshold = 500
```

## 浏览器支持

- iOS Safari 12+
- Android Chrome 80+
- Samsung Internet 12+
- Firefox Mobile 85+
- Edge Mobile 90+

## 文档

详细文档请查看:
- `docs/MOBILE_INTERACTIONS_USAGE.md` - 完整使用指南
- `docs/MOBILE_INTERACTIONS_QUICK_START.md` - 快速开始

## 故障排除

### 下拉刷新不工作
- 确保页面在顶部（scrollY = 0）
- 检查是否定义了 `window.loadNotifications`

### 无限滚动不触发
- 检查 `hasMore` 状态
- 确保 `loading` 为 false

### iOS输入框缩放
- 确保输入框字体至少16px
- 检查viewport meta标签

## 性能优化

- 使用防抖处理滚动事件
- 使用被动事件监听器
- CSS硬件加速
- 批量DOM更新

## 最佳实践

1. **总是定义 loadNotifications 函数**
2. **正确设置 hasMore 状态**
3. **提供加载反馈**
4. **处理错误情况**
5. **优化大量数据渲染**

## 示例代码

### 完整示例

```javascript
let currentPage = 1;

window.loadNotifications = async function(reset = false) {
    if (reset) {
        currentPage = 1;
        clearList();
    }
    
    try {
        const response = await fetch(`/api/data?page=${currentPage}`);
        const data = await response.json();
        
        renderData(data.items);
        
        currentPage++;
        window.mobileInteractions.setHasMore(data.has_more);
        
        showToast(reset ? '刷新成功' : '加载成功');
    } catch (error) {
        showToast('加载失败');
    }
};
```

## 更新日志

### v1.0.0 (2025-01-10)
- ✅ 初始版本
- ✅ 下拉刷新
- ✅ 无限滚动
- ✅ 移动导航
- ✅ 输入优化
- ✅ 触摸优化

## 许可证

与LinuxDo监控系统相同

---

LinuxDo监控系统 | 移动端交互优化
