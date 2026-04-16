"""Dashboard page with analytics and visualizations."""


def get_dashboard_page_html() -> str:
    """Get the dashboard HTML with embedded CSS and JavaScript."""
    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>统计仪表板 - LinuxDo 监控系统</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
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
            max-width: 1400px;
            margin: 0 auto;
            padding: 20px;
        }

        /* Time Range Selector */
        .time-range-selector {
            background: white;
            border-radius: 12px;
            padding: 16px;
            margin-bottom: 20px;
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
            display: flex;
            gap: 12px;
            align-items: center;
            flex-wrap: wrap;
        }

        .time-range-label {
            font-weight: 600;
            color: #333;
        }

        .time-range-btn {
            padding: 8px 16px;
            border: 2px solid #e0e0e0;
            background: white;
            color: #666;
            border-radius: 8px;
            font-size: 14px;
            cursor: pointer;
            transition: all 0.3s;
        }

        .time-range-btn.active {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            border-color: #667eea;
        }

        /* Dashboard Grid */
        .dashboard-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 20px;
            margin-bottom: 20px;
        }

        .dashboard-card {
            background: white;
            border-radius: 12px;
            padding: 20px;
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
        }

        .card-header {
            font-size: 18px;
            font-weight: 600;
            color: #333;
            margin-bottom: 16px;
            display: flex;
            align-items: center;
            gap: 8px;
        }

        .chart-container {
            position: relative;
            height: 300px;
        }

        .chart-container.tall {
            height: 400px;
        }

        /* Word Cloud */
        .word-cloud {
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            padding: 20px;
            justify-content: center;
            align-items: center;
            min-height: 300px;
        }

        .word-item {
            padding: 6px 12px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            border-radius: 8px;
            cursor: pointer;
            transition: all 0.3s;
            font-weight: 600;
        }

        .word-item:hover {
            transform: scale(1.1);
            box-shadow: 0 4px 12px rgba(102, 126, 234, 0.4);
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

        /* Mobile Responsive */
        @media (max-width: 768px) {
            .dashboard-grid {
                grid-template-columns: 1fr;
            }

            .time-range-selector {
                flex-direction: column;
                align-items: stretch;
            }

            .time-range-btn {
                width: 100%;
            }
        }
    </style>
</head>
<body>
    <!-- Header -->
    <div class="header">
        <div class="header-title">📊 统计仪表板</div>
        <div class="header-nav">
            <button class="theme-toggle-btn" onclick="window.ThemeManager && window.ThemeManager.toggleTheme()" title="切换主题" aria-label="切换主题">
                <span class="theme-icon">🌙</span>
            </button>
            <a href="/" class="nav-btn">📱 消息列表</a>
            <a href="/admin" class="nav-btn">⚙️ 管理后台</a>
        </div>
    </div>

    <!-- Container -->
    <div class="container">
        <!-- Time Range Selector -->
        <div class="time-range-selector">
            <span class="time-range-label">时间范围:</span>
            <button class="time-range-btn active" data-days="7" onclick="changeTimeRange(7)">最近7天</button>
            <button class="time-range-btn" data-days="30" onclick="changeTimeRange(30)">最近30天</button>
            <button class="time-range-btn" data-days="90" onclick="changeTimeRange(90)">最近90天</button>
        </div>

        <!-- Dashboard Grid -->
        <div class="dashboard-grid">
            <!-- Message Trends Chart -->
            <div class="dashboard-card" style="grid-column: span 2;">
                <div class="card-header">📈 消息趋势</div>
                <div class="chart-container">
                    <canvas id="trendsChart"></canvas>
                </div>
            </div>

            <!-- Site Distribution Chart -->
            <div class="dashboard-card">
                <div class="card-header">🌐 站点分布</div>
                <div class="chart-container">
                    <canvas id="siteChart"></canvas>
                </div>
            </div>

            <!-- Hourly Heatmap -->
            <div class="dashboard-card" style="grid-column: span 2;">
                <div class="card-header">🔥 24小时活跃热力图</div>
                <div class="chart-container">
                    <canvas id="heatmapChart"></canvas>
                </div>
            </div>

            <!-- Word Cloud -->
            <div class="dashboard-card" style="grid-column: span 2;">
                <div class="card-header">☁️ 热门关键词</div>
                <div class="word-cloud" id="wordCloud">
                    <div class="loading">
                        <div class="loading-spinner"></div>
                        <div>加载中...</div>
                    </div>
                </div>
            </div>
        </div>
    </div>

    <!-- Toast -->
    <div class="toast" id="toast"></div>

    <script>
        const API_BASE = window.location.origin;
        let currentToken = getCookie('session_token');
        let currentDays = 7;
        let charts = {};

        // Initialize
        document.addEventListener('DOMContentLoaded', async () => {
            await loadDashboard();
        });

        // Change time range
        function changeTimeRange(days) {
            currentDays = days;
            
            // Update button states
            document.querySelectorAll('.time-range-btn').forEach(btn => {
                btn.classList.remove('active');
                if (parseInt(btn.dataset.days) === days) {
                    btn.classList.add('active');
                }
            });

            loadDashboard();
        }

        // Load dashboard data
        async function loadDashboard() {
            await Promise.all([
                loadTrends(),
                loadSiteDistribution(),
                loadHeatmap(),
                loadWordCloud()
            ]);
        }

        // Load trends data
        async function loadTrends() {
            try {
                const response = await fetch(`${API_BASE}/api/analytics/trends?days=${currentDays}`, {
                    headers: currentToken ? { 'Authorization': `Bearer ${currentToken}` } : {}
                });

                const data = await response.json();
                if (data.status === 'success') {
                    renderTrendsChart(data.data);
                }
            } catch (error) {
                console.error('Failed to load trends:', error);
            }
        }

        // Render trends chart
        function renderTrendsChart(data) {
            const ctx = document.getElementById('trendsChart');
            
            if (charts.trends) {
                charts.trends.destroy();
            }

            charts.trends = new Chart(ctx, {
                type: 'line',
                data: {
                    labels: data.labels || [],
                    datasets: [{
                        label: '消息数量',
                        data: data.values || [],
                        borderColor: 'rgb(102, 126, 234)',
                        backgroundColor: 'rgba(102, 126, 234, 0.1)',
                        tension: 0.4,
                        fill: true
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            display: false
                        }
                    },
                    scales: {
                        y: {
                            beginAtZero: true,
                            ticks: {
                                precision: 0
                            }
                        }
                    }
                }
            });
        }

        // Load site distribution
        async function loadSiteDistribution() {
            try {
                const response = await fetch(`${API_BASE}/api/analytics/dashboard?days=${currentDays}`, {
                    headers: currentToken ? { 'Authorization': `Bearer ${currentToken}` } : {}
                });

                const data = await response.json();
                if (data.status === 'success' && data.data.site_distribution) {
                    renderSiteChart(data.data.site_distribution);
                }
            } catch (error) {
                console.error('Failed to load site distribution:', error);
            }
        }

        // Render site chart
        function renderSiteChart(data) {
            const ctx = document.getElementById('siteChart');
            
            if (charts.site) {
                charts.site.destroy();
            }

            const labels = Object.keys(data);
            const values = Object.values(data);

            charts.site = new Chart(ctx, {
                type: 'doughnut',
                data: {
                    labels: labels,
                    datasets: [{
                        data: values,
                        backgroundColor: [
                            'rgba(102, 126, 234, 0.8)',
                            'rgba(240, 147, 251, 0.8)',
                            'rgba(253, 203, 110, 0.8)',
                            'rgba(99, 205, 218, 0.8)'
                        ]
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            position: 'bottom'
                        }
                    }
                }
            });
        }

        // Load heatmap
        async function loadHeatmap() {
            try {
                const response = await fetch(`${API_BASE}/api/analytics/heatmap?days=${currentDays}`, {
                    headers: currentToken ? { 'Authorization': `Bearer ${currentToken}` } : {}
                });

                const data = await response.json();
                if (data.status === 'success') {
                    renderHeatmap(data.data);
                }
            } catch (error) {
                console.error('Failed to load heatmap:', error);
            }
        }

        // Render heatmap
        function renderHeatmap(data) {
            const ctx = document.getElementById('heatmapChart');
            
            if (charts.heatmap) {
                charts.heatmap.destroy();
            }

            const hours = Array.from({length: 24}, (_, i) => `${i}:00`);
            const values = data.hourly_counts || Array(24).fill(0);

            charts.heatmap = new Chart(ctx, {
                type: 'bar',
                data: {
                    labels: hours,
                    datasets: [{
                        label: '消息数量',
                        data: values,
                        backgroundColor: values.map(v => {
                            const max = Math.max(...values);
                            const intensity = max > 0 ? v / max : 0;
                            return `rgba(102, 126, 234, ${0.3 + intensity * 0.7})`;
                        })
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            display: false
                        }
                    },
                    scales: {
                        y: {
                            beginAtZero: true,
                            ticks: {
                                precision: 0
                            }
                        }
                    }
                }
            });
        }

        // Load word cloud
        async function loadWordCloud() {
            try {
                const response = await fetch(`${API_BASE}/api/analytics/word-cloud?days=${currentDays}`, {
                    headers: currentToken ? { 'Authorization': `Bearer ${currentToken}` } : {}
                });

                const data = await response.json();
                if (data.status === 'success') {
                    renderWordCloud(data.data.keywords || []);
                }
            } catch (error) {
                console.error('Failed to load word cloud:', error);
                document.getElementById('wordCloud').innerHTML = '<div class="loading">加载失败</div>';
            }
        }

        // Render word cloud
        function renderWordCloud(keywords) {
            const container = document.getElementById('wordCloud');
            
            if (keywords.length === 0) {
                container.innerHTML = '<div class="loading">暂无数据</div>';
                return;
            }

            // Calculate font sizes based on frequency
            const maxCount = Math.max(...keywords.map(k => k.count));
            const minSize = 12;
            const maxSize = 32;

            container.innerHTML = keywords.map(keyword => {
                const size = minSize + (keyword.count / maxCount) * (maxSize - minSize);
                return `<span class="word-item" style="font-size: ${size}px;" onclick="searchKeyword('${keyword.word}')">${keyword.word} (${keyword.count})</span>`;
            }).join('');
        }

        // Search keyword
        function searchKeyword(keyword) {
            window.location.href = `/?search=${encodeURIComponent(keyword)}`;
        }

        // Show toast
        function showToast(message) {
            const toast = document.getElementById('toast');
            toast.textContent = message;
            toast.classList.add('show');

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
