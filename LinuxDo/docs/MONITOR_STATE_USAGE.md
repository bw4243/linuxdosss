# Monitor State Management Usage Guide

## Overview

The monitor state management system provides frequency-based polling control for multi-source monitoring. It tracks execution state for each source and ensures that sources are only polled according to their configured intervals.

## Quick Start

### Basic Usage

```python
from linuxdo.monitor_state import JsonStateBackend
from linuxdo.monitor_source_parser import MonitorSource

# Create state backend
backend = JsonStateBackend()

# Define a source
source = MonitorSource(
    key="latest",
    type="latest",
    value=None,
    interval_minutes=10
)

# Check if should run
if backend.should_run(source):
    # Perform monitoring
    try:
        fetch_and_process_data()
        backend.record_run(source.key, success=True)
    except Exception as e:
        backend.record_run(source.key, success=False, error=str(e))
```

### Multi-Source Monitoring

```python
from linuxdo.monitor_source_parser import parse_sources, parse_intervals
from linuxdo.monitor_state import JsonStateBackend

# Parse configuration
sources = parse_sources("latest,tag:deals,category:5")
sources = parse_intervals("latest:5,tag:deals:10,category:5:15", sources)

# Create backend
backend = JsonStateBackend()

# Process each source
for source in sources:
    if backend.should_run(source):
        try:
            data = fetch_source_data(source)
            process_data(data)
            backend.record_run(source.key, success=True)
        except Exception as e:
            logger.error(f"Error processing {source.key}: {e}")
            backend.record_run(source.key, success=False, error=str(e))
```

## API Reference

### JsonStateBackend

#### Constructor

```python
backend = JsonStateBackend(state_file_path="data/monitor_state.json")
```

**Parameters:**
- `state_file_path` (optional): Path to the JSON state file. Defaults to `data/monitor_state.json`

#### Methods

##### should_run(source, force=False)

Determine if a source should run based on its interval.

```python
should_run = backend.should_run(source, force=False)
```

**Parameters:**
- `source`: MonitorSource object
- `force` (optional): If True, bypass interval check. Defaults to False

**Returns:** `bool` - True if the source should run

**Logic:**
- Returns True if `force=True`
- Returns True if no previous run exists
- Returns True if elapsed time >= interval
- Returns False otherwise

##### record_run(source_key, success=True, error=None)

Record a run execution for a source.

```python
backend.record_run("latest", success=True)
backend.record_run("tag:deals", success=False, error="Network timeout")
```

**Parameters:**
- `source_key`: Unique identifier for the source
- `success` (optional): Whether the run was successful. Defaults to True
- `error` (optional): Error message if the run failed

**Effects:**
- Updates `last_run_at` to current timestamp
- Updates `last_run_success` flag
- Increments `total_runs` counter
- Sets or clears `last_error`

##### load_state(source_key)

Load the state for a specific source.

```python
state = backend.load_state("latest")
if state:
    print(f"Last run: {state.last_run_at}")
    print(f"Total runs: {state.total_runs}")
```

**Parameters:**
- `source_key`: Unique identifier for the source

**Returns:** `SourceState` object or `None` if not found

##### load_all_states()

Load states for all sources.

```python
all_states = backend.load_all_states()
for key, state in all_states.items():
    print(f"{key}: {state.total_runs} runs")
```

**Returns:** `Dict[str, SourceState]` - Dictionary mapping source keys to states

### SourceState

Data class representing the execution state of a source.

**Attributes:**
- `source_key`: Unique identifier for the source
- `last_run_at`: ISO 8601 timestamp of last execution
- `last_run_success`: Whether the last run was successful
- `total_runs`: Total number of executions
- `last_error`: Last error message if any

**Methods:**
- `to_dict()`: Convert to dictionary
- `from_dict(data)`: Create from dictionary

## State File Format

The state is stored in JSON format:

```json
{
  "latest": {
    "source_key": "latest",
    "last_run_at": "2025-10-13T21:48:35.327989",
    "last_run_success": true,
    "total_runs": 3,
    "last_error": null
  },
  "tag:deals": {
    "source_key": "tag:deals",
    "last_run_at": "2025-10-13T21:48:33.180533",
    "last_run_success": true,
    "total_runs": 1,
    "last_error": null
  }
}
```

## Common Patterns

### Error Recovery

```python
source = MonitorSource(key="latest", type="latest", value=None, interval_minutes=5)

if backend.should_run(source):
    try:
        # Attempt operation
        result = fetch_data()
        process_data(result)
        
        # Record success
        backend.record_run(source.key, success=True)
        
    except Exception as e:
        # Record failure
        logger.error(f"Error: {e}")
        backend.record_run(source.key, success=False, error=str(e))
        
        # The source will be retried after the interval
```

### Force Run

```python
# Force run regardless of interval (e.g., manual trigger)
if backend.should_run(source, force=True):
    perform_monitoring()
    backend.record_run(source.key, success=True)
```

### State Inspection

```python
# Check state before running
state = backend.load_state(source.key)
if state and state.last_error:
    logger.warning(f"Previous run failed: {state.last_error}")

# Run monitoring
if backend.should_run(source):
    # ...
```

### Different Intervals per Source

```python
sources = [
    MonitorSource(key="latest", type="latest", value=None, interval_minutes=5),
    MonitorSource(key="tag:deals", type="tag", value="deals", interval_minutes=10),
    MonitorSource(key="category:5", type="category", value="5", interval_minutes=15),
]

for source in sources:
    if backend.should_run(source):
        # Each source runs at its own interval
        process_source(source)
        backend.record_run(source.key, success=True)
```

## Integration with Existing Code

### In scraper.py

```python
from linuxdo.monitor_state import JsonStateBackend

class LinuxDoScraper:
    def __init__(self, config):
        self.config = config
        self.state_backend = JsonStateBackend()
    
    def scrape_sources(self):
        sources = self._get_configured_sources()
        
        for source in sources:
            if not self.state_backend.should_run(source):
                logger.info(f"Skipping {source.key} - interval not reached")
                continue
            
            try:
                topics = self._fetch_source_topics(source)
                self._process_topics(topics)
                self.state_backend.record_run(source.key, success=True)
                
            except Exception as e:
                logger.error(f"Error processing {source.key}: {e}")
                self.state_backend.record_run(source.key, success=False, error=str(e))
```

### In cli.py

```python
from linuxdo.monitor_state import JsonStateBackend

def run_once(config):
    state_backend = JsonStateBackend()
    sources = get_configured_sources(config)
    
    for source in sources:
        if state_backend.should_run(source):
            try:
                # Existing monitoring logic
                scraper.scrape_source(source)
                state_backend.record_run(source.key, success=True)
            except Exception as e:
                state_backend.record_run(source.key, success=False, error=str(e))
```

## Configuration

The state backend uses the intervals configured in `MonitorSource` objects, which are typically parsed from environment variables:

```bash
# .env
LINUXDO_MONITOR_SOURCES=latest,tag:deals,category:5
LINUXDO_SOURCE_INTERVALS=latest:5,tag:deals:10,category:5:15
```

## Troubleshooting

### State file not found

The state file is created automatically on first use. If you see errors, ensure the `data/` directory is writable.

### Corrupted state file

If the state file becomes corrupted, the backend will handle it gracefully and treat all sources as first-run. You can also manually delete the file to reset all states.

### Sources not running

Check the state file to see when each source last ran:

```python
state = backend.load_state("latest")
if state:
    print(f"Last run: {state.last_run_at}")
    print(f"Interval: {source.interval_minutes} minutes")
```

### Force a source to run

Use the `force=True` parameter:

```python
if backend.should_run(source, force=True):
    # Will always run
    pass
```

## Best Practices

1. **Always record runs**: Call `record_run()` after every execution attempt
2. **Record failures**: Use `success=False` and provide error messages
3. **Check before running**: Always use `should_run()` before processing
4. **Use appropriate intervals**: Set intervals based on API rate limits and data freshness needs
5. **Monitor state file**: Periodically check the state file for errors or anomalies
6. **Handle errors gracefully**: Don't let state management errors stop monitoring

## Examples

See `linuxdo/monitor_state_example.py` for complete working examples of all features.

## See Also

- [Monitor Source Parser Documentation](MULTI_SOURCE_VALIDATION.md)
- [API Documentation](API_DOCUMENTATION.md)
- [Deployment Guide](DEPLOYMENT_GUIDE.md)
