-- Migration: 004_fix_xianbao_site_name.sql
-- Description: Fix xianbao site_name to include www
-- Created: 2025-01-XX

-- ============================================
-- 修复线报屋站点的 site_name 字段，添加 www 前缀
-- ============================================
UPDATE site_configs
SET site_name = 'www.hxm5.com'
WHERE site_id = 'xianbao' AND site_name = 'hxm5.com';

-- ============================================
-- Migration完成
-- ============================================
