# Theme System Quick Reference

## Quick Start

### Add to HTML Head
```html
<script>
(function(){const t=localStorage.getItem('linuxdo_theme_preference')||'auto';document.documentElement.setAttribute('data-theme',t);})();
</script>
<link rel="stylesheet" href="/static/theme.css">
```

### Add to HTML Body
```html
<button onclick="ThemeManager.toggleTheme()">🌙</button>
<script src="/static/theme.js"></script>
```

## Most Used CSS Variables

### Colors
```css
/* Backgrounds */
--bg-primary: #ffffff / #1a1a1a
--bg-secondary: #f5f7fa / #0f0f0f
--card-bg: #ffffff / #2d2d2d

/* Text */
--text-primary: #333333 / #e0e0e0
--text-secondary: #666666 / #b0b0b0

/* Primary */
--primary-color: #667eea / #7c8ef5
--primary-gradient: linear-gradient(...)

/* Borders */
--border-medium: #e0e0e0 / #404040
--border-focus: #667eea / #7c8ef5
```

### Spacing
```css
--spacing-sm: 8px
--spacing-md: 12px
--spacing-lg: 16px
--spacing-xl: 20px
```

### Shadows
```css
--shadow-sm: 0 2px 4px rgba(...)
--shadow-md: 0 2px 8px rgba(...)
--shadow-lg: 0 4px 12px rgba(...)
```

## JavaScript API

```javascript
// Set theme
ThemeManager.setTheme('dark');  // 'light', 'dark', 'auto'

// Get theme
const theme = ThemeManager.getTheme();

// Toggle
ThemeManager.toggleTheme();

// Listen for changes
window.addEventListener('themechange', (e) => {
    console.log(e.detail.theme);
});
```

## Common Patterns

### Card Component
```css
.card {
    background: var(--card-bg);
    color: var(--text-primary);
    border: 1px solid var(--border-medium);
    border-radius: var(--radius-lg);
    padding: var(--spacing-xl);
    box-shadow: var(--shadow-md);
}
```

### Button Component
```css
.btn-primary {
    background: var(--btn-primary-bg);
    color: var(--btn-primary-text);
    border: none;
    border-radius: var(--radius-md);
    padding: var(--spacing-sm) var(--spacing-lg);
}
```

### Input Component
```css
.input {
    background: var(--input-bg);
    color: var(--input-text);
    border: 2px solid var(--input-border);
    border-radius: var(--radius-md);
}

.input:focus {
    border-color: var(--input-border-focus);
}
```

### Status Badge
```css
.badge-success {
    background: var(--status-success-bg);
    color: var(--status-success-text);
}
```

## Python Integration

```python
from linuxdo.theme_helper import inject_theme_system

html = inject_theme_system(your_html)
```

## Testing

Open: `linuxdo/static/theme-demo.html`

## Full Documentation

See: `docs/THEME_SYSTEM_USAGE.md`
