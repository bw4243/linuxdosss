"""
Example usage of the monitor state management system.

This example demonstrates how to use the state backend to control
polling frequency for multiple monitor sources.
"""

import logging
import time
from datetime import datetime

import click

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
    click.echo("\n" + "="*60)
    click.echo("Example 1: Basic Usage")
    click.echo("="*60)
    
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
    click.echo(f"\n1. First check:")
    if backend.should_run(source):
        click.echo(f"   ✓ Source '{source.key}' should run (first time)")
        backend.record_run(source.key, success=True)
    else:
        click.echo(f"   ✗ Source '{source.key}' should NOT run")
    
    # Immediate second check - should not run
    click.echo(f"\n2. Immediate second check:")
    if backend.should_run(source):
        click.echo(f"   ✓ Source '{source.key}' should run")
    else:
        click.echo(f"   ✗ Source '{source.key}' should NOT run (interval not reached)")
    
    # Check state
    state = backend.load_state(source.key)
    if state:
        click.echo(f"\n3. Current state:")
        click.echo(f"   - Last run: {state.last_run_at}")
        click.echo(f"   - Total runs: {state.total_runs}")
        click.echo(f"   - Last success: {state.last_run_success}")


def example_multi_source():
    """Example 2: Multi-source monitoring with different intervals."""
    click.echo("\n" + "="*60)
    click.echo("Example 2: Multi-Source Monitoring")
    click.echo("="*60)
    
    # Parse sources from configuration
    sources_raw = "latest,tag:deals,category:5"
    intervals_raw = "latest:5,tag:deals:10,category:5:15"
    
    sources = parse_sources(sources_raw)
    sources = parse_intervals(intervals_raw, sources)
    
    # Create backend
    backend = JsonStateBackend(state_file_path="data/example_state.json")
    
    click.echo(f"\nConfigured sources:")
    for source in sources:
        click.echo(f"  - {source.key}: interval={source.interval_minutes} minutes")
    
    # Simulate monitoring cycle
    click.echo(f"\n1. First monitoring cycle:")
    for source in sources:
        if backend.should_run(source):
            click.echo(f"   ✓ Running source: {source.key}")
            backend.record_run(source.key, success=True)
        else:
            click.echo(f"   ✗ Skipping source: {source.key}")
    
    # Immediate second cycle
    click.echo(f"\n2. Immediate second cycle:")
    for source in sources:
        if backend.should_run(source):
            click.echo(f"   ✓ Running source: {source.key}")
        else:
            click.echo(f"   ✗ Skipping source: {source.key} (interval not reached)")
    
    # Show all states
    click.echo(f"\n3. All source states:")
    all_states = backend.load_all_states()
    for key, state in all_states.items():
        click.echo(f"   - {key}:")
        click.echo(f"     Last run: {state.last_run_at}")
        click.echo(f"     Total runs: {state.total_runs}")


def example_error_handling():
    """Example 3: Error handling and recovery."""
    click.echo("\n" + "="*60)
    click.echo("Example 3: Error Handling")
    click.echo("="*60)
    
    backend = JsonStateBackend(state_file_path="data/example_state.json")
    
    source = MonitorSource(
        key="tag:test",
        type="tag",
        value="test",
        interval_minutes=5
    )
    
    # Simulate a failed run
    click.echo(f"\n1. Simulating failed run:")
    if backend.should_run(source):
        click.echo(f"   Running source: {source.key}")
        try:
            # Simulate an error
            raise Exception("Network timeout")
        except Exception as e:
            click.echo(f"   ✗ Error occurred: {e}")
            backend.record_run(source.key, success=False, error=str(e))
    
    # Check state after failure
    state = backend.load_state(source.key)
    click.echo(f"\n2. State after failure:")
    click.echo(f"   - Last success: {state.last_run_success}")
    click.echo(f"   - Last error: {state.last_error}")
    click.echo(f"   - Total runs: {state.total_runs}")
    
    # Simulate successful retry
    click.echo(f"\n3. Simulating successful retry:")
    # Manually set last_run_at to past to allow retry
    from datetime import datetime, timedelta
    state.last_run_at = (datetime.now() - timedelta(minutes=6)).isoformat()
    backend.save_state(state)
    
    if backend.should_run(source):
        click.echo(f"   Running source: {source.key}")
        backend.record_run(source.key, success=True)
        click.echo(f"   ✓ Run successful")
    
    # Check state after success
    state = backend.load_state(source.key)
    click.echo(f"\n4. State after successful retry:")
    click.echo(f"   - Last success: {state.last_run_success}")
    click.echo(f"   - Last error: {state.last_error}")
    click.echo(f"   - Total runs: {state.total_runs}")


def example_force_run():
    """Example 4: Force run mode."""
    click.echo("\n" + "="*60)
    click.echo("Example 4: Force Run Mode")
    click.echo("="*60)
    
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
    click.echo(f"\n1. Normal check (just ran):")
    if backend.should_run(source):
        click.echo(f"   ✓ Should run")
    else:
        click.echo(f"   ✗ Should NOT run (interval not reached)")
    
    # Force run - should run
    click.echo(f"\n2. Force run mode:")
    if backend.should_run(source, force=True):
        click.echo(f"   ✓ Should run (force mode bypasses interval)")
        backend.record_run(source.key, success=True)
    
    # Check total runs
    state = backend.load_state(source.key)
    click.echo(f"\n3. Total runs after force: {state.total_runs}")


def example_factory_function():
    """Example 5: Using the factory function."""
    click.echo("\n" + "="*60)
    click.echo("Example 5: Factory Function")
    click.echo("="*60)
    
    # Create backend using factory
    backend = create_state_backend(
        backend_type="json",
        state_file_path="data/example_state.json"
    )
    
    click.echo(f"\nCreated backend: {type(backend).__name__}")
    click.echo(f"State file: {backend.state_file_path}")
    
    # Use the backend
    source = MonitorSource(
        key="category:10",
        type="category",
        value="10",
        interval_minutes=15
    )
    
    if backend.should_run(source):
        click.echo(f"\nSource '{source.key}' should run")
        backend.record_run(source.key, success=True)


def main():
    """Run all examples."""
    click.echo("\n" + "="*60)
    click.echo("Monitor State Management Examples")
    click.echo("="*60)
    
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
        
        click.echo("\n" + "="*60)
        click.echo("All examples completed successfully!")
        click.echo("="*60)
        
    except Exception as e:
        logger.error(f"Error running examples: {e}", exc_info=True)


if __name__ == "__main__":
    main()
