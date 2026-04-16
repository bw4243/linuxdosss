# Permission Management Usage Guide

## Overview

The permission management system allows administrators to control which sites users can access in the LinuxDo monitoring system. This provides fine-grained access control at the site level.

## Core Concepts

### Site Permissions

- **All Sites Access**: When a user has no site permissions configured (empty list), they have access to all sites
- **Restricted Access**: When a user has specific sites configured, they can only access those sites
- **Admin Privileges**: Admins without explicit permissions have access to all sites by default

### Permission Levels

1. **No Restrictions** (empty permissions list): User can access all sites
2. **Specific Sites**: User can only access configured sites
3. **Admin Override**: Admins can be restricted if needed, but default to all sites

## Using PermissionManager

### Basic Usage

```python
from linuxdo.permission_manager import PermissionManager

# Initialize the manager
pm = PermissionManager()

# Get user's site permissions
sites = pm.get_user_sites(user_id=1)
# Returns: ['linuxdo', 'zuanke8'] or [] for all sites

# Set user's site permissions
pm.set_user_sites(user_id=1, site_ids=['linuxdo'])
# User can now only access linuxdo

# Grant access to all sites
pm.set_user_sites(user_id=1, site_ids=[])
# Empty list = all sites

# Check if user has permission for a specific site
has_access = pm.has_site_permission(user_id=1, site_id='linuxdo')
# Returns: True or False

# Get all available sites
sites = pm.get_all_sites()
# Returns: [{'id': 'linuxdo', 'name': 'linux.do', ...}, ...]
```

### Error Handling

```python
from linuxdo.permission_manager import PermissionError

try:
    pm.set_user_sites(user_id=999, site_ids=['linuxdo'])
except PermissionError as e:
    print(f"Permission error: {e}")
    # Handle error (user doesn't exist)

try:
    pm.set_user_sites(user_id=1, site_ids=['invalid_site'])
except PermissionError as e:
    print(f"Permission error: {e}")
    # Handle error (invalid site ID)
```

## Using UserManager with Permissions

### Creating Users with Permissions

```python
from linuxdo.user_manager import UserManager, UserCreateRequest

um = UserManager()

# Create user with specific site access
request = UserCreateRequest(
    username='newuser',
    password='SecurePass123',
    nickname='New User',
    role='user',
    site_permissions=['linuxdo']  # Only access to linuxdo
)

user = um.create_user(request)

# Create user with access to all sites
request = UserCreateRequest(
    username='poweruser',
    password='SecurePass123',
    site_permissions=[]  # Access to all sites
)

user = um.create_user(request)

# Create user without specifying permissions (defaults to all sites)
request = UserCreateRequest(
    username='defaultuser',
    password='SecurePass123'
    # site_permissions not specified = all sites
)

user = um.create_user(request)
```

### Updating User Permissions

```python
from linuxdo.user_manager import UserUpdateRequest

# Update only site permissions
request = UserUpdateRequest(
    site_permissions=['linuxdo', 'zuanke8']
)

updated_user = um.update_user(user_id=1, request=request)

# Update user info and permissions together
request = UserUpdateRequest(
    nickname='Updated Name',
    role='admin',
    site_permissions=['linuxdo']
)

updated_user = um.update_user(user_id=1, request=request)

# Remove all restrictions (grant all sites)
request = UserUpdateRequest(
    site_permissions=[]
)

updated_user = um.update_user(user_id=1, request=request)
```

### Listing Users with Permissions

```python
# List all users with their site permissions
result = um.list_users(page=1, limit=20)

for user in result['users']:
    print(f"User: {user['username']}")
    print(f"Role: {user['role']}")
    print(f"Sites: {user['site_permissions']}")
    # Empty list means access to all sites
    if not user['site_permissions']:
        print("  -> Access to all sites")
    else:
        print(f"  -> Access to: {', '.join(user['site_permissions'])}")

# Search users with filters
result = um.list_users(
    page=1,
    limit=20,
    search='john',  # Search by username/nickname
    role='user'     # Filter by role
)
```

## Common Scenarios

### Scenario 1: Restrict User to Single Site

```python
pm = PermissionManager()

# User should only see linuxdo posts
pm.set_user_sites(user_id=5, site_ids=['linuxdo'])

# Verify
assert pm.has_site_permission(5, 'linuxdo') == True
assert pm.has_site_permission(5, 'zuanke8') == False
```

### Scenario 2: Grant User Access to Multiple Sites

```python
# User should see both linuxdo and zuanke8
pm.set_user_sites(user_id=5, site_ids=['linuxdo', 'zuanke8'])

# Verify
assert pm.has_site_permission(5, 'linuxdo') == True
assert pm.has_site_permission(5, 'zuanke8') == True
```

### Scenario 3: Remove All Restrictions

```python
# Grant access to all sites
pm.set_user_sites(user_id=5, site_ids=[])

# Verify - should have access to all sites
assert pm.has_site_permission(5, 'linuxdo') == True
assert pm.has_site_permission(5, 'zuanke8') == True
assert pm.has_site_permission(5, 'any_site') == True
```

### Scenario 4: Admin with Restricted Access

```python
# Even admins can be restricted if needed
pm.set_user_sites(user_id=1, site_ids=['linuxdo'])

# Admin now only has access to linuxdo
assert pm.has_site_permission(1, 'linuxdo') == True
assert pm.has_site_permission(1, 'zuanke8') == False
```

### Scenario 5: Bulk User Creation with Permissions

```python
um = UserManager()

users_to_create = [
    ('user1', ['linuxdo']),
    ('user2', ['zuanke8']),
    ('user3', ['linuxdo', 'zuanke8']),
    ('user4', []),  # All sites
]

for username, sites in users_to_create:
    request = UserCreateRequest(
        username=username,
        password='TempPass123',
        site_permissions=sites
    )
    user = um.create_user(request)
    print(f"Created {username} with access to: {sites or 'all sites'}")
```

## API Integration

When implementing API endpoints, use the permission system to filter data:

```python
def get_posts_for_user(user_id: int):
    """Get posts filtered by user's site permissions."""
    pm = PermissionManager()
    user_sites = pm.get_user_sites(user_id)
    
    if not user_sites:
        # User has access to all sites
        return get_all_posts()
    else:
        # Filter posts by user's allowed sites
        return get_posts_by_sites(user_sites)

def check_post_access(user_id: int, post_site: str):
    """Check if user can access a post from a specific site."""
    pm = PermissionManager()
    
    if not pm.has_site_permission(user_id, post_site):
        raise PermissionError("User does not have access to this site")
    
    return True
```

## Database Schema

### user_site_permissions Table

```sql
CREATE TABLE user_site_permissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    site_id TEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, site_id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
```

### site_configs Table

```sql
CREATE TABLE site_configs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id TEXT UNIQUE NOT NULL,
    site_name TEXT NOT NULL,
    display_name TEXT NOT NULL,
    site_url TEXT NOT NULL,
    site_type TEXT NOT NULL,
    config_json TEXT,
    is_active BOOLEAN DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);
```

## Best Practices

1. **Default to All Sites**: When creating users, consider defaulting to all sites access unless there's a specific reason to restrict

2. **Validate Site IDs**: Always validate site IDs against site_configs before setting permissions

3. **Handle Errors Gracefully**: Permission operations can fail - always use try-catch blocks

4. **Log Permission Changes**: All permission changes are logged automatically for audit purposes

5. **Check Permissions Early**: Check permissions at the API layer before processing requests

6. **Use Empty List for All Sites**: Use `[]` instead of listing all sites explicitly for "all sites" access

7. **Admin Flexibility**: Remember that admins can be restricted if needed, but default to all sites

## Troubleshooting

### User Can't Access Any Sites

```python
# Check user's permissions
sites = pm.get_user_sites(user_id)
print(f"User has access to: {sites}")

# If empty list, user should have all sites
# If specific sites, check if they're valid
all_sites = pm.get_all_sites()
print(f"Available sites: {[s['id'] for s in all_sites]}")
```

### Permission Changes Not Taking Effect

```python
# Verify the change was saved
pm.set_user_sites(user_id, ['linuxdo'])

# Immediately check
sites = pm.get_user_sites(user_id)
assert sites == ['linuxdo'], "Permission change failed"
```

### Invalid Site ID Error

```python
# Get list of valid sites first
all_sites = pm.get_all_sites()
valid_site_ids = [s['id'] for s in all_sites]

# Only use valid site IDs
pm.set_user_sites(user_id, valid_site_ids)
```

## Migration Notes

When migrating from a system without permissions:

1. Run migration 002 to create required tables
2. Existing users will have no permissions configured (= all sites access)
3. No action needed for backward compatibility
4. Gradually configure permissions as needed

## Security Considerations

1. **Permission Checks**: Always check permissions before serving data
2. **Audit Logging**: All permission changes are logged
3. **Validation**: Site IDs are validated against site_configs
4. **Cascade Deletes**: Permissions are automatically deleted when users are deleted
5. **Transaction Safety**: Permission updates use transactions for consistency

## Future Enhancements

Potential future improvements:

- Role-based default permissions
- Permission templates
- Bulk permission updates
- Permission inheritance
- Time-based permissions
- Permission history tracking
