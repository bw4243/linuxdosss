# Task 9: 轮询频率控制与状态持久化 - Implementation Summary

## Overview

Implemented a comprehensive state management system for multi-source monitoring with frequency-based gating. The system tracks execution state for each monitor source and controls when sources should run based on their configured intervals.

## Implementation Details

### 1. Core Components

#### SourceState Dataclass
- **Purpose**: Represents the execution state of a single monitor source
- **Attributes**:
  - `source_key`: Unique identifier for the source
  - `last_run_at`: ISO 8601 timestamp of last execution
  - `last_run_success`: Whether the last run was successful
  - `total_runs`: Total number of executions
  - `last_error`: Last error message if any
- **Methods**:
  - `to_dict()`: Convert to dictionary for serialization
  - `from_dict()`: Create from dictionary

#### MonitorStateBackend (Abstract Base Class)
- **Purpose**: Defines the interface for state persistence backends
- **Abstract Methods**:
  - `load_state(source_key)`: Load state for a specific source
  - `save_state(state)`: Save state for a specific source
  - `load_all_states()`: Load states for all sources
- **Concrete Methods**:
  - `should_run(source, force)`: Determine if a source should run based on interval
  - `record_run(source_key, success, error)`: Record a run execution

#### JsonStateBackend (Concrete Implementation)
- **Purpose**: JSON file-based implementation of state persistence
- **Features**:
  - Stores state in `data/monitor_state.json` by default
  - Automatically creates directory and file if they don't exist
  - Handles corrupted or invalid JSON gracefully
  - Thread-safe file operations
- **File Format**:
  ```json
  {
    "latest": {
      "source_key": "latest",
      "last_run_at": "2024-01-01T12:00:00",
      "last_run_success": true,
      "total_runs": 42,
      "last_error": null
    },
    "tag:deals": {
      "source_key": "tag:deals",
      "last_run_at": "2024-01-01T12:05:00",
      "last_run_success": true,
      "total_runs": 15,
      "last_error": null
    }
  }
  ```

### 2. Frequency Control Logic

#### should_run() Method
The method implements intelligent frequency gating:

1. **Force Mode**: If `force=True`, always returns `True` (bypass interval check)
2. **First Run**: If no state exists or `last_run_at` is `None`, returns `True`
3. **Interval Check**: 
   - Calculate elapsed time since last run
   - Compare with source's `interval_minutes`
   - Return `True` if `elapsed >= required_interval`
4. **Error Handling**: Invalid timestamps are treated as first run

**Example**:
```python
source = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)

# First run
backend.should_run(source)  # True

# Record run
backend.record_run("latest", success=True)

# Immediate check
backend.should_run(source)  # False (0 minutes < 10 minutes)

# After 10+ minutes
backend.should_run(source)  # True (10 minutes >= 10 minutes)
```

#### record_run() Method
Records execution state with automatic timestamp management:

1. **Load or Create State**: Get existing state or create new one
2. **Update Timestamp**: Set `last_run_at` to current time (ISO 8601 format)
3. **Update Success Status**: Set `last_run_success` flag
4. **Increment Counter**: Increment `total_runs`
5. **Error Management**:
   - If error provided, store in `last_error`
   - If success, clear `last_error`
6. **Persist**: Save updated state to backend

### 3. Factory Function

#### create_state_backend()
- **Purpose**: Factory function to create state backends
- **Parameters**:
  - `backend_type`: Type of backend ("json" currently supported)
  - `**kwargs`: Additional arguments for backend constructor
- **Returns**: MonitorStateBackend instance
- **Extensibility**: Easy to add new backend types (e.g., Redis, SQLite)

## Usage Examples

### Basic Usage

```python
from linuxdo.monitor_state import JsonStateBackend
from linuxdo.monitor_source_parser import MonitorSource

# Create backend
backend = JsonStateBackend()

# Define source
source = MonitorSource(
    key="latest",
    type="latest",
    value=None,
    interval_minutes=10
)

# Check if should run
if backend.should_run(source):
    try:
        # Perform monitoring task
        fetch_and_process_posts()
        
        # Record successful run
        backend.record_run("latest", success=True)
    except Exception as e:
        # Record failed run
        backend.record_run("latest", success=False, error=str(e))
```

### Multi-Source Monitoring

```python
from linuxdo.monitor_source_parser import parse_sources, parse_intervals
from linuxdo.monitor_state import JsonStateBackend

# Parse sources
sources = parse_sources("latest,tag:deals,category:5")
sources = parse_intervals("latest:5,tag:deals:10,category:5:15", sources)

# Create backend
backend = JsonStateBackend()

# Process each source
for source in sources:
    if backend.should_run(source):
        print(f"Running source: {source.key}")
        
        try:
            # Fetch data for this source
            data = fetch_source_data(source)
            
            # Record success
            backend.record_run(source.key, success=True)
        except Exception as e:
            # Record failure
            backend.record_run(source.key, success=False, error=str(e))
    else:
        print(f"Skipping source: {source.key} (interval not reached)")
```

### Force Run

```python
# Force run regardless of interval
if backend.should_run(source, force=True):
    # Will always be True
    perform_monitoring()
    backend.record_run(source.key, success=True)
```

### State Inspection

```python
# Load state for a specific source
state = backend.load_state("latest")
if state:
    print(f"Last run: {state.last_run_at}")
    print(f"Total runs: {state.total_runs}")
    print(f"Last success: {state.last_run_success}")
    if state.last_error:
        print(f"Last error: {state.last_error}")

# Load all states
all_states = backend.load_all_states()
for key, state in all_states.items():
    print(f"{key}: {state.total_runs} runs")
```

## Testing

### Test Coverage

Comprehensive test suite with 33 tests covering:

1. **SourceState Tests** (4 tests):
   - Creation with all fields
   - Default values
   - Dictionary serialization/deserialization

2. **JsonStateBackend Tests** (10 tests):
   - File and directory creation
   - Save and load operations
   - Multiple states management
   - State updates
   - Corrupted file handling
   - Invalid format handling

3. **should_run() Tests** (7 tests):
   - First run scenario
   - After interval passed
   - Before interval passed
   - Exactly at interval boundary
   - Force mode
   - Invalid timestamp handling
   - Different sources with different intervals

4. **record_run() Tests** (6 tests):
   - First run recording
   - Multiple runs
   - Failed run recording
   - Error clearing on success
   - Timestamp updates
   - Different sources

5. **Factory Function Tests** (3 tests):
   - JSON backend creation
   - Invalid backend type
   - Backend with kwargs

6. **Integration Tests** (3 tests):
   - Typical monitoring cycle
   - Multi-source monitoring
   - Error recovery scenario

### Test Results

```
33 passed in 0.46s
```

All tests pass successfully with no diagnostics issues.

## Key Features

### 1. Flexible Interval Control
- Each source can have its own polling interval
- Intervals are enforced automatically
- Force mode available for manual triggers

### 2. Robust Error Handling
- Gracefully handles corrupted state files
- Invalid timestamps treated as first run
- Errors are recorded and cleared on success

### 3. State Persistence
- JSON file-based storage (default)
- Automatic file and directory creation
- Human-readable format for debugging

### 4. Extensible Architecture
- Abstract backend interface
- Easy to add new backends (Redis, SQLite, etc.)
- Factory function for backend creation

### 5. Comprehensive Logging
- Debug logs for all operations
- State changes logged
- Error conditions logged

## Integration Points

### With Monitor Source Parser
```python
from linuxdo.monitor_source_parser import parse_sources, parse_intervals
from linuxdo.monitor_state import JsonStateBackend

# Parse configuration
sources = parse_sources(config.monitor_sources_raw)
sources = parse_intervals(config.source_intervals_raw, sources)

# Create state backend
backend = JsonStateBackend()

# Use together
for source in sources:
    if backend.should_run(source):
        # Process source
        pass
```

### With Scraper Integration
```python
from linuxdo.monitor_state import JsonStateBackend

def run_monitoring_cycle(config):
    backend = JsonStateBackend()
    sources = get_configured_sources(config)
    
    for source in sources:
        if not backend.should_run(source):
            logger.info(f"Skipping {source.key} - interval not reached")
            continue
        
        try:
            # Fetch and process
            topics = fetch_source_topics(source, config)
            process_topics(topics)
            
            # Record success
            backend.record_run(source.key, success=True)
            
        except Exception as e:
            logger.error(f"Error processing {source.key}: {e}")
            backend.record_run(source.key, success=False, error=str(e))
```

## File Structure

```
linuxdo/
  monitor_state.py          # State management implementation
tests/
  test_monitor_state.py     # Comprehensive test suite
data/
  monitor_state.json        # State file (created automatically)
```

## Requirements Satisfied

✅ **Requirement 10.5**: 按源频率门控 (Frequency gating by source)
- `should_run()` method implements interval-based gating
- Each source can have different intervals
- Automatic timestamp tracking

✅ **定义 MonitorStateBackend 抽象层**
- Abstract base class with clear interface
- Extensible for future backends

✅ **实现 JsonStateBackend（默认）**
- Full JSON file-based implementation
- Robust error handling
- Automatic file management

✅ **实现 should_run() 按源频率门控**
- Intelligent interval checking
- Force mode support
- First run detection

✅ **记录最后执行时间**
- ISO 8601 timestamp format
- Automatic updates via `record_run()`
- Persistent storage

## Benefits

1. **Prevents Excessive API Calls**: Respects configured intervals
2. **Flexible Configuration**: Different intervals per source
3. **Reliable State Tracking**: Persistent across restarts
4. **Error Recovery**: Tracks failures and allows retries
5. **Easy Debugging**: Human-readable JSON format
6. **Extensible**: Easy to add new backend types

## Next Steps

This implementation is ready for integration with the scraper system. The next task should integrate this state management into the main monitoring loop to enforce frequency control across all sources.
