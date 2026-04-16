/**
 * Theme Management System
 * Handles theme switching between light, dark, and auto modes
 * LinuxDo Monitoring System
 */

(function() {
    'use strict';

    const ThemeManager = {
        // Theme constants
        THEMES: {
            LIGHT: 'light',
            DARK: 'dark',
            AUTO: 'auto'
        },

        // Storage key
        STORAGE_KEY: 'linuxdo_theme_preference',

        // Current theme
        currentTheme: null,

        /**
         * Initialize theme system
         */
        init() {
            // Load saved theme or default to auto
            this.currentTheme = this.getSavedTheme() || this.THEMES.AUTO;
            
            // Apply theme immediately (before page renders)
            this.applyTheme(this.currentTheme, false);
            
            // Listen for system theme changes
            this.watchSystemTheme();
            
            // Expose global functions
            window.setTheme = this.setTheme.bind(this);
            window.getTheme = this.getTheme.bind(this);
            window.toggleTheme = this.toggleTheme.bind(this);
        },

        /**
         * Get saved theme from localStorage
         */
        getSavedTheme() {
            try {
                return localStorage.getItem(this.STORAGE_KEY);
            } catch (e) {
                console.warn('Failed to read theme from localStorage:', e);
                return null;
            }
        },

        /**
         * Save theme to localStorage
         */
        saveTheme(theme) {
            try {
                localStorage.setItem(this.STORAGE_KEY, theme);
            } catch (e) {
                console.warn('Failed to save theme to localStorage:', e);
            }
        },

        /**
         * Get current theme
         */
        getTheme() {
            return this.currentTheme;
        },

        /**
         * Get effective theme (resolves 'auto' to actual theme)
         */
        getEffectiveTheme() {
            if (this.currentTheme === this.THEMES.AUTO) {
                return this.getSystemTheme();
            }
            return this.currentTheme;
        },

        /**
         * Get system theme preference
         */
        getSystemTheme() {
            if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
                return this.THEMES.DARK;
            }
            return this.THEMES.LIGHT;
        },

        /**
         * Set theme
         * @param {string} theme - 'light', 'dark', or 'auto'
         * @param {boolean} animate - Whether to animate the transition
         */
        setTheme(theme, animate = true) {
            // Validate theme
            if (!Object.values(this.THEMES).includes(theme)) {
                console.warn('Invalid theme:', theme);
                return;
            }

            // Update current theme
            this.currentTheme = theme;
            
            // Save to localStorage
            this.saveTheme(theme);
            
            // Apply theme
            this.applyTheme(theme, animate);
            
            // Sync with server if user is logged in
            this.syncThemeWithServer(theme);
            
            // Dispatch custom event
            this.dispatchThemeChangeEvent(theme);
        },

        /**
         * Apply theme to document
         * @param {string} theme - Theme to apply
         * @param {boolean} animate - Whether to animate the transition
         */
        applyTheme(theme, animate = true) {
            const root = document.documentElement;
            
            // Disable transitions during instant theme change
            if (!animate) {
                root.classList.add('theme-transitioning');
            }
            
            // Set theme attribute
            root.setAttribute('data-theme', theme);
            
            // Update meta theme-color for mobile browsers
            this.updateMetaThemeColor(theme);
            
            // Re-enable transitions after a brief delay
            if (!animate) {
                setTimeout(() => {
                    root.classList.remove('theme-transitioning');
                }, 50);
            }
        },

        /**
         * Update meta theme-color for mobile browsers
         */
        updateMetaThemeColor(theme) {
            const effectiveTheme = theme === this.THEMES.AUTO ? this.getSystemTheme() : theme;
            const color = effectiveTheme === this.THEMES.DARK ? '#1a1a1a' : '#667eea';
            
            let metaThemeColor = document.querySelector('meta[name="theme-color"]');
            if (!metaThemeColor) {
                metaThemeColor = document.createElement('meta');
                metaThemeColor.name = 'theme-color';
                document.head.appendChild(metaThemeColor);
            }
            metaThemeColor.content = color;
        },

        /**
         * Toggle between light and dark themes
         */
        toggleTheme() {
            const effectiveTheme = this.getEffectiveTheme();
            const newTheme = effectiveTheme === this.THEMES.LIGHT ? this.THEMES.DARK : this.THEMES.LIGHT;
            this.setTheme(newTheme);
        },

        /**
         * Watch for system theme changes
         */
        watchSystemTheme() {
            if (!window.matchMedia) return;
            
            const darkModeQuery = window.matchMedia('(prefers-color-scheme: dark)');
            
            // Modern browsers
            if (darkModeQuery.addEventListener) {
                darkModeQuery.addEventListener('change', () => {
                    if (this.currentTheme === this.THEMES.AUTO) {
                        this.applyTheme(this.THEMES.AUTO, true);
                        this.dispatchThemeChangeEvent(this.THEMES.AUTO);
                    }
                });
            }
            // Legacy browsers (deprecated but kept for compatibility)
            else if (darkModeQuery.addListener) {
                darkModeQuery.addListener(() => {
                    if (this.currentTheme === this.THEMES.AUTO) {
                        this.applyTheme(this.THEMES.AUTO, true);
                        this.dispatchThemeChangeEvent(this.THEMES.AUTO);
                    }
                });
            }
        },

        /**
         * Sync theme preference with server
         */
        async syncThemeWithServer(theme) {
            try {
                const token = this.getCookie('session_token');
                if (!token) return;

                const response = await fetch(`${window.location.origin}/api/user/preferences/theme`, {
                    method: 'PUT',
                    headers: {
                        'Authorization': `Bearer ${token}`,
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({ theme })
                });

                if (!response.ok) {
                    console.warn('Failed to sync theme with server');
                }
            } catch (error) {
                console.warn('Error syncing theme with server:', error);
            }
        },

        /**
         * Load theme from server
         */
        async loadThemeFromServer() {
            try {
                const token = this.getCookie('session_token');
                if (!token) return null;

                const response = await fetch(`${window.location.origin}/api/user/preferences`, {
                    headers: {
                        'Authorization': `Bearer ${token}`
                    }
                });

                if (response.ok) {
                    const data = await response.json();
                    if (data.status === 'success' && data.data.theme) {
                        return data.data.theme;
                    }
                }
            } catch (error) {
                console.warn('Error loading theme from server:', error);
            }
            return null;
        },

        /**
         * Get cookie value
         */
        getCookie(name) {
            const value = `; ${document.cookie}`;
            const parts = value.split(`; ${name}=`);
            if (parts.length === 2) {
                return parts.pop().split(';').shift();
            }
            return null;
        },

        /**
         * Dispatch theme change event
         */
        dispatchThemeChangeEvent(theme) {
            const event = new CustomEvent('themechange', {
                detail: {
                    theme: theme,
                    effectiveTheme: this.getEffectiveTheme()
                }
            });
            window.dispatchEvent(event);
        },

        /**
         * Create theme toggle button
         * @param {HTMLElement} container - Container to append button to
         * @returns {HTMLElement} The created button
         */
        createThemeToggle(container) {
            const button = document.createElement('button');
            button.className = 'theme-toggle-btn';
            button.setAttribute('aria-label', 'Toggle theme');
            button.title = 'Toggle theme';
            
            this.updateToggleButton(button);
            
            button.addEventListener('click', () => {
                this.toggleTheme();
                this.updateToggleButton(button);
            });
            
            // Listen for theme changes from other sources
            window.addEventListener('themechange', () => {
                this.updateToggleButton(button);
            });
            
            if (container) {
                container.appendChild(button);
            }
            
            return button;
        },

        /**
         * Update theme toggle button appearance
         */
        updateToggleButton(button) {
            const effectiveTheme = this.getEffectiveTheme();
            const icon = effectiveTheme === this.THEMES.DARK ? '☀️' : '🌙';
            const label = effectiveTheme === this.THEMES.DARK ? 'Light mode' : 'Dark mode';
            
            button.textContent = icon;
            button.title = label;
            button.setAttribute('aria-label', label);
        }
    };

    // Initialize theme system as early as possible
    // This runs before DOMContentLoaded to prevent flash of wrong theme
    ThemeManager.init();

    // Load theme from server after page loads (if user is logged in)
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', async () => {
            const serverTheme = await ThemeManager.loadThemeFromServer();
            if (serverTheme && serverTheme !== ThemeManager.currentTheme) {
                ThemeManager.setTheme(serverTheme, false);
            }
        });
    } else {
        // Document already loaded
        ThemeManager.loadThemeFromServer().then(serverTheme => {
            if (serverTheme && serverTheme !== ThemeManager.currentTheme) {
                ThemeManager.setTheme(serverTheme, false);
            }
        });
    }

    // Expose ThemeManager globally
    window.ThemeManager = ThemeManager;

})();
