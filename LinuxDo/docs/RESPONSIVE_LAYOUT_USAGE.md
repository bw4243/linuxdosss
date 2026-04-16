# 响应式布局使用指南

## 概述

LinuxDo 监控系统现已支持完整的响应式布局，可在桌面、平板和移动设备上提供优化的用户体验。本文档介绍响应式布局的功能、使用方法和最佳实践。

## 功能特性

### 1. 自适应布局

- **桌面端** (>1024px): 完整的多列布局，充分利用屏幕空间
- **平板端** (768px-1024px): 优化的两列布局
- **移动端** (<768px): 单列布局，优化触摸操作
- **小屏手机** (<480px): 进一步压缩的紧凑布局

### 2. 触摸优化

- 所有交互元素最小尺寸为 44x44px (符合 WCAG 2.1 AAA 标准)
- 增大的触摸区域，减少误触
- 优化的按钮间距
- 移除悬停效果，添加激活状态

### 3. 移动端优化

- 响应式导航菜单（汉堡菜单）
- 优化的表单输入（防止 iOS 自动缩放）
- 卡片式表格布局
- 全宽按钮和表单元素
- 优化的模态框和对话框

### 4. 性能优化

- 硬件加速的滚动
- 优化的图片加载
- 减少的动画效果（支持 prefers-reduced-motion）
- 高效的媒体查询

## 文件结构

```
linuxdo/static/
├── theme.css           # 主题系统（亮色/暗色模式）
├── responsive.css      # 响应式布局样式
├── theme.js           # 主题切换逻辑
└── responsive-test.html # 响应式布局测试页面
```

## 使用方法

### 1. 在 HTML 中引入

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="color-scheme" content="light dark">
    
    <!-- 引入样式文件 -->
    <link rel="stylesheet" href="/static/theme.css">
    <link rel="stylesheet" href="/static/responsive.css">
</head>
<body>
    <!-- 页面内容 -->
</body>
</html>
```

### 2. 使用 Python 注入（推荐）

```python
from linuxdo.theme_helper import inject_theme_system

# 自动注入主题系统和响应式样式
html_content = """
<!DOCTYPE html>
<html>
<head>
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>My Page</title>
</head>
<body>
    <h1>Hello World</h1>
</body>
</html>
"""

# 注入主题和响应式样式
enhanced_html = inject_theme_system(html_content)
```

## 响应式断点

系统使用以下断点：

| 断点 | 屏幕宽度 | 设备类型 | 布局特点 |
|------|---------|---------|---------|
| Desktop | >1024px | 桌面电脑 | 多列布局，完整功能 |
| Tablet | 768px-1024px | 平板 | 两列布局，优化间距 |
| Mobile | 480px-768px | 手机 | 单列布局，大触摸目标 |
| Small Mobile | <480px | 小屏手机 | 紧凑布局，最小间距 |

## 响应式组件

### 1. 导航菜单

```html
<header>
    <div class="header-content">
        <h1 class="header-title">LinuxDo 监控</h1>
        
        <!-- 移动端菜单按钮 -->
        <button class="mobile-menu-toggle" onclick="toggleMenu()">
            ☰
        </button>
        
        <!-- 导航菜单 -->
        <nav>
            <ul class="nav-menu" id="navMenu">
                <li><a href="#" class="nav-item">首页</a></li>
                <li><a href="#" class="nav-item">消息</a></li>
                <li><a href="#" class="nav-item">设置</a></li>
            </ul>
        </nav>
    </div>
</header>
```

### 2. 卡片布局

```html
<div class="notification-card">
    <div class="notification-header">
        <h3 class="notification-title">消息标题</h3>
        <div class="notification-meta">
            <span class="badge site-badge">Linux.do</span>
            <span>2小时前</span>
        </div>
    </div>
    <p>消息内容...</p>
    <div class="notification-actions">
        <button class="btn btn-primary">查看详情</button>
        <button class="btn btn-secondary">标记已读</button>
    </div>
</div>
```

### 3. 统计网格

```html
<div class="stats-grid">
    <div class="stat-card">
        <div class="stat-value">128</div>
        <div class="stat-label">未读消息</div>
    </div>
    <div class="stat-card">
        <div class="stat-value">1,234</div>
        <div class="stat-label">总消息数</div>
    </div>
</div>
```

### 4. 响应式表格

```html
<!-- 桌面端：标准表格 -->
<!-- 移动端：卡片式布局 -->
<div class="table-responsive">
    <table class="table-mobile-cards">
        <thead>
            <tr>
                <th>用户名</th>
                <th>角色</th>
                <th>状态</th>
            </tr>
        </thead>
        <tbody>
            <tr>
                <td data-label="用户名">admin</td>
                <td data-label="角色">管理员</td>
                <td data-label="状态">活跃</td>
            </tr>
        </tbody>
    </table>
</div>
```

### 5. 表单

```html
<form>
    <div class="form-group">
        <label class="form-label" for="search">搜索</label>
        <input type="search" id="search" placeholder="输入关键词...">
    </div>
    
    <div class="form-row">
        <div class="form-col">
            <label class="form-label">开始日期</label>
            <input type="date">
        </div>
        <div class="form-col">
            <label class="form-label">结束日期</label>
            <input type="date">
        </div>
    </div>
    
    <div class="button-group">
        <button class="btn btn-primary">搜索</button>
        <button class="btn btn-secondary">重置</button>
    </div>
</form>
```

## CSS 工具类

### 显示/隐藏

```html
<!-- 仅在移动端隐藏 -->
<div class="hide-mobile">桌面端内容</div>

<!-- 仅在移动端显示 -->
<div class="show-mobile">移动端内容</div>
```

### 间距调整

```html
<!-- 移动端移除上边距 -->
<div class="mobile-mt-0">内容</div>

<!-- 移动端移除下边距 -->
<div class="mobile-mb-0">内容</div>

<!-- 移动端小内边距 -->
<div class="mobile-p-sm">内容</div>
```

### 文本对齐

```html
<!-- 移动端居中对齐 -->
<div class="mobile-text-center">文本内容</div>
```

## 触摸目标尺寸

所有交互元素都符合 WCAG 2.1 AAA 标准的最小触摸目标尺寸：

```css
/* 标准按钮 - 最小 44x44px */
button, .btn {
    min-height: 44px;
    min-width: 44px;
    padding: 12px 16px;
}

/* 小按钮 - 最小 40x40px */
.btn-sm {
    min-height: 40px;
    min-width: 40px;
}

/* 图标按钮 - 正方形 44x44px */
.icon-btn {
    min-height: 44px;
    min-width: 44px;
}
```

## 最佳实践

### 1. 视口设置

始终在 `<head>` 中包含正确的视口元标签：

```html
<meta name="viewport" content="width=device-width, initial-scale=1.0">
```

### 2. 防止 iOS 自动缩放

输入框字体大小至少 16px，防止 iOS 自动缩放：

```css
input, select, textarea {
    font-size: 16px; /* 至少 16px */
}
```

### 3. 触摸友好的间距

在移动端增加元素间距，防止误触：

```css
.notification-actions {
    gap: 8px; /* 至少 8px 间距 */
}
```

### 4. 优化滚动性能

使用硬件加速的滚动：

```css
.scrollable-container {
    overflow-y: auto;
    -webkit-overflow-scrolling: touch;
}
```

### 5. 减少动画

支持用户的动画偏好设置：

```css
@media (prefers-reduced-motion: reduce) {
    * {
        animation-duration: 0.01ms !important;
        transition-duration: 0.01ms !important;
    }
}
```

## 测试

### 1. 浏览器测试

在以下浏览器中测试：
- Chrome/Edge (桌面和移动)
- Firefox (桌面和移动)
- Safari (桌面和 iOS)

### 2. 设备测试

测试常见设备尺寸：
- iPhone SE (375px)
- iPhone 12/13 (390px)
- iPhone 12/13 Pro Max (428px)
- iPad (768px)
- iPad Pro (1024px)
- 桌面 (1920px)

### 3. 使用测试页面

访问测试页面查看响应式效果：

```bash
# 启动 Web 服务器
python -m linuxdo.cli web

# 访问测试页面
http://localhost:8080/static/responsive-test.html
```

### 4. 浏览器开发工具

使用 Chrome DevTools 的设备模拟器：
1. 按 F12 打开开发工具
2. 点击设备工具栏图标（Ctrl+Shift+M）
3. 选择不同的设备预设
4. 测试触摸交互和滚动

## 常见问题

### Q: 为什么输入框在 iOS 上会自动缩放？

A: 确保输入框字体大小至少为 16px：

```css
input {
    font-size: 16px; /* 防止 iOS 自动缩放 */
}
```

### Q: 如何在移动端隐藏某些元素？

A: 使用 `.hide-mobile` 类：

```html
<div class="hide-mobile">仅在桌面端显示</div>
```

### Q: 按钮在移动端太小，难以点击？

A: 确保按钮符合最小触摸目标尺寸（44x44px）：

```css
button {
    min-height: 44px;
    min-width: 44px;
}
```

### Q: 表格在移动端显示不完整？

A: 使用 `.table-responsive` 包装器或 `.table-mobile-cards` 类：

```html
<div class="table-responsive">
    <table class="table-mobile-cards">
        <!-- 表格内容 -->
    </table>
</div>
```

### Q: 如何测试不同屏幕尺寸？

A: 使用浏览器开发工具的响应式设计模式，或访问 `/static/responsive-test.html` 测试页面。

## 性能优化

### 1. 图片优化

```html
<!-- 使用 srcset 提供不同尺寸的图片 -->
<img src="image.jpg" 
     srcset="image-small.jpg 480w,
             image-medium.jpg 768w,
             image-large.jpg 1200w"
     sizes="(max-width: 768px) 100vw, 50vw"
     alt="描述">
```

### 2. 懒加载

```html
<!-- 延迟加载图片 -->
<img src="image.jpg" loading="lazy" alt="描述">
```

### 3. 减少重绘

避免在滚动时触发重绘：

```css
.fixed-header {
    will-change: transform;
    transform: translateZ(0);
}
```

## 无障碍支持

响应式布局包含以下无障碍功能：

1. **键盘导航**: 所有交互元素可通过键盘访问
2. **焦点可见**: 清晰的焦点指示器
3. **触摸目标**: 符合 WCAG 2.1 AAA 标准
4. **减少动画**: 支持 `prefers-reduced-motion`
5. **高对比度**: 支持 `prefers-contrast: high`

## 更新日志

### v1.0.0 (2024-01-10)
- ✅ 初始响应式布局实现
- ✅ 支持桌面、平板、移动端
- ✅ 触摸优化（44x44px 最小目标）
- ✅ 响应式导航菜单
- ✅ 卡片式表格布局
- ✅ 优化的表单和按钮
- ✅ 无障碍支持
- ✅ 性能优化

## 相关文档

- [主题系统使用指南](THEME_SYSTEM_USAGE.md)
- [主题切换使用指南](THEME_TOGGLE_USAGE.md)
- [前端开发指南](FRONTEND_USAGE.md)

## 技术支持

如有问题或建议，请：
1. 查看本文档的常见问题部分
2. 访问测试页面进行调试
3. 提交 Issue 或 Pull Request
