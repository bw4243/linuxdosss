# Message Enhancement Module - Usage Guide

## Overview

The Message Enhancement Module provides four key features for improving the user experience with messages in the LinuxDo monitoring system:

1. **Priority Management** - Mark messages as important
2. **Search Engine** - Search messages with multiple filters
3. **Export** - Export messages to CSV or JSON
4. **Custom Filters** - Create personalized filter rules

## Quick Start

### 1. Priority Management

```python
from linuxdo.message_enhancement import MessagePriorityManager

# Initialize
priority_mgr = MessagePriorityManager()

# Mark a message as important
priority_mgr.set_priority(user_id=1, post_id=123, is_important=True)

# Check if a message is important
is_important = priority_mgr.get_priority(user_id=1, post_id=123)

# Get all important messages for a user
important_ids = priority_mgr.get_important_posts(user_id=1, limit=50)

# Batch get priorities for multiple messages
priorities = priority_mgr.get_priorities_for_posts(
    user_id=1, 
    post_ids=[123, 124, 125]
)
# Returns: {123: True, 124: False, 125: True}
```

### 2. Search Engine

```python
from linuxdo.message_enhancement import MessageSearchEngine

# Initialize
search_engine = MessageSearchEngine()

# Simple keyword search
results = search_engine.search(user_id=1, keyword="Python")

# Advanced search with multiple filters
results = search_engine.search(
    user_id=1,
    keyword="Python",
    start_date="2024-01-01",
    end_date="2024-12-31",
    site="linuxdo",
    only_important=True,
    limit=20,
    offset=0
)

# Each result includes:
# - All post fields (id, title, url, site, etc.)
# - is_important flag
# - highlighted_title (with <mark> tags around keywords)

# Count results for pagination
total = search_engine.count_search_results(
    user_id=1,
    keyword="Python",
    site="linuxdo"
)
```

### 3. Export

```python
from linuxdo.message_enhancement import MessageExporter

# Initialize
exporter = MessageExporter()

# Export to CSV
csv_content = exporter.export_csv(posts)
# Save to file
with open('messages.csv', 'w', encoding='utf-8') as f:
    f.write(csv_content)

# Export to JSON
json_content = exporter.export_json(posts)
with open('messages.json', 'w', encoding='utf-8') as f:
    f.write(json_content)

# Export with metadata
json_with_meta = exporter.export_with_metadata(posts, format='json')
# Includes: export_time, total_count, format_version
```

### 4. Custom Filters

```python
from linuxdo.message_enhancement import MessageFilterManager

# Initialize
filter_mgr = MessageFilterManager()

# Save filter rules
filter_mgr.save_filter_rules(
    user_id=1,
    blacklist_keywords=['spam', 'advertisement', 'scam'],
    whitelist_keywords=['python', 'linux', 'programming'],
    min_score=3.0,
    enabled=True
)

# Get user's filter rules
rules = filter_mgr.get_filter_rules(user_id=1)
# Returns: {
#     'blacklist_keywords': ['spam', 'advertisement', 'scam'],
#     'whitelist_keywords': ['python', 'linux', 'programming'],
#     'min_score': 3.0,
#     'enabled': True
# }

# Apply filters to a list of posts
filtered_posts = filter_mgr.apply_filters(user_id=1, posts=all_posts)

# Delete filter rules
filter_mgr.delete_filter_rules(user_id=1)
```

## API Integration Examples

### Priority API Endpoint

```python
from linuxdo.message_enhancement import MessagePriorityManager

def set_message_priority(request):
    """POST /api/messages/:post_id/priority"""
    user_id = get_current_user_id(request)
    post_id = request.path_params['post_id']
    is_important = request.json.get('is_important', False)
    
    priority_mgr = MessagePriorityManager()
    success = priority_mgr.set_priority(user_id, post_id, is_important)
    
    return {'success': success}
```

### Search API Endpoint

```python
from linuxdo.message_enhancement import MessageSearchEngine

def search_messages(request):
    """GET /api/messages/search"""
    user_id = get_current_user_id(request)
    
    # Get query parameters
    keyword = request.query_params.get('keyword')
    start_date = request.query_params.get('start_date')
    end_date = request.query_params.get('end_date')
    site = request.query_params.get('site')
    only_important = request.query_params.get('only_important') == 'true'
    limit = int(request.query_params.get('limit', 20))
    offset = int(request.query_params.get('offset', 0))
    
    search_engine = MessageSearchEngine()
    
    # Get results
    results = search_engine.search(
        user_id=user_id,
        keyword=keyword,
        start_date=start_date,
        end_date=end_date,
        site=site,
        only_important=only_important,
        limit=limit,
        offset=offset
    )
    
    # Get total count
    total = search_engine.count_search_results(
        user_id=user_id,
        keyword=keyword,
        start_date=start_date,
        end_date=end_date,
        site=site,
        only_important=only_important
    )
    
    return {
        'results': results,
        'total': total,
        'limit': limit,
        'offset': offset
    }
```

### Export API Endpoint

```python
from linuxdo.message_enhancement import MessageSearchEngine, MessageExporter

def export_messages(request):
    """GET /api/messages/export"""
    user_id = get_current_user_id(request)
    format = request.query_params.get('format', 'json')  # 'csv' or 'json'
    
    # Get search parameters (same as search endpoint)
    keyword = request.query_params.get('keyword')
    # ... other parameters
    
    # Search for messages
    search_engine = MessageSearchEngine()
    posts = search_engine.search(
        user_id=user_id,
        keyword=keyword,
        # ... other parameters
        limit=None  # No limit for export
    )
    
    # Export
    exporter = MessageExporter()
    if format == 'csv':
        content = exporter.export_csv(posts)
        content_type = 'text/csv'
        filename = 'messages.csv'
    else:
        content = exporter.export_with_metadata(posts, format='json')
        content_type = 'application/json'
        filename = 'messages.json'
    
    return Response(
        content=content,
        content_type=content_type,
        headers={
            'Content-Disposition': f'attachment; filename="{filename}"'
        }
    )
```

### Filter Rules API Endpoints

```python
from linuxdo.message_enhancement import MessageFilterManager

def get_filter_rules(request):
    """GET /api/user/filter-rules"""
    user_id = get_current_user_id(request)
    
    filter_mgr = MessageFilterManager()
    rules = filter_mgr.get_filter_rules(user_id)
    
    return rules

def update_filter_rules(request):
    """PUT /api/user/filter-rules"""
    user_id = get_current_user_id(request)
    
    blacklist = request.json.get('blacklist_keywords', [])
    whitelist = request.json.get('whitelist_keywords', [])
    min_score = request.json.get('min_score', 0.0)
    enabled = request.json.get('enabled', True)
    
    filter_mgr = MessageFilterManager()
    success = filter_mgr.save_filter_rules(
        user_id=user_id,
        blacklist_keywords=blacklist,
        whitelist_keywords=whitelist,
        min_score=min_score,
        enabled=enabled
    )
    
    return {'success': success}
```

## Frontend Integration Examples

### Priority Toggle Button

```javascript
async function togglePriority(postId, currentState) {
    const response = await fetch(`/api/messages/${postId}/priority`, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({is_important: !currentState})
    });
    
    const data = await response.json();
    if (data.success) {
        // Update UI
        updatePriorityIcon(postId, !currentState);
    }
}
```

### Search Form

```javascript
async function searchMessages() {
    const keyword = document.getElementById('search-keyword').value;
    const startDate = document.getElementById('start-date').value;
    const endDate = document.getElementById('end-date').value;
    const site = document.getElementById('site-filter').value;
    const onlyImportant = document.getElementById('only-important').checked;
    
    const params = new URLSearchParams({
        keyword: keyword,
        start_date: startDate,
        end_date: endDate,
        site: site,
        only_important: onlyImportant,
        limit: 20,
        offset: 0
    });
    
    const response = await fetch(`/api/messages/search?${params}`);
    const data = await response.json();
    
    displayResults(data.results);
    updatePagination(data.total, data.limit, data.offset);
}
```

### Export Button

```javascript
function exportMessages(format) {
    // Get current search parameters
    const params = getCurrentSearchParams();
    params.set('format', format);
    
    // Download file
    window.location.href = `/api/messages/export?${params}`;
}
```

### Filter Rules Form

```javascript
async function saveFilterRules() {
    const blacklist = document.getElementById('blacklist').value
        .split(',').map(k => k.trim()).filter(k => k);
    const whitelist = document.getElementById('whitelist').value
        .split(',').map(k => k.trim()).filter(k => k);
    const minScore = parseFloat(document.getElementById('min-score').value);
    const enabled = document.getElementById('filter-enabled').checked;
    
    const response = await fetch('/api/user/filter-rules', {
        method: 'PUT',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
            blacklist_keywords: blacklist,
            whitelist_keywords: whitelist,
            min_score: minScore,
            enabled: enabled
        })
    });
    
    const data = await response.json();
    if (data.success) {
        showNotification('Filter rules saved successfully');
    }
}
```

## Database Schema

### message_priorities Table

```sql
CREATE TABLE message_priorities (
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

CREATE INDEX idx_message_priorities_user_post ON message_priorities(user_id, post_id);
CREATE INDEX idx_message_priorities_important ON message_priorities(user_id, is_important) 
    WHERE is_important = 1;
```

### user_filter_rules Table

```sql
CREATE TABLE user_filter_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE,
    blacklist_keywords TEXT,  -- JSON array
    whitelist_keywords TEXT,  -- JSON array
    min_score REAL DEFAULT 0.0,
    enabled BOOLEAN DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
```

## Testing

Run the comprehensive test suite:

```bash
python -m pytest tests/test_message_enhancement.py -v
```

Test with custom database:

```python
from linuxdo.message_enhancement import MessagePriorityManager

# Use custom database for testing
manager = MessagePriorityManager(db_path='/path/to/test.db')
```

## Performance Tips

1. **Batch Operations**: Use `get_priorities_for_posts()` instead of multiple `get_priority()` calls
2. **Pagination**: Always use limit/offset for large result sets
3. **Indexes**: The module creates appropriate indexes automatically
4. **Caching**: Consider caching filter rules in memory for the request duration
5. **Export Limits**: Consider adding a maximum export limit for very large datasets

## Error Handling

All methods include error handling and return safe defaults:

- Invalid inputs return `False` or empty lists/dicts
- Database errors are logged and don't crash the application
- All operations are transaction-safe

## Security Considerations

1. **User Isolation**: All operations are scoped to user_id
2. **SQL Injection**: Uses parameterized queries throughout
3. **Input Validation**: Validates user_id and post_id
4. **XSS Prevention**: Keyword highlighting uses proper HTML escaping
5. **Foreign Keys**: CASCADE DELETE ensures data consistency

## Support

For issues or questions:
- Check the test file: `tests/test_message_enhancement.py`
- Review the implementation: `linuxdo/message_enhancement.py`
- See the summary: `TASK_3_MESSAGE_ENHANCEMENT_SUMMARY.md`
