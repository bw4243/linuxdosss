# AI Reply User ID Filtering

## Overview

The AI reply system now includes user ID filtering functionality to prevent automatic replies to posts from specific users, such as system accounts, administrators, or other special users.

## Features

### User ID Range Filtering

Posts from authors whose `user_id` falls within a configured range will be automatically skipped and not receive AI-generated replies.

**Default Configuration:**
- Minimum User ID: `0`
- Maximum User ID: `1000`

This default range typically covers system users, administrators, and other special accounts on most forum platforms.

## Configuration

### Environment Variables

Add the following to your `.env` file:

```bash
# Skip replies to users with user_id in this range
AI_REPLY_SKIP_USER_ID_MIN=0
AI_REPLY_SKIP_USER_ID_MAX=1000
```

### Configuration Options

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `AI_REPLY_SKIP_USER_ID_MIN` | integer | `0` | Minimum user ID to skip (inclusive) |
| `AI_REPLY_SKIP_USER_ID_MAX` | integer | `1000` | Maximum user ID to skip (inclusive) |

## How It Works

### 1. Post Filtering

When processing lottery posts for AI replies, the system:

1. Fetches the `author_user_id` from the database
2. Checks if the `author_user_id` falls within the configured skip range
3. If yes, marks the post as `skipped` and logs the reason
4. If no, continues with normal AI reply processing

### 2. Logging

When a post is skipped due to user ID filtering, the system logs:

- The post ID
- The author's user ID
- The configured skip range
- The post title (truncated)

Example log entry:
```
INFO: Skipping post from filtered author
  post_id: 12345
  author_user_id: 500
  title: "抽奖活动 - 免费送..."
  skip_range: [0, 1000]
```

### 3. Database Status

Posts skipped due to user ID filtering are marked with:
- `ai_reply_status`: `'skipped'`

This prevents the system from attempting to process them again in future runs.

## Implementation Details

### TopicContentFetcher Class

A new `TopicContentFetcher` class has been added to handle topic content fetching and user filtering:

```python
from linuxdo.topic_content_fetcher import TopicContentFetcher

fetcher = TopicContentFetcher()

# Check if an author should be skipped
should_skip = fetcher.should_skip_author(author_user_id=500)  # Returns True

# Check if a topic has enough replies
has_enough = fetcher.has_enough_replies(reply_count=10)  # Returns True
```

### AIReplyManager Integration

The `AIReplyManager` now integrates user ID filtering at the earliest stage of processing:

1. **Early Filtering**: User ID check happens before lottery keyword detection
2. **Efficient Processing**: Filtered posts are skipped immediately, saving API calls
3. **Comprehensive Logging**: All skip decisions are logged with detailed reasons

## Use Cases

### 1. Skip System Users

Prevent AI replies to posts from system accounts (typically user_id 0-100):

```bash
AI_REPLY_SKIP_USER_ID_MIN=0
AI_REPLY_SKIP_USER_ID_MAX=100
```

### 2. Skip Administrators

Prevent AI replies to posts from admin accounts (typically user_id 1-1000):

```bash
AI_REPLY_SKIP_USER_ID_MIN=0
AI_REPLY_SKIP_USER_ID_MAX=1000
```

### 3. Skip Specific User Range

Skip a custom range of users:

```bash
AI_REPLY_SKIP_USER_ID_MIN=500
AI_REPLY_SKIP_USER_ID_MAX=600
```

### 4. Disable User ID Filtering

To disable user ID filtering entirely, set both values to 0:

```bash
AI_REPLY_SKIP_USER_ID_MIN=0
AI_REPLY_SKIP_USER_ID_MAX=0
```

Or set the range to an impossible value:

```bash
AI_REPLY_SKIP_USER_ID_MIN=999999
AI_REPLY_SKIP_USER_ID_MAX=999999
```

## Testing

The implementation includes comprehensive tests:

```bash
# Run user ID filtering tests
python -m pytest tests/test_user_id_filtering.py -v
```

Test coverage includes:
- User ID within skip range
- User ID outside skip range
- None/null user IDs
- Reply count validation
- Configuration validation
- Integration with AIReplyManager

## Monitoring

### Statistics

Check AI reply statistics to see how many posts were skipped due to user filtering:

```python
from linuxdo.storage import get_ai_reply_stats

stats = get_ai_reply_stats()
print(f"Skipped posts: {stats['skipped']}")
```

### Logs

Monitor logs for user filtering activity:

```bash
# Search for user filtering logs
grep "Skipping post from filtered author" logs/app.log

# Search for skip reasons
grep "skip range" logs/app.log
```

## Best Practices

1. **Review User IDs**: Check your forum's user ID allocation to determine appropriate ranges
2. **Monitor Logs**: Regularly review logs to ensure filtering is working as expected
3. **Adjust Range**: Fine-tune the skip range based on your forum's user structure
4. **Test Configuration**: Test with a small range first before deploying to production
5. **Document Changes**: Keep track of configuration changes and their reasons

## Troubleshooting

### Issue: Too Many Posts Being Skipped

**Solution**: Check if your skip range is too broad. Reduce the `AI_REPLY_SKIP_USER_ID_MAX` value.

### Issue: Admin Posts Still Getting Replies

**Solution**: Verify that admin user IDs fall within your configured range. Check the database to confirm admin user IDs.

### Issue: None User IDs

**Solution**: Posts with `None` or `NULL` user IDs are not filtered. This is intentional to avoid skipping posts where user ID couldn't be determined.

## Related Configuration

User ID filtering works alongside other AI reply filters:

- `AI_REPLY_SKIP_USERS`: Skip specific usernames or user IDs (comma-separated)
- `AI_REPLY_MIN_EXISTING_REPLIES`: Minimum replies required before AI responds
- `AI_REPLY_KEYWORDS`: Keywords to identify lottery posts

## Future Enhancements

Potential future improvements:
- Multiple skip ranges
- Whitelist mode (only reply to specific user ranges)
- Dynamic range adjustment based on user roles
- Integration with forum API to fetch user roles automatically
