# Task 5: 源抓取统一输出 6 元组 - Implementation Summary

## Overview

Successfully implemented the `fetch_source_topics()` function in `linuxdo/api_scraper.py` that provides unified 6-tuple output format for multi-source monitoring with JSON/HTML fallback strategy.

## Implementation Details

### Core Function: `fetch_source_topics()`

**Location**: `linuxdo/api_scraper.py` - `LinuxDoAPIClient` class

**Signature**:
```python
def fetch_source_topics(self, source: MonitorSource) -> List[Tuple[int, str, str, Optional[int], Optional[str], str]]
```

**Returns**: List of 6-tuples with format:
- `topic_id` (int): Discourse topic ID
- `url` (str): Full URL to the topic
- `title` (str): Topic title
- `author_user_id` (Optional[int]): Original poster's user ID (None if unavailable)
- `created_at` (Optional[str]): Topic creation timestamp (None if unavailable)
- `site` (str): Site identifier (e.g., "linux.do")

### Key Features

1. **Multi-Endpoint Strategy**
   - Uses `build_candidate_urls()` to generate prioritized endpoint list
   - Tries JSON API endpoints first (higher priority)
   - Automatically falls back to HTML parsing if JSON fails
   - Supports all source types: latest, tag, category, and absolute URLs

2. **JSON Parsing** (`_parse_json_topics()`)
   - Parses standard Discourse API response structure
   - Extracts topic metadata: id, title, slug, created_at
   - Identifies original poster from posters array
   - Falls back to first valid poster if original not found
   - Validates and sanitizes titles (minimum 6 characters)
   - Constructs proper URLs with slug and topic_id

3. **HTML Fallback** (`get_topics_from_html()`)
   - Extended to support URL parameter for specific page scraping
   - Extracts topic_id from URL patterns
   - Uses multiple CSS selectors for robustness
   - Returns consistent 5-tuple format converted to 6-tuple

4. **Format Conversion** (`_convert_html_to_6tuple()`)
   - Converts HTML parsing results to unified 6-tuple format
   - Extracts topic_id from URL if not already available
   - Uses 0 as placeholder if topic_id cannot be extracted
   - Maintains consistency with JSON parsing output

### Error Handling

- Gracefully handles JSON parsing errors
- Logs detailed information about endpoint attempts
- Returns empty list if all candidates fail
- Filters out invalid topics (short titles, missing data)
- Provides clear warning messages for debugging

### Integration Points

1. **Monitor Source Parser Integration**
   - Imports `MonitorSource`, `EndpointCandidate`, `build_candidate_urls`
   - Works seamlessly with parsed source configurations
   - Respects source-specific intervals and settings

2. **Existing API Client Integration**
   - Uses existing `_make_request()` method
   - Leverages cookie management and authentication
   - Maintains session state across requests

## Testing

### Unit Tests (`tests/test_fetch_source_topics.py`)

Created comprehensive test suite with 16 test cases:

1. **JSON Fetching Tests**
   - `test_fetch_latest_json_success`: Verify latest source JSON parsing
   - `test_fetch_tag_json_success`: Verify tag source JSON parsing
   - `test_fetch_category_json_success`: Verify category source JSON parsing
   - `test_fetch_url_source_json`: Verify absolute URL source parsing

2. **Fallback Tests**
   - `test_fetch_json_fallback_to_html`: Verify JSON→HTML fallback
   - `test_fetch_no_author_fallback`: Verify author fallback logic
   - `test_fetch_all_endpoints_fail`: Verify graceful failure handling

3. **Data Validation Tests**
   - `test_fetch_filters_short_titles`: Verify title length filtering
   - `test_fetch_empty_response`: Verify empty response handling
   - `test_fetch_invalid_json`: Verify invalid JSON handling

4. **Author Detection Tests**
   - `test_fetch_multiple_posters_finds_original`: Verify original poster detection

5. **Helper Method Tests**
   - `test_parse_standard_structure`: Test JSON parsing
   - `test_parse_alternative_structure`: Test alternative JSON structure
   - `test_convert_with_topic_id`: Test HTML conversion with ID
   - `test_convert_without_topic_id`: Test HTML conversion with URL extraction
   - `test_convert_no_extractable_id`: Test placeholder ID handling

**Test Results**: ✅ All 16 tests passing

### Integration Tests (`tests/test_fetch_source_integration.py`)

Created 4 integration tests to verify end-to-end workflow:

1. **Complete Workflow Tests**
   - `test_complete_workflow_latest_source`: Parse → Build → Fetch workflow
   - `test_complete_workflow_multiple_sources`: Multiple source handling
   - `test_json_to_html_fallback_workflow`: Complete fallback workflow

2. **Format Consistency Tests**
   - `test_6tuple_format_consistency`: Verify consistent output format

**Test Results**: ✅ All 4 tests passing

## Code Quality

- ✅ No syntax errors or linting issues
- ✅ Comprehensive docstrings with examples
- ✅ Type hints for all parameters and return values
- ✅ Detailed logging for debugging
- ✅ Follows existing code style and patterns

## Files Modified

1. **linuxdo/api_scraper.py**
   - Added import for monitor_source_parser components
   - Extended `get_topics_from_html()` to accept URL parameter
   - Added `fetch_source_topics()` main function
   - Added `_parse_json_topics()` helper method
   - Added `_convert_html_to_6tuple()` helper method

## Files Created

1. **tests/test_fetch_source_topics.py** (16 unit tests)
2. **tests/test_fetch_source_integration.py** (4 integration tests)
3. **TASK_5_FETCH_SOURCE_TOPICS_SUMMARY.md** (this file)

## Requirements Satisfied

✅ **Requirement 10.6**: 聚合多源数据时保持与现有 LinuxDoSite.get_latest_posts() 相同的 6 元组数据结构

The implementation:
- Returns unified 6-tuple format: (topic_id, url, title, author_user_id, created_at, site)
- Handles JSON API responses with full metadata
- Handles HTML fallback with partial metadata
- Maintains consistency across all source types
- Provides graceful degradation when data is unavailable

## Usage Example

```python
from linuxdo.api_scraper import LinuxDoAPIClient
from linuxdo.monitor_source_parser import MonitorSource

# Create client
client = LinuxDoAPIClient()

# Create source
source = MonitorSource(
    key="tag:deals",
    type="tag",
    value="deals",
    interval_minutes=15
)

# Fetch topics
topics = client.fetch_source_topics(source)

# Process results
for topic_id, url, title, author_id, created_at, site in topics:
    print(f"Topic {topic_id}: {title}")
    print(f"  URL: {url}")
    print(f"  Author: {author_id}")
    print(f"  Created: {created_at}")
    print(f"  Site: {site}")
```

## Next Steps

The implementation is complete and ready for integration with:
- Task 6: HTML 解析扩展 (already integrated via extended `get_topics_from_html()`)
- Task 7: 聚合、去重、排序与截断
- Task 8: 与现有抓取流程对接

## Notes

- The function prioritizes JSON endpoints for better data quality
- HTML fallback ensures robustness when JSON is unavailable
- The 6-tuple format provides all necessary data for downstream processing
- Author detection handles multiple poster scenarios gracefully
- Topic ID extraction from URLs provides fallback when direct ID unavailable
