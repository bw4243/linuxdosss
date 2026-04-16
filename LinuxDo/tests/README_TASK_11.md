# Task 11 Unit Tests - Quick Reference

## Running the Tests

### Run Task 11 Tests Only
```bash
python -m pytest tests/test_task_11_parsing_endpoints_frequency.py -v
```

### Run with Coverage
```bash
python -m pytest tests/test_task_11_parsing_endpoints_frequency.py \
  --cov=linuxdo.monitor_source_parser \
  --cov=linuxdo.monitor_state \
  --cov-report=term-missing
```

### Run All Related Tests
```bash
python -m pytest \
  tests/test_task_11_parsing_endpoints_frequency.py \
  tests/test_monitor_source_parser.py \
  tests/test_monitor_state.py \
  -v
```

### Run Specific Test Class
```bash
# Test parsing only
python -m pytest tests/test_task_11_parsing_endpoints_frequency.py::TestParseSourcesAndIntervals -v

# Test endpoints only
python -m pytest tests/test_task_11_parsing_endpoints_frequency.py::TestEndpointCandidatesOrder -v

# Test frequency control only
python -m pytest tests/test_task_11_parsing_endpoints_frequency.py::TestShouldRunFrequencyControl -v
```

### Run Specific Test
```bash
python -m pytest tests/test_task_11_parsing_endpoints_frequency.py::TestParseSourcesAndIntervals::test_parse_sources_basic_formats -v
```

## Test Structure

### TestParseSourcesAndIntervals
Tests for parsing source strings and interval configurations.

**Key Tests:**
- `test_parse_sources_basic_formats` - Validates all source types
- `test_parse_intervals_with_all_sources` - Interval assignment
- `test_parse_intervals_partial_coverage` - Default interval handling

### TestEndpointCandidatesOrder
Tests for endpoint candidate generation and priority ordering.

**Key Tests:**
- `test_latest_endpoint_order` - JSON before HTML for latest
- `test_tag_endpoint_order` - Multiple JSON endpoints for tags
- `test_candidates_sorted_by_priority` - Priority ordering validation

### TestShouldRunFrequencyControl
Tests for frequency-based execution gating.

**Key Tests:**
- `test_should_run_first_time` - First execution always runs
- `test_should_run_after_interval_elapsed` - Interval-based gating
- `test_should_run_multiple_sources_different_intervals` - Multi-source coordination

### TestIntegrationScenarios
End-to-end integration tests.

**Key Tests:**
- `test_complete_workflow_parse_to_frequency_control` - Full workflow
- `test_endpoint_fallback_with_frequency_control` - Combined functionality

## Expected Results

All tests should pass:
```
22 passed in ~0.3s
```

## Requirements Coverage

- ✅ **Requirement 10.1**: Source and interval parsing
- ✅ **Requirement 10.4**: Endpoint candidates and fallback
- ✅ **Requirement 10.5**: Frequency control and gating

## Troubleshooting

### Tests Fail Due to Import Errors
Ensure you're in the project root directory and the virtual environment is activated:
```bash
cd /path/to/LinuxDo
source .venv/bin/activate  # Linux/Mac
.venv\Scripts\activate     # Windows
```

### Tests Fail Due to Missing Dependencies
Install test dependencies:
```bash
pip install -r requirements-dev.txt
```

### Temporary Files Not Cleaned Up
The tests use `tempfile` which should auto-cleanup. If you see leftover files:
```bash
# Linux/Mac
find /tmp -name "*.json" -mtime +1 -delete

# Windows
# Temporary files are in %TEMP%, usually auto-cleaned by OS
```

## Related Documentation

- [TASK_11_UNIT_TESTS_SUMMARY.md](../TASK_11_UNIT_TESTS_SUMMARY.md) - Detailed implementation summary
- [linuxdo/monitor_source_parser.py](../linuxdo/monitor_source_parser.py) - Source parsing implementation
- [linuxdo/monitor_state.py](../linuxdo/monitor_state.py) - State management implementation
