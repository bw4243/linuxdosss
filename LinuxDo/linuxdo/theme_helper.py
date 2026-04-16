"""
Theme Helper Module
Provides utilities for integrating theme system into HTML pages
"""


def get_theme_css() -> str:
    """Get the theme CSS content to be embedded in HTML pages."""
    try:
        with open('linuxdo/static/theme.css', 'r', encoding='utf-8') as f:
            return f.read()
    except FileNotFoundError:
        # Fallback to inline minimal theme CSS
        return """
        :root {
            --primary-color: #667eea;
            --bg-primary: #ffffff;
            --text-primary: #333333;
        }
        [data-theme="dark"] {
            --primary-color: #7c8ef5;
            --bg-primary: #1a1a1a;
            --text-primary: #e0e0e0;
        }
        """


def get_responsive_css() -> str:
    """Get the responsive CSS content to be embedded in HTML pages."""
    try:
        with open('linuxdo/static/responsive.css', 'r', encoding='utf-8') as f:
            return f.read()
    except FileNotFoundError:
        # Fallback to minimal responsive CSS
        return """
        @media (max-width: 768px) {
            .container { padding: 8px; }
            button, .btn { min-height: 44px; min-width: 44px; }
        }
        """


def get_theme_js() -> str:
    """Get the theme JavaScript content to be embedded in HTML pages."""
    try:
        with open('linuxdo/static/theme.js', 'r', encoding='utf-8') as f:
            return f.read()
    except FileNotFoundError:
        # Fallback to minimal theme JS
        return """
        (function() {
            const theme = localStorage.getItem('linuxdo_theme_preference') || 'auto';
            document.documentElement.setAttribute('data-theme', theme);
            window.setTheme = function(t) {
                localStorage.setItem('linuxdo_theme_preference', t);
                document.documentElement.setAttribute('data-theme', t);
            };
        })();
        """


def get_theme_toggle_button_html() -> str:
    """Get HTML for theme toggle button."""
    return """
    <button class="theme-toggle-btn" onclick="toggleTheme()" title="切换主题" aria-label="切换主题">
        <span class="theme-icon">🌙</span>
    </button>
    """


def get_theme_toggle_button_css() -> str:
    """Get CSS for theme toggle button."""
    return """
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
        backdrop-filter: blur(10px);
    }

    .theme-toggle-btn:hover {
        background: rgba(255, 255, 255, 0.3);
        transform: scale(1.1);
    }

    .theme-toggle-btn:active {
        transform: scale(0.95);
    }

    .theme-icon {
        transition: transform 0.3s ease;
    }

    [data-theme="dark"] .theme-toggle-btn .theme-icon::before {
        content: '☀️';
    }

    [data-theme="light"] .theme-toggle-btn .theme-icon::before {
        content: '🌙';
    }

    [data-theme="auto"] .theme-toggle-btn .theme-icon::before {
        content: '🌓';
    }

    /* Mobile positioning */
    @media (max-width: 768px) {
        .theme-toggle-btn {
            width: 36px;
            height: 36px;
            font-size: 18px;
        }
    }
    """


def get_theme_toggle_js() -> str:
    """Get JavaScript for theme toggle functionality."""
    return """
    function toggleTheme() {
        const currentTheme = window.ThemeManager ? window.ThemeManager.getTheme() : 
                           (localStorage.getItem('linuxdo_theme_preference') || 'auto');
        
        // Cycle through: light -> dark -> auto -> light
        let newTheme;
        if (currentTheme === 'light') {
            newTheme = 'dark';
        } else if (currentTheme === 'dark') {
            newTheme = 'auto';
        } else {
            newTheme = 'light';
        }
        
        if (window.ThemeManager) {
            window.ThemeManager.setTheme(newTheme);
        } else {
            // Fallback
            localStorage.setItem('linuxdo_theme_preference', newTheme);
            document.documentElement.setAttribute('data-theme', newTheme);
        }
        
        updateThemeIcon();
    }

    function updateThemeIcon() {
        const theme = window.ThemeManager ? window.ThemeManager.getTheme() : 
                     (localStorage.getItem('linuxdo_theme_preference') || 'auto');
        const btn = document.querySelector('.theme-toggle-btn');
        if (btn) {
            const icons = { light: '🌙', dark: '☀️', auto: '🌓' };
            const labels = { light: '切换到暗色模式', dark: '切换到自动模式', auto: '切换到亮色模式' };
            btn.querySelector('.theme-icon').textContent = icons[theme] || '🌙';
            btn.title = labels[theme] || '切换主题';
        }
    }

    // Update icon on theme change
    if (window.addEventListener) {
        window.addEventListener('themechange', updateThemeIcon);
        window.addEventListener('DOMContentLoaded', updateThemeIcon);
    }
    """


def inject_theme_system(html_content: str) -> str:
    """
    Inject theme system into existing HTML content.
    
    Args:
        html_content: The HTML content to inject theme system into
        
    Returns:
        Modified HTML content with theme system injected
    """
    # Read theme files
    theme_css = get_theme_css()
    responsive_css = get_responsive_css()
    theme_js = get_theme_js()
    toggle_css = get_theme_toggle_button_css()
    toggle_js = get_theme_toggle_js()
    
    # Inject CSS before </style> or </head>
    if '</style>' in html_content:
        html_content = html_content.replace('</style>', f'\n{theme_css}\n{responsive_css}\n{toggle_css}\n</style>', 1)
    elif '</head>' in html_content:
        html_content = html_content.replace('</head>', f'<style>\n{theme_css}\n{responsive_css}\n{toggle_css}\n</style>\n</head>', 1)
    
    # Inject JS before </script> or </body>
    js_injection = f'\n{theme_js}\n{toggle_js}\n'
    if '</script>' in html_content:
        # Find the last </script> tag
        last_script_pos = html_content.rfind('</script>')
        html_content = html_content[:last_script_pos] + js_injection + html_content[last_script_pos:]
    elif '</body>' in html_content:
        html_content = html_content.replace('</body>', f'<script>\n{js_injection}\n</script>\n</body>', 1)
    
    return html_content


def get_theme_meta_tags() -> str:
    """Get meta tags for theme support."""
    return """
    <meta name="color-scheme" content="light dark">
    <meta name="theme-color" content="#667eea" media="(prefers-color-scheme: light)">
    <meta name="theme-color" content="#1a1a1a" media="(prefers-color-scheme: dark)">
    """


def get_inline_theme_script() -> str:
    """
    Get inline script to prevent flash of unstyled content.
    This should be placed in <head> before any other scripts.
    """
    return """
    <script>
        // Prevent flash of unstyled content - must run before page renders
        (function() {
            const theme = localStorage.getItem('linuxdo_theme_preference') || 'auto';
            document.documentElement.setAttribute('data-theme', theme);
        })();
    </script>
    """
