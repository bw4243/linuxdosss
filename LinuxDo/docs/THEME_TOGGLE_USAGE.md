# Theme Toggle Feature Documentation

## Overview

The theme toggle feature allows users to switch between light, dark, and auto themes across all pages of the LinuxDo monitoring system. The theme preference is saved to both localStorage and the server (when logged in), ensuring a consistent experience across devices and sessions.

## Features

### 1. Theme Modes

- **Light Mode** (🌙): Traditional light color scheme
- **Dark Mode** (☀️): Eye-friendly dark color scheme for low-light environments
- **Auto Mode** (🌓): Automatically follows system/browser theme preference

### 2. Theme Toggle Button

A circular button with an emoji icon appears in the navigation bar of all pages:
- **Location**: Top-right corner of the header/navigation area
- **Icon**: Changes based on current theme (🌙 for light, ☀️ for dark, 🌓 for auto)
- **Behavior**: Cycles through themes: light → dark → auto → light

### 3. Persistence

- **LocalStorage**: Theme preference is saved locally for instant loading
- **Server Sync**: When logged in, theme is synced to user preferences on the server
- **Cross-Device**: Logged-in users get the same theme on all devices

### 4. System Theme Detection

When in "Auto" mode, the theme automatically follows the system/browser preference:
- Detects `prefers-color-scheme` media query
- Updates automatically when system theme changes
- No page reload required

## Implementation Details

### Files Modified

1. **linuxdo/web_frontend.py**
   - Added theme toggle button to header
   - Added CSS styles for the button
   - Added JavaScript to update button icon

2. **linuxdo/web_admin_page.py**
   - Added theme toggle button to header
   - Added CSS styles for the button
   - Added JavaScript to update button icon

3. **linuxdo/web_dashboard_page.py**
   - Added theme toggle button to header
   - Added CSS styles for the button
   - Added JavaScript to update button icon

4. **linuxdo/web_settings_page.py**
   - Added theme toggle button to header
   - Added CSS styles for the button
   - Added JavaScript to update button icon

5. **linuxdo/static/theme.js**
   - Fixed linting issues (removed unused parameters)
   - Improved compatibility comments

### Theme Toggle Button HTML

```html
<button class="theme-toggle-btn" 
        onclick="window.ThemeManager && window.ThemeManager.toggleTheme()" 
        title="切换主题" 
        aria-label="切换主题">
    <span class="theme-icon">🌙</span>
</button>
```

### Theme Toggle Button CSS

```css
.theme-toggle-btn {
    position: relative;
    width: 40px;
    height: 40px;
    border: none;
    background: rgba(255, 255, 255, 0.2);
    border-radius: 50%;
    cursor: pointer;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 20px;
    transition: all 0.3s ease;
    color: white;
}

.theme-toggle-btn:hover {
    background: rgba(255, 255, 255, 0.3);
    transform: scale(1.1);
}

.theme-toggle-btn:active {
    transform: scale(0.95);
}
```

### Theme Icon Update JavaScript

```javascript
function updateThemeIcon() {
    if (!window.ThemeManager) return;
    
    const theme = window.ThemeManager.getTheme();
    const btn = document.querySelector('.theme-toggle-btn .theme-icon');
    
    if (btn) {
        const icons = { light: '🌙', dark: '☀️', auto: '🌓' };
        const labels = { 
            light: '切换到暗色模式', 
            dark: '切换到自动模式', 
            auto: '切换到亮色模式' 
        };
        btn.textContent = icons[theme] || '🌙';
        
        const toggleBtn = document.querySelector('.theme-toggle-btn');
        if (toggleBtn) {
            toggleBtn.title = labels[theme] || '切换主题';
            toggleBtn.setAttribute('aria-label', labels[theme] || '切换主题');
        }
    }
}

// Listen for theme changes
window.addEventListener('themechange', updateThemeIcon);
window.addEventListener('DOMContentLoaded', updateThemeIcon);

// Update icon immediately if theme system is already loaded
if (window.ThemeManager) {
    updateThemeIcon();
}
```

## User Guide

### How to Use

1. **Toggle Theme**: Click the theme button in the top-right corner of any page
2. **Cycle Through Modes**: Each click cycles to the next theme mode
3. **Automatic Sync**: Your preference is automatically saved

### Theme Cycle

```
Light (🌙) → Dark (☀️) → Auto (🌓) → Light (🌙) → ...
```

### Keyboard Accessibility

- The theme toggle button is fully keyboard accessible
- Use Tab to focus the button
- Press Enter or Space to toggle the theme
- Screen readers will announce the current theme and action

## API Integration

### Server Endpoint

The theme preference is synced with the server via:

```
PUT /api/user/preferences/theme
Content-Type: application/json
Authorization: Bearer <token>

{
  "theme": "light" | "dark" | "auto"
}
```

### Response

```json
{
  "status": "success",
  "message": "Theme updated successfully"
}
```

## Testing

### Manual Testing

1. Open any page in the system
2. Click the theme toggle button
3. Verify the theme changes immediately
4. Verify the icon updates correctly
5. Refresh the page and verify theme persists
6. Check localStorage for `linuxdo_theme_preference`
7. Test on different pages to ensure consistency

### Test File

A dedicated test page is available at:
```
linuxdo/static/theme-toggle-test.html
```

This page provides:
- Visual theme toggle demonstration
- Current theme information display
- Manual theme selection buttons
- Color sample previews
- Feature checklist

### Browser Compatibility

- ✅ Chrome/Edge (latest)
- ✅ Firefox (latest)
- ✅ Safari (latest)
- ✅ Mobile browsers (iOS Safari, Chrome Mobile)

## Troubleshooting

### Theme Not Persisting

1. Check browser localStorage is enabled
2. Verify cookies are enabled (for server sync)
3. Check browser console for errors

### Theme Not Syncing Across Devices

1. Ensure user is logged in
2. Check network connectivity
3. Verify API endpoint is accessible
4. Check server logs for errors

### Icon Not Updating

1. Verify `theme.js` is loaded
2. Check browser console for JavaScript errors
3. Ensure `ThemeManager` is available globally
4. Try hard refresh (Ctrl+F5)

## Future Enhancements

1. **Custom Themes**: Allow users to create custom color schemes
2. **Scheduled Themes**: Auto-switch based on time of day
3. **Theme Preview**: Preview theme before applying
4. **Accessibility Options**: High contrast mode, larger text options
5. **Animation Controls**: Option to disable theme transitions

## Related Documentation

- [Theme System Usage](THEME_SYSTEM_USAGE.md)
- [Theme Quick Reference](THEME_QUICK_REFERENCE.md)
- [Theme Integration Checklist](THEME_INTEGRATION_CHECKLIST.md)
- [User Preferences API](../README.md#user-preferences-api)

## Requirements Satisfied

This implementation satisfies the following requirements from the specification:

- ✅ **15.1**: Theme toggle button in navigation bar
- ✅ **15.2**: Instant theme switching
- ✅ **15.3**: Theme preference saved to localStorage
- ✅ **15.4**: Theme preference synced with server
- ✅ **15.5**: All page elements use theme colors
- ✅ **15.6**: Auto theme detection based on system settings

## Changelog

### Version 1.0.0 (Current)
- Initial implementation of theme toggle button
- Added to all main pages (frontend, admin, dashboard, settings)
- Integrated with existing theme system
- Added icon update functionality
- Created test page and documentation
