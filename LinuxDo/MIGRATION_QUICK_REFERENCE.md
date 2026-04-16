# Database Migration Quick Reference

## Quick Commands

### Check Migration Status
```bash
python -m linuxdo.cli migrate status
```

### Apply Migrations
```bash
python -m linuxdo.cli migrate run
```

### Run Tests
```bash
python tests/test_migrations.py
```

## What Was Created

### 7 New Tables
- `user_site_permissions` - Site access control
- `message_priorities` - Message importance flags
- `user_filter_rules` - Custom filtering
- `site_configs` - Site configuration
- `site_health_logs` - Health monitoring
- `user_preferences` - User settings
- `statistics_cache` - Analytics cache

### 9 New Indexes
All optimized for common queries on user_id, site_id, post_id, and timestamps.

### Default Data
- 2 site configs: linuxdo (Linux中文社区) and zuanke8 (赚客吧)

## Migration Safety

✅ **Idempotent** - Can run multiple times safely
✅ **Backward Compatible** - No breaking changes
✅ **Foreign Keys** - Proper cascade deletes
✅ **Tested** - 7 comprehensive tests passing

## Verification

After running migration, verify with:
```bash
python -m linuxdo.cli migrate status
```

Expected output:
```
✅ Applied Migrations:
   ✓ 001_add_user_auth.sql
   ✓ 002_add_site_permissions_and_enhancements.sql

✅ Database is up to date!
```

## Documentation

- Full guide: `docs/MIGRATION_002_GUIDE.md`
- Implementation summary: `TASK_1_IMPLEMENTATION_SUMMARY.md`
- General migrations: `docs/DATABASE_MIGRATIONS.md`

## Support

If issues occur:
1. Check migration status
2. Review error logs
3. Run test suite
4. See troubleshooting in docs/MIGRATION_002_GUIDE.md
