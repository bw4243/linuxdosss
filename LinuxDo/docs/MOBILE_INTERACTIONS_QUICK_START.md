# 移动端交互优化快速开始

## 5分钟快速集成

### 1. 引入文件

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
    <link rel="stylesheet" href="/static/responsive.css">
</head>
<body>
    <!-- 你的内容 -->
    
    <script src="/static/mobile-interactions.js"></script>
</body>
</html>
```

### 2. 定义刷新函数

```javascript
// 刷新和加载更多的回调
window.loadNotifications = async function(reset = false) {
    if (reset) {
        // 重置状态，清空列表
        currentPage = 1;
        clearList();
    }
    
    // 加载数据
    const data = await fetchData(currentPage);
    
    // 渲染数据
    renderData(data.items);
    
    // 更新状态
    currentPage++;
    window.mobileInteractions.setHasMore(data.has_more);
};
```

### 3. 完成！

所有功能自动启用：
- ✅ 下拉刷新
- ✅ 无限滚动
- ✅ 移动导航
- ✅ 输入优化
- ✅ 触摸优化

## 功能概览

### 下拉刷新

在页面顶部向下拉动即可刷新。

```javascript
// 手动触发刷新
window.mobileInteractions.triggerRefresh();
```

### 无限滚动

滚动到底部自动加载更多。

```javascript
// 设置是否还有更多内容
window.mobileInteractions.setHasMore(false);
```

### 移动导航

自动根据屏幕尺寸选择：
- 平板：汉堡菜单
- 手机：底部导航

```javascript
// 打开/关闭菜单
window.mobileInteractions.openMobileMenu();
window.mobileInteractions.closeMobileMenu();
```

### 输入优化

自动优化：
- 防止iOS缩放
- 自动滚动到可见区域
- Enter键隐藏键盘

### 触摸优化

自动优化：
- 44x44px最小触摸区域
- 触摸反馈
- 滑动手势

## 配置选项

```javascript
// 访问配置
const mi = window.mobileInteractions;

// 下拉刷新
mi.pullToRefresh.enabled = true;
mi.pullToRefresh.threshold = 80;

// 无限滚动
mi.infiniteScroll.enabled = true;
mi.infiniteScroll.threshold = 500;
```

## 测试

访问测试页面：
```
http://localhost:8080/static/mobile-interactions-test.html
```

## 完整示例

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
    <title>我的应用</title>
    <link rel="stylesheet" href="/static/theme.css">
    <link rel="stylesheet" href="/static/responsive.css">
</head>
<body>
    <header class="header">
        <div class="header-title">我的应用</div>
    </header>
    
    <div class="container">
        <div id="content"></div>
    </div>
    
    <script src="/static/mobile-interactions.js"></script>
    <script>
        let currentPage = 1;
        
        window.loadNotifications = async function(reset = false) {
            if (reset) {
                currentPage = 1;
                document.getElementById('content').innerHTML = '';
            }
            
            const response = await fetch(`/api/data?page=${currentPage}`);
            const data = await response.json();
            
            renderData(data.items);
            
            currentPage++;
            window.mobileInteractions.setHasMore(data.has_more);
        };
        
        function renderData(items) {
            const container = document.getElementById('content');
            items.forEach(item => {
                const div = document.createElement('div');
                div.className = 'item';
                div.textContent = item.title;
                container.appendChild(div);
            });
        }
        
        loadNotifications(true);
    </script>
</body>
</html>
```

## 常见问题

### Q: 下拉刷新不工作？
A: 确保页面在顶部（scrollY = 0）且定义了 `window.loadNotifications` 函数。

### Q: 无限滚动不触发？
A: 检查 `hasMore` 状态和 `loading` 状态。

### Q: iOS输入框缩放？
A: 确保输入框字体至少16px。

## 更多信息

详细文档：`docs/MOBILE_INTERACTIONS_USAGE.md`

---

快速开始指南 | LinuxDo监控系统
