"""Site Configuration Web Page

Provides HTML for the site configuration management interface.
"""


def get_site_config_page_html() -> str:
    """Generate HTML for site configuration page."""
    return '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>站点配置管理 - LinuxDo Monitor</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        :root {
            --bg-primary: #ffffff;
            --bg-secondary: #f8f9fa;
            --bg-tertiary: #e9ecef;
            --text-primary: #212529;
            --text-secondary: #6c757d;
            --border-color: #dee2e6;
            --primary-color: #007bff;
            --primary-hover: #0056b3;
            --success-color: #28a745;
            --danger-color: #dc3545;
            --warning-color: #ffc107;
            --info-color: #17a2b8;
            --shadow: 0 2px 4px rgba(0,0,0,0.1);
            --shadow-hover: 0 4px 8px rgba(0,0,0,0.15);
        }

        [data-theme="dark"] {
            --bg-primary: #1a1a1a;
            --bg-secondary: #2d2d2d;
            --bg-tertiary: #3d3d3d;
            --text-primary: #e9ecef;
            --text-secondary: #adb5bd;
            --border-color: #495057;
            --shadow: 0 2px 4px rgba(0,0,0,0.3);
            --shadow-hover: 0 4px 8px rgba(0,0,0,0.4);
        }

        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            background: var(--bg-secondary);
            color: var(--text-primary);
            line-height: 1.6;
            transition: background-color 0.3s, color 0.3s;
        }

        .container {
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
        }

        .header {
            background: var(--bg-primary);
            padding: 20px;
            border-radius: 8px;
            box-shadow: var(--shadow);
            margin-bottom: 20px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 15px;
        }

        .header h1 {
            font-size: 24px;
            color: var(--text-primary);
        }

        .header-actions {
            display: flex;
            gap: 10px;
            flex-wrap: wrap;
        }

        .btn {
            padding: 10px 20px;
            border: none;
            border-radius: 6px;
            cursor: pointer;
            font-size: 14px;
            font-weight: 500;
            transition: all 0.3s;
            text-decoration: none;
            display: inline-flex;
            align-items: center;
            gap: 5px;
        }

        .btn:hover {
            transform: translateY(-2px);
            box-shadow: var(--shadow-hover);
        }

        .btn-primary {
            background: var(--primary-color);
            color: white;
        }

        .btn-primary:hover {
            background: var(--primary-hover);
        }

        .btn-success {
            background: var(--success-color);
            color: white;
        }

        .btn-secondary {
            background: var(--text-secondary);
            color: white;
        }

        .btn-small {
            padding: 5px 10px;
            font-size: 12px;
        }

        .theme-toggle {
            width: 40px;
            height: 40px;
            border-radius: 50%;
            background: var(--bg-tertiary);
            border: 2px solid var(--border-color);
            cursor: pointer;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 20px;
            transition: all 0.3s;
        }

        .theme-toggle:hover {
            transform: scale(1.1);
        }

        .sites-grid {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(400px, 1fr));
            gap: 20px;
        }

        .site-card {
            background: var(--bg-primary);
            border-radius: 8px;
            padding: 20px;
            box-shadow: var(--shadow);
            transition: all 0.3s;
        }

        .site-card:hover {
            box-shadow: var(--shadow-hover);
            transform: translateY(-2px);
        }

        .site-card-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 15px;
            padding-bottom: 15px;
            border-bottom: 2px solid var(--border-color);
        }

        .site-name {
            font-size: 18px;
            font-weight: 600;
            color: var(--text-primary);
        }

        .toggle-switch {
            position: relative;
            display: inline-block;
            width: 50px;
            height: 24px;
        }

        .toggle-switch input {
            opacity: 0;
            width: 0;
            height: 0;
        }

        .slider {
            position: absolute;
            cursor: pointer;
            top: 0;
            left: 0;
            right: 0;
            bottom: 0;
            background-color: var(--text-secondary);
            transition: 0.4s;
            border-radius: 24px;
        }

        .slider:before {
            position: absolute;
            content: "";
            height: 18px;
            width: 18px;
            left: 3px;
            bottom: 3px;
            background-color: white;
            transition: 0.4s;
            border-radius: 50%;
        }

        input:checked + .slider {
            background-color: var(--success-color);
        }

        input:checked + .slider:before {
            transform: translateX(26px);
        }

        .form-group {
            margin-bottom: 15px;
        }

        .form-group label {
            display: block;
            margin-bottom: 5px;
            font-weight: 500;
            color: var(--text-secondary);
            font-size: 13px;
        }

        .form-control {
            width: 100%;
            padding: 8px 12px;
            border: 1px solid var(--border-color);
            border-radius: 4px;
            font-size: 14px;
            background: var(--bg-secondary);
            color: var(--text-primary);
            transition: all 0.3s;
        }

        .form-control:focus {
            outline: none;
            border-color: var(--primary-color);
            box-shadow: 0 0 0 3px rgba(0, 123, 255, 0.1);
        }

        textarea.form-control {
            resize: vertical;
            min-height: 60px;
            font-family: inherit;
        }

        .keyword-tags {
            display: flex;
            flex-wrap: wrap;
            gap: 5px;
            margin-top: 5px;
        }

        .keyword-tag {
            background: var(--primary-color);
            color: white;
            padding: 4px 8px;
            border-radius: 4px;
            font-size: 12px;
            display: inline-flex;
            align-items: center;
            gap: 5px;
        }

        .keyword-tag-remove {
            cursor: pointer;
            font-weight: bold;
        }

        .card-actions {
            display: flex;
            gap: 10px;
            margin-top: 15px;
            padding-top: 15px;
            border-top: 1px solid var(--border-color);
        }

        .toast {
            position: fixed;
            top: 20px;
            right: 20px;
            padding: 15px 20px;
            border-radius: 8px;
            box-shadow: var(--shadow-hover);
            z-index: 1000;
            animation: slideIn 0.3s ease-out;
            max-width: 400px;
        }

        @keyframes slideIn {
            from {
                transform: translateX(400px);
                opacity: 0;
            }
            to {
                transform: translateX(0);
                opacity: 1;
            }
        }

        .toast-success {
            background: var(--success-color);
            color: white;
        }

        .toast-error {
            background: var(--danger-color);
            color: white;
        }

        .toast-info {
            background: var(--info-color);
            color: white;
        }

        .loading {
            display: none;
            position: fixed;
            top: 50%;
            left: 50%;
            transform: translate(-50%, -50%);
            background: var(--bg-primary);
            padding: 30px;
            border-radius: 8px;
            box-shadow: var(--shadow-hover);
            z-index: 999;
        }

        .loading.active {
            display: block;
        }

        .spinner {
            border: 4px solid var(--border-color);
            border-top: 4px solid var(--primary-color);
            border-radius: 50%;
            width: 40px;
            height: 40px;
            animation: spin 1s linear infinite;
            margin: 0 auto;
        }

        @keyframes spin {
            0% { transform: rotate(0deg); }
            100% { transform: rotate(360deg); }
        }

        .empty-state {
            text-align: center;
            padding: 60px 20px;
            color: var(--text-secondary);
        }

        .empty-state-icon {
            font-size: 64px;
            margin-bottom: 20px;
        }

        @media (max-width: 768px) {
            .sites-grid {
                grid-template-columns: 1fr;
            }

            .header {
                flex-direction: column;
                align-items: flex-start;
            }

            .header-actions {
                width: 100%;
            }

            .btn {
                flex: 1;
            }
        }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <div>
                <h1>站点配置管理</h1>
            </div>
            <div class="header-actions">
                <button class="btn btn-success" onclick="reloadConfigs()">🔄 重新加载配置</button>
                <a href="/admin" class="btn btn-secondary">← 返回管理面板</a>
                <button class="theme-toggle" onclick="toggleTheme()" title="切换主题">🌙</button>
            </div>
        </div>

        <div id="sitesContainer" class="sites-grid">
            <!-- Sites will be loaded here -->
        </div>

        <div id="emptyState" class="empty-state" style="display: none;">
            <div class="empty-state-icon">📋</div>
            <h2>暂无站点配置</h2>
            <p>请检查配置文件或添加新的站点配置</p>
        </div>
    </div>

    <div id="loading" class="loading">
        <div class="spinner"></div>
        <p style="margin-top: 15px; text-align: center;">处理中...</p>
    </div>

    <script>
        let siteConfigs = {};

        // Helper function to get fetch headers with optional auth
        function getAuthHeaders() {
            const headers = {
                'Content-Type': 'application/json'
            };
            
            const authToken = localStorage.getItem('auth_token');
            if (authToken && authToken !== 'null' && authToken !== 'undefined' && authToken !== '') {
                headers['Authorization'] = `Bearer ${authToken}`;
            }
            
            return headers;
        }

        // Theme management
        function initTheme() {
            const theme = localStorage.getItem('theme') || 'light';
            document.documentElement.setAttribute('data-theme', theme);
            updateThemeIcon(theme);
        }

        function toggleTheme() {
            const currentTheme = document.documentElement.getAttribute('data-theme');
            const newTheme = currentTheme === 'dark' ? 'light' : 'dark';
            document.documentElement.setAttribute('data-theme', newTheme);
            localStorage.setItem('theme', newTheme);
            updateThemeIcon(newTheme);
        }

        function updateThemeIcon(theme) {
            const toggle = document.querySelector('.theme-toggle');
            toggle.textContent = theme === 'dark' ? '☀️' : '🌙';
        }

        // Toast notifications
        function showToast(message, type = 'success') {
            const toast = document.createElement('div');
            toast.className = `toast toast-${type}`;
            toast.textContent = message;
            document.body.appendChild(toast);

            setTimeout(() => {
                toast.remove();
            }, 3000);
        }

        // Loading indicator
        function showLoading() {
            document.getElementById('loading').classList.add('active');
        }

        function hideLoading() {
            document.getElementById('loading').classList.remove('active');
        }

        // Load site configurations
        async function loadSiteConfigs() {
            showLoading();
            try {
                const response = await fetch('/api/admin/site-configs', {
                    headers: getAuthHeaders(),
                    credentials: 'same-origin'
                });

                if (!response.ok) {
                    throw new Error(`HTTP error! status: ${response.status}`);
                }

                const result = await response.json();
                siteConfigs = result.data;

                renderSites();
            } catch (error) {
                console.error('Failed to load site configs:', error);
                showToast('加载站点配置失败: ' + error.message, 'error');
                document.getElementById('emptyState').style.display = 'block';
            } finally {
                hideLoading();
            }
        }

        // Render sites
        function renderSites() {
            const container = document.getElementById('sitesContainer');
            const emptyState = document.getElementById('emptyState');

            if (Object.keys(siteConfigs).length === 0) {
                container.innerHTML = '';
                emptyState.style.display = 'block';
                return;
            }

            emptyState.style.display = 'none';
            container.innerHTML = '';

            Object.entries(siteConfigs).forEach(([siteName, config]) => {
                const card = createSiteCard(siteName, config);
                container.appendChild(card);
            });
        }

        // Create site card
        function createSiteCard(siteName, config) {
            const card = document.createElement('div');
            card.className = 'site-card';
            card.id = `site-${siteName}`;

            const keywords = config.ai_keywords || [];
            const keywordTags = keywords.map(kw =>
                `<span class="keyword-tag">${escapeHtml(kw)} <span class="keyword-tag-remove" onclick="removeKeyword('${siteName}', '${escapeHtml(kw)}')">×</span></span>`
            ).join('');

            card.innerHTML = `
                <div class="site-card-header">
                    <div class="site-name">${escapeHtml(siteName)}</div>
                    <label class="toggle-switch">
                        <input type="checkbox" ${config.enabled ? 'checked' : ''}
                               onchange="toggleSiteEnabled('${siteName}', this.checked)">
                        <span class="slider"></span>
                    </label>
                </div>

                <div class="form-group">
                    <label>基础URL</label>
                    <input type="text" class="form-control" value="${escapeHtml(config.base_url || '')}"
                           onchange="updateConfig('${siteName}', 'base_url', this.value)">
                </div>

                <div class="form-group">
                    <label>AI筛选提示词</label>
                    <textarea class="form-control"
                              onchange="updateConfig('${siteName}', 'interest_prompt', this.value)">${escapeHtml(config.interest_prompt || '')}</textarea>
                </div>

                <div class="form-group">
                    <label>AI关键词</label>
                    <div class="keyword-tags" id="keywords-${siteName}">
                        ${keywordTags}
                    </div>
                    <input type="text" class="form-control" placeholder="输入关键词后按回车"
                           id="keyword-input-${siteName}"
                           onkeypress="handleKeywordInput(event, '${siteName}')">
                </div>

                <div class="form-group">
                    <label>每次处理帖子数</label>
                    <input type="number" class="form-control" value="${config.max_posts_per_run || 30}"
                           onchange="updateConfig('${siteName}', 'max_posts_per_run', parseInt(this.value))">
                </div>

                <div class="form-group">
                    <label>
                        <input type="checkbox" ${config.ai_reply_enabled ? 'checked' : ''}
                               onchange="updateConfig('${siteName}', 'ai_reply_enabled', this.checked)">
                        启用AI自动回复
                    </label>
                </div>

                <div class="card-actions">
                    <button class="btn btn-primary btn-small" onclick="saveSiteConfig('${siteName}')">💾 保存配置</button>
                    <button class="btn btn-secondary btn-small" onclick="resetSiteConfig('${siteName}')">↺ 重置</button>
                </div>
            `;

            return card;
        }

        // Toggle site enabled
        async function toggleSiteEnabled(siteName, enabled) {
            try {
                await updateSiteConfig(siteName, { enabled });
                showToast(`${siteName} 已${enabled ? '启用' : '禁用'}`, 'success');
            } catch (error) {
                console.error('Failed to toggle site:', error);
                showToast('更新失败: ' + error.message, 'error');
                // Revert checkbox
                const checkbox = document.querySelector(`#site-${siteName} input[type="checkbox"]`);
                checkbox.checked = !enabled;
            }
        }

        // Update config field
        function updateConfig(siteName, field, value) {
            if (!siteConfigs[siteName]) {
                siteConfigs[siteName] = {};
            }
            siteConfigs[siteName][field] = value;
        }

        // Handle keyword input
        function handleKeywordInput(event, siteName) {
            if (event.key === 'Enter') {
                event.preventDefault();
                const input = event.target;
                const keyword = input.value.trim();

                if (keyword) {
                    if (!siteConfigs[siteName].ai_keywords) {
                        siteConfigs[siteName].ai_keywords = [];
                    }
                    if (!siteConfigs[siteName].ai_keywords.includes(keyword)) {
                        siteConfigs[siteName].ai_keywords.push(keyword);

                        // Add tag
                        const container = document.getElementById(`keywords-${siteName}`);
                        const tag = document.createElement('span');
                        tag.className = 'keyword-tag';
                        tag.innerHTML = `${escapeHtml(keyword)} <span class="keyword-tag-remove" onclick="removeKeyword('${siteName}', '${escapeHtml(keyword)}')">×</span>`;
                        container.appendChild(tag);
                    }
                    input.value = '';
                }
            }
        }

        // Remove keyword
        function removeKeyword(siteName, keyword) {
            if (siteConfigs[siteName] && siteConfigs[siteName].ai_keywords) {
                siteConfigs[siteName].ai_keywords = siteConfigs[siteName].ai_keywords.filter(k => k !== keyword);

                // Re-render keywords
                const container = document.getElementById(`keywords-${siteName}`);
                const tags = siteConfigs[siteName].ai_keywords.map(kw =>
                    `<span class="keyword-tag">${escapeHtml(kw)} <span class="keyword-tag-remove" onclick="removeKeyword('${siteName}', '${escapeHtml(kw)}')">×</span></span>`
                ).join('');
                container.innerHTML = tags;
            }
        }

        // Save site config
        async function saveSiteConfig(siteName) {
            showLoading();
            try {
                await updateSiteConfig(siteName, siteConfigs[siteName]);
                showToast(`${siteName} 配置已保存`, 'success');
            } catch (error) {
                console.error('Failed to save config:', error);
                showToast('保存失败: ' + error.message, 'error');
            } finally {
                hideLoading();
            }
        }

        // Update site config via API
        async function updateSiteConfig(siteName, updates) {
            const response = await fetch(`/api/admin/sites/${siteName}/config`, {
                method: 'PUT',
                headers: getAuthHeaders(),
                credentials: 'same-origin',
                body: JSON.stringify(updates)
            });

            if (!response.ok) {
                const error = await response.json();
                throw new Error(error.error || 'Update failed');
            }

            return await response.json();
        }

        // Reset site config
        function resetSiteConfig(siteName) {
            if (confirm(`确定要重置 ${siteName} 的配置吗？`)) {
                loadSiteConfigs();
            }
        }

        // Reload configs
        async function reloadConfigs() {
            showLoading();
            try {
                const response = await fetch('/api/admin/site-configs/reload', {
                    method: 'POST',
                    headers: getAuthHeaders(),
                    credentials: 'same-origin'
                });

                if (!response.ok) {
                    throw new Error(`HTTP error! status: ${response.status}`);
                }

                const result = await response.json();
                showToast('配置已重新加载', 'success');
                await loadSiteConfigs();
            } catch (error) {
                console.error('Failed to reload configs:', error);
                showToast('重新加载失败: ' + error.message, 'error');
            } finally {
                hideLoading();
            }
        }

        // Utility: Escape HTML
        function escapeHtml(text) {
            const div = document.createElement('div');
            div.textContent = text;
            return div.innerHTML;
        }

        // Initialize
        document.addEventListener('DOMContentLoaded', () => {
            initTheme();
            loadSiteConfigs();
        });
    </script>
</body>
</html>
'''.strip()
