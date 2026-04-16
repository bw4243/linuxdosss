# Quick Start: Database Migrations

## For Users

### Check if migrations are needed
```bash
python -m linuxdo.cli migrate status
```

### Run migrations
```bash
python -m linuxdo.cli migrate run
```

That's it! The system will automatically:
- Create all required tables
- Set up indexes for performance
- Initialize default data
- Preserve existing data

## For Developers

### Run tests
```bash
# Run migration tests
python -m pytest tests/test_migrations.py -v

# Or run directly
python tests/test_migrations.py
```

### View documentation
See `docs/DATABASE_MIGRATIONS.md` for complete documentation.

## What Was Created

### Tables
- `user_site_permissions` - Site access control
- `message_priorities` - Important message flags
- `user_filter_rules` - Custom filters
- `site_configs` - Site management
- `site_health_logs` - Health monitoring
- `user_preferences` - UI preferences
- `statistics_cache` - Performance cache

### Default Data
- Linux.do site configuration
- Zuanke8 site configuration
- Default preferences for existing users

## Troubleshooting

### "Database is locked"
Wait a moment and try again. Ensure no other processes are using the database.

### "Migration failed"
Check the error message. The migration is idempotent, so you can safely run it again after fixing issues.

### Need help?
See `docs/DATABASE_MIGRATIONS.md` for detailed troubleshooting.
