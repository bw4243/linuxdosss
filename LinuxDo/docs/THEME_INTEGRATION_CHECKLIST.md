# Theme System Integration Checklist

Use this checklist when integrating the theme system into existing pages.

## Pre-Integration

- [ ] Read `docs/THEME_SYSTEM_USAGE.md`
- [ ] Review `docs/THEME_QUICK_REFERENCE.md`
- [ ] Test the demo at `linuxdo/static/theme-demo.html`
- [ ] Identify all pages that need theme support

## For Each Page

### 1. HTML Head Updates

- [ ] Add FOUC prevention script (must be first in `<head>`)
  ```html
  <script>
  (function(){const t=localStorage.getItem('linuxdo_theme_preference')||'auto';document.documentElement.setAttribute('data-theme',t);})();
  </script>
  ```

- [ ] Add meta tags for mobile browsers
  ```html
  <meta name="color-scheme" content="light dark">
  <meta name="theme-color" content="#667eea" media="(prefers-color-scheme: light)">
  <meta name="theme-color" content="#1a1a1a" media="(prefers-color-scheme: dark)">
  ```

- [ ] Include theme CSS
  ```html
  <link rel="stylesheet" href="/static/theme.css">
  ```
  OR embed it inline in `<style>` tag

### 2. CSS Updates

- [ ] Replace hardcoded colors with CSS variables
  - [ ] Background colors → `var(--bg-*)`
  - [ ] Text colors → `var(--text-*)`
  - [ ] Border colors → `var(--border-*)`
  - [ ] Shadow values → `var(--shadow-*)`
  - [ ] Button colors → `var(--btn-*)`
  - [ ] Status colors → `var(--status-*)`

- [ ] Replace hardcoded spacing with variables
  - [ ] Padding/margin → `var(--spacing-*)`
  - [ ] Border radius → `var(--radius-*)`

- [ ] Add transitions where needed
  - [ ] Use `var(--transition-*)` for consistent timing

### 3. HTML Body Updates

- [ ] Add theme toggle button to navigation/header
  ```html
  <button class="theme-toggle-btn" onclick="ThemeManager.toggleTheme()">
      <span class="theme-icon">🌙</span>
  </button>
  ```

- [ ] Include theme JavaScript (before closing `</body>`)
  ```html
  <script src="/static/theme.js"></script>
  ```

### 4. JavaScript Updates (if applicable)

- [ ] Update any dynamic color generation to use CSS variables
- [ ] Add theme change listeners if needed
  ```javascript
  window.addEventListener('themechange', (e) => {
      // Update dynamic content
  });
  ```

- [ ] Update chart/graph colors to be theme-aware

### 5. Testing

- [ ] Test page in light mode
  - [ ] All text is readable
  - [ ] All colors have sufficient contrast
  - [ ] No visual glitches

- [ ] Test page in dark mode
  - [ ] All text is readable
  - [ ] All colors have sufficient contrast
  - [ ] No visual glitches

- [ ] Test theme switching
  - [ ] Smooth transition
  - [ ] No flash of unstyled content
  - [ ] Theme persists on reload

- [ ] Test auto mode
  - [ ] Follows system preference
  - [ ] Updates when system changes

- [ ] Test on mobile
  - [ ] Theme-color meta tag works
  - [ ] Toggle button is accessible
  - [ ] Layout is responsive

### 6. Accessibility

- [ ] Theme toggle has proper `aria-label`
- [ ] Color contrast meets WCAG AA standards
- [ ] Focus indicators are visible in both themes
- [ ] Interactive elements are clearly distinguishable

### 7. Performance

- [ ] No layout shift when theme loads
- [ ] Transitions are smooth (not janky)
- [ ] Page loads quickly in both themes

## Python Integration (Alternative)

If using Python to generate HTML:

- [ ] Import theme helper
  ```python
  from linuxdo.theme_helper import inject_theme_system
  ```

- [ ] Inject theme system
  ```python
  html = inject_theme_system(your_html_content)
  ```

- [ ] Test the output

## Common Issues & Solutions

### Issue: Flash of unstyled content
**Solution**: Ensure FOUC prevention script is first in `<head>`

### Issue: Colors not updating
**Solution**: Check that you're using CSS variables, not hardcoded colors

### Issue: Theme not persisting
**Solution**: Verify localStorage is accessible and not blocked

### Issue: Auto mode not working
**Solution**: Check browser support for `prefers-color-scheme`

### Issue: Transitions too slow/fast
**Solution**: Adjust `--transition-*` variables or use different ones

## Pages to Update

### Priority 1 (User-Facing)
- [ ] `web_frontend.py` - Main message list
- [ ] `web_dashboard_page.py` - Analytics dashboard
- [ ] `web_settings_page.py` - User settings
- [ ] `web_login_page.py` - Login page

### Priority 2 (Admin)
- [ ] `web_admin_page.py` - Admin panel

### Priority 3 (Other)
- [ ] Any other custom pages
- [ ] Error pages
- [ ] Help/documentation pages

## Post-Integration

- [ ] Update user documentation
- [ ] Announce new feature to users
- [ ] Monitor for user feedback
- [ ] Check analytics for theme usage

## Rollback Plan

If issues arise:

1. Remove theme toggle button
2. Set `data-theme="light"` permanently
3. Keep CSS variables (they work in light mode)
4. Fix issues
5. Re-enable theme switching

## Notes

- Theme system is backward compatible
- CSS variables work even without theme switching
- Users can still use the site if JavaScript is disabled (defaults to light)
- Theme preference syncs with server when user is logged in

## Resources

- Full documentation: `docs/THEME_SYSTEM_USAGE.md`
- Quick reference: `docs/THEME_QUICK_REFERENCE.md`
- Demo page: `linuxdo/static/theme-demo.html`
- Helper module: `linuxdo/theme_helper.py`

---

**Last Updated**: December 10, 2025
**Version**: 1.0
