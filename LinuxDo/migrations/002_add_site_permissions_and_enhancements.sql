-- Migration: 002_add_site_permissions_and_enhancements.sql
-- Description: Add site permissions, message enhancements, site management, analytics, and user preferences
-- Created: 2025-01-11

-- ============================================
-- 1. 用户站点权限表
-- ============================================
CREATE TABLE IF NOT EXISTS user_site_permissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    site_id TEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, site_id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_user_site_permissions_user_id ON user_site_permissions(user_id);
CREATE INDEX IF NOT EXISTS idx_user_site_permissions_site_id ON user_site_permissions(site_id);

-- ============================================
-- 2. 消息优先级表
-- ============================================
CREATE TABLE IF NOT EXISTS message_priorities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    post_id INTEGER NOT NULL,
    is_important BOOLEAN DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, post_id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (post_id) REFERENCES posts(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_message_priorities_user_post ON message_priorities(user_id, post_id);
CREATE INDEX IF NOT EXISTS idx_message_priorities_important ON message_priorities(user_id, is_important) WHERE is_important = 1;

-- ============================================
-- 3. 用户过滤规则表
-- ============================================
CREATE TABLE IF NOT EXISTS user_filter_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE,
    blacklist_keywords TEXT,  -- JSON array: ["keyword1", "keyword2"]
    whitelist_keywords TEXT,  -- JSON array: ["keyword1", "keyword2"]
    min_score REAL DEFAULT 0.0,
    enabled BOOLEAN DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- ============================================
-- 4. 站点配置表
-- ============================================
CREATE TABLE IF NOT EXISTS site_configs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id TEXT UNIQUE NOT NULL,
    site_name TEXT NOT NULL,
    display_name TEXT NOT NULL,
    site_url TEXT NOT NULL,
    site_type TEXT NOT NULL,  -- 'linuxdo', 'zuanke8', etc.
    config_json TEXT,  -- JSON configuration
    is_active BOOLEAN DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_site_configs_site_id ON site_configs(site_id);
CREATE INDEX IF NOT EXISTS idx_site_configs_active ON site_configs(is_active) WHERE is_active = 1;

-- ============================================
-- 5. 站点健康日志表
-- ============================================
CREATE TABLE IF NOT EXISTS site_health_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id TEXT NOT NULL,
    status TEXT NOT NULL,  -- 'online', 'offline', 'error'
    response_time REAL,  -- milliseconds
    status_code INTEGER,
    error_message TEXT,
    checked_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_site_health_logs_site_time ON site_health_logs(site_id, checked_at DESC);
CREATE INDEX IF NOT EXISTS idx_site_health_logs_checked_at ON site_health_logs(checked_at DESC);

-- ============================================
-- 6. 用户偏好设置表
-- ============================================
CREATE TABLE IF NOT EXISTS user_preferences (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE,
    theme TEXT DEFAULT 'light',  -- 'light', 'dark', 'auto'
    items_per_page INTEGER DEFAULT 20,
    default_sort TEXT DEFAULT 'time_desc',  -- 'time_desc', 'score_desc', 'site'
    default_view TEXT DEFAULT 'list',  -- 'list', 'card', 'compact'
    browser_notifications BOOLEAN DEFAULT 0,
    email_notifications BOOLEAN DEFAULT 0,
    email_address TEXT,
    email_frequency TEXT DEFAULT 'realtime',  -- 'realtime', 'hourly', 'daily'
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

-- ============================================
-- 7. 统计数据缓存表
-- ============================================
CREATE TABLE IF NOT EXISTS statistics_cache (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cache_key TEXT UNIQUE NOT NULL,
    cache_data TEXT NOT NULL,  -- JSON data
    expires_at DATETIME NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_statistics_cache_key_expires ON statistics_cache(cache_key, expires_at);

-- ============================================
-- 8. 初始化默认站点配置
-- ============================================
INSERT OR IGNORE INTO site_configs (site_id, site_name, display_name, site_url, site_type, is_active)
VALUES 
    ('linuxdo', 'linux.do', 'Linux中文社区', 'https://linux.do', 'linuxdo', 1),
    ('zuanke8', 'zuanke8.com', '赚客吧', 'https://www.zuanke8.com', 'zuanke8', 1);

-- ============================================
-- 9. 为现有用户创建默认偏好设置
-- ============================================
INSERT OR IGNORE INTO user_preferences (user_id, theme, items_per_page, default_sort, default_view)
SELECT id, 'light', 20, 'time_desc', 'list'
FROM users;

-- ============================================
-- 10. 清理过期的统计缓存（可选，用于定期维护）
-- ============================================
-- DELETE FROM statistics_cache WHERE expires_at < datetime('now');

-- ============================================
-- Migration完成
-- ============================================
