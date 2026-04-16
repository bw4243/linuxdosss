"""User settings page."""


def get_settings_page_html() -> str:
    """Get the user settings HTML with embedded CSS and JavaScript."""
    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>个人设置 - LinuxDo 监控系统</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: #f5f7fa;
            min-height: 100vh;
        }

        /* Header */
        .header {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 16px 20px;
            box-shadow: 0 2px 10px rgba(0, 0, 0, 0.1);
            display: flex;
            justify-content: space-between;
            align-items: center;
            position: sticky;
            top: 0;
            z-index: 100;
        }

        .header-title {
            font-size: 20px;
            font-weight: 600;
        }

        .header-nav {
            display: flex;
            gap: 12px;
        }

        .nav-btn {
            padding: 8px 16px;
            background: rgba(255, 255, 255, 0.2);
            border: 1px solid rgba(255, 255, 255, 0.3);
            border-radius: 8px;
            color: white;
            text-decoration: none;
            font-size: 14px;
            transition: all 0.3s;
        }

        .nav-btn:hover {
            background: rgba(255, 255, 255, 0.3);
        }

        /* Theme Toggle Button */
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

        .theme-icon {
            transition: transform 0.3s ease;
        }

        /* Container */
        .container {
            max-width: 800px;
            margin: 0 auto;
            padding: 20px;
        }

        /* Settings Card */
        .settings-card {
            background: white;
            border-radius: 12px;
            padding: 24px;
            margin-bottom: 20px;
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
        }

        .card-header {
            font-size: 18px;
            font-weight: 600;
            color: #333;
            margin-bottom: 20px;
            padding-bottom: 12px;
            border-bottom: 2px solid #f0f0f0;
            display: flex;
            align-items: center;
            gap: 8px;
        }

        /* Form Group */
        .form-group {
            margin-bottom: 20px;
        }

        .form-label {
            display: block;
            font-size: 14px;
            font-weight: 600;
            color: #333;
            margin-bottom: 8px;
        }

        .form-input {
            width: 100%;
            padding: 10px 16px;
            border: 2px solid #e0e0e0;
            border-radius: 8px;
            font-size: 14px;
            transition: all 0.3s;
        }

        .form-input:focus {
            outline: none;
            border-color: #667eea;
        }

        .form-select {
            width: 100%;
            padding: 10px 16px;
            border: 2px solid #e0e0e0;
            border-radius: 8px;
            font-size: 14px;
            cursor: pointer;
            background: white;
        }

        .form-help {
            font-size: 12px;
            color: #999;
            margin-top: 4px;
        }

        /* Checkbox */
        .checkbox-group {
            display: flex;
            align-items: center;
            gap: 8px;
            padding: 12px;
            background: #f8f9fa;
            border-radius: 8px;
            cursor: pointer;
            transition: all 0.2s;
        }

        .checkbox-group:hover {
            background: #e9ecef;
        }

        .checkbox-group input[type="checkbox"] {
            width: 20px;
            height: 20px;
            cursor: pointer;
        }

        .checkbox-group label {
            cursor: pointer;
            font-size: 14px;
            color: #333;
            flex: 1;
        }

        /* Keyword List */
        .keyword-list {
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            padding: 12px;
            background: #f8f9fa;
            border-radius: 8px;
            min-height: 60px;
        }

        .keyword-tag {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 6px 12px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            border-radius: 16px;
            font-size: 13px;
            font-weight: 500;
        }

        .keyword-remove {
            cursor: pointer;
            font-weight: bold;
            opacity: 0.8;
            transition: opacity 0.2s;
        }

        .keyword-remove:hover {
            opacity: 1;
        }

        .keyword-input-group {
            display: flex;
            gap: 8px;
            margin-top: 8px;
        }

        /* Button */
        .btn {
            padding: 10px 20px;
            border: none;
            border-radius: 8px;
            font-size: 14px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.3s;
        }

        .btn-primary {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
        }

        .btn-primary:hover {
            transform: translateY(-2px);
            box-shadow: 0 4px 12px rgba(102, 126, 234, 0.4);
        }

        .btn-secondary {
            background: #f0f0f0;
            color: #333;
        }

        .btn-secondary:hover {
            background: #e0e0e0;
        }

        .btn-small {
            padding: 6px 12px;
            font-size: 13px;
        }

        /* Save Button */
        .save-section {
            display: flex;
            gap: 12px;
            justify-content: flex-end;
            padding-top: 20px;
            border-top: 2px solid #f0f0f0;
        }

        /* Toast */
        .toast {
            position: fixed;
            bottom: 20px;
            right: 20px;
            background: rgba(0, 0, 0, 0.85);
            color: white;
            padding: 16px 24px;
            border-radius: 8px;
            font-size: 14px;
            z-index: 2000;
            opacity: 0;
            transform: translateY(20px);
            transition: all 0.3s;
        }

        .toast.show {
            opacity: 1;
            transform: translateY(0);
        }

        .toast.success {
            background: linear-gradient(135deg, #66bb6a 0%, #43a047 100%);
        }

        .toast.error {
            background: linear-gradient(135deg, #ef5350 0%, #d32f2f 100%);
        }

        /* Loading */
        .loading {
            text-align: center;
            padding: 40px;
            color: #999;
        }

        .loading-spinner {
            width: 40px;
            height: 40px;
            border: 4px solid #f0f0f0;
            border-top-color: #667eea;
            border-radius: 50%;
            animation: spin 1s linear infinite;
            margin: 0 auto 16px;
        }

        @keyframes spin {
            to { transform: rotate(360deg); }
        }

        /* Mobile Responsive */
        @media (max-width: 768px) {
            .container {
                padding: 12px;
            }

            .settings-card {
                padding: 16px;
            }
        }
    </style>
</head>
<body>
    <!-- Header -->
    <div class="header">
        <div class="header-title">⚙️ 个人设置</div>
        <div class="header-nav">
            <button class="theme-toggle-btn" onclick="window.ThemeManager && window.ThemeManager.toggleTheme()" title="切换主题" aria-label="切换主题">
                <span class="theme-icon">🌙</span>
            </button>
            <a href="/" class="nav-btn">📱 消息列表</a>
            <a href="/dashboard" class="nav-btn">📊 仪表板</a>
        </div>
    </div>

    <!-- Container -->
    <div class="container" id="mainContainer">
        <div class="loading">
            <div class="loading-spinner"></div>
            <div>加载设置中...</div>
        </div>
    </div>

    <!-- Toast -->
    <div class="toast" id="toast"></div>

    <script>
        const API_BASE = window.location.origin;
        let currentToken = getCookie('session_token');
        let blacklistKeywords = [];
        let whitelistKeywords = [];

        // Initialize
        document.addEventListener('DOMContentLoaded', async () => {
            if (!currentToken) {
                window.location.href = '/login';
                return;
            }

            await loadSettings();
        });

        // Load all settings
        async function loadSettings() {
            try {
                const [preferences, filterRules, notifications] = await Promise.all([
                    loadPreferences(),
                    loadFilterRules(),
                    loadNotifications()
                ]);

                renderSettings(preferences, filterRules, notifications);
            } catch (error) {
                console.error('Failed to load settings:', error);
                showToast('加载设置失败', 'error');
            }
        }

        // Load preferences
        async function loadPreferences() {
            const response = await fetch(`${API_BASE}/api/user/preferences`, {
                headers: { 'Authorization': `Bearer ${currentToken}` }
            });
            const data = await response.json();
            return data.status === 'success' ? data.data : {};
        }

        // Load filter rules
        async function loadFilterRules() {
            const response = await fetch(`${API_BASE}/api/user/filter-rules`, {
                headers: { 'Authorization': `Bearer ${currentToken}` }
            });
            const data = await response.json();
            return data.status === 'success' ? data.data : {};
        }

        // Load notifications
        async function loadNotifications() {
            const response = await fetch(`${API_BASE}/api/user/preferences/notifications`, {
                headers: { 'Authorization': `Bearer ${currentToken}` }
            });
            const data = await response.json();
            return data.status === 'success' ? data.data : {};
        }

        // Render settings
        function renderSettings(preferences, filterRules, notifications) {
            blacklistKeywords = filterRules.blacklist_keywords || [];
            whitelistKeywords = filterRules.whitelist_keywords || [];

            const container = document.getElementById('mainContainer');
            container.innerHTML = `
                <!-- Filter Rules -->
                <div class="settings-card">
                    <div class="card-header">🔍 过滤规则</div>
                    
                    <div class="form-group">
                        <label class="form-label">关键词黑名单</label>
                        <div class="keyword-list" id="blacklistContainer">
                            ${blacklistKeywords.map(kw => `
                                <span class="keyword-tag">
                                    ${kw}
                                    <span class="keyword-remove" onclick="removeBlacklistKeyword('${kw}')">×</span>
                                </span>
                            `).join('')}
                        </div>
                        <div class="keyword-input-group">
                            <input type="text" class="form-input" id="blacklistInput" placeholder="输入关键词后按回车添加">
                            <button class="btn btn-secondary btn-small" onclick="addBlacklistKeyword()">添加</button>
                        </div>
                        <div class="form-help">包含这些关键词的消息将被隐藏</div>
                    </div>

                    <div class="form-group">
                        <label class="form-label">关键词白名单</label>
                        <div class="keyword-list" id="whitelistContainer">
                            ${whitelistKeywords.map(kw => `
                                <span class="keyword-tag">
                                    ${kw}
                                    <span class="keyword-remove" onclick="removeWhitelistKeyword('${kw}')">×</span>
                                </span>
                            `).join('')}
                        </div>
                        <div class="keyword-input-group">
                            <input type="text" class="form-input" id="whitelistInput" placeholder="输入关键词后按回车添加">
                            <button class="btn btn-secondary btn-small" onclick="addWhitelistKeyword()">添加</button>
                        </div>
                        <div class="form-help">只显示包含这些关键词的消息（留空则不限制）</div>
                    </div>

                    <div class="form-group">
                        <label class="form-label">最低评分阈值</label>
                        <input type="number" class="form-input" id="minScore" 
                               value="${filterRules.min_score || 0}" 
                               min="0" max="10" step="0.1">
                        <div class="form-help">低于此分数的消息将被隐藏</div>
                    </div>

                    <div class="form-group">
                        <div class="checkbox-group">
                            <input type="checkbox" id="filterEnabled" 
                                   ${filterRules.enabled !== false ? 'checked' : ''}>
                            <label for="filterEnabled">启用过滤规则</label>
                        </div>
                    </div>
                </div>

                <!-- Notification Settings -->
                <div class="settings-card">
                    <div class="card-header">🔔 通知设置</div>
                    
                    <div class="form-group">
                        <div class="checkbox-group">
                            <input type="checkbox" id="browserNotifications" 
                                   ${notifications.browser_notifications ? 'checked' : ''}>
                            <label for="browserNotifications">启用浏览器通知</label>
                        </div>
                    </div>

                    <div class="form-group">
                        <div class="checkbox-group">
                            <input type="checkbox" id="emailNotifications" 
                                   ${notifications.email_notifications ? 'checked' : ''}>
                            <label for="emailNotifications">启用邮件通知</label>
                        </div>
                    </div>

                    <div class="form-group">
                        <label class="form-label">邮件地址</label>
                        <input type="email" class="form-input" id="emailAddress" 
                               value="${notifications.email_address || ''}" 
                               placeholder="your@email.com">
                    </div>

                    <div class="form-group">
                        <label class="form-label">邮件通知频率</label>
                        <select class="form-select" id="emailFrequency">
                            <option value="realtime" ${notifications.email_frequency === 'realtime' ? 'selected' : ''}>实时</option>
                            <option value="hourly" ${notifications.email_frequency === 'hourly' ? 'selected' : ''}>每小时</option>
                            <option value="daily" ${notifications.email_frequency === 'daily' ? 'selected' : ''}>每天</option>
                        </select>
                    </div>
                </div>

                <!-- Interface Settings -->
                <div class="settings-card">
                    <div class="card-header">🎨 界面设置</div>
                    
                    <div class="form-group">
                        <label class="form-label">每页显示数量</label>
                        <select class="form-select" id="itemsPerPage">
                            <option value="10" ${preferences.items_per_page === 10 ? 'selected' : ''}>10条</option>
                            <option value="20" ${preferences.items_per_page === 20 ? 'selected' : ''}>20条</option>
                            <option value="50" ${preferences.items_per_page === 50 ? 'selected' : ''}>50条</option>
                            <option value="100" ${preferences.items_per_page === 100 ? 'selected' : ''}>100条</option>
                        </select>
                    </div>

                    <div class="form-group">
                        <label class="form-label">默认排序方式</label>
                        <select class="form-select" id="defaultSort">
                            <option value="time_desc" ${preferences.default_sort === 'time_desc' ? 'selected' : ''}>时间降序</option>
                            <option value="time_asc" ${preferences.default_sort === 'time_asc' ? 'selected' : ''}>时间升序</option>
                            <option value="score_desc" ${preferences.default_sort === 'score_desc' ? 'selected' : ''}>评分降序</option>
                            <option value="site" ${preferences.default_sort === 'site' ? 'selected' : ''}>按站点</option>
                        </select>
                    </div>

                    <div class="form-group">
                        <label class="form-label">视图模式</label>
                        <select class="form-select" id="defaultView">
                            <option value="list" ${preferences.default_view === 'list' ? 'selected' : ''}>列表视图</option>
                            <option value="card" ${preferences.default_view === 'card' ? 'selected' : ''}>卡片视图</option>
                            <option value="compact" ${preferences.default_view === 'compact' ? 'selected' : ''}>紧凑视图</option>
                        </select>
                    </div>
                </div>

                <!-- Save Button -->
                <div class="settings-card">
                    <div class="save-section">
                        <button class="btn btn-secondary" onclick="window.location.href='/'">取消</button>
                        <button class="btn btn-primary" onclick="saveSettings()">保存设置</button>
                    </div>
                </div>
            `;

            // Add enter key listeners
            document.getElementById('blacklistInput').addEventListener('keypress', (e) => {
                if (e.key === 'Enter') addBlacklistKeyword();
            });
            document.getElementById('whitelistInput').addEventListener('keypress', (e) => {
                if (e.key === 'Enter') addWhitelistKeyword();
            });
        }

        // Add blacklist keyword
        function addBlacklistKeyword() {
            const input = document.getElementById('blacklistInput');
            const keyword = input.value.trim();
            
            if (keyword && !blacklistKeywords.includes(keyword)) {
                blacklistKeywords.push(keyword);
                input.value = '';
                updateKeywordList('blacklist');
            }
        }

        // Remove blacklist keyword
        function removeBlacklistKeyword(keyword) {
            blacklistKeywords = blacklistKeywords.filter(kw => kw !== keyword);
            updateKeywordList('blacklist');
        }

        // Add whitelist keyword
        function addWhitelistKeyword() {
            const input = document.getElementById('whitelistInput');
            const keyword = input.value.trim();
            
            if (keyword && !whitelistKeywords.includes(keyword)) {
                whitelistKeywords.push(keyword);
                input.value = '';
                updateKeywordList('whitelist');
            }
        }

        // Remove whitelist keyword
        function removeWhitelistKeyword(keyword) {
            whitelistKeywords = whitelistKeywords.filter(kw => kw !== keyword);
            updateKeywordList('whitelist');
        }

        // Update keyword list display
        function updateKeywordList(type) {
            const container = document.getElementById(type === 'blacklist' ? 'blacklistContainer' : 'whitelistContainer');
            const keywords = type === 'blacklist' ? blacklistKeywords : whitelistKeywords;
            const removeFunc = type === 'blacklist' ? 'removeBlacklistKeyword' : 'removeWhitelistKeyword';
            
            container.innerHTML = keywords.map(kw => `
                <span class="keyword-tag">
                    ${kw}
                    <span class="keyword-remove" onclick="${removeFunc}('${kw}')">×</span>
                </span>
            `).join('');
        }

        // Save settings
        async function saveSettings() {
            try {
                // Save filter rules
                await fetch(`${API_BASE}/api/user/filter-rules`, {
                    method: 'PUT',
                    headers: {
                        'Authorization': `Bearer ${currentToken}`,
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        blacklist_keywords: blacklistKeywords,
                        whitelist_keywords: whitelistKeywords,
                        min_score: parseFloat(document.getElementById('minScore').value),
                        enabled: document.getElementById('filterEnabled').checked
                    })
                });

                // Save notification settings
                await fetch(`${API_BASE}/api/user/preferences/notifications`, {
                    method: 'PUT',
                    headers: {
                        'Authorization': `Bearer ${currentToken}`,
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        browser_notifications: document.getElementById('browserNotifications').checked,
                        email_notifications: document.getElementById('emailNotifications').checked,
                        email_address: document.getElementById('emailAddress').value,
                        email_frequency: document.getElementById('emailFrequency').value
                    })
                });

                // Save preferences
                await fetch(`${API_BASE}/api/user/preferences`, {
                    method: 'PUT',
                    headers: {
                        'Authorization': `Bearer ${currentToken}`,
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        items_per_page: parseInt(document.getElementById('itemsPerPage').value),
                        default_sort: document.getElementById('defaultSort').value,
                        default_view: document.getElementById('defaultView').value
                    })
                });

                showToast('设置已保存', 'success');
                setTimeout(() => window.location.href = '/', 1500);
            } catch (error) {
                console.error('Failed to save settings:', error);
                showToast('保存失败', 'error');
            }
        }

        // Show toast
        function showToast(message, type = 'success') {
            const toast = document.getElementById('toast');
            toast.textContent = message;
            toast.className = `toast ${type} show`;

            setTimeout(() => {
                toast.classList.remove('show');
            }, 2000);
        }

        // Get cookie helper
        function getCookie(name) {
            const value = `; ${document.cookie}`;
            const parts = value.split(`; ${name}=`);
            if (parts.length === 2) return parts.pop().split(';').shift();
            return null;
        }

        // Update theme toggle button icon
        function updateThemeIcon() {
            if (!window.ThemeManager) return;
            
            const theme = window.ThemeManager.getTheme();
            const effectiveTheme = window.ThemeManager.getEffectiveTheme();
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
    </script>
</body>
</html>"""
