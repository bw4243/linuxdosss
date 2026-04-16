# Migration 002: Site Permissions and Enhancements

## Overview

Migration 002 adds comprehensive site permission management, message enhancements, site management, analytics, and user preferences to the LinuxDo monitoring system.

## What's New

### 1. Site Permission Management
- **user_site_permissions** table: Controls which sites each user can access
- Allows administrators to grant/revoke site access per user
- Supports multi-site monitoring with granular permissions

### 2. Message Enhancements
- **message_priorities** table: Users can mark messages as important
- **user_filter_rules** table: Custom filtering rules (blacklist, whitelist, score threshold)
- Enhanced message search and export capabilities

### 3. Site Management
- **site_configs** table: Centralized site configuration management
- **site_health_logs** table: Track site health and response times
- Support for site aliases and display names

### 4. Analytics & Statistics
- **statistics_cache** table: Cache for analytics data
- Support for message trends, site distribution, and activity heatmaps
- Keyword extraction and word cloud generation

### 5. User Preferences
- **user_preferences** table: Personalized user settings
- Theme preferences (light/dark/auto)
- Notification settings (browser/email)
- Display preferences (items per page, sort order, view mode)

## Database Schema

### New Tables

1. **user_site_permissions**
   - Links users to sites they can access
   - Foreign keys: user_id → users(id), site_id → site_configs(site_id)
   - Unique constraint on (user_id, site_id)

2. **message_priorities**
   - Stores user-specific message importance flags
   - Foreign keys: user_id → users(id), post_id → posts(id)
   - Unique constraint on (user_id, post_id)

3. **user_filter_rules**
   - Stores custom filtering rules per user
   - JSON fields for blacklist/whitelist keywords
   - One rule set per user

4. **site_configs**
   - Central repository for site configurations
   - Includes display names, URLs, and JSON config
   - Unique site_id for each site

5. **site_health_logs**
   - Historical health check data
   - Tracks response times and error messages
   - Indexed by site_id and checked_at

6. **user_preferences**
   - User-specific UI and notification preferences
   - One preference set per user
   - Includes theme, pagination, and notification settings

7. **statistics_cache**
   - Temporary cache for expensive analytics queries
   - Includes expiration timestamps
   - Automatically cleaned up

### Default Data

The migration automatically creates:
- **linuxdo** site config (Linux中文社区)
- **zuanke8** site config (赚客吧)
- Default preferences for existing users

## Running the Migration

### Check Migration Status

```bash
python -m linuxdo.cli migrate status
```

This will show:
- Number of applied migrations
- Number of pending migrations
- List of migration files

### Apply Migrations

```bash
python -m linuxdo.cli migrate run
```

This will:
1. Create all new tables
2. Create all indexes
3. Insert default site configurations
4. Create default user preferences

### Verify Migration

```bash
python verify_migration.py
```

This verification script checks:
- All tables are created
- All indexes are created
- Default site configs exist
- Table structures are correct

## Migration Safety

### Idempotency
The migration is idempotent - it can be run multiple times safely:
- Uses `CREATE TABLE IF NOT EXISTS`
- Uses `CREATE INDEX IF NOT EXISTS`
- Uses `INSERT OR IGNORE` for default data

### Backward Compatibility
- Existing tables are not modified
- Existing data is preserved
- New tables use foreign keys with CASCADE delete
- No breaking changes to existing functionality

### Rollback
If you need to rollback:
1. Backup your database first
2. Manually drop the new tables:

```sql
DROP TABLE IF EXISTS statistics_cache;
DROP TABLE IF EXISTS user_preferences;
DROP TABLE IF EXISTS site_health_logs;
DROP TABLE IF EXISTS site_configs;
DROP TABLE IF EXISTS user_filter_rules;
DROP TABLE IF EXISTS message_priorities;
DROP TABLE IF EXISTS user_site_permissions;
```

3. Remove the migration record:

```sql
DELETE FROM schema_migrations WHERE migration_name = '002_add_site_permissions_and_enhancements.sql';
```

## Testing

### Unit Tests
Run the comprehensive migration test suite:

```bash
python tests/test_migrations.py
```

Tests include:
- Fresh database migration
- Migration idempotency
- Table creation verification
- Index creation verification
- Foreign key constraints
- Default data insertion

### Integration Tests
Test on a fresh database:

```bash
python test_fresh_migration.py
```

This creates a temporary database and verifies:
- All migrations apply successfully
- All tables and indexes are created
- Default data is inserted
- Re-running migrations is safe

## Post-Migration Steps

After running the migration:

1. **Verify Database**
   ```bash
   python verify_migration.py
   ```

2. **Check Migration Status**
   ```bash
   python -m linuxdo.cli migrate status
   ```

3. **Test Application**
   - Start the web server
   - Verify user login works
   - Check that existing data is accessible

## Troubleshooting

### Migration Fails
If the migration fails:
1. Check the error message in the logs
2. Verify database file permissions
3. Ensure no other process is using the database
4. Check disk space

### Missing Tables
If tables are missing after migration:
1. Run `python -m linuxdo.cli migrate status`
2. Check if migration was recorded in schema_migrations
3. Re-run migration: `python -m linuxdo.cli migrate run`

### Foreign Key Errors
If you get foreign key constraint errors:
1. Ensure migration 001 was applied first
2. Check that users table exists
3. Verify foreign keys are enabled: `PRAGMA foreign_keys = ON`

## Performance Considerations

### Indexes
The migration creates indexes on:
- user_site_permissions(user_id, site_id)
- message_priorities(user_id, post_id)
- site_health_logs(site_id, checked_at)
- statistics_cache(cache_key, expires_at)

These indexes optimize:
- Permission checks
- Message priority lookups
- Health history queries
- Cache lookups

### Cache Management
The statistics_cache table should be periodically cleaned:

```sql
DELETE FROM statistics_cache WHERE expires_at < datetime('now');
```

Consider adding this to a maintenance cron job.

## Next Steps

After migration, you can:
1. Configure site permissions for users
2. Set up site health monitoring
3. Enable analytics and statistics
4. Configure user preferences
5. Implement message filtering rules

See the main documentation for details on using these features.

## Support

For issues or questions:
1. Check the logs in the application
2. Run verification scripts
3. Review the migration SQL file
4. Check the test suite for examples

## References

- Migration file: `migrations/002_add_site_permissions_and_enhancements.sql`
- Test suite: `tests/test_migrations.py`
- Verification script: `verify_migration.py`
- Design document: `.kiro/specs/site-permission-management/design.md`
