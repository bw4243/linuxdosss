"""
Example usage of the monitor source parser.

This file demonstrates how to use the monitor source parser to parse
and validate multi-source monitoring configurations.
"""

from linuxdo.monitor_source_parser import (
    parse_sources,
    parse_intervals,
    validate_sources,
    get_source_by_key,
    build_candidate_urls,
)


def example_basic_usage():
    """Basic usage example."""
    print("=== Basic Usage Example ===\n")
    
    # Parse sources from configuration string
    sources_raw = "latest,tag:deals,category:5"
    sources = parse_sources(sources_raw)
    
    print(f"Parsed {len(sources)} sources:")
    for source in sources:
        print(f"  - {source.key}: type={source.type}, value={source.value}, interval={source.interval_minutes}min")
    print()


def example_with_intervals():
    """Example with custom intervals."""
    print("=== Custom Intervals Example ===\n")
    
    # Parse sources
    sources_raw = "latest,tag:deals,category:5"
    sources = parse_sources(sources_raw)
    
    # Parse and apply intervals
    intervals_raw = "latest:5,tag:deals:15,category:5:30"
    updated_sources = parse_intervals(intervals_raw, sources)
    
    print(f"Sources with custom intervals:")
    for source in updated_sources:
        print(f"  - {source.key}: {source.interval_minutes} minutes")
    print()


def example_with_url():
    """Example with absolute URL."""
    print("=== URL Source Example ===\n")
    
    # Parse sources including a URL
    sources_raw = "latest,https://linux.do/tag/deals.json"
    sources = parse_sources(sources_raw)
    
    print(f"Parsed {len(sources)} sources:")
    for source in sources:
        print(f"  - {source.key}")
        print(f"    Type: {source.type}")
        print(f"    Value: {source.value}")
    print()


def example_validation():
    """Example with validation."""
    print("=== Validation Example ===\n")
    
    # Parse sources
    sources_raw = "latest,tag:deals,category:5"
    sources = parse_sources(sources_raw)
    
    # Validate sources
    errors = validate_sources(sources)
    
    if errors:
        print("Validation errors found:")
        for error in errors:
            print(f"  - {error}")
    else:
        print("✓ All sources are valid!")
    print()


def example_find_source():
    """Example of finding a source by key."""
    print("=== Find Source Example ===\n")
    
    # Parse sources
    sources_raw = "latest,tag:deals,category:5"
    sources = parse_sources(sources_raw)
    
    # Find a specific source
    deals_source = get_source_by_key(sources, "tag:deals")
    
    if deals_source:
        print(f"Found source: {deals_source.key}")
        print(f"  Type: {deals_source.type}")
        print(f"  Value: {deals_source.value}")
        print(f"  Interval: {deals_source.interval_minutes} minutes")
    else:
        print("Source not found")
    print()


def example_error_handling():
    """Example of error handling."""
    print("=== Error Handling Example ===\n")
    
    # Parse sources with some invalid items
    sources_raw = "latest,invalid_format,tag:deals,lastest,category:abc"
    sources = parse_sources(sources_raw)
    
    print(f"Parsed {len(sources)} valid sources (invalid items were skipped):")
    for source in sources:
        print(f"  - {source.key}")
    print()
    
    # Note: Invalid items are logged as warnings but don't stop parsing


def example_endpoint_candidates():
    """Example of building endpoint candidates with fallback strategy."""
    print("=== Endpoint Candidates Example ===\n")
    
    # Parse sources
    sources_raw = "latest,tag:deals,category:5"
    sources = parse_sources(sources_raw)
    
    base_url = "https://linux.do"
    
    print("Building candidate URLs with JSON→HTML fallback:\n")
    for source in sources:
        candidates = build_candidate_urls(source, base_url)
        print(f"Source: {source.key}")
        for candidate in candidates:
            print(f"  {candidate.priority}. [{candidate.endpoint_type.upper()}] {candidate.url}")
        print()


def example_complete_workflow():
    """Complete workflow example."""
    print("=== Complete Workflow Example ===\n")
    
    # Step 1: Parse sources from environment variable
    sources_raw = "latest,tag:deals,category:5,https://linux.do/c/announcements/5.json"
    print(f"1. Parsing sources: {sources_raw}")
    sources = parse_sources(sources_raw)
    print(f"   → Parsed {len(sources)} sources\n")
    
    # Step 2: Parse and apply intervals
    intervals_raw = "latest:5,tag:deals:15,category:5:30"
    print(f"2. Applying intervals: {intervals_raw}")
    updated_sources = parse_intervals(intervals_raw, sources, default_interval=10)
    print(f"   → Updated {len(updated_sources)} sources\n")
    
    # Step 3: Validate
    print("3. Validating sources...")
    errors = validate_sources(updated_sources)
    if errors:
        print(f"   ✗ Found {len(errors)} errors:")
        for error in errors:
            print(f"     - {error}")
    else:
        print("   ✓ All sources are valid!\n")
    
    # Step 4: Build endpoint candidates
    print("4. Building endpoint candidates:")
    base_url = "https://linux.do"
    for source in updated_sources:
        candidates = build_candidate_urls(source, base_url)
        print(f"   {source.key}: {len(candidates)} candidates")
        print(f"     Primary: {candidates[0].url} ({candidates[0].endpoint_type})")
        if len(candidates) > 1:
            print(f"     Fallback: {candidates[1].url} ({candidates[1].endpoint_type})")
    print()
    
    # Step 5: Display final configuration
    print("5. Final configuration:")
    for source in updated_sources:
        print(f"   - {source.key}")
        print(f"     Type: {source.type}")
        if source.value:
            print(f"     Value: {source.value}")
        print(f"     Interval: {source.interval_minutes} minutes")
        print()


if __name__ == "__main__":
    example_basic_usage()
    example_with_intervals()
    example_with_url()
    example_validation()
    example_find_source()
    example_error_handling()
    example_endpoint_candidates()
    example_complete_workflow()
