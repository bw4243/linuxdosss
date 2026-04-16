# Database Migrations Guide

## Overview

The LinuxDo monitoring system uses a migration-based approach to manage database schema changes. This ensures that database updates are applied consistently across all environments.

## Migration System

### Components

1. **Migration Files**: SQL files in the `migrations/` directory
2. **Migration Tracker**: `schema_migrations` table tracks applied migrations
3. **Migration CLI**: Commands to run and check migration status

### Migration Files

Migration files are stored in the `migrations/` directory and follow this naming convention:

```
NNN_description.sql
```

Where:
- `NNN` is a zero-padded sequential number (001, 002, etc.)
- `description` is a brief description of the migration

Example: `002_add_site_permissions_and_enhancements.sql`

### Current Migrations

#### 001_add_user_auth.sql
- Creates user authentication tables
- Adds user sessions management
- Implements user post status tracking
- Creates audit logs

#### 002_add_site_permissions_and_enhancements.sql
- Adds site-level permission management
- Implements message priority and filtering
- Creates site configuration and health monitoring
- Adds user preferences and statistics caching

## Using Migrations

### Check Migration Status

To see which migrations have been applied and which are pending:

```bash
python -m linuxdo.cli migrate status
```

Output example:
```
=== Database Migration Status ===

Database: D:\Develop\script\LinuxDo\dev_data\posts.db
Applied migrations: 2
Pending migrations: 0

✅ Applied Migrations:
   ✓ 001_add_user_auth.sql
   ✓ 002_add_site_permissions_and_enhancements.sql

✅ Database is up to date!
```

### Run Pending Migrations

To apply all pending migrations:

```bash
python -m linuxdo.cli migrate run
```

Or simply:

```bash
python -m linuxdo.cli migrate
```

Output example:
```
🔄 Running database migrations...

✅ Successfully applied 2 migration(s)
```

### First-Time Setup

When setting up a new database, run migrations to create all required tables:

```bash
# Initialize database with all migrations
python -m linuxdo.cli migrate run
```

## Creating New Migrations

### Step 1: Create Migration File

Create a new SQL file in the `migrations/` directory:

```bash
# Example: migrations/003_add_new_feature.sql
```

### Step 2: Write Migration SQL

Use `CREATE TABLE IF NOT EXISTS` and `CREATE INDEX IF NOT EXISTS` to make migrations idempotent:

```sql
-- Migration: 003_add_new_feature.sql
-- Description: Add new feature tables
-- Created: 2025-01-12

-- Create new table
CREATE TABLE IF NOT EXISTS new_feature (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes
CREATE INDEX IF NOT EXISTS idx_new_feature_name ON new_feature(name);

-- Insert default data
INSERT OR IGNORE INTO new_feature (name) VALUES ('default');
```

### Step 3: Test Migration

Test the migration on a fresh database:

```bash
# Run the test script
python test_migration.py
```

### Step 4: Apply Migration

Apply the migration to your database:

```bash
python -m linuxdo.cli migrate run
```

## Migration Best Practices

### 1. Idempotency

Always use `IF NOT EXISTS` clauses to make migrations idempotent:

```sql
CREATE TABLE IF NOT EXISTS my_table (...);
CREATE INDEX IF NOT EXISTS idx_my_index ON my_table(column);
```

### 2. Foreign Keys

Use foreign keys with appropriate cascade rules:

```sql
FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
```

### 3. Default Values

Provide sensible defaults for new columns:

```sql
is_active BOOLEAN DEFAULT 1
```

### 4. Indexes

Create indexes for frequently queried columns:

```sql
CREATE INDEX IF NOT EXISTS idx_table_column ON table(column);
```

### 5. Data Migration

When adding new tables, consider initializing with default data:

```sql
INSERT OR IGNORE INTO site_configs (site_id, site_name, display_name)
VALUES ('linuxdo', 'linux.do', 'Linux中文社区');
```

### 6. Backward Compatibility

When modifying existing tables:
- Add new columns with default values
- Don't remove columns (mark as deprecated instead)
- Use `ALTER TABLE` carefully

## Migration Schema

### schema_migrations Table

The system tracks applied migrations in the `schema_migrations` table:

```sql
CREATE TABLE schema_migrations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    migration_name TEXT UNIQUE NOT NULL,
    applied_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

## Troubleshooting

### Migration Failed

If a migration fails:

1. Check the error message for details
2. Fix the SQL in the migration file
3. Manually rollback changes if needed
4. Remove the failed migration record:

```sql
DELETE FROM schema_migrations WHERE migration_name = 'XXX_failed_migration.sql';
```

5. Run the migration again

### Database Locked

If you get a "database is locked" error:

1. Ensure no other processes are accessing the database
2. Check for stale lock files
3. Wait a moment and try again

### Missing Migrations Table

If the `schema_migrations` table doesn't exist:

```bash
# Run migrations to create it
python -m linuxdo.cli migrate run
```

## Testing Migrations

### Automated Testing

Use the provided test script to verify migrations:

```bash
# Test on a temporary database
python test_migration.py
```

This script:
- Creates a temporary database
- Runs all migrations
- Verifies all tables and indexes were created
- Tests idempotency
- Cleans up after testing

### Manual Verification

Verify migration results:

```bash
# Check migration status
python -m linuxdo.cli migrate status

# Verify database schema
python verify_migration.py
```

## Database Backup

Before running migrations on production:

1. **Backup the database**:
   ```bash
   cp dev_data/posts.db dev_data/posts.db.backup
   ```

2. **Run migrations**:
   ```bash
   python -m linuxdo.cli migrate run
   ```

3. **Verify results**:
   ```bash
   python -m linuxdo.cli migrate status
   python verify_migration.py
   ```

4. **If issues occur, restore backup**:
   ```bash
   cp dev_data/posts.db.backup dev_data/posts.db
   ```

## Integration with Setup

Migrations are automatically run during:

- Initial setup wizard
- Database initialization
- System upgrades

## API Reference

### Python API

```python
from linuxdo.db_migrate import run_migrations, migration_status

# Run migrations
result = run_migrations()
print(f"Applied {result['applied']} migrations")

# Check status
status = migration_status()
print(f"Applied: {status['total_applied']}")
print(f"Pending: {status['total_pending']}")
```

### CLI Commands

```bash
# Show migration status
python -m linuxdo.cli migrate status

# Run pending migrations
python -m linuxdo.cli migrate run

# Backward compatible (runs migrations)
python -m linuxdo.cli migrate
```

## Future Enhancements

Planned improvements to the migration system:

1. **Rollback Support**: Add down migrations for rollback capability
2. **Migration Validation**: Pre-flight checks before applying migrations
3. **Dry Run Mode**: Preview migration changes without applying
4. **Migration History**: Detailed history of migration execution
5. **Multi-Database Support**: Support for different database backends

## References

- [SQLite Documentation](https://www.sqlite.org/docs.html)
- [Database Migration Best Practices](https://www.prisma.io/dataguide/types/relational/what-are-database-migrations)
- [Schema Versioning](https://martinfowler.com/articles/evodb.html)
