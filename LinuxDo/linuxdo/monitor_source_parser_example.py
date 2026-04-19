"""
Example usage of the monitor source parser.

This file demonstrates how to use the monitor source parser to parse
and validate multi-source monitoring configurations.
"""

import click

from linuxdo.monitor_source_parser import (
    parse_sources,
    parse_intervals,
    validate_sources,
    get_source_by_key,
    build_candidate_urls,
)


def example_basic_usage():
    """Basic usage example."""
    click.echo("=== Basic Usage Example ===\n")
    
    # Parse sources from configuration string
    sources_raw = "latest,tag:deals,category:5"
    sources = parse_sources(sources_raw)
    
    click.echo(f"Parsed {len(sources)} sources:")
    for source in sources:
        click.echo(f"  - {source.key}: type={source.type}, value={source.value}, interval={source.interval_minutes}min")
    click.echo()


def example_with_intervals():
    """Example with custom intervals."""
    click.echo("=== Custom Intervals Example ===\n")
    
    # Parse sources
    sources_raw = "latest,tag:deals,category:5"
    sources = parse_sources(sources_raw)
    
    # Parse and apply intervals
    intervals_raw = "latest:5,tag:deals:15,category:5:30"
    updated_sources = parse_intervals(intervals_raw, sources)
    
    click.echo(f"Sources with custom intervals:")
    for source in updated_sources:
        click.echo(f"  - {source.key}: {source.interval_minutes} minutes")
    click.echo()


def example_with_url():
    """Example with absolute URL."""
    click.echo("=== URL Source Example ===\n")
    
    # Parse sources including a URL
    sources_raw = "latest,https://linux.do/tag/deals.json"
    sources = parse_sources(sources_raw)
    
    click.echo(f"Parsed {len(sources)} sources:")
    for source in sources:
        click.echo(f"  - {source.key}")
        click.echo(f"    Type: {source.type}")
        click.echo(f"    Value: {source.value}")
    click.echo()


def example_validation():
    """Example with validation."""
    click.echo("=== Validation Example ===\n")
    
    # Parse sources
    sources_raw = "latest,tag:deals,category:5"
    sources = parse_sources(sources_raw)
    
    # Validate sources
    errors = validate_sources(sources)
    
    if errors:
        click.echo("Validation errors found:")
        for error in errors:
            click.echo(f"  - {error}")
    else:
        click.echo("✓ All sources are valid!")
    click.echo()


def example_find_source():
    """Example of finding a source by key."""
    click.echo("=== Find Source Example ===\n")
    
    # Parse sources
    sources_raw = "latest,tag:deals,category:5"
    sources = parse_sources(sources_raw)
    
    # Find a specific source
    deals_source = get_source_by_key(sources, "tag:deals")
    
    if deals_source:
        click.echo(f"Found source: {deals_source.key}")
        click.echo(f"  Type: {deals_source.type}")
        click.echo(f"  Value: {deals_source.value}")
        click.echo(f"  Interval: {deals_source.interval_minutes} minutes")
    else:
        click.echo("Source not found")
    click.echo()


def example_error_handling():
    """Example of error handling."""
    click.echo("=== Error Handling Example ===\n")
    
    # Parse sources with some invalid items
    sources_raw = "latest,invalid_format,tag:deals,lastest,category:abc"
    sources = parse_sources(sources_raw)
    
    click.echo(f"Parsed {len(sources)} valid sources (invalid items were skipped):")
    for source in sources:
        click.echo(f"  - {source.key}")
    click.echo()
    
    # Note: Invalid items are logged as warnings but don't stop parsing


def example_endpoint_candidates():
    """Example of building endpoint candidates with fallback strategy."""
    click.echo("=== Endpoint Candidates Example ===\n")
    
    # Parse sources
    sources_raw = "latest,tag:deals,category:5"
    sources = parse_sources(sources_raw)
    
    base_url = "https://linux.do"
    
    click.echo("Building candidate URLs with JSON→HTML fallback:\n")
    for source in sources:
        candidates = build_candidate_urls(source, base_url)
        click.echo(f"Source: {source.key}")
        for candidate in candidates:
            click.echo(f"  {candidate.priority}. [{candidate.endpoint_type.upper()}] {candidate.url}")
        click.echo()


def example_complete_workflow():
    """Complete workflow example."""
    click.echo("=== Complete Workflow Example ===\n")
    
    # Step 1: Parse sources from environment variable
    sources_raw = "latest,tag:deals,category:5,https://linux.do/c/announcements/5.json"
    click.echo(f"1. Parsing sources: {sources_raw}")
    sources = parse_sources(sources_raw)
    click.echo(f"   → Parsed {len(sources)} sources\n")
    
    # Step 2: Parse and apply intervals
    intervals_raw = "latest:5,tag:deals:15,category:5:30"
    click.echo(f"2. Applying intervals: {intervals_raw}")
    updated_sources = parse_intervals(intervals_raw, sources, default_interval=10)
    click.echo(f"   → Updated {len(updated_sources)} sources\n")
    
    # Step 3: Validate
    click.echo("3. Validating sources...")
    errors = validate_sources(updated_sources)
    if errors:
        click.echo(f"   ✗ Found {len(errors)} errors:")
        for error in errors:
            click.echo(f"     - {error}")
    else:
        click.echo("   ✓ All sources are valid!\n")
    
    # Step 4: Build endpoint candidates
    click.echo("4. Building endpoint candidates:")
    base_url = "https://linux.do"
    for source in updated_sources:
        candidates = build_candidate_urls(source, base_url)
        click.echo(f"   {source.key}: {len(candidates)} candidates")
        click.echo(f"     Primary: {candidates[0].url} ({candidates[0].endpoint_type})")
        if len(candidates) > 1:
            click.echo(f"     Fallback: {candidates[1].url} ({candidates[1].endpoint_type})")
    click.echo()
    
    # Step 5: Display final configuration
    click.echo("5. Final configuration:")
    for source in updated_sources:
        click.echo(f"   - {source.key}")
        click.echo(f"     Type: {source.type}")
        if source.value:
            click.echo(f"     Value: {source.value}")
        click.echo(f"     Interval: {source.interval_minutes} minutes")
        click.echo()


if __name__ == "__main__":
    example_basic_usage()
    example_with_intervals()
    example_with_url()
    example_validation()
    example_find_source()
    example_error_handling()
    example_endpoint_candidates()
    example_complete_workflow()
