# Task 6: HTML 解析扩展：按 URL 抓取 - Implementation Summary

## Overview

Task 6 extends the HTML parsing functionality to support scraping from custom URLs, enabling flexible fallback when JSON APIs are unavailable for different monitoring sources (tags, categories, custom URLs).

## Implementation Status

✅ **COMPLETE** - The implementation was already completed in Task 5 as part of the `fetch_source_topics` integration.

## What Was Implemented

### 1. Extended `get_topics_from_html()` Function

**Location**: `linuxdo/api_scraper.py`

The function signature was extended to accept an optional URL parameter:

```python
def get_topics_from_html(self, url: Optional[str] = None) -> List[Tuple[str, str, Optional[int], Optional[str], Optional[int]]]:
    """
    Fallback: scrape topics from HTML when API is not available.
    
    Args:
        url: Optional specific URL to scrape. If None, uses base_url.
        
    Returns:
        List of tuples: (title, url, topic_id, created_at, author_user_id)
    """
```

### 2. Key Features

#### URL Parameter Support
- Accepts custom URL for scraping specific pages
- Falls back to `base_url` when no URL is provided
- Maintains backward compatibility with existing code

#### Preserved Existing Logic
- **CSS Selectors**: Uses the same robust selector strategy
  - `a.raw-topic-link`
  - `a.title`
  - `a[href*="/t/"]`
  - `.topic-list a[href*="/t/"]`
  - `#topic-list a[href*="/t/"]`
  - Fallback to all `/t/` links

- **Title Cleaning**: 
  - Uses `sanitize_title()` for validation
  - Filters titles shorter than 6 characters
  - Strips whitespace

- **URL Processing**:
  - Converts relative URLs to absolute
  - Validates URLs with `validate_url()`
  - Extracts topic_id from URL patterns

- **Error Handling**:
  - Gracefully handles request failures
  - Returns empty list on errors
  - Logs detailed error messages

### 3. Integration with fetch_source_topics

The extended function is used by `fetch_source_topics()` for HTML fallback:

```python
elif candidate.endpoint_type == "html":
    log.debug(f"Trying HTML endpoint: {candidate.url}")
    html_topics = self.get_topics_from_html(candidate.url)  # ← Uses custom URL
    
    if html_topics:
        topics = self._convert_html_to_6tuple(html_topics, site)
        if topics:
            log.info(f"Successfully fetched {len(topics)} topics from HTML endpoint: {candidate.url}")
            return topics
```

## Testing

### Test Coverage

Created comprehensive test suite in `tests/test_html_url_parsing.py`:

#### Unit Tests (12 tests, all passing)

1. ✅ **test_get_topics_from_html_with_custom_url**
   - Verifies custom URL is used for scraping
   - Validates topic extraction from custom pages

2. ✅ **test_get_topics_from_html_without_url_uses_base**
   - Ensures backward compatibility
   - Confirms base_url fallback behavior

3. ✅ **test_get_topics_from_html_category_url**
   - Tests scraping from category pages
   - Validates topic_id extraction

4. ✅ **test_get_topics_from_html_tag_url**
   - Tests scraping from tag pages
   - Verifies title extraction

5. ✅ **test_get_topics_from_html_preserves_selectors**
   - Confirms existing CSS selectors still work
   - Tests selector priority

6. ✅ **test_get_topics_from_html_filters_short_titles**
   - Validates title length filtering (< 6 chars)
   - Ensures quality control

7. ✅ **test_get_topics_from_html_extracts_topic_id_from_url**
   - Tests topic_id extraction from URL patterns
   - Validates regex matching

8. ✅ **test_get_topics_from_html_handles_relative_urls**
   - Tests relative to absolute URL conversion
   - Validates URL construction

9. ✅ **test_get_topics_from_html_error_handling**
   - Tests error scenarios (HTTP 500)
   - Validates graceful failure

10. ✅ **test_get_topics_from_html_skips_invalid_links**
    - Tests filtering of non-topic links
    - Validates URL pattern matching

11. ✅ **test_get_topics_from_html_multiple_selectors_fallback**
    - Tests selector fallback mechanism
    - Validates robustness

12. ✅ **test_fetch_source_topics_uses_html_url_fallback**
    - Integration test with fetch_source_topics
    - Validates end-to-end HTML fallback

### Test Results

```
============= 12 passed in 0.39s =============
```

All tests pass successfully, confirming the implementation works correctly.

## Requirements Satisfied

✅ **Requirement 10.4**: "WHEN 某个源的 JSON API 不可用时 THEN 系统 SHALL 自动回退到 HTML 解析"

The implementation provides:
- Automatic HTML fallback when JSON APIs fail
- Support for custom URLs (tags, categories, absolute URLs)
- Preserved existing selectors and cleaning logic
- Robust error handling and logging

## Files Modified

### Implementation
- `linuxdo/api_scraper.py` - Extended `get_topics_from_html()` with URL parameter

### Tests
- `tests/test_html_url_parsing.py` - New comprehensive test suite (12 tests)

## Usage Examples

### Scraping from Default URL (base_url)
```python
client = LinuxDoAPIClient()
topics = client.get_topics_from_html()  # Uses base_url
```

### Scraping from Tag URL
```python
topics = client.get_topics_from_html(url="https://linux.do/tag/deals")
```

### Scraping from Category URL
```python
topics = client.get_topics_from_html(url="https://linux.do/c/announcements/5")
```

### Scraping from Custom URL
```python
topics = client.get_topics_from_html(url="https://linux.do/latest?order=views")
```

### Integration with fetch_source_topics
```python
from linuxdo.monitor_source_parser import MonitorSource

source = MonitorSource(
    key="tag:giveaway",
    type="tag",
    value="giveaway",
    interval_minutes=15
)

# Automatically uses HTML fallback if JSON fails
topics = client.fetch_source_topics(source)
```

## Benefits

1. **Flexibility**: Supports scraping from any Discourse page URL
2. **Reliability**: Provides fallback when JSON APIs are unavailable
3. **Compatibility**: Maintains backward compatibility with existing code
4. **Robustness**: Preserves all existing validation and cleaning logic
5. **Testability**: Comprehensive test coverage ensures reliability

## Next Steps

This task is complete. The implementation is ready for:
- ✅ Task 7: 聚合、去重、排序与截断 (Aggregation, deduplication, sorting, and truncation)
- ✅ Task 8: 与现有抓取流程对接 (Integration with existing scraping flow)

## Notes

- The implementation was completed as part of Task 5 (`fetch_source_topics`)
- HTML parsing cannot extract `created_at` or `author_user_id` (returns None)
- Topic IDs are extracted from URL patterns when possible
- The function maintains the same 5-tuple return format as before
- Conversion to 6-tuple format is handled by `_convert_html_to_6tuple()`
