# Theme System Usage Guide

## Overview

The LinuxDo Monitoring System now includes a comprehensive theme system that supports light mode, dark mode, and automatic theme switching based on system preferences.

## Features

- **Three Theme Modes**: Light, Dark, and Auto (follows system preference)
- **CSS Variables**: All colors and styles use CSS custom properties for easy theming
- **Smooth Transitions**: Animated theme switching with configurable transition speeds
- **Persistent Preferences**: Theme choice is saved to localStorage and synced with server
- **System Integration**: Automatically detects and follows system dark mode preference
- **Mobile Support**: Includes meta theme-color tags for mobile browsers
- **No Flash**: Prevents flash of unstyled content on page load

## File Structure

```
linuxdo/
├── static/
│   ├── theme.css          # CSS variables and theme definitions
│   └── theme.js           # Theme management JavaScript
└── theme_helper.py        # Python utilities for theme integration

docs/
└── THEME_SYSTEM_USAGE.md  # This file
```

## Quick Start

### For New Pages

Add these elements to your HTML:

```html
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    
    <!-- Theme meta tags -->
    <meta name="color-scheme" content="light dark">
    <meta name="theme-color" content="#667eea" media="(prefers-color-scheme: light)">
    <meta name="theme-color" content="#1a1a1a" media="(prefers-color-scheme: dark)">
    
    <!-- Prevent flash of unstyled content -->
    <script>
        (function() {
            const theme = localStorage.getItem('linuxdo_theme_preference') || 'auto';
            document.documentElement.setAttribute('data-theme', theme);
        })();
    </script>
    
    <title>Your Page</title>
    
    <style>
        /* Include theme.css content here or link to it */
        @import url('/static/theme.css');
        
        /* Your custom styles using CSS variables */
        body {
            background: var(--bg-primary);
            color: var(--text-primary);
        }
    </style>
</head>
<body>
    <!-- Your content -->
    
    <!-- Theme toggle button -->
    <button class="theme-toggle-btn" onclick="toggleTheme()">
        <span class="theme-icon">🌙</span>
    </button>
    
    <!-- Include theme.js -->
    <script src="/static/theme.js"></script>
    <script>
        function toggleTheme() {
            if (window.ThemeManager) {
                window.ThemeManager.toggleTheme();
            }
        }
    </script>
</body>
</html>
```

### For Existing Pages (Python Integration)

Use the theme helper module:

```python
from linuxdo.theme_helper import inject_theme_system, get_inline_theme_script

def get_my_page_html():
    html = """<!DOCTYPE html>
    <html>
    <head>
        <!-- Add inline script to prevent flash -->
        """ + get_inline_theme_script() + """
        <style>
            /* Your existing styles */
        </style>
    </head>
    <body>
        <!-- Your content -->
    </body>
    </html>"""
    
    # Inject theme system
    return inject_theme_system(html)
```

## CSS Variables Reference

### Colors

#### Primary Colors
```css
--primary-color: #667eea;        /* Main brand color */
--primary-dark: #764ba2;         /* Darker variant */
--primary-light: #8b9aee;        /* Lighter variant */
--primary-gradient: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
```

#### Background Colors
```css
--bg-primary: #ffffff;           /* Main background */
--bg-secondary: #f5f7fa;         /* Secondary background */
--bg-tertiary: #f8f9fa;          /* Tertiary background */
--bg-card: #ffffff;              /* Card background */
--bg-hover: #f8f9fa;             /* Hover state */
--bg-active: #e9ecef;            /* Active state */
```

#### Text Colors
```css
--text-primary: #333333;         /* Main text */
--text-secondary: #666666;       /* Secondary text */
--text-tertiary: #999999;        /* Tertiary text */
--text-inverse: #ffffff;         /* Inverse text (on dark bg) */
--text-muted: #adb5bd;           /* Muted text */
```

#### Border Colors
```css
--border-light: #f0f0f0;         /* Light border */
--border-medium: #e0e0e0;        /* Medium border */
--border-dark: #d0d0d0;          /* Dark border */
--border-focus: #667eea;         /* Focus state */
```

#### Status Colors
```css
--status-success-bg: #e8f5e9;    /* Success background */
--status-success-text: #388e3c;  /* Success text */
--status-warning-bg: #fff3e0;    /* Warning background */
--status-warning-text: #f57c00;  /* Warning text */
--status-error-bg: #ffebee;      /* Error background */
--status-error-text: #d32f2f;    /* Error text */
--status-info-bg: #e3f2fd;       /* Info background */
--status-info-text: #1976d2;     /* Info text */
```

### Shadows
```css
--shadow-sm: 0 2px 4px rgba(0, 0, 0, 0.05);
--shadow-md: 0 2px 8px rgba(0, 0, 0, 0.05);
--shadow-lg: 0 4px 12px rgba(0, 0, 0, 0.1);
--shadow-xl: 0 8px 24px rgba(0, 0, 0, 0.15);
--shadow-primary: 0 4px 12px rgba(102, 126, 234, 0.4);
```

### Spacing
```css
--spacing-xs: 4px;
--spacing-sm: 8px;
--spacing-md: 12px;
--spacing-lg: 16px;
--spacing-xl: 20px;
--spacing-2xl: 24px;
--spacing-3xl: 32px;
```

### Border Radius
```css
--radius-sm: 6px;
--radius-md: 8px;
--radius-lg: 12px;
--radius-xl: 16px;
--radius-full: 50%;
```

### Transitions
```css
--transition-fast: 0.2s ease;
--transition-normal: 0.3s ease;
--transition-slow: 0.5s ease;
```

## JavaScript API

### ThemeManager Object

The global `ThemeManager` object provides the following methods:

#### `setTheme(theme, animate)`
Set the current theme.

```javascript
// Set to dark mode with animation
ThemeManager.setTheme('dark', true);

// Set to light mode without animation
ThemeManager.setTheme('light', false);

// Set to auto (follow system)
ThemeManager.setTheme('auto');
```

**Parameters:**
- `theme` (string): 'light', 'dark', or 'auto'
- `animate` (boolean, optional): Whether to animate the transition (default: true)

#### `getTheme()`
Get the current theme setting.

```javascript
const theme = ThemeManager.getTheme();
console.log(theme); // 'light', 'dark', or 'auto'
```

#### `getEffectiveTheme()`
Get the actual theme being displayed (resolves 'auto' to 'light' or 'dark').

```javascript
const effectiveTheme = ThemeManager.getEffectiveTheme();
console.log(effectiveTheme); // 'light' or 'dark'
```

#### `toggleTheme()`
Toggle between light and dark modes.

```javascript
ThemeManager.toggleTheme();
```

#### `createThemeToggle(container)`
Create a theme toggle button and append it to a container.

```javascript
const header = document.querySelector('.header');
ThemeManager.createThemeToggle(header);
```

### Events

Listen for theme changes:

```javascript
window.addEventListener('themechange', (event) => {
    console.log('Theme changed to:', event.detail.theme);
    console.log('Effective theme:', event.detail.effectiveTheme);
});
```

## Usage Examples

### Example 1: Basic Theme Toggle Button

```html
<button onclick="ThemeManager.toggleTheme()">
    Toggle Theme
</button>
```

### Example 2: Theme Selector Dropdown

```html
<select onchange="ThemeManager.setTheme(this.value)">
    <option value="light">Light</option>
    <option value="dark">Dark</option>
    <option value="auto">Auto</option>
</select>

<script>
    // Set initial value
    document.querySelector('select').value = ThemeManager.getTheme();
</script>
```

### Example 3: Custom Styled Component

```html
<style>
    .custom-card {
        background: var(--card-bg);
        color: var(--text-primary);
        border: 1px solid var(--border-medium);
        border-radius: var(--radius-lg);
        padding: var(--spacing-xl);
        box-shadow: var(--shadow-md);
        transition: box-shadow var(--transition-normal);
    }
    
    .custom-card:hover {
        box-shadow: var(--shadow-lg);
    }
    
    .custom-button {
        background: var(--btn-primary-bg);
        color: var(--btn-primary-text);
        border: none;
        border-radius: var(--radius-md);
        padding: var(--spacing-md) var(--spacing-xl);
        cursor: pointer;
        transition: transform var(--transition-fast);
    }
    
    .custom-button:hover {
        transform: translateY(-2px);
        box-shadow: var(--shadow-primary);
    }
</style>

<div class="custom-card">
    <h2>Card Title</h2>
    <p>This card automatically adapts to the current theme.</p>
    <button class="custom-button">Action</button>
</div>
```

### Example 4: React to Theme Changes

```javascript
// Update chart colors when theme changes
window.addEventListener('themechange', (event) => {
    const isDark = event.detail.effectiveTheme === 'dark';
    
    if (window.myChart) {
        myChart.options.scales.x.ticks.color = isDark ? '#e0e0e0' : '#333333';
        myChart.options.scales.y.ticks.color = isDark ? '#e0e0e0' : '#333333';
        myChart.update();
    }
});
```

## Best Practices

### 1. Always Use CSS Variables

❌ **Don't:**
```css
.my-element {
    background: #ffffff;
    color: #333333;
}
```

✅ **Do:**
```css
.my-element {
    background: var(--bg-primary);
    color: var(--text-primary);
}
```

### 2. Prevent Flash of Unstyled Content

Always include the inline script in `<head>`:

```html
<head>
    <script>
        (function() {
            const theme = localStorage.getItem('linuxdo_theme_preference') || 'auto';
            document.documentElement.setAttribute('data-theme', theme);
        })();
    </script>
</head>
```

### 3. Use Semantic Variable Names

Choose variables based on purpose, not appearance:

❌ **Don't:**
```css
.error-message {
    color: var(--red-500);
}
```

✅ **Do:**
```css
.error-message {
    color: var(--status-error-text);
    background: var(--status-error-bg);
}
```

### 4. Test Both Themes

Always test your UI in both light and dark modes to ensure readability and proper contrast.

### 5. Respect User Preferences

Don't force a theme on users. Always provide a way to switch themes and respect their choice.

## Troubleshooting

### Theme Not Persisting

**Problem:** Theme resets on page reload.

**Solution:** Ensure localStorage is accessible and not blocked by browser settings.

```javascript
// Check if localStorage is available
try {
    localStorage.setItem('test', 'test');
    localStorage.removeItem('test');
    console.log('localStorage is available');
} catch (e) {
    console.error('localStorage is not available:', e);
}
```

### Flash of Unstyled Content

**Problem:** Page briefly shows wrong theme on load.

**Solution:** Ensure the inline script is in `<head>` before any stylesheets:

```html
<head>
    <script>
        (function() {
            const theme = localStorage.getItem('linuxdo_theme_preference') || 'auto';
            document.documentElement.setAttribute('data-theme', theme);
        })();
    </script>
    <link rel="stylesheet" href="styles.css">
</head>
```

### Colors Not Updating

**Problem:** Some elements don't change color when theme switches.

**Solution:** Make sure you're using CSS variables, not hardcoded colors:

```css
/* Wrong */
.element { color: #333; }

/* Correct */
.element { color: var(--text-primary); }
```

### System Theme Not Detected

**Problem:** Auto mode doesn't follow system preference.

**Solution:** Ensure the browser supports `prefers-color-scheme` media query. Check browser compatibility.

## Browser Support

- **Modern Browsers**: Full support (Chrome 76+, Firefox 67+, Safari 12.1+, Edge 79+)
- **Legacy Browsers**: Graceful degradation to light theme
- **CSS Variables**: Supported in all modern browsers
- **prefers-color-scheme**: Supported in all modern browsers

## Server Integration

The theme preference is automatically synced with the server when a user is logged in. The API endpoint is:

```
PUT /api/user/preferences/theme
Content-Type: application/json
Authorization: Bearer <token>

{
    "theme": "dark"
}
```

## Customization

### Adding New Colors

To add new theme colors, update `linuxdo/static/theme.css`:

```css
:root {
    /* Add your custom color */
    --custom-color: #your-light-color;
}

[data-theme="dark"] {
    /* Add dark mode variant */
    --custom-color: #your-dark-color;
}
```

### Creating Custom Themes

You can create additional themes by adding new data-theme attributes:

```css
[data-theme="high-contrast"] {
    --bg-primary: #000000;
    --text-primary: #ffffff;
    /* ... other variables */
}
```

## Migration Guide

### Updating Existing Pages

1. **Add theme meta tags** to `<head>`
2. **Include inline theme script** before stylesheets
3. **Replace hardcoded colors** with CSS variables
4. **Include theme.css and theme.js**
5. **Add theme toggle button** to navigation
6. **Test in both themes**

### Example Migration

**Before:**
```html
<style>
    body {
        background: #ffffff;
        color: #333333;
    }
    .card {
        background: white;
        border: 1px solid #e0e0e0;
    }
</style>
```

**After:**
```html
<head>
    <script>
        (function() {
            const theme = localStorage.getItem('linuxdo_theme_preference') || 'auto';
            document.documentElement.setAttribute('data-theme', theme);
        })();
    </script>
    <style>
        @import url('/static/theme.css');
        
        body {
            background: var(--bg-primary);
            color: var(--text-primary);
        }
        .card {
            background: var(--card-bg);
            border: 1px solid var(--border-medium);
        }
    </style>
</head>
```

## Support

For issues or questions about the theme system, please refer to:
- This documentation
- `linuxdo/static/theme.css` for available CSS variables
- `linuxdo/static/theme.js` for JavaScript API
- `linuxdo/theme_helper.py` for Python integration utilities
