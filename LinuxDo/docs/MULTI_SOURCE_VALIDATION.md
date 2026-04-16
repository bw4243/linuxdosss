# Multi-Source Monitoring Configuration Validation

## Overview

The system provides comprehensive validation for multi-source monitoring configuration to ensure correct setup and catch common errors early.

## Validated Configuration Variables

### 1. LINUXDO_MONITOR_SOURCES

Specifies which sources to monitor for new posts.

**Format:** Comma-separated list of sources

**Supported Source Types:**

1. **Latest Posts** (全站最新)
   ```
   latest
   ```

2. **Tag-based** (标签)
   ```
   tag:<slug>
   ```
   - Slug must be lowercase
   - Can contain letters, numbers, and hyphens
   - Example: `tag:giveaway`, `tag:free-stuff`

3. **Category-based** (分类)
   ```
   category:<id>
   ```
   - ID must be numeric
   - Example: `category:5`, `category:123`

4. **Absolute URL** (绝对URL)
   ```
   https://linux.do/path/to/endpoint.json
   ```
   - Must be a valid HTTP/HTTPS URL
   - Example: `https://linux.do/latest.json`

**Example:**
```bash
LINUXDO_MONITOR_SOURCES="latest,tag:giveaway,category:5,https://linux.do/c/test/123.json"
```

**Common Errors:**
- ❌ `tag:` - Empty tag slug
- ❌ `tag:GiveAway` - Uppercase letters in slug
- ❌ `category:` - Empty category ID
- ❌ `category:abc` - Non-numeric category ID
- ❌ `invalid-format` - Unrecognized format

### 2. LINUXDO_SOURCE_INTERVALS

Specifies polling intervals for each source in minutes.

**Format:** Comma-separated list of `source:minutes` pairs

**Rules:**
- Source key must not be empty
- Minutes must be a positive integer (≥ 1)
- For complex sources like tags, use the full source key: `tag:giveaway:15`

**Example:**
```bash
LINUXDO_SOURCE_INTERVALS="latest:10,tag:giveaway:15,category:5:20"
```

**Explanation:**
- `latest` - Check every 10 minutes
- `tag:giveaway` - Check every 15 minutes
- `category:5` - Check every 20 minutes

**Common Errors:**
- ❌ `latest10` - Missing colon separator
- ❌ `:10` - Empty source key
- ❌ `latest:abc` - Non-numeric minutes
- ❌ `latest:0` - Zero or negative minutes
- ❌ `latest:-5` - Negative minutes

### 3. LINUXDO_MAX_NEW_ITEMS_PER_RUN

Maximum number of new items to process per run.

**Format:** Positive integer

**Rules:**
- Must be a valid integer
- Must be at least 1

**Example:**
```bash
LINUXDO_MAX_NEW_ITEMS_PER_RUN=50
```

**Common Errors:**
- ❌ `abc` - Non-numeric value
- ❌ `0` - Zero value
- ❌ `-5` - Negative value

## Typo Detection

The validator automatically detects the common typo "lastest" (should be "latest") and provides helpful warnings.

**Detection Scope:**
- In `LINUXDO_MONITOR_SOURCES` values
- In `LINUXDO_SOURCE_INTERVALS` source keys
- In URLs (e.g., `https://linux.do/lastest.json`)

**Example Warning:**
```
⚠ Possible typo in LINUXDO_MONITOR_SOURCES: 'lastest' - did you mean 'latest'?
```

## Validation Usage

### Programmatic Validation

```python
from linuxdo.config_validator import ConfigValidator

validator = ConfigValidator()
result = validator.validate_all()

if result['valid']:
    print("Configuration is valid!")
else:
    print("Configuration errors:")
    for error in result['errors']:
        print(f"  - {error}")
    
    print("Warnings:")
    for warning in result['warnings']:
        print(f"  - {warning}")
```

### Command Line Validation

The validator is automatically called during configuration loading. Any errors will be reported when the application starts.

## Best Practices

1. **Start Simple**: Begin with a single source like `latest` and add more sources gradually

2. **Use Appropriate Intervals**: 
   - High-traffic sources: 5-10 minutes
   - Medium-traffic sources: 15-30 minutes
   - Low-traffic sources: 30-60 minutes

3. **Monitor Validation Warnings**: Even if the configuration is valid, warnings may indicate potential issues

4. **Test Configuration**: Use the validator to test configuration changes before deployment

5. **Document Custom Sources**: If using absolute URLs, document what each URL monitors

## Example Configurations

### Minimal Configuration
```bash
# Monitor only latest posts
LINUXDO_MONITOR_SOURCES="latest"
LINUXDO_MAX_NEW_ITEMS_PER_RUN=20
```

### Multi-Source Configuration
```bash
# Monitor multiple sources with different intervals
LINUXDO_MONITOR_SOURCES="latest,tag:giveaway,tag:free,category:5"
LINUXDO_SOURCE_INTERVALS="latest:10,tag:giveaway:15,tag:free:20,category:5:30"
LINUXDO_MAX_NEW_ITEMS_PER_RUN=50
```

### Advanced Configuration
```bash
# Mix of different source types
LINUXDO_MONITOR_SOURCES="latest,tag:giveaway,category:5,https://linux.do/c/special/123.json"
LINUXDO_SOURCE_INTERVALS="latest:5,tag:giveaway:10,category:5:15,https://linux.do/c/special/123.json:20"
LINUXDO_MAX_NEW_ITEMS_PER_RUN=100
```

## Troubleshooting

### Issue: "Invalid source format" error

**Cause:** Source doesn't match any of the supported formats

**Solution:** Check that your source is one of:
- `latest`
- `tag:<lowercase-slug>`
- `category:<numeric-id>`
- `https://...` (valid URL)

### Issue: "Tag slug must contain only lowercase" error

**Cause:** Tag slug contains uppercase letters

**Solution:** Convert tag slug to lowercase: `tag:GiveAway` → `tag:giveaway`

### Issue: "Minutes must be at least 1" error

**Cause:** Interval is set to 0 or negative value

**Solution:** Use a positive integer: `latest:0` → `latest:10`

### Issue: "Possible typo" warning

**Cause:** Used "lastest" instead of "latest"

**Solution:** Correct the typo: `lastest` → `latest`

## Related Documentation

- [Multi-Source Monitoring Requirements](../.kiro/specs/ai-lottery-reply/requirements.md#requirement-10)
- [Configuration Guide](./DEPLOYMENT_GUIDE.md)
- [API Documentation](./API_DOCUMENTATION.md)
