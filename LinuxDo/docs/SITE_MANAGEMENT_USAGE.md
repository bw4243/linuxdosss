# Site Management Module Usage Guide

## Overview

The Site Management Module provides comprehensive functionality for managing monitoring sites and tracking their health status. This guide covers how to use the `SiteConfigManager` and `SiteHealthMonitor` classes.

## Table of Contents

1. [Site Configuration Management](#site-configuration-management)
2. [Site Health Monitoring](#site-health-monitoring)
3. [Helper Functions](#helper-functions)
4. [API Integration](#api-integration)
5. [Examples](#examples)

## Site Configuration Management

### Creating a Site

```python
from linuxdo.site_config_manager import SiteConfigManager

manager = SiteConfigManager()

# Create a new site with all fields
site_config = {
    'site_id': 'mysite',           # Required: Unique identifier
    'site_name': 'mysite.com',     # Required: Technical name
    'display_name': 'My Site',     # Required: User-friendly name
    'site_url': 'https://mysite.com',  # Required: Base URL
    'site_type': 'custom',         # Required: Site type
    'config_json': {               # Optional: Additional config
        'api_key': 'secret',
        'timeout': 30
    },
    'is_active': True              # Optional: Active status (default: True)
}

site_id = manager.create_site(site_config)
print(f"Created site with ID: {site_id}")
```

### Updating a Site

```python
# Update specific fields
update_data = {
    'display_name': 'My Updated Site',
    'is_active': False,
    'config_json': {'api_key': 'new_secret'}
}

success = manager.update_site('mysite', update_data)
if success:
    print("Site updated successfully")
```

### Getting Site Information

```python
# Get a single site
site = manager.get_site('mysite')
if site:
    print(f"Site: {site['display_name']}")
    print(f"URL: {site['site_url']}")
    print(f"Active: {site['is_active']}")
    print(f"Config: {site['config_json']}")

# List all sites
all_sites = manager.list_sites()
for site in all_sites:
    print(f"{site['site_id']}: {site['display_name']}")

# List only active sites
active_sites = manager.list_sites(active_only=True)
```

### Deleting a Site

```python
success = manager.delete_site('mysite')
if success:
    print("Site deleted successfully")
```

## Site Health Monitoring

### Performing a Health Check

```python
from linuxdo.site_config_manager import SiteHealthMonitor

monitor = SiteHealthMonitor()

# Check site health (automatically records result)
result = monitor.check_site_health('mysite')

print(f"Status: {result['status']}")  # 'online', 'offline', or 'error'
print(f"Response Time: {result['response_time']}ms")
print(f"Status Code: {result['status_code']}")
if result['error_message']:
    print(f"Error: {result['error_message']}")
```

### Recording Health Checks Manually

```python
# Record a health check result manually
success = monitor.record_health_check(
    site_id='mysite',
    status='online',
    response_time=123.45,
    status_code=200,
    error_message=None
)
```

### Getting Health History

```python
# Get last 24 hours of health checks
history = monitor.get_health_history('mysite', hours=24)

for check in history:
    print(f"{check['checked_at']}: {check['status']} ({check['response_time']}ms)")

# Get last 7 days
history_week = monitor.get_health_history('mysite', hours=168)
```

### Getting Latest Health Status

```python
latest = monitor.get_latest_health_status('mysite')
if latest:
    print(f"Latest status: {latest['status']}")
    print(f"Checked at: {latest['checked_at']}")
```

### Getting Health Summary

```python
# Get 24-hour health summary
summary = monitor.get_health_summary('mysite', hours=24)

print(f"Total Checks: {summary['total_checks']}")
print(f"Online: {summary['online_count']}")
print(f"Offline: {summary['offline_count']}")
print(f"Errors: {summary['error_count']}")
print(f"Uptime: {summary['uptime_percentage']}%")
print(f"Avg Response Time: {summary['avg_response_time']}ms")
print(f"Latest Status: {summary['latest_status']}")
```

## Helper Functions

### Getting Display Names

```python
from linuxdo.site_config_manager import get_site_display_name, get_all_site_display_names

# Get display name for a single site
display_name = get_site_display_name('linuxdo')
print(display_name)  # Output: "Linux中文社区"

# Get all display names
all_names = get_all_site_display_names()
for site_id, display_name in all_names.items():
    print(f"{site_id}: {display_name}")
```

## API Integration

The module is integrated with the Web API. The following endpoints use the site management functionality:

### GET /api/notifications
Returns notifications with site display names from the database:
```json
{
  "id": 123,
  "title": "Example Post",
  "site": "linuxdo",
  "site_display": "Linux中文社区"
}
```

### GET /api/sites
Returns site information with display names:
```json
{
  "name": "linuxdo",
  "display_name": "Linux中文社区",
  "enabled": true,
  "logged_in": true
}
```

## Examples

### Example 1: Setting Up a New Monitoring Site

```python
from linuxdo.site_config_manager import SiteConfigManager, SiteHealthMonitor

# Create site configuration
manager = SiteConfigManager()
site_config = {
    'site_id': 'techforum',
    'site_name': 'techforum.com',
    'display_name': 'Tech Forum',
    'site_url': 'https://techforum.com',
    'site_type': 'discourse',
    'config_json': {
        'api_endpoint': '/api/v1',
        'check_interval': 300
    }
}

site_id = manager.create_site(site_config)
print(f"Site created with ID: {site_id}")

# Perform initial health check
monitor = SiteHealthMonitor()
result = monitor.check_site_health('techforum')
print(f"Initial health check: {result['status']}")
```

### Example 2: Monitoring Site Health Over Time

```python
from linuxdo.site_config_manager import SiteHealthMonitor
import time

monitor = SiteHealthMonitor()

# Perform health checks every 5 minutes
for i in range(12):  # 1 hour of monitoring
    result = monitor.check_site_health('techforum')
    print(f"Check {i+1}: {result['status']} - {result['response_time']}ms")
    time.sleep(300)  # Wait 5 minutes

# Get summary after 1 hour
summary = monitor.get_health_summary('techforum', hours=1)
print(f"\nHourly Summary:")
print(f"Uptime: {summary['uptime_percentage']}%")
print(f"Average Response Time: {summary['avg_response_time']}ms")
```

### Example 3: Bulk Site Management

```python
from linuxdo.site_config_manager import SiteConfigManager, SiteHealthMonitor

manager = SiteConfigManager()
monitor = SiteHealthMonitor()

# Get all active sites
sites = manager.list_sites(active_only=True)

# Check health of all sites
for site in sites:
    result = monitor.check_site_health(site['site_id'])
    print(f"{site['display_name']}: {result['status']}")

# Get summaries
print("\n24-Hour Health Summaries:")
for site in sites:
    summary = monitor.get_health_summary(site['site_id'], hours=24)
    print(f"{site['display_name']}: {summary['uptime_percentage']}% uptime")
```

### Example 4: Updating Site Configuration

```python
from linuxdo.site_config_manager import SiteConfigManager

manager = SiteConfigManager()

# Get current configuration
site = manager.get_site('techforum')
print(f"Current display name: {site['display_name']}")

# Update configuration
manager.update_site('techforum', {
    'display_name': 'Tech Community Forum',
    'config_json': {
        'api_endpoint': '/api/v2',  # Updated API version
        'check_interval': 180       # More frequent checks
    }
})

# Verify update
updated_site = manager.get_site('techforum')
print(f"New display name: {updated_site['display_name']}")
```

### Example 5: Error Handling

```python
from linuxdo.site_config_manager import SiteConfigManager, SiteHealthMonitor

manager = SiteConfigManager()
monitor = SiteHealthMonitor()

# Handle missing required fields
try:
    manager.create_site({
        'site_id': 'incomplete',
        'site_name': 'incomplete.com'
        # Missing required fields
    })
except ValueError as e:
    print(f"Validation error: {e}")

# Handle non-existent site
site = manager.get_site('nonexistent')
if site is None:
    print("Site not found")

# Handle health check errors
result = monitor.check_site_health('offline_site')
if result['status'] == 'offline':
    print(f"Site is offline: {result['error_message']}")
elif result['status'] == 'error':
    print(f"Health check error: {result['error_message']}")
```

## Best Practices

1. **Always validate input**: The module validates required fields, but additional validation in your code is recommended.

2. **Handle errors gracefully**: Check return values and handle None/False responses appropriately.

3. **Use appropriate time windows**: For health history and summaries, choose time windows that match your monitoring needs.

4. **Monitor regularly**: Set up periodic health checks (see Task 7 for background task implementation).

5. **Keep configuration updated**: Update site configurations when URLs or settings change.

6. **Archive old health logs**: Consider implementing cleanup for old health check records to prevent database bloat.

7. **Use display names consistently**: Always use `get_site_display_name()` in user-facing interfaces.

## Troubleshooting

### Site creation fails with IntegrityError
- **Cause**: site_id already exists
- **Solution**: Use a unique site_id or update the existing site

### Health check always returns 'error'
- **Cause**: Invalid site_url or site not found
- **Solution**: Verify site exists and URL is correct

### Health check times out
- **Cause**: Site is slow or unreachable
- **Solution**: Check site availability, consider increasing timeout in future updates

### Display name not updating in API
- **Cause**: Caching or old code path
- **Solution**: Verify API is using `get_site_display_name()` function

## Related Documentation

- [Database Migrations Guide](DATABASE_MIGRATIONS.md)
- [Permission Management Usage](PERMISSION_MANAGEMENT_USAGE.md)
- [Message Enhancement Usage](MESSAGE_ENHANCEMENT_USAGE.md)
- [Admin Panel Usage](ADMIN_PANEL_USAGE.md)

## Support

For issues or questions:
1. Check the test file (`tests/test_site_config_manager.py`) for usage examples
2. Review the implementation summary (`TASK_4_SITE_MANAGEMENT_SUMMARY.md`)
3. Consult the design document (`.kiro/specs/site-permission-management/design.md`)
