"""Admin panel HTML page for LinuxDo monitor."""


def get_admin_page_html() -> str:
    """Get the admin panel HTML with embedded CSS and JavaScript."""
    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
    <meta name="apple-mobile-web-app-capable" content="yes">
    <title>管理后台 - LinuxDo 监控系统</title>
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

        .header-user {
            display: flex;
            align-items: center;
            gap: 12px;
        }

        .user-avatar {
            width: 36px;
            height: 36px;
            border-radius: 50%;
            background: rgba(255, 255, 255, 0.3);
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 600;
        }

        .btn-logout {
            padding: 8px 16px;
            background: rgba(255, 255, 255, 0.2);
            border: 1px solid rgba(255, 255, 255, 0.3);
            border-radius: 8px;
            color: white;
            cursor: pointer;
            font-size: 14px;
            transition: all 0.3s;
        }

        .btn-logout:hover {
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
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
        }

        /* Stats Cards */
        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 16px;
            margin-bottom: 24px;
        }

        .stat-card {
            background: white;
            border-radius: 12px;
            padding: 20px;
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
        }

        .stat-value {
            font-size: 32px;
            font-weight: 700;
            color: #667eea;
            margin-bottom: 8px;
        }

        .stat-label {
            font-size: 14px;
            color: #666;
        }

        /* Toolbar */
        .toolbar {
            background: white;
            border-radius: 12px;
            padding: 16px;
            margin-bottom: 16px;
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
            display: flex;
            gap: 12px;
            flex-wrap: wrap;
            align-items: center;
        }

        .search-box {
            flex: 1;
            min-width: 200px;
        }

        .search-input {
            width: 100%;
            padding: 10px 16px;
            border: 2px solid #e0e0e0;
            border-radius: 8px;
            font-size: 14px;
            transition: all 0.3s;
        }

        .search-input:focus {
            outline: none;
            border-color: #667eea;
        }

        .filter-select {
            padding: 10px 16px;
            border: 2px solid #e0e0e0;
            border-radius: 8px;
            font-size: 14px;
            cursor: pointer;
            background: white;
        }

        .btn-primary {
            padding: 10px 20px;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            border: none;
            border-radius: 8px;
            font-size: 14px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.3s;
            white-space: nowrap;
        }

        .btn-primary:hover {
            transform: translateY(-2px);
            box-shadow: 0 4px 12px rgba(102, 126, 234, 0.4);
        }

        /* Table */
        .table-container {
            background: white;
            border-radius: 12px;
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
            overflow: hidden;
        }

        .table {
            width: 100%;
            border-collapse: collapse;
        }

        .table thead {
            background: #f8f9fa;
        }

        .table th {
            padding: 16px;
            text-align: left;
            font-weight: 600;
            color: #333;
            font-size: 14px;
            border-bottom: 2px solid #e0e0e0;
        }

        .table td {
            padding: 16px;
            border-bottom: 1px solid #f0f0f0;
            font-size: 14px;
        }

        .table tbody tr:hover {
            background: #f8f9fa;
        }

        .badge {
            display: inline-block;
            padding: 4px 12px;
            border-radius: 12px;
            font-size: 12px;
            font-weight: 600;
        }

        .badge-admin {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
        }

        .badge-user {
            background: #e3f2fd;
            color: #1976d2;
        }

        .badge-active {
            background: #e8f5e9;
            color: #388e3c;
        }

        .badge-inactive {
            background: #ffebee;
            color: #d32f2f;
        }

        /* Action Buttons */
        .action-buttons {
            display: flex;
            gap: 8px;
        }

        .btn-action {
            padding: 6px 12px;
            border: none;
            border-radius: 6px;
            font-size: 12px;
            cursor: pointer;
            transition: all 0.2s;
        }

        .btn-edit {
            background: #e3f2fd;
            color: #1976d2;
        }

        .btn-edit:hover {
            background: #bbdefb;
        }

        .btn-reset {
            background: #fff3e0;
            color: #f57c00;
        }

        .btn-reset:hover {
            background: #ffe0b2;
        }

        .btn-delete {
            background: #ffebee;
            color: #d32f2f;
        }

        .btn-delete:hover {
            background: #ffcdd2;
        }

        /* Modal */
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
            animation: fadeIn 0.3s;
        }

        .modal.show {
            display: flex;
        }

        @keyframes fadeIn {
            from { opacity: 0; }
            to { opacity: 1; }
        }

        .modal-content {
            background: white;
            border-radius: 16px;
            padding: 24px;
            max-width: 500px;
            width: 90%;
            max-height: 90vh;
            overflow-y: auto;
            animation: slideUp 0.3s;
        }

        @keyframes slideUp {
            from { transform: translateY(50px); opacity: 0; }
            to { transform: translateY(0); opacity: 1; }
        }

        .modal-header {
            font-size: 20px;
            font-weight: 600;
            margin-bottom: 20px;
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

        .modal-footer {
            display: flex;
            gap: 12px;
            justify-content: flex-end;
            margin-top: 24px;
        }

        .btn-secondary {
            padding: 10px 20px;
            background: #f0f0f0;
            color: #333;
            border: none;
            border-radius: 8px;
            font-size: 14px;
            font-weight: 600;
            cursor: pointer;
        }

        .btn-secondary:hover {
            background: #e0e0e0;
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
            max-width: 400px;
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

        /* Empty State */
        .empty-state {
            text-align: center;
            padding: 60px 20px;
            color: #999;
        }

        .empty-icon {
            font-size: 64px;
            margin-bottom: 16px;
        }

        /* Tabs */
        .tabs {
            display: flex;
            gap: 8px;
            margin-bottom: 20px;
            background: white;
            padding: 8px;
            border-radius: 12px;
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
        }

        .tab-btn {
            flex: 1;
            padding: 12px 20px;
            background: transparent;
            border: none;
            border-radius: 8px;
            font-size: 14px;
            font-weight: 600;
            color: #666;
            cursor: pointer;
            transition: all 0.3s;
        }

        .tab-btn:hover {
            background: #f8f9fa;
        }

        .tab-btn.active {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
        }

        .tab-content {
            display: none;
        }

        .tab-content.active {
            display: block;
        }

        /* Site Health Status */
        .health-status {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 4px 12px;
            border-radius: 12px;
            font-size: 12px;
            font-weight: 600;
        }

        .health-status.online {
            background: #e8f5e9;
            color: #388e3c;
        }

        .health-status.offline {
            background: #ffebee;
            color: #d32f2f;
        }

        .health-status.checking {
            background: #fff3e0;
            color: #f57c00;
        }

        .health-indicator {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: currentColor;
            animation: pulse 2s infinite;
        }

        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.5; }
        }

        /* Checkbox Group */
        .checkbox-group {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
            gap: 12px;
            padding: 12px;
            background: #f8f9fa;
            border-radius: 8px;
            max-height: 200px;
            overflow-y: auto;
        }

        .checkbox-item {
            display: flex;
            align-items: center;
            gap: 8px;
        }

        .checkbox-item input[type="checkbox"] {
            width: 18px;
            height: 18px;
            cursor: pointer;
        }

        .checkbox-item label {
            cursor: pointer;
            font-size: 14px;
            color: #333;
        }

        /* Mobile Responsive */
        @media (max-width: 768px) {
            .header-title {
                font-size: 16px;
            }

            .table-container {
                overflow-x: auto;
            }

            .table {
                min-width: 800px;
            }

            .action-buttons {
                flex-direction: column;
            }

            .tabs {
                flex-direction: column;
            }

            .tab-btn {
                text-align: left;
            }
        }
    </style>
</head>
<body>
    <!-- Header -->
    <div class="header">
        <div class="header-title">📊 管理后台 - LinuxDo 监控系统</div>
        <div class="header-user">
            <button class="theme-toggle-btn" onclick="window.ThemeManager && window.ThemeManager.toggleTheme()" title="切换主题" aria-label="切换主题">
                <span class="theme-icon">🌙</span>
            </button>
            <div class="user-avatar" id="userAvatar">A</div>
            <span id="userName">管理员</span>
            <button id="logoutBtn" class="btn-logout" onclick="logout()" style="display: none;">退出登录</button>
        </div>
    </div>

    <!-- Container -->
    <div class="container">
        <!-- Stats Cards -->
        <div class="stats-grid">
            <div class="stat-card">
                <div class="stat-value" id="statTotalUsers">-</div>
                <div class="stat-label">总用户数</div>
            </div>
            <div class="stat-card">
                <div class="stat-value" id="statActiveUsers">-</div>
                <div class="stat-label">活跃用户</div>
            </div>
            <div class="stat-card">
                <div class="stat-value" id="statAdminUsers">-</div>
                <div class="stat-label">管理员</div>
            </div>
        </div>

        <!-- Tabs -->
        <div class="tabs">
            <button class="tab-btn active" onclick="switchTab('users', event)">👥 用户管理</button>
            <button class="tab-btn" onclick="switchTab('sites', event)">🌐 站点管理</button>
            <button class="tab-btn" onclick="window.location.href='/site-config'">⚙️ 站点配置</button>
        </div>

        <!-- Users Tab -->
        <div id="usersTab" class="tab-content active">
            <!-- Toolbar -->
            <div class="toolbar">
                <div class="search-box">
                    <input
                        type="text"
                        class="search-input"
                        placeholder="🔍 搜索用户名或昵称..."
                        id="searchInput"
                        onkeyup="handleSearch()"
                    >
                </div>
                <select class="filter-select" id="roleFilter" onchange="handleFilter()">
                    <option value="">全部角色</option>
                    <option value="admin">管理员</option>
                    <option value="user">普通用户</option>
                </select>
                <button class="btn-primary" onclick="showCreateModal()">
                    ➕ 新建用户
                </button>
            </div>

            <!-- Table -->
            <div class="table-container">
                <table class="table">
                    <thead>
                        <tr>
                            <th>ID</th>
                            <th>用户名</th>
                            <th>昵称</th>
                            <th>角色</th>
                            <th>状态</th>
                            <th>站点权限</th>
                            <th>最后登录</th>
                            <th>操作</th>
                        </tr>
                    </thead>
                    <tbody id="usersTableBody">
                        <tr>
                            <td colspan="8">
                                <div class="loading">
                                    <div class="loading-spinner"></div>
                                    <div>加载中...</div>
                                </div>
                            </td>
                        </tr>
                    </tbody>
                </table>
            </div>
        </div>

        <!-- Sites Tab -->
        <div id="sitesTab" class="tab-content">
            <!-- Toolbar -->
            <div class="toolbar">
                <div class="search-box">
                    <input
                        type="text"
                        class="search-input"
                        placeholder="🔍 搜索站点..."
                        id="siteSearchInput"
                        onkeyup="handleSiteSearch()"
                    >
                </div>
                <div class="form-help">
                    💡 系统支持固定的站点类型，您可以配置和管理现有站点
                </div>
            </div>

            <!-- Sites Table -->
            <div class="table-container">
                <table class="table">
                    <thead>
                        <tr>
                            <th>站点ID</th>
                            <th>显示名称</th>
                            <th>站点URL</th>
                            <th>类型</th>
                            <th>健康状态</th>
                            <th>状态</th>
                            <th>操作</th>
                        </tr>
                    </thead>
                    <tbody id="sitesTableBody">
                        <tr>
                            <td colspan="7">
                                <div class="loading">
                                    <div class="loading-spinner"></div>
                                    <div>加载中...</div>
                                </div>
                            </td>
                        </tr>
                    </tbody>
                </table>
            </div>
        </div>
    </div>

    <!-- Create/Edit User Modal -->
    <div class="modal" id="userModal">
        <div class="modal-content">
            <div class="modal-header" id="modalTitle">新建用户</div>
            <form onsubmit="handleSubmitUser(event)">
                <input type="hidden" id="userId">

                <div class="form-group">
                    <label class="form-label">用户名 *</label>
                    <input
                        type="text"
                        class="form-input"
                        id="inputUsername"
                        required
                        minlength="3"
                        maxlength="20"
                        pattern="[a-zA-Z0-9_]+"
                    >
                    <div class="form-help">3-20个字符，仅支持字母、数字和下划线</div>
                </div>

                <div class="form-group" id="passwordGroup">
                    <label class="form-label">密码 *</label>
                    <input
                        type="password"
                        class="form-input"
                        id="inputPassword"
                        minlength="8"
                    >
                    <div class="form-help">至少8个字符，必须包含字母和数字</div>
                </div>

                <div class="form-group">
                    <label class="form-label">昵称</label>
                    <input
                        type="text"
                        class="form-input"
                        id="inputNickname"
                    >
                    <div class="form-help">可选，用于显示</div>
                </div>

                <div class="form-group">
                    <label class="form-label">角色 *</label>
                    <select class="form-select" id="inputRole" required>
                        <option value="user">普通用户</option>
                        <option value="admin">管理员</option>
                    </select>
                </div>

                <div class="form-group" id="statusGroup">
                    <label class="form-label">状态</label>
                    <select class="form-select" id="inputStatus">
                        <option value="1">启用</option>
                        <option value="0">禁用</option>
                    </select>
                </div>

                <div class="form-group">
                    <label class="form-label">站点权限</label>
                    <div class="checkbox-group" id="sitePermissionsGroup">
                        <div class="loading">
                            <div class="loading-spinner"></div>
                            <div>加载站点列表...</div>
                        </div>
                    </div>
                    <div class="form-help" id="sitePermissionsHelp">
                        💡 选择用户可以访问的站点，不选择则默认可访问所有站点<br>
                        <span id="permissionPreview" style="color: #667eea; font-weight: 600;"></span>
                    </div>
                </div>

                <div class="modal-footer">
                    <button type="button" class="btn-secondary" onclick="closeModal()">取消</button>
                    <button type="submit" class="btn-primary">保存</button>
                </div>
            </form>
        </div>
    </div>

    <!-- Create/Edit Site Modal -->
    <div class="modal" id="siteModal">
        <div class="modal-content">
            <div class="modal-header" id="siteModalTitle">配置站点</div>
            <form onsubmit="handleSubmitSite(event)">
                <input type="hidden" id="siteId">

                <div class="form-group">
                    <label class="form-label">站点ID *</label>
                    <input
                        type="text"
                        class="form-input"
                        id="inputSiteId"
                        required
                        pattern="[a-z0-9_]+"
                    >
                    <div class="form-help">小写字母、数字和下划线，如: linuxdo, zuanke8</div>
                </div>

                <div class="form-group">
                    <label class="form-label">站点名称 *</label>
                    <input
                        type="text"
                        class="form-input"
                        id="inputSiteName"
                        required
                    >
                    <div class="form-help">技术名称，如: linux.do</div>
                </div>

                <div class="form-group">
                    <label class="form-label">显示名称 *</label>
                    <input
                        type="text"
                        class="form-input"
                        id="inputSiteDisplayName"
                        required
                    >
                    <div class="form-help">用户界面显示的名称，如: Linux中文社区</div>
                </div>

                <div class="form-group">
                    <label class="form-label">站点URL *</label>
                    <input
                        type="url"
                        class="form-input"
                        id="inputSiteUrl"
                        required
                    >
                    <div class="form-help">完整的URL，如: https://linux.do</div>
                </div>

                <div class="form-group">
                    <label class="form-label">站点类型 *</label>
                    <select class="form-select" id="inputSiteType" required>
                        <option value="linuxdo">LinuxDo</option>
                        <option value="zuanke8">赚客吧</option>
                        <option value="other">其他</option>
                    </select>
                </div>

                <div class="form-group" id="siteStatusGroup">
                    <label class="form-label">状态</label>
                    <select class="form-select" id="inputSiteStatus">
                        <option value="1">启用</option>
                        <option value="0">禁用</option>
                    </select>
                </div>

                <div class="modal-footer">
                    <button type="button" class="btn-secondary" onclick="closeSiteModal()">取消</button>
                    <button type="submit" class="btn-primary">保存</button>
                </div>
            </form>
        </div>
    </div>

    <!-- Site Health Detail Modal -->
    <div class="modal" id="siteHealthModal">
        <div class="modal-content">
            <div class="modal-header">站点健康状态</div>
            <div id="siteHealthContent">
                <div class="loading">
                    <div class="loading-spinner"></div>
                    <div>加载中...</div>
                </div>
            </div>
            <div class="modal-footer">
                <button type="button" class="btn-secondary" onclick="closeSiteHealthModal()">关闭</button>
            </div>
        </div>
    </div>

    <!-- 删除站点功能已移除：系统站点不应被删除 -->

    <!-- Reset Password Modal -->
    <div class="modal" id="resetPasswordModal">
        <div class="modal-content">
            <div class="modal-header">重置密码</div>
            <form onsubmit="handleResetPassword(event)">
                <input type="hidden" id="resetUserId">

                <p style="margin-bottom: 20px; color: #666;">
                    确定要重置用户 <strong id="resetUsername"></strong> 的密码吗？
                </p>

                <div class="form-group">
                    <label class="form-label">新密码 *</label>
                    <input
                        type="password"
                        class="form-input"
                        id="resetPassword"
                        required
                        minlength="8"
                    >
                    <div class="form-help">至少8个字符，必须包含字母和数字</div>
                </div>

                <div class="modal-footer">
                    <button type="button" class="btn-secondary" onclick="closeResetModal()">取消</button>
                    <button type="submit" class="btn-primary">确认重置</button>
                </div>
            </form>
        </div>
    </div>

    <!-- Delete Confirmation Modal -->
    <div class="modal" id="deleteModal">
        <div class="modal-content">
            <div class="modal-header">删除用户</div>
            <p style="margin-bottom: 20px; color: #666;">
                确定要删除用户 <strong id="deleteUsername"></strong> 吗？<br>
                此操作不可撤销！
            </p>
            <div class="modal-footer">
                <button type="button" class="btn-secondary" onclick="closeDeleteModal()">取消</button>
                <button type="button" class="btn-delete" onclick="confirmDelete()">确认删除</button>
            </div>
        </div>
    </div>

    <!-- Toast -->
    <div class="toast" id="toast"></div>

    <script type="module">
        const API_BASE = window.location.origin;
        let currentToken = '';
        let currentUser = null;
        let deleteUserId = null;
        let deleteSiteId = null;
        let searchTerm = '';
        let roleFilter = '';
        let siteSearchTerm = '';
        let allSites = [];
        let currentTab = 'users';

        // Helper function to get fetch headers with auth
        function getAuthHeaders() {
            const headers = {
                'Content-Type': 'application/json'
            };
            
            // Use currentToken if available, otherwise try localStorage
            let token = currentToken || localStorage.getItem('auth_token');
            if (token && token !== 'null' && token !== 'undefined' && token !== '') {
                headers['Authorization'] = `Bearer ${token}`;
            }
            
            return headers;
        }

        // Initialize
        document.addEventListener('DOMContentLoaded', async () => {
            currentToken = getCookie('session_token');
            if (!currentToken) {
                window.location.href = '/login';
                return;
            }

            await loadCurrentUser();
            await loadSites();
            await loadUsers();
        });

        // Switch tabs
        function switchTab(tab, event) {
            currentTab = tab;

            // Update tab buttons
            document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
            event.target.classList.add('active');
            
            // Update tab content
            document.querySelectorAll('.tab-content').forEach(content => content.classList.remove('active'));
            
            if (tab === 'users') {
                document.getElementById('usersTab').classList.add('active');
            } else if (tab === 'sites') {
                document.getElementById('sitesTab').classList.add('active');
                loadSites();
            }
        }

        // Load current user info
        async function loadCurrentUser() {
            try {
                const response = await fetch(`${API_BASE}/api/auth/me`, {
                    headers: getAuthHeaders(),
                    credentials: 'same-origin'
                });

                // Handle 401 Unauthorized immediately
                if (response.status === 401) {
                    console.log('Not authenticated, redirecting to login...');
                    window.location.href = '/login';
                    return;
                }

                const data = await response.json();
                if (data.status === 'success') {
                    currentUser = data.data;
                    document.getElementById('userName').textContent = currentUser.nickname || currentUser.username;
                    document.getElementById('userAvatar').textContent = (currentUser.nickname || currentUser.username).substring(0, 1).toUpperCase();
                    const lb = document.getElementById('logoutBtn');
                    if (lb) lb.style.display = 'inline-block';

                    // Check if user is admin
                    if (currentUser.role !== 'admin') {
                        showToast('您没有权限访问此页面', 'error');
                        setTimeout(() => window.location.href = '/', 2000);
                    }
                } else {
                    console.log('Failed to load user, redirecting to login...');
                    window.location.href = '/login';
                }
            } catch (error) {
                console.error('Failed to load user:', error);
                window.location.href = '/login';
            }
        }

        // Load users list
        async function loadUsers() {
            try {
                const params = new URLSearchParams({ limit: 100 });
                if (searchTerm) params.append('search', searchTerm);
                if (roleFilter) params.append('role', roleFilter);

                const response = await fetch(`${API_BASE}/api/admin/users?${params}`, {
                    headers: getAuthHeaders(),
                    credentials: 'same-origin'
                });

                // Handle 401 Unauthorized
                if (response.status === 401) {
                    console.log('Not authenticated, redirecting to login...');
                    window.location.href = '/login';
                    return;
                }

                const data = await response.json();
                if (data.status === 'success') {
                    renderUsers(data.data.users);
                    updateStats(data.data.users);
                } else {
                    showToast(data.error || '加载失败', 'error');
                }
            } catch (error) {
                console.error('Failed to load users:', error);
                showToast('网络错误', 'error');
            }
        }

        // Render users table
        function renderUsers(users) {
            const tbody = document.getElementById('usersTableBody');

            if (users.length === 0) {
                tbody.innerHTML = `
                    <tr>
                        <td colspan="8">
                            <div class="empty-state">
                                <div class="empty-icon">👥</div>
                                <div>暂无用户</div>
                            </div>
                        </td>
                    </tr>
                `;
                return;
            }

            tbody.innerHTML = users.map(user => {
                const sitePermissions = user.site_permissions || [];
                const sitesText = sitePermissions.length > 0 
                    ? sitePermissions.map(siteId => {
                        const site = allSites.find(s => s.site_id === siteId);
                        return site ? site.display_name : siteId;
                    }).join(', ')
                    : '全部站点';
                
                return `
                    <tr>
                        <td>${user.id}</td>
                        <td><strong>${user.username}</strong></td>
                        <td>${user.nickname || '-'}</td>
                        <td>
                            <span class="badge ${user.role === 'admin' ? 'badge-admin' : 'badge-user'}">
                                ${user.role === 'admin' ? '管理员' : '普通用户'}
                            </span>
                        </td>
                        <td>
                            <span class="badge ${user.is_active ? 'badge-active' : 'badge-inactive'}">
                                ${user.is_active ? '启用' : '禁用'}
                            </span>
                        </td>
                        <td><small>${sitesText}</small></td>
                        <td>${formatDate(user.last_login_at) || '从未登录'}</td>
                        <td>
                            <div class="action-buttons">
                                <button class="btn-action btn-edit" onclick="showEditModal(${user.id})">✏️ 编辑</button>
                                <button class="btn-action btn-reset" onclick="showResetModal(${user.id}, '${user.username}')">🔑 重置密码</button>
                                <button class="btn-action btn-delete" onclick="showDeleteModal(${user.id}, '${user.username}')">🗑️ 删除</button>
                            </div>
                        </td>
                    </tr>
                `;
            }).join('');
        }

        // Update stats
        function updateStats(users) {
            const total = users.length;
            const active = users.filter(u => u.is_active).length;
            const admins = users.filter(u => u.role === 'admin').length;

            document.getElementById('statTotalUsers').textContent = total;
            document.getElementById('statActiveUsers').textContent = active;
            document.getElementById('statAdminUsers').textContent = admins;
        }

        // Render site permissions checkboxes
        function renderSitePermissions(selectedSites = []) {
            const container = document.getElementById('sitePermissionsGroup');

            if (allSites.length === 0) {
                container.innerHTML = '<div class="form-help">暂无可用站点</div>';
                return;
            }

            container.innerHTML = allSites.map(site => `
                <div class="checkbox-item">
                    <input
                        type="checkbox"
                        id="site_${site.site_id}"
                        value="${site.site_id}"
                        ${selectedSites.includes(site.site_id) ? 'checked' : ''}
                        onchange="updatePermissionPreview()"
                    >
                    <label for="site_${site.site_id}">${site.display_name}</label>
                </div>
            `).join('');

            // Update preview after rendering
            updatePermissionPreview();
        }

        // Update permission preview
        function updatePermissionPreview() {
            const selected = getSelectedSitePermissions();
            const previewEl = document.getElementById('permissionPreview');

            if (!previewEl) return;

            if (selected.length === 0) {
                previewEl.textContent = '✨ 当前配置：该用户可访问所有站点';
                previewEl.style.color = '#667eea';
            } else {
                const siteNames = selected.map(siteId => {
                    const site = allSites.find(s => s.site_id === siteId);
                    return site ? site.display_name : siteId;
                }).join('、');
                previewEl.textContent = `🎯 当前配置：仅可访问 ${siteNames} (共${selected.length}个站点)`;
                previewEl.style.color = '#f57c00';
            }
        }

        // Get selected site permissions
        function getSelectedSitePermissions() {
            const checkboxes = document.querySelectorAll('#sitePermissionsGroup input[type="checkbox"]:checked');
            return Array.from(checkboxes).map(cb => cb.value);
        }

        // Show create modal
        function showCreateModal() {
            document.getElementById('modalTitle').textContent = '新建用户';
            document.getElementById('userId').value = '';
            document.getElementById('inputUsername').value = '';
            document.getElementById('inputUsername').disabled = false;
            document.getElementById('inputPassword').value = '';
            document.getElementById('inputPassword').required = true;
            document.getElementById('inputNickname').value = '';
            document.getElementById('inputRole').value = 'user';
            document.getElementById('inputStatus').value = '1';
            document.getElementById('passwordGroup').style.display = 'block';
            document.getElementById('statusGroup').style.display = 'none';
            renderSitePermissions([]);
            document.getElementById('userModal').classList.add('show');
        }

        // Show edit modal
        async function showEditModal(userId) {
            try {
                const response = await fetch(`${API_BASE}/api/admin/users`, {
                    headers: getAuthHeaders(),
                    credentials: 'same-origin'
                });

                const data = await response.json();
                if (data.status === 'success') {
                    const user = data.data.users.find(u => u.id === userId);
                    if (user) {
                        document.getElementById('modalTitle').textContent = '编辑用户';
                        document.getElementById('userId').value = user.id;
                        document.getElementById('inputUsername').value = user.username;
                        document.getElementById('inputUsername').disabled = true;
                        document.getElementById('inputPassword').value = '';
                        document.getElementById('inputPassword').required = false;
                        document.getElementById('inputNickname').value = user.nickname || '';
                        document.getElementById('inputRole').value = user.role;
                        document.getElementById('inputStatus').value = user.is_active ? '1' : '0';
                        document.getElementById('passwordGroup').style.display = 'none';
                        document.getElementById('statusGroup').style.display = 'block';
                        renderSitePermissions(user.site_permissions || []);
                        document.getElementById('userModal').classList.add('show');
                    }
                }
            } catch (error) {
                showToast('加载用户信息失败', 'error');
            }
        }

        // Handle submit user
        async function handleSubmitUser(event) {
            event.preventDefault();

            const userId = document.getElementById('userId').value;
            const username = document.getElementById('inputUsername').value;
            const password = document.getElementById('inputPassword').value;
            const nickname = document.getElementById('inputNickname').value;
            const role = document.getElementById('inputRole').value;
            const is_active = document.getElementById('inputStatus').value === '1';
            const site_permissions = getSelectedSitePermissions();

            try {
                let response;

                if (userId) {
                    // Update user
                    response = await fetch(`${API_BASE}/api/admin/users/${userId}`, {
                        method: 'PUT',
                        headers: getAuthHeaders(),
                        credentials: 'same-origin',
                        body: JSON.stringify({ nickname, role, is_active, site_permissions })
                    });
                } else {
                    // Create user
                    response = await fetch(`${API_BASE}/api/admin/users`, {
                        method: 'POST',
                        headers: getAuthHeaders(),
                        credentials: 'same-origin',
                        body: JSON.stringify({ username, password, nickname, role, site_permissions })
                    });
                }

                const data = await response.json();
                if (data.status === 'success') {
                    const selectedSites = getSelectedSitePermissions();
                    let successMsg = userId ? '用户信息已更新' : '用户创建成功';

                    // Add permission info to success message
                    if (selectedSites.length === 0) {
                        // Use template literal to tolerate embedded newline safely
                        successMsg += `\n该用户可以访问所有站点的消息`;
                    } else {
                        const siteNames = selectedSites.map(siteId => {
                            const site = allSites.find(s => s.site_id === siteId);
                            return site ? site.display_name : siteId;
                        }).join('、');
                        successMsg += `\n仅可访问：${siteNames}`;
                    }

                    showToast(successMsg, 'success');
                    closeModal();
                    await loadUsers();
                } else {
                    showToast(data.error || '操作失败', 'error');
                }
            } catch (error) {
                console.error('Failed to submit user:', error);
                showToast('网络错误', 'error');
            }
        }

        // Show reset password modal
        function showResetModal(userId, username) {
            document.getElementById('resetUserId').value = userId;
            document.getElementById('resetUsername').textContent = username;
            document.getElementById('resetPassword').value = '';
            document.getElementById('resetPasswordModal').classList.add('show');
        }

        // Handle reset password
        async function handleResetPassword(event) {
            event.preventDefault();

            const userId = document.getElementById('resetUserId').value;
            const newPassword = document.getElementById('resetPassword').value;

            try {
                const response = await fetch(`${API_BASE}/api/admin/users/${userId}/reset_password`, {
                    method: 'POST',
                    headers: getAuthHeaders(),
                    credentials: 'same-origin',
                    body: JSON.stringify({ new_password: newPassword })
                });

                const data = await response.json();
                if (data.status === 'success') {
                    showToast('密码重置成功', 'success');
                    closeResetModal();
                } else {
                    showToast(data.error || '重置失败', 'error');
                }
            } catch (error) {
                console.error('Failed to reset password:', error);
                showToast('网络错误', 'error');
            }
        }

        // Show delete modal
        function showDeleteModal(userId, username) {
            deleteUserId = userId;
            document.getElementById('deleteUsername').textContent = username;
            document.getElementById('deleteModal').classList.add('show');
        }

        // Confirm delete
        async function confirmDelete() {
            try {
                const response = await fetch(`${API_BASE}/api/admin/users/${deleteUserId}`, {
                    method: 'DELETE',
                    headers: getAuthHeaders(),
                    credentials: 'same-origin'
                });

                const data = await response.json();
                if (data.status === 'success') {
                    showToast('删除成功', 'success');
                    closeDeleteModal();
                    await loadUsers();
                } else {
                    showToast(data.error || '删除失败', 'error');
                }
            } catch (error) {
                console.error('Failed to delete user:', error);
                showToast('网络错误', 'error');
            }
        }

        // Close modals
        function closeModal() {
            document.getElementById('userModal').classList.remove('show');
        }

        function closeResetModal() {
            document.getElementById('resetPasswordModal').classList.remove('show');
        }

        function closeDeleteModal() {
            document.getElementById('deleteModal').classList.remove('show');
            deleteUserId = null;
        }

        // Search and filter
        function handleSearch() {
            searchTerm = document.getElementById('searchInput').value;
            loadUsers();
        }

        function handleFilter() {
            roleFilter = document.getElementById('roleFilter').value;
            loadUsers();
        }

        // Logout
        async function logout() {
            try {
                await fetch(`${API_BASE}/api/auth/logout`, {
                    method: 'POST',
                    headers: getAuthHeaders(),
                    credentials: 'same-origin'
                });
            } catch (error) {
                console.error('Logout error:', error);
            }

            document.cookie = 'session_token=; path=/; max-age=0';
            window.location.href = '/login';
        }

        // Utility functions
        function formatDate(dateStr) {
            if (!dateStr) return null;
            const date = new Date(dateStr);
            return date.toLocaleString('zh-CN');
        }

        function getCookie(name) {
            const value = `; ${document.cookie}`;
            const parts = value.split(`; ${name}=`);
            if (parts.length === 2) return parts.pop().split(';').shift();
            return null;
        }

        function showToast(message, type = 'success') {
            const toast = document.getElementById('toast');
            toast.textContent = message;
            toast.className = `toast ${type} show`;

            setTimeout(() => {
                toast.classList.remove('show');
            }, 3000);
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

        // ==================== Site Management Functions ====================

        // Load sites list
        async function loadSites() {
            try {
                const response = await fetch(`${API_BASE}/api/admin/sites`, {
                    headers: getAuthHeaders(),
                    credentials: 'same-origin'
                });

                // Handle 401 Unauthorized
                if (response.status === 401) {
                    console.log('Not authenticated, redirecting to login...');
                    window.location.href = '/login';
                    return;
                }

                const data = await response.json();
                if (data.status === 'success') {
                    allSites = data.data.sites || [];
                    renderSites(allSites);
                } else {
                    showToast(data.error || '加载站点失败', 'error');
                }
            } catch (error) {
                console.error('Failed to load sites:', error);
                showToast('网络错误', 'error');
            }
        }

        // Render sites table
        function renderSites(sites) {
            const tbody = document.getElementById('sitesTableBody');

            if (sites.length === 0) {
                tbody.innerHTML = `
                    <tr>
                        <td colspan="7">
                            <div class="empty-state">
                                <div class="empty-icon">🌐</div>
                                <div>暂无站点</div>
                            </div>
                        </td>
                    </tr>
                `;
                return;
            }

            tbody.innerHTML = sites.map(site => `
                <tr>
                    <td><code>${site.site_id}</code></td>
                    <td><strong>${site.display_name}</strong></td>
                    <td><a href="${site.site_url}" target="_blank">${site.site_url}</a></td>
                    <td><span class="badge badge-user">${site.site_type}</span></td>
                    <td>
                        <span class="health-status ${site.health_status || 'checking'}" onclick="showSiteHealth('${site.site_id}')">
                            <span class="health-indicator"></span>
                            ${getHealthStatusText(site.health_status)}
                        </span>
                    </td>
                    <td>
                        <span class="badge ${site.is_active ? 'badge-active' : 'badge-inactive'}">
                            ${site.is_active ? '启用' : '禁用'}
                        </span>
                    </td>
                    <td>
                        <div class="action-buttons">
                            <button class="btn-action btn-edit" onclick="showEditSiteModal('${site.site_id}')">⚙️ 配置</button>
                            <button class="btn-action btn-info" onclick="showSiteHealthModal('${site.site_id}')">📊 健康状态</button>
                        </div>
                    </td>
                </tr>
            `).join('');
        }

        // Get health status text
        function getHealthStatusText(status) {
            const statusMap = {
                'online': '在线',
                'offline': '离线',
                'checking': '检查中'
            };
            return statusMap[status] || '未知';
        }

        // Note: 站点创建功能已移除，系统只支持配置现有站点

        // Show edit site modal
        async function showEditSiteModal(siteId) {
            try {
                const site = allSites.find(s => s.site_id === siteId);
                if (site) {
                    document.getElementById('siteModalTitle').textContent = '配置站点';
                    document.getElementById('siteId').value = site.site_id;
                    document.getElementById('inputSiteId').value = site.site_id;
                    document.getElementById('inputSiteId').disabled = true;
                    document.getElementById('inputSiteName').value = site.site_name;
                    document.getElementById('inputSiteDisplayName').value = site.display_name;
                    document.getElementById('inputSiteUrl').value = site.site_url;
                    document.getElementById('inputSiteType').value = site.site_type;
                    document.getElementById('inputSiteStatus').value = site.is_active ? '1' : '0';
                    document.getElementById('siteStatusGroup').style.display = 'block';
                    document.getElementById('siteModal').classList.add('show');
                }
            } catch (error) {
                showToast('加载站点信息失败', 'error');
            }
        }

        // Handle submit site
        async function handleSubmitSite(event) {
            event.preventDefault();

            const originalSiteId = document.getElementById('siteId').value;
            const siteId = document.getElementById('inputSiteId').value;
            const siteName = document.getElementById('inputSiteName').value;
            const displayName = document.getElementById('inputSiteDisplayName').value;
            const siteUrl = document.getElementById('inputSiteUrl').value;
            const siteType = document.getElementById('inputSiteType').value;
            const isActive = document.getElementById('inputSiteStatus').value === '1';

            try {
                let response;

                if (originalSiteId) {
                    // Update site
                    response = await fetch(`${API_BASE}/api/admin/sites/${originalSiteId}`, {
                        method: 'PUT',
                        headers: getAuthHeaders(),
                        credentials: 'same-origin',
                        body: JSON.stringify({
                            site_name: siteName,
                            display_name: displayName,
                            site_url: siteUrl,
                            site_type: siteType,
                            is_active: isActive
                        })
                    });
                } else {
                    // 不支持创建新站点
                    showToast('系统不支持创建新站点', 'error');
                    return;
                }

                const data = await response.json();
                if (data.status === 'success') {
                    showToast(originalSiteId ? '更新成功' : '创建成功', 'success');
                    closeSiteModal();
                    await loadSites();
                } else {
                    showToast(data.error || '操作失败', 'error');
                }
            } catch (error) {
                console.error('Failed to submit site:', error);
                showToast('网络错误', 'error');
            }
        }

        // Show site health detail
        async function showSiteHealth(siteId) {
            document.getElementById('siteHealthModal').classList.add('show');
            document.getElementById('siteHealthContent').innerHTML = `
                <div class="loading">
                    <div class="loading-spinner"></div>
                    <div>加载健康状态...</div>
                </div>
            `;

            try {
                const response = await fetch(`${API_BASE}/api/admin/sites/${siteId}/health`, {
                    headers: getAuthHeaders(),
                    credentials: 'same-origin'
                });

                const data = await response.json();
                if (data.status === 'success') {
                    const health = data.data;
                    document.getElementById('siteHealthContent').innerHTML = `
                        <div style="margin-bottom: 20px;">
                            <h3 style="margin-bottom: 12px;">当前状态</h3>
                            <div style="display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px;">
                                <div class="stat-card">
                                    <div class="stat-label">状态</div>
                                    <div class="stat-value" style="font-size: 18px;">
                                        <span class="health-status ${health.current_status}">
                                            ${getHealthStatusText(health.current_status)}
                                        </span>
                                    </div>
                                </div>
                                <div class="stat-card">
                                    <div class="stat-label">响应时间</div>
                                    <div class="stat-value" style="font-size: 18px;">
                                        ${health.response_time ? health.response_time.toFixed(0) + 'ms' : '-'}
                                    </div>
                                </div>
                            </div>
                        </div>
                        ${health.error_message ? `
                            <div style="padding: 12px; background: #ffebee; border-radius: 8px; margin-bottom: 20px;">
                                <strong style="color: #d32f2f;">错误信息:</strong><br>
                                <code style="color: #666;">${health.error_message}</code>
                            </div>
                        ` : ''}
                        <div>
                            <h3 style="margin-bottom: 12px;">最近检查记录</h3>
                            ${health.history && health.history.length > 0 ? `
                                <div style="max-height: 300px; overflow-y: auto;">
                                    ${health.history.map(record => `
                                        <div style="padding: 8px; border-bottom: 1px solid #f0f0f0;">
                                            <div style="display: flex; justify-content: space-between; align-items: center;">
                                                <span class="health-status ${record.status}">${getHealthStatusText(record.status)}</span>
                                                <span style="font-size: 12px; color: #999;">${formatDate(record.checked_at)}</span>
                                            </div>
                                            ${record.response_time ? `<div style="font-size: 12px; color: #666;">响应时间: ${record.response_time.toFixed(0)}ms</div>` : ''}
                                            ${record.error_message ? `<div style="font-size: 12px; color: #d32f2f;">${record.error_message}</div>` : ''}
                                        </div>
                                    `).join('')}
                                </div>
                            ` : '<div class="form-help">暂无历史记录</div>'}
                        </div>
                    `;
                } else {
                    document.getElementById('siteHealthContent').innerHTML = `
                        <div class="empty-state">
                            <div class="empty-icon">⚠️</div>
                            <div>${data.error || '加载失败'}</div>
                        </div>
                    `;
                }
            } catch (error) {
                console.error('Failed to load site health:', error);
                document.getElementById('siteHealthContent').innerHTML = `
                    <div class="empty-state">
                        <div class="empty-icon">⚠️</div>
                        <div>网络错误</div>
                    </div>
                `;
            }
        }

        // 删除站点功能已移除：系统站点不应被删除

        // Handle site search
        function handleSiteSearch() {
            siteSearchTerm = document.getElementById('siteSearchInput').value.toLowerCase();
            const filtered = allSites.filter(site => 
                site.site_id.toLowerCase().includes(siteSearchTerm) ||
                site.site_name.toLowerCase().includes(siteSearchTerm) ||
                site.display_name.toLowerCase().includes(siteSearchTerm)
            );
            renderSites(filtered);
        }

        // Close site modal
        function closeSiteModal() {
            document.getElementById('siteModal').classList.remove('show');
        }

        // Close site health modal
        function closeSiteHealthModal() {
            document.getElementById('siteHealthModal').classList.remove('show');
        }

        // 删除站点模态框已移除

        // Expose functions to window for inline HTML handlers (because script is type="module")
        // User/auth
        window.logout = logout;
        // Tabs
        window.switchTab = switchTab;
        // User CRUD + modals
        window.showCreateModal = showCreateModal;
        window.showEditModal = showEditModal;
        window.handleSubmitUser = handleSubmitUser;
        window.showResetModal = showResetModal;
        window.handleResetPassword = handleResetPassword;
        window.showDeleteModal = showDeleteModal;
        window.confirmDelete = confirmDelete;
        window.closeModal = closeModal;
        window.closeResetModal = closeResetModal;
        window.closeDeleteModal = closeDeleteModal;
        // Sites
        window.handleSubmitSite = handleSubmitSite;
        window.showEditSiteModal = showEditSiteModal;
        window.closeSiteModal = closeSiteModal;
        window.showSiteHealth = showSiteHealth;
        window.closeSiteHealthModal = closeSiteHealthModal;
        window.handleSiteSearch = handleSiteSearch;
        // Backward compatibility alias
        window.showSiteHealthModal = showSiteHealth;
    </script>

    <!-- Fallback for legacy browsers (no module support) -->
    <script nomodule>
      (function(){
        try {
          var msg = '当前浏览器过旧，无法打开管理页。请使用最新的 Chrome/Edge/Firefox。';
          var box = document.createElement('div');
          box.style.cssText = 'max-width:600px;margin:40px auto;padding:16px;border:1px solid #ddd;border-radius:8px;font-family:Arial;';
          box.innerHTML = '<h3>浏览器不受支持</h3><p>'+msg+'</p>';
          document.body.innerHTML = '';
          document.body.appendChild(box);
        } catch(e) {}
      })();
    </script>
</body>
</html>"""
