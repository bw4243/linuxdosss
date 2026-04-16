"""
Example usage of the monitor state management system.

This example demonstrates how to use the state backend to control
polling frequency for multiple monitor sources.
"""

import logging
import time
from datetime import datetime

from linuxdo.monitor_source_parser import MonitorSource, parse_sources, parse_intervals
from linuxdo.monitor_state import JsonStateBackend, create_state_backend

# Configure logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)


def example_basic_usage():
    """Example 1: Basic usage with a single source."""
    print("\n" + "="*60)
    print("Example 1: Basic Usage")
    print("="*60)
    
    # Create backend
    backend = JsonStateBackend(state_file_path="data/example_state.json")
    
    # Define a source with 5-minute interval
    source = MonitorSource(
        key="latest",
        type="latest",
        value=None,
        interval_minutes=5
    )
    
    # First check - should run (first time)
    print(f"\n1. First check:")
    if backend.should_run(source):
        print(f"   ✓ Source '{source.key}' should run (first time)")
        backend.record_run(source.key, success=True)
    else:
        print(f"   ✗ Source '{source.key}' should NOT run")
    
    # Immediate second check - should not run
    print(f"\n2. Immediate second check:")
    if backend.should_run(source):
        print(f"   ✓ Source '{source.key}' should run")
    else:
        print(f"   ✗ Source '{source.key}' should NOT run (interval not reached)")
    
    # Check state
    state = backend.load_state(source.key)
    if state:
        print(f"\n3. Current state:")
        print(f"   - Last run: {state.last_run_at}")
        print(f"   - Total runs: {state.total_runs}")
        print(f"   - Last success: {state.last_run_success}")


def example_multi_source():
    """Example 2: Multi-source monitoring with different intervals."""
    print("\n" + "="*60)
    print("Example 2: Multi-Source Monitoring")
    print("="*60)
    
    # Parse sources from configuration
    sources_raw = "latest,tag:deals,category:5"
    intervals_raw = "latest:5,tag:deals:10,category:5:15"
    
    sources = parse_sources(sources_raw)
    sources = parse_intervals(intervals_raw, sources)
    
    # Create backend
    backend = JsonStateBackend(state_file_path="data/example_state.json")
    
    print(f"\nConfigured sources:")
    for source in sources:
        print(f"  - {source.key}: interval={source.interval_minutes} minutes")
    
    # Simulate monitoring cycle
    print(f"\n1. First monitoring cycle:")
    for source in sources:
        if backend.should_run(source):
            print(f"   ✓ Running source: {source.key}")
            backend.record_run(source.key, success=True)
        else:
            print(f"   ✗ Skipping source: {source.key}")
    
    # Immediate second cycle
    print(f"\n2. Immediate second cycle:")
    for source in sources:
        if backend.should_run(source):
            print(f"   ✓ Running source: {source.key}")
        else:
            print(f"   ✗ Skipping source: {source.key} (interval not reached)")
    
    # Show all states
    print(f"\n3. All source states:")
    all_states = backend.load_all_states()
    for key, state in all_states.items():
        print(f"   - {key}:")
        print(f"     Last run: {state.last_run_at}")
        print(f"     Total runs: {state.total_runs}")


def example_error_handling():
    """Example 3: Error handling and recovery."""
    print("\n" + "="*60)
    print("Example 3: Error Handling")
    print("="*60)
    
    backend = JsonStateBackend(state_file_path="data/example_state.json")
    
    source = MonitorSource(
        key="tag:test",
        type="tag",
        value="test",
        interval_minutes=5
    )
    
    # Simulate a failed run
    print(f"\n1. Simulating failed run:")
    if backend.should_run(source):
        print(f"   Running source: {source.key}")
        try:
            # Simulate an error
            raise Exception("Network timeout")
        except Exception as e:
            print(f"   ✗ Error occurred: {e}")
            backend.record_run(source.key, success=False, error=str(e))
    
    # Check state after failure
    state = backend.load_state(source.key)
    print(f"\n2. State after failure:")
    print(f"   - Last success: {state.last_run_success}")
    print(f"   - Last error: {state.last_error}")
    print(f"   - Total runs: {state.total_runs}")
    
    # Simulate successful retry
    print(f"\n3. Simulating successful retry:")
    # Manually set last_run_at to past to allow retry
    from datetime import datetime, timedelta
    state.last_run_at = (datetime.now() - timedelta(minutes=6)).isoformat()
    backend.save_state(state)
    
    if backend.should_run(source):
        print(f"   Running source: {source.key}")
        backend.record_run(source.key, success=True)
        print(f"   ✓ Run successful")
    
    # Check state after success
    state = backend.load_state(source.key)
    print(f"\n4. State after successful retry:")
    print(f"   - Last success: {state.last_run_success}")
    print(f"   - Last error: {state.last_error}")
    print(f"   - Total runs: {state.total_runs}")


def example_force_run():
    """Example 4: Force run mode."""
    print("\n" + "="*60)
    print("Example 4: Force Run Mode")
    print("="*60)
    
    backend = JsonStateBackend(state_file_path="data/example_state.json")
    
    source = MonitorSource(
        key="latest",
        type="latest",
        value=None,
        interval_minutes=10
    )
    
    # Record a recent run
    backend.record_run(source.key, success=True)
    
    # Normal check - should not run
    print(f"\n1. Normal check (just ran):")
    if backend.should_run(source):
        print(f"   ✓ Should run")
    else:
        print(f"   ✗ Should NOT run (interval not reached)")
    
    # Force run - should run
    print(f"\n2. Force run mode:")
    if backend.should_run(source, force=True):
        print(f"   ✓ Should run (force mode bypasses interval)")
        backend.record_run(source.key, success=True)
    
    # Check total runs
    state = backend.load_state(source.key)
    print(f"\n3. Total runs after force: {state.total_runs}")


def example_factory_function():
    """Example 5: Using the factory function."""
    print("\n" + "="*60)
    print("Example 5: Factory Function")
    print("="*60)
    
    # Create backend using factory
    backend = create_state_backend(
        backend_type="json",
        state_file_path="data/example_state.json"
    )
    
    print(f"\nCreated backend: {type(backend).__name__}")
    print(f"State file: {backend.state_file_path}")
    
    # Use the backend
    source = MonitorSource(
        key="category:10",
        type="category",
        value="10",
        interval_minutes=15
    )
    
    if backend.should_run(source):
        print(f"\nSource '{source.key}' should run")
        backend.record_run(source.key, success=True)


def main():
    """Run all examples."""
    print("\n" + "="*60)
    print("Monitor State Management Examples")
    print("="*60)
    
    try:
        example_basic_usage()
        time.sleep(1)
        
        example_multi_source()
        time.sleep(1)
        
        example_error_handling()
        time.sleep(1)
        
        example_force_run()
        time.sleep(1)
        
        example_factory_function()
        
        print("\n" + "="*60)
        print("All examples completed successfully!")
        print("="*60)
        
    except Exception as e:
        logger.error(f"Error running examples: {e}", exc_info=True)


if __name__ == "__main__":
    main()
