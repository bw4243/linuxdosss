"""Frontend HTML templates for the web API."""


def get_mobile_frontend_html() -> str:
    """Get the mobile-friendly frontend HTML with embedded CSS and JavaScript."""
    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
    <meta name="apple-mobile-web-app-capable" content="yes">
    <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
    <title>LinuxDo 监控 - 推送消息</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }

        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding-bottom: 60px;
        }

        .container {
            max-width: 100%;
            margin: 0 auto;
        }

        /* Header */
        .header {
            background: rgba(255, 255, 255, 0.95);
            backdrop-filter: blur(10px);
            padding: 12px 16px;
            box-shadow: 0 2px 10px rgba(0, 0, 0, 0.1);
            z-index: 100;
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 12px;
        }

        .header-title {
            font-size: 18px;
            font-weight: 600;
            color: #333;
            flex: 1;
            min-width: 0;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }

        .header-subtitle {
            display: none;
        }

        /* User Status */
        .user-status {
            display: flex;
            align-items: center;
            gap: 6px;
            font-size: 13px;
            color: #333;
        }

        .user-avatar {
            width: 28px;
            height: 28px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            color: white;
            font-weight: 600;
            font-size: 12px;
            flex-shrink: 0;
        }

        .user-info {
            display: none;
        }

        .auth-buttons {
            display: flex;
            gap: 6px;
            align-items: center;
        }

        .auth-btn {
            padding: 6px 12px;
            border: none;
            background: rgba(102, 126, 234, 0.1);
            color: #667eea;
            border-radius: 6px;
            font-size: 13px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.2s ease;
            text-decoration: none;
            display: flex;
            align-items: center;
            gap: 4px;
            white-space: nowrap;
        }

        .auth-btn:active {
            transform: scale(0.95);
        }

        .auth-btn.logout {
            background: rgba(220, 53, 69, 0.1);
            color: #dc3545;
        }

        /* Stats Bar */
        .stats-bar {
            display: flex;
            gap: 8px;
            padding: 12px 16px;
            background: rgba(255, 255, 255, 0.9);
            overflow-x: auto;
            -webkit-overflow-scrolling: touch;
        }

        .stat-card {
            flex: 0 0 auto;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 12px 16px;
            border-radius: 12px;
            min-width: 100px;
            text-align: center;
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
        }

        .stat-value {
            font-size: 24px;
            font-weight: 700;
            margin-bottom: 4px;
        }

        .stat-label {
            font-size: 12px;
            opacity: 0.9;
        }

        /* Filter Bar */
        .filter-bar {
            padding: 12px 16px;
            background: rgba(255, 255, 255, 0.9);
            display: flex;
            gap: 8px;
            overflow-x: auto;
            -webkit-overflow-scrolling: touch;
        }

        .filter-btn {
            flex: 0 0 auto;
            padding: 8px 16px;
            border: 2px solid #667eea;
            background: white;
            color: #667eea;
            border-radius: 20px;
            font-size: 14px;
            font-weight: 500;
            cursor: pointer;
            transition: all 0.3s ease;
            white-space: nowrap;
        }

        .filter-btn.active {
            background: #667eea;
            color: white;
        }

        .filter-btn:active {
            transform: scale(0.95);
        }

        /* Notifications List */
        .notifications-list {
            padding: 16px;
        }

        .notification-card {
            background: white;
            border-radius: 16px;
            padding: 16px;
            margin-bottom: 12px;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
            transition: transform 0.2s ease, box-shadow 0.2s ease;
        }

        .notification-card:active {
            transform: scale(0.98);
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
        }

        .notification-header {
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            margin-bottom: 8px;
        }

        .site-badge {
            display: inline-block;
            padding: 4px 10px;
            border-radius: 12px;
            font-size: 11px;
            font-weight: 600;
            text-transform: uppercase;
        }

        .site-badge.linuxdo {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
        }

        .site-badge.zuanke8 {
            background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);
            color: white;
        }

        .site-badge.xianbao {
            background: linear-gradient(135deg, #fa709a 0%, #fee140 100%);
            color: white;
        }

        .notification-time {
            font-size: 12px;
            color: #999;
        }

        .notification-title {
            font-size: 16px;
            font-weight: 600;
            color: #333;
            margin-bottom: 8px;
            line-height: 1.4;
            word-break: break-word;
        }

        .notification-meta {
            display: flex;
            gap: 12px;
            margin-bottom: 12px;
            flex-wrap: wrap;
        }

        .meta-item {
            display: flex;
            align-items: center;
            gap: 4px;
            font-size: 13px;
            color: #666;
        }

        .score-badge {
            display: inline-flex;
            align-items: center;
            gap: 4px;
            padding: 4px 8px;
            background: linear-gradient(135deg, #ffeaa7 0%, #fdcb6e 100%);
            color: #333;
            border-radius: 8px;
            font-size: 12px;
            font-weight: 600;
        }

        .notification-reason {
            font-size: 13px;
            color: #666;
            margin-bottom: 12px;
            padding: 8px 12px;
            background: #f8f9fa;
            border-radius: 8px;
            border-left: 3px solid #667eea;
        }

        .notification-actions {
            display: flex;
            gap: 8px;
        }

        .action-btn {
            flex: 1;
            padding: 10px;
            border: none;
            border-radius: 10px;
            font-size: 14px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.2s ease;
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 6px;
        }

        .btn-primary {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
        }

        .btn-secondary {
            background: #f8f9fa;
            color: #333;
            border: 1px solid #e0e0e0;
        }

        .action-btn:active {
            transform: scale(0.95);
        }

        /* Loading */
        .loading {
            text-align: center;
            padding: 40px 20px;
            color: white;
        }

        .loading-spinner {
            width: 40px;
            height: 40px;
            border: 4px solid rgba(255, 255, 255, 0.3);
            border-top-color: white;
            border-radius: 50%;
            animation: spin 1s linear infinite;
            margin: 0 auto 16px;
        }

        @keyframes spin {
            to { transform: rotate(360deg); }
        }

        /* Empty State */
        .empty-state {
            text-align: center;
            padding: 60px 20px;
            color: white;
        }

        .empty-icon {
            font-size: 60px;
            margin-bottom: 16px;
            opacity: 0.8;
        }

        .empty-text {
            font-size: 18px;
            font-weight: 500;
            margin-bottom: 8px;
        }

        .empty-subtext {
            font-size: 14px;
            opacity: 0.8;
        }

        /* Toast Notification */
        .toast {
            position: fixed;
            bottom: 80px;
            left: 50%;
            transform: translateX(-50%) translateY(100px);
            background: rgba(0, 0, 0, 0.85);
            color: white;
            padding: 12px 24px;
            border-radius: 24px;
            font-size: 14px;
            font-weight: 500;
            z-index: 1000;
            opacity: 0;
            transition: all 0.3s ease;
            backdrop-filter: blur(10px);
        }

        .toast.show {
            transform: translateX(-50%) translateY(0);
            opacity: 1;
        }

        /* Refresh Button */
        .refresh-btn {
            position: fixed;
            bottom: 80px;
            right: 20px;
            width: 50px;
            height: 50px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            border: none;
            border-radius: 50%;
            font-size: 20px;
            cursor: pointer;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.2);
            transition: all 0.3s ease;
            z-index: 99;
        }

        .refresh-btn:active {
            transform: scale(0.9);
        }

        .refresh-btn.spinning {
            animation: spin 1s linear infinite;
        }

        /* Load More */
        .load-more-btn {
            display: block;
            width: calc(100% - 32px);
            margin: 16px auto;
            padding: 12px;
            background: rgba(255, 255, 255, 0.9);
            color: #667eea;
            border: 2px solid #667eea;
            border-radius: 12px;
            font-size: 14px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.2s ease;
        }

        .load-more-btn:active {
            transform: scale(0.98);
        }

        .load-more-btn:disabled {
            opacity: 0.5;
            cursor: not-allowed;
        }

        /* Search Bar */
        .search-bar {
            padding: 12px 16px;
            background: rgba(255, 255, 255, 0.9);
        }

        .search-container {
            position: relative;
        }

        .search-input {
            width: 100%;
            padding: 12px 40px 12px 16px;
            border: 2px solid #667eea;
            border-radius: 12px;
            font-size: 14px;
            background: white;
        }

        .search-input:focus {
            outline: none;
            box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.2);
        }

        .search-icon {
            position: absolute;
            right: 12px;
            top: 50%;
            transform: translateY(-50%);
            font-size: 18px;
            color: #667eea;
        }

        /* Toolbar */
        .toolbar {
            padding: 12px 16px;
            background: rgba(255, 255, 255, 0.9);
            display: flex;
            gap: 8px;
            flex-wrap: wrap;
        }

        .toolbar-btn {
            flex: 1;
            min-width: 100px;
            padding: 10px 16px;
            border: 2px solid #667eea;
            background: white;
            color: #667eea;
            border-radius: 10px;
            font-size: 13px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.2s ease;
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 6px;
        }

        .toolbar-btn:active {
            transform: scale(0.95);
        }

        .toolbar-btn.active {
            background: #667eea;
            color: white;
        }

        /* Priority Star */
        .priority-star {
            font-size: 20px;
            cursor: pointer;
            transition: all 0.2s ease;
            user-select: none;
        }

        .priority-star.important {
            color: #ffd700;
            text-shadow: 0 0 10px rgba(255, 215, 0, 0.5);
        }

        .priority-star:active {
            transform: scale(1.2);
        }

        /* Advanced Search Modal */
        .modal {
            display: none;
            position: fixed;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            background: rgba(0, 0, 0, 0.5);
            z-index: 1000;
            align-items: center;
            justify-content: center;
        }

        .modal.show {
            display: flex;
        }

        .modal-content {
            background: white;
            border-radius: 16px;
            padding: 24px;
            max-width: 90%;
            width: 400px;
            max-height: 80vh;
            overflow-y: auto;
        }

        .modal-header {
            font-size: 18px;
            font-weight: 600;
            margin-bottom: 16px;
            color: #333;
        }

        .form-group {
            margin-bottom: 16px;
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
            padding: 10px 12px;
            border: 2px solid #e0e0e0;
            border-radius: 8px;
            font-size: 14px;
        }

        .form-input:focus {
            outline: none;
            border-color: #667eea;
        }

        .modal-footer {
            display: flex;
            gap: 12px;
            margin-top: 20px;
        }

        .btn-modal {
            flex: 1;
            padding: 12px;
            border: none;
            border-radius: 10px;
            font-size: 14px;
            font-weight: 600;
            cursor: pointer;
        }

        .btn-modal-primary {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
        }

        .btn-modal-secondary {
            background: #f0f0f0;
            color: #333;
        }
    </style>
</head>
<body>
    <div class="container">
        <!-- Header -->
        <div class="header">
            <div class="header-title">📱 LinuxDo 监控</div>
            <div id="userStatusArea" class="user-status" style="display: none;"></div>
            <div id="authButtons" class="auth-buttons" style="display: none;">
                <a href="/login" class="auth-btn">🔑</a>
            </div>
        </div>

        <!-- Stats Bar -->
        <div class="stats-bar" id="statsBar">
            <div class="stat-card">
                <div class="stat-value" id="totalCount">-</div>
                <div class="stat-label">总推送</div>
            </div>
            <div class="stat-card">
                <div class="stat-value" id="todayCount">-</div>
                <div class="stat-label">今日推送</div>
            </div>
            <div class="stat-card">
                <div class="stat-value" id="siteCount">-</div>
                <div class="stat-label">监控站点</div>
            </div>
        </div>

        <!-- Search Bar -->
        <div class="search-bar">
            <div class="search-container">
                <input 
                    type="text" 
                    class="search-input" 
                    id="searchInput" 
                    placeholder="🔍 搜索消息标题或内容..."
                    onkeyup="handleSearch()"
                >
                <span class="search-icon">🔍</span>
            </div>
        </div>

        <!-- Toolbar -->
        <div class="toolbar">
            <button class="toolbar-btn" onclick="showAdvancedSearch()">
                🔎 高级搜索
            </button>
            <button class="toolbar-btn" id="importantFilterBtn" onclick="toggleImportantFilter()">
                ⭐ 重要消息
            </button>
            <button class="toolbar-btn" onclick="exportMessages()">
                📥 导出
            </button>
        </div>

        <!-- Filter Bar -->
        <div class="filter-bar" id="filterBar">
            <button class="filter-btn active" data-site="all">全部</button>
            <button class="filter-btn" data-site="linuxdo">LinuxDo</button>
            <button class="filter-btn" data-site="zuanke8">赚客吧</button>
            <button class="filter-btn" data-site="xianbao">线报屋</button>
        </div>

        <!-- Notifications List -->
        <div class="notifications-list" id="notificationsList">
            <div class="loading">
                <div class="loading-spinner"></div>
                <div>正在加载推送消息...</div>
            </div>
        </div>

        <!-- Refresh Button -->
        <button class="refresh-btn" id="refreshBtn" title="刷新">
            🔄
        </button>
    </div>

    <!-- Toast -->
    <div class="toast" id="toast"></div>

    <!-- Advanced Search Modal -->
    <div class="modal" id="advancedSearchModal">
        <div class="modal-content">
            <div class="modal-header">高级搜索</div>
            <form onsubmit="handleAdvancedSearch(event)">
                <div class="form-group">
                    <label class="form-label">关键词</label>
                    <input type="text" class="form-input" id="advSearchKeyword" placeholder="搜索标题或内容">
                </div>
                <div class="form-group">
                    <label class="form-label">开始日期</label>
                    <input type="date" class="form-input" id="advSearchStartDate">
                </div>
                <div class="form-group">
                    <label class="form-label">结束日期</label>
                    <input type="date" class="form-input" id="advSearchEndDate">
                </div>
                <div class="form-group">
                    <label class="form-label">站点</label>
                    <select class="form-input" id="advSearchSite">
                        <option value="">全部站点</option>
                        <option value="linuxdo">LinuxDo</option>
                        <option value="zuanke8">赚客吧</option>
                        <option value="xianbao">线报屋</option>
                    </select>
                </div>
                <div class="modal-footer">
                    <button type="button" class="btn-modal btn-modal-secondary" onclick="closeAdvancedSearch()">取消</button>
                    <button type="submit" class="btn-modal btn-modal-primary">搜索</button>
                </div>
            </form>
        </div>
    </div>

    <!-- Export Modal -->
    <div class="modal" id="exportModal">
        <div class="modal-content">
            <div class="modal-header">导出消息</div>
            <div class="form-group">
                <label class="form-label">选择格式</label>
                <div style="display: flex; gap: 12px;">
                    <button class="btn-modal btn-modal-primary" style="flex: 1;" onclick="doExport('csv')">
                        📊 CSV格式
                    </button>
                    <button class="btn-modal btn-modal-primary" style="flex: 1;" onclick="doExport('json')">
                        📄 JSON格式
                    </button>
                </div>
            </div>
            <div class="modal-footer">
                <button type="button" class="btn-modal btn-modal-secondary" onclick="closeExportModal()">取消</button>
            </div>
        </div>
    </div>

    <script>
        // Configuration
        const API_BASE = window.location.origin;
        const REFRESH_INTERVAL = 30000; // 30 seconds

        // State
        let currentSite = 'all';
        let currentOffset = 0;
        let hasMore = true;
        let isLoading = false;
        let autoRefreshTimer = null;
        let searchKeyword = '';
        let showImportantOnly = false;
        let advancedSearchParams = null;
        let currentToken = getCookie('session_token');

        // Initialize
        document.addEventListener('DOMContentLoaded', () => {
            checkAuthStatus();
            setupEventListeners();
            loadStats();
            loadNotifications();
            startAutoRefresh();
        });

        function setupEventListeners() {
            // Filter buttons
            document.querySelectorAll('.filter-btn').forEach(btn => {
                btn.addEventListener('click', () => {
                    document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
                    btn.classList.add('active');
                    currentSite = btn.dataset.site;
                    currentOffset = 0;
                    loadNotifications(true);
                });
            });

            // Refresh button
            document.getElementById('refreshBtn').addEventListener('click', () => {
                currentOffset = 0;
                loadNotifications(true);
            });

            // Infinite scroll
            window.addEventListener('scroll', () => {
                if (isLoading || !hasMore) return;

                const scrollTop = window.pageYOffset || document.documentElement.scrollTop;
                const scrollHeight = document.documentElement.scrollHeight;
                const clientHeight = document.documentElement.clientHeight;

                if (scrollTop + clientHeight >= scrollHeight - 500) {
                    loadNotifications(false);
                }
            });
        }

        async function loadStats() {
            try {
                // Add timeout to prevent hanging
                const controller = new AbortController();
                const timeoutId = setTimeout(() => controller.abort(), 8000); // 8s timeout

                const response = await fetch(`${API_BASE}/api/stats`, {
                    signal: controller.signal
                });
                clearTimeout(timeoutId);

                const data = await response.json();

                if (data.status === 'success') {
                    const stats = data.data;
                    document.getElementById('totalCount').textContent = stats.by_status?.notified || 0;
                    document.getElementById('todayCount').textContent = stats.last_24h?.notified || 0;
                    document.getElementById('siteCount').textContent = Object.keys(stats.by_site || {}).length;
                }
            } catch (error) {
                console.error('Failed to load stats:', error);
                // Don't show error to user, just log it
                // Stats bar will keep showing previous values or defaults
            }
        }

        async function loadNotifications(reset = false) {
            if (isLoading) return;
            isLoading = true;

            if (reset) {
                currentOffset = 0;
                hasMore = true;
            }

            const refreshBtn = document.getElementById('refreshBtn');
            refreshBtn.classList.add('spinning');

            try {
                const params = new URLSearchParams({
                    limit: '20',
                    offset: currentOffset.toString()
                });

                // Don't filter by status - show all posts (new, notified, etc.)
                // This allows users to see newly fetched posts immediately

                if (currentSite !== 'all') {
                    params.append('site', currentSite);
                }

                // Add timeout to prevent hanging
                const controller = new AbortController();
                const timeoutId = setTimeout(() => controller.abort(), 10000); // 10s timeout

                const response = await fetch(`${API_BASE}/api/notifications?${params}`, {
                    signal: controller.signal
                });
                clearTimeout(timeoutId);

                const data = await response.json();

                if (data.status === 'success') {
                    const notifications = data.data;
                    hasMore = data.pagination.has_more;

                    if (reset) {
                        renderNotifications(notifications, true);
                    } else {
                        renderNotifications(notifications, false);
                    }

                    currentOffset += notifications.length;

                    // Update last update time
                    const now = new Date();
                    document.getElementById('lastUpdate').textContent =
                        `最后更新: ${now.toLocaleTimeString('zh-CN')}`;
                } else {
                    showToast('加载失败: ' + data.error);
                }
            } catch (error) {
                console.error('Failed to load notifications:', error);
                if (error.name === 'AbortError') {
                    showToast('请求超时，请稍后重试');
                } else {
                    showToast('网络错误，请稍后重试');
                }
            } finally {
                isLoading = false;
                refreshBtn.classList.remove('spinning');
            }
        }

        function renderNotifications(notifications, reset = false) {
            const container = document.getElementById('notificationsList');

            if (reset) {
                container.innerHTML = '';
            }

            if (notifications.length === 0 && reset) {
                container.innerHTML = `
                    <div class="empty-state">
                        <div class="empty-icon">📭</div>
                        <div class="empty-text">暂无推送消息</div>
                        <div class="empty-subtext">当有新的相关内容时会显示在这里</div>
                    </div>
                `;
                return;
            }

            notifications.forEach(notif => {
                const card = createNotificationCard(notif);
                container.appendChild(card);
            });

            // Always remove existing load more button first
            const existingLoadMore = container.querySelector('.load-more-btn');
            if (existingLoadMore) {
                existingLoadMore.remove();
            }

            // Only add load more button if there are actually more items
            if (hasMore && notifications.length > 0) {
                const loadMoreBtn = document.createElement('button');
                loadMoreBtn.className = 'load-more-btn';
                loadMoreBtn.textContent = `加载更多 (还有 ${notifications.length > 0 ? '更多' : '0'} 条)`;
                loadMoreBtn.onclick = () => {
                    if (!isLoading) {
                        loadNotifications(false);
                    }
                };
                container.appendChild(loadMoreBtn);
            } else if (!hasMore && !reset) {
                // Show "no more" message
                const noMoreDiv = document.createElement('div');
                noMoreDiv.className = 'load-more-btn';
                noMoreDiv.style.opacity = '0.6';
                noMoreDiv.style.cursor = 'default';
                noMoreDiv.textContent = '已加载全部内容';
                noMoreDiv.onclick = null;
                container.appendChild(noMoreDiv);
            }
        }

        function createNotificationCard(notif) {
            const card = document.createElement('div');
            card.className = 'notification-card';

            const timeAgo = formatTimeAgo(parseServerDate(notif.matched_at));
            const isImportant = notif.is_important || false;

            card.innerHTML = `
                <div class="notification-header">
                    <div style="display: flex; align-items: center; gap: 8px;">
                        <span class="site-badge ${notif.site}">${notif.site_display}</span>
                        <span class="priority-star ${isImportant ? 'important' : ''}" 
                              onclick="togglePriority(${notif.id}, this)"
                              title="${isImportant ? '取消重要标记' : '标记为重要'}">
                            ${isImportant ? '⭐' : '☆'}
                        </span>
                    </div>
                    <span class="notification-time">${timeAgo}</span>
                </div>
                <div class="notification-title">${escapeHtml(notif.title)}</div>
                <div class="notification-meta">
                    <div class="meta-item">
                        <span class="score-badge">⭐ ${notif.score.toFixed(2)}</span>
                    </div>
                </div>
                <div class="notification-reason">
                    💡 ${escapeHtml(notif.reason)}
                </div>
                <div class="notification-actions">
                    <button class="action-btn btn-secondary" onclick="copyLink('${notif.url}')">
                        📋 复制链接
                    </button>
                    <button class="action-btn btn-primary" onclick="openLink('${notif.url}')">
                        🔗 打开
                    </button>
                </div>
            `;

            return card;
        }

        function copyLink(url) {
            if (navigator.clipboard) {
                navigator.clipboard.writeText(url).then(() => {
                    showToast('✅ 链接已复制');
                }).catch(() => {
                    fallbackCopy(url);
                });
            } else {
                fallbackCopy(url);
            }
        }

        function fallbackCopy(url) {
            const textarea = document.createElement('textarea');
            textarea.value = url;
            textarea.style.position = 'fixed';
            textarea.style.opacity = '0';
            document.body.appendChild(textarea);
            textarea.select();

            try {
                document.execCommand('copy');
                showToast('✅ 链接已复制');
            } catch (err) {
                showToast('❌ 复制失败，请手动复制');
            }

            document.body.removeChild(textarea);
        }

        function openLink(url) {
            window.open(url, '_blank');
        }

        function showToast(message) {
            const toast = document.getElementById('toast');
            toast.textContent = message;
            toast.classList.add('show');

            setTimeout(() => {
                toast.classList.remove('show');
            }, 2000);
        }

        function parseServerDate(input) {
            if (!input) return new Date(NaN);
            if (input instanceof Date) return input;
            if (typeof input === 'string') {
                const s = input.trim();
                // Already ISO 8601 with timezone info
                if (/\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})$/.test(s)) {
                    return new Date(s);
                }
                // SQLite style: 'YYYY-MM-DD HH:MM:SS' (server stores UTC)
                if (/\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(s)) {
                    return new Date(s.replace(' ', 'T') + 'Z');
                }
                // Fallback to native parsing
                return new Date(s);
            }
            return new Date(input);
        }

        function formatTimeAgo(date) {
            const seconds = Math.floor((new Date() - date) / 1000);

            if (seconds < 60) return '刚刚';
            if (seconds < 3600) return `${Math.floor(seconds / 60)}分钟前`;
            if (seconds < 86400) return `${Math.floor(seconds / 3600)}小时前`;
            if (seconds < 604800) return `${Math.floor(seconds / 86400)}天前`;

            return date.toLocaleDateString('zh-CN');
        }

        function escapeHtml(text) {
            const div = document.createElement('div');
            div.textContent = text;
            return div.innerHTML;
        }

        function startAutoRefresh() {
            autoRefreshTimer = setInterval(() => {
                loadStats();
                // Only refresh if at the top
                if (window.pageYOffset === 0) {
                    currentOffset = 0;
                    loadNotifications(true);
                }
            }, REFRESH_INTERVAL);
        }

        // ==================== New Features ====================

        // Toggle priority
        async function togglePriority(postId, element) {
            if (!requireAuth()) return;

            const isImportant = element.classList.contains('important');
            
            try {
                const response = await fetch(`${API_BASE}/api/messages/${postId}/priority`, {
                    method: 'POST',
                    headers: {
                        'Authorization': `Bearer ${currentToken}`,
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({ is_important: !isImportant })
                });

                const data = await response.json();
                if (data.status === 'success') {
                    element.classList.toggle('important');
                    element.textContent = !isImportant ? '⭐' : '☆';
                    element.title = !isImportant ? '取消重要标记' : '标记为重要';
                    showToast(isImportant ? '✅ 已取消重要标记' : '✅ 已标记为重要');
                } else {
                    showToast('❌ 操作失败');
                }
            } catch (error) {
                console.error('Failed to toggle priority:', error);
                showToast('❌ 网络错误');
            }
        }

        // Handle search
        function handleSearch() {
            searchKeyword = document.getElementById('searchInput').value;
            currentOffset = 0;
            loadNotifications(true);
        }

        // Show advanced search modal
        function showAdvancedSearch() {
            document.getElementById('advancedSearchModal').classList.add('show');
        }

        // Close advanced search modal
        function closeAdvancedSearch() {
            document.getElementById('advancedSearchModal').classList.remove('show');
        }

        // Handle advanced search
        function handleAdvancedSearch(event) {
            event.preventDefault();
            
            advancedSearchParams = {
                keyword: document.getElementById('advSearchKeyword').value,
                start_date: document.getElementById('advSearchStartDate').value,
                end_date: document.getElementById('advSearchEndDate').value,
                site: document.getElementById('advSearchSite').value
            };

            closeAdvancedSearch();
            currentOffset = 0;
            loadNotifications(true);
        }

        // Toggle important filter
        function toggleImportantFilter() {
            showImportantOnly = !showImportantOnly;
            const btn = document.getElementById('importantFilterBtn');
            btn.classList.toggle('active');
            currentOffset = 0;
            loadNotifications(true);
        }

        // Export messages
        function exportMessages() {
            document.getElementById('exportModal').classList.add('show');
        }

        // Close export modal
        function closeExportModal() {
            document.getElementById('exportModal').classList.remove('show');
        }

        // Do export
        async function doExport(format) {
            if (!requireAuth()) return;

            try {
                const params = new URLSearchParams();
                params.append('format', format);
                
                if (currentSite !== 'all') {
                    params.append('site', currentSite);
                }
                
                if (searchKeyword) {
                    params.append('keyword', searchKeyword);
                }
                
                if (showImportantOnly) {
                    params.append('important_only', 'true');
                }
                
                if (advancedSearchParams) {
                    if (advancedSearchParams.keyword) params.append('keyword', advancedSearchParams.keyword);
                    if (advancedSearchParams.start_date) params.append('start_date', advancedSearchParams.start_date);
                    if (advancedSearchParams.end_date) params.append('end_date', advancedSearchParams.end_date);
                    if (advancedSearchParams.site) params.append('site', advancedSearchParams.site);
                }

                const response = await fetch(`${API_BASE}/api/messages/export?${params}`, {
                    headers: { 'Authorization': `Bearer ${currentToken}` }
                });

                if (response.ok) {
                    const blob = await response.blob();
                    const url = window.URL.createObjectURL(blob);
                    const a = document.createElement('a');
                    a.href = url;
                    a.download = `messages_${new Date().toISOString().split('T')[0]}.${format}`;
                    document.body.appendChild(a);
                    a.click();
                    document.body.removeChild(a);
                    window.URL.revokeObjectURL(url);
                    
                    showToast('✅ 导出成功');
                    closeExportModal();
                } else {
                    showToast('❌ 导出失败');
                }
            } catch (error) {
                console.error('Failed to export:', error);
                showToast('❌ 网络错误');
            }
        }

        // Get cookie helper
        function getCookie(name) {
            const value = `; ${document.cookie}`;
            const parts = value.split(`; ${name}=`);
            if (parts.length === 2) return parts.pop().split(';').shift();
            return null;
        }

        // Authentication functions
        async function checkAuthStatus() {
            const token = getCookie('session_token');
            
            if (!token) {
                showAuthButtons();
                return;
            }

            try {
                const response = await fetch(`${API_BASE}/api/auth/me`, {
                    headers: {
                        'Authorization': `Bearer ${token}`
                    }
                });

                const data = await response.json();
                
                if (data.status === 'success') {
                    showUserStatus(data.data);
                    currentToken = token;
                } else {
                    // Token invalid, clear it and show login
                    document.cookie = 'session_token=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT';
                    showAuthButtons();
                }
            } catch (error) {
                console.error('Auth check failed:', error);
                showAuthButtons();
            }
        }

        function showUserStatus(user) {
            const userStatusArea = document.getElementById('userStatusArea');
            const authButtons = document.getElementById('authButtons');

            // Hide auth buttons
            authButtons.style.display = 'none';

            // Show user status
            userStatusArea.innerHTML = `
                <div class="user-avatar" title="${user.nickname || user.username}">${user.username.charAt(0).toUpperCase()}</div>
                <button class="auth-btn logout" onclick="handleLogout()" title="退出登录">🚪</button>
            `;
            userStatusArea.style.display = 'flex';
        }

        function showAuthButtons() {
            const userStatusArea = document.getElementById('userStatusArea');
            const authButtons = document.getElementById('authButtons');
            
            // Hide user status
            userStatusArea.style.display = 'none';
            
            // Show auth buttons
            authButtons.style.display = 'flex';
            
            // Clear current token
            currentToken = null;
        }

        async function handleLogout() {
            try {
                const token = getCookie('session_token');
                if (token) {
                    await fetch(`${API_BASE}/api/auth/logout`, {
                        method: 'POST',
                        headers: {
                            'Authorization': `Bearer ${token}`
                        }
                    });
                }
            } catch (error) {
                console.error('Logout request failed:', error);
            } finally {
                // Clear cookie and redirect to login
                document.cookie = 'session_token=; path=/; expires=Thu, 01 Jan 1970 00:00:00 GMT';
                window.location.href = '/login';
            }
        }

        function requireAuth() {
            if (!currentToken) {
                showToast('请先登录');
                setTimeout(() => {
                    window.location.href = '/login';
                }, 1500);
                return false;
            }
            return true;
        }

        // Cleanup on page unload
        window.addEventListener('beforeunload', () => {
            if (autoRefreshTimer) {
                clearInterval(autoRefreshTimer);
            }
        });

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
    
    <!-- Browser Notifications -->
    <script src="/static/notifications.js"></script>
</body>
</html>"""
