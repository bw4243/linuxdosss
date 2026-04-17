# Task 4: Endpoint Candidate and Fallback Strategy - Implementation Summary

## Overview

Implemented the `build_candidate_urls()` function to generate endpoint candidates with automatic JSON→HTML fallback strategy for multi-source monitoring.

## Implementation Details

### 1. New Data Structure: EndpointCandidate

Created a frozen dataclass to represent endpoint candidates:

```python
@dataclass(frozen=True)
class EndpointCandidate:
    url: str              # Full URL to try
    endpoint_type: str    # "json" or "html"
    priority: int         # Lower number = higher priority
```

### 2. Core Function: build_candidate_urls()

Implemented the main function that generates candidate URLs for each source type:

**Function Signature:**
```python
def build_candidate_urls(source: MonitorSource, base_url: str) -> List[EndpointCandidate]
```

**Supported Source Types:**

1. **Latest** (`type="latest"`)
   - Primary: `/latest.json` (JSON)
   - Fallback: `/latest` (HTML)

2. **Tag** (`type="tag"`)
   - Primary: `/tag/{slug}.json` (JSON)
   - Alternative: `/tags/{slug}.json` (JSON, plural form)
   - Fallback 1: `/tag/{slug}` (HTML)
   - Fallback 2: `/tags/{slug}` (HTML, plural form)

3. **Category** (`type="category"`)
   - Primary: `/c/{id}.json` (JSON)
   - Alternative: `/c/{id}/l/latest.json` (JSON, with latest path)
   - Fallback: `/c/{id}` (HTML)

4. **URL** (`type="url"`)
   - If URL ends with `.json`:
     - Primary: Original URL (JSON)
     - Fallback: URL without `.json` (HTML)
   - If URL doesn't end with `.json`:
     - Primary: URL + `.json` (JSON)
     - Fallback: Original URL (HTML)

### 3. Priority System

- All candidates are sorted by priority (ascending order)
- JSON endpoints always have lower priority numbers (higher priority)
- HTML endpoints are used as fallbacks
- Multiple JSON endpoint variations are tried before falling back to HTML

### 4. Key Features

✅ **Automatic Fallback**: JSON endpoints are tried first, with automatic HTML fallback
✅ **Multiple Variations**: Supports different endpoint formats (e.g., `/tag/` vs `/tags/`)
✅ **URL Normalization**: Handles trailing slashes in base_url
✅ **Type Safety**: Uses frozen dataclasses for immutability
✅ **Comprehensive Testing**: 95 tests covering all scenarios

## Testing

### Test Coverage

- **9 tests** for `build_candidate_urls()` function
- **3 tests** for `EndpointCandidate` dataclass
- **1 integration test** for complete workflow with endpoint candidates
- **All 95 tests pass** (including existing tests)

### Test Scenarios

✅ Latest source candidates
✅ Tag source candidates (with multiple variations)
✅ Category source candidates
✅ URL source candidates (JSON and HTML)
✅ Trailing slash handling
✅ Priority ordering
✅ Tag with hyphens
✅ Multi-digit category IDs
✅ Immutability of EndpointCandidate

## Example Usage

```python
from linuxdo.monitor_source_parser import (
    parse_sources,
    build_candidate_urls,
)

# Parse sources
sources = parse_sources("latest,tag:deals,category:5")

# Build candidate URLs for each source
base_url = "https://linux.do"
for source in sources:
    candidates = build_candidate_urls(source, base_url)
    
    print(f"Source: {source.key}")
    for candidate in candidates:
        print(f"  {candidate.priority}. [{candidate.endpoint_type}] {candidate.url}")
```

**Output:**
```
Source: latest
  1. [json] https://linux.do/latest.json
  2. [html] https://linux.do/latest

Source: tag:deals
  1. [json] https://linux.do/tag/deals.json
  2. [json] https://linux.do/tags/deals.json
  3. [html] https://linux.do/tag/deals
  4. [html] https://linux.do/tags/deals

Source: category:5
  1. [json] https://linux.do/c/5.json
  2. [json] https://linux.do/c/5/l/latest.json
  3. [html] https://linux.do/c/5
```

## Files Modified

1. **linuxdo/monitor_source_parser.py**
   - Added `EndpointCandidate` dataclass
   - Added `build_candidate_urls()` function
   - ~150 lines of new code

2. **tests/test_monitor_source_parser.py**
   - Added `TestBuildCandidateUrls` test class (9 tests)
   - Added `TestEndpointCandidate` test class (3 tests)
   - Updated integration tests
   - ~200 lines of new test code

3. **linuxdo/monitor_source_parser_example.py**
   - Added `example_endpoint_candidates()` function
   - Updated `example_complete_workflow()` to demonstrate endpoint candidates
   - ~30 lines of new example code

## Requirements Satisfied

✅ **Requirement 10.4**: "WHEN 某个源的 JSON API 不可用时 THEN 系统 SHALL 自动回退到 HTML 解析"

The implementation provides:
- Multiple JSON endpoint candidates per source
- Automatic HTML fallback when JSON fails
- Priority-based ordering for systematic fallback
- Support for all source types (latest, tag, category, URL)

## Next Steps

This implementation provides the foundation for:
- **Task 5**: Source fetching using candidate URLs
- **Task 6**: HTML parsing extension for fallback
- **Task 7**: Aggregation, deduplication, and sorting

The endpoint candidate system can be integrated into the scraping logic to automatically try JSON endpoints first and fall back to HTML parsing when needed.

## Verification

```bash
# Run all tests
python -m pytest tests/test_monitor_source_parser.py -v

# Run specific tests
python -m pytest tests/test_monitor_source_parser.py::TestBuildCandidateUrls -v

# Run example
python -m linuxdo.monitor_source_parser_example
```

All tests pass with no diagnostics errors.
