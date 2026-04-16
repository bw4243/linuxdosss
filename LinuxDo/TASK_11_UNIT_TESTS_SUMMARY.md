# Task 11: Unit Tests for Parsing, Endpoints, and Frequency Control - Implementation Summary

## Overview

Implemented comprehensive unit tests for Task 11 covering:
1. Source and interval parsing functionality
2. Endpoint candidate order and JSON→HTML fallback strategy
3. Frequency control with should_run priority and window judgment

## Requirements Addressed

- **Requirement 10.1**: Multi-source monitoring configuration validation
- **Requirement 10.4**: Endpoint candidate generation and fallback strategy
- **Requirement 10.5**: Frequency-based execution gating

## Implementation Details

### Test File Created

**File**: `tests/test_task_11_parsing_endpoints_frequency.py`

### Test Coverage

#### 1. Parse Sources and Intervals (6 tests)
- ✅ Basic format parsing (latest, tag, category, URL)
- ✅ Interval configuration for all source types
- ✅ Partial interval coverage with defaults
- ✅ Source deduplication
- ✅ Invalid item filtering
- ✅ Interval override behavior

#### 2. Endpoint Candidate Order (6 tests)
- ✅ Latest source: JSON before HTML
- ✅ Tag source: Multiple JSON endpoints before HTML
- ✅ Category source: JSON endpoints before HTML
- ✅ URL source with .json: JSON to HTML fallback
- ✅ URL source without .json: JSON attempt then HTML
- ✅ Candidates sorted by priority (ascending)

#### 3. Frequency Control (8 tests)
- ✅ First-time execution (should run)
- ✅ After interval elapsed (should run)
- ✅ Before interval elapsed (should not run)
- ✅ Exact interval boundary (should run)
- ✅ Force flag bypasses interval check
- ✅ Multiple sources with different intervals
- ✅ Invalid timestamp handling (treat as first run)
- ✅ Precise window judgment near boundaries

#### 4. Integration Scenarios (2 tests)
- ✅ Complete workflow: parse → endpoints → frequency control
- ✅ Endpoint fallback with frequency control

## Test Results

```
tests/test_task_11_parsing_endpoints_frequency.py
- 22 tests passed
- 0 tests failed
- Execution time: 0.26s
```

### Existing Test Compatibility

All existing related tests continue to pass:
```
tests/test_monitor_source_parser.py: 92 tests passed
tests/test_monitor_state.py: 36 tests passed
Total: 128 tests passed
```

## Key Test Scenarios

### 1. Parsing Validation

```python
# Test parsing multiple source types
sources = parse_sources("latest,tag:deals,category:5,https://linux.do/custom.json")
# Verifies: 4 sources with correct types

# Test interval configuration
updated = parse_intervals("latest:5,tag:deals:10,category:5:15", sources)
# Verifies: Each source has correct interval
```

### 2. Endpoint Priority

```python
# Test JSON→HTML fallback order
source = MonitorSource("tag:deals", "tag", "deals", 10)
candidates = build_candidate_urls(source, "https://linux.do")
# Verifies:
# - Priority 1-2: JSON endpoints
# - Priority 3-4: HTML endpoints
# - All priorities in ascending order
```

### 3. Frequency Control

```python
# Test interval-based gating
source = MonitorSource("latest", "latest", None, 10)
# First run: should_run() returns True
# Immediate retry: should_run() returns False
# After 10+ minutes: should_run() returns True
```

### 4. Multi-Source Coordination

```python
# Test different sources with different intervals
sources = [
    MonitorSource("latest", "latest", None, 5),      # 5 min interval
    MonitorSource("tag:deals", "tag", "deals", 10),  # 10 min interval
    MonitorSource("category:5", "category", "5", 15) # 15 min interval
]
# Verifies: Each source runs independently based on its interval
```

## Edge Cases Covered

1. **Parsing Edge Cases**
   - Empty/whitespace input
   - Duplicate sources
   - Invalid formats
   - Typos (e.g., "lastest" → warning)

2. **Endpoint Edge Cases**
   - Trailing slashes in base URL
   - URLs with/without .json extension
   - Multi-digit category IDs
   - Tags with hyphens

3. **Frequency Control Edge Cases**
   - Exact interval boundary (>=)
   - Invalid timestamps (treat as first run)
   - Force flag override
   - Precision near boundaries (seconds)

## Verification

### Manual Testing

```bash
# Run task 11 tests
python -m pytest tests/test_task_11_parsing_endpoints_frequency.py -v

# Run all related tests
python -m pytest tests/test_monitor_source_parser.py tests/test_monitor_state.py -v

# Run with coverage
python -m pytest tests/test_task_11_parsing_endpoints_frequency.py --cov=linuxdo.monitor_source_parser --cov=linuxdo.monitor_state
```

### Test Organization

```
tests/test_task_11_parsing_endpoints_frequency.py
├── TestParseSourcesAndIntervals (6 tests)
│   ├── Basic format parsing
│   ├── Interval configuration
│   └── Edge cases
├── TestEndpointCandidatesOrder (6 tests)
│   ├── Priority ordering
│   ├── JSON→HTML fallback
│   └── URL handling
├── TestShouldRunFrequencyControl (8 tests)
│   ├── Interval judgment
│   ├── Window boundaries
│   └── Force override
└── TestIntegrationScenarios (2 tests)
    ├── Complete workflow
    └── Combined functionality
```

## Benefits

1. **Comprehensive Coverage**: All three areas (parsing, endpoints, frequency) fully tested
2. **Edge Case Handling**: Covers boundary conditions and error scenarios
3. **Integration Testing**: Verifies components work together correctly
4. **Regression Prevention**: Ensures existing functionality remains intact
5. **Documentation**: Tests serve as usage examples

## Next Steps

Task 11 is complete. The unit tests provide:
- ✅ Full coverage of parse_sources/parse_intervals
- ✅ Verification of endpoint candidate order and fallback
- ✅ Validation of should_run priority and window judgment
- ✅ Integration scenarios combining all components

All requirements (10.1, 10.4, 10.5) are satisfied with comprehensive test coverage.
