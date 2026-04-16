-- Migration: 003_add_xianbao_site.sql
-- Description: Add xianbao (线报屋) site configuration
-- Created: 2025-01-12

-- ============================================
-- 添加线报屋站点配置
-- ============================================
INSERT OR IGNORE INTO site_configs (site_id, site_name, display_name, site_url, site_type, is_active, created_at, updated_at)
VALUES ('xianbao', 'www.hxm5.com', '线报屋', 'https://www.hxm5.com', 'xianbao', 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP);

-- ============================================
-- Migration完成
-- ============================================
