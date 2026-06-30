"""
Monitor Source Parser Module

This module provides semantic modeling and parsing for multi-source monitoring configuration.
It handles parsing of LINUXDO_MONITOR_SOURCES and LINUXDO_SOURCE_INTERVALS environment variables.
"""

import logging
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MonitorSource:
    """
    Represents a single monitor source with its configuration.
    
    Attributes:
        key: Unique identifier for the source (e.g., "latest", "tag:deals", "category:5")
        type: Type of source ("latest", "tag", "category", "url")
        value: The value associated with the type (e.g., tag slug, category id, or full URL)
        interval_minutes: Polling interval in minutes for this source
    """
    key: str
    type: str
    value: Optional[str]
    interval_minutes: int
    
    def __post_init__(self):
        """Validate the MonitorSource after initialization."""
        if not self.key:
            raise ValueError("MonitorSource key cannot be empty")
        if self.type not in ("latest", "tag", "category", "url"):
            raise ValueError(f"Invalid source type: {self.type}")
        if self.interval_minutes < 1:
            raise ValueError(f"Interval must be at least 1 minute, got: {self.interval_minutes}")


def parse_sources(sources_raw: Optional[str]) -> List[MonitorSource]:
    """
    Parse LINUXDO_MONITOR_SOURCES configuration string into MonitorSource objects.
    
    Supported formats:
    - "latest" - Monitor the latest posts
    - "tag:<slug>" - Monitor a specific tag (e.g., "tag:deals")
    - "category:<id>" - Monitor a specific category (e.g., "category:5")
    - Absolute URL - Monitor a specific URL endpoint
    
    Args:
        sources_raw: Comma-separated string of source specifications
        
    Returns:
        List of MonitorSource objects with default interval (will be updated by parse_intervals)
        
    Examples:
        >>> parse_sources("latest,tag:deals,category:5")
        [MonitorSource(key='latest', type='latest', value=None, interval_minutes=10),
         MonitorSource(key='tag:deals', type='tag', value='deals', interval_minutes=10),
         MonitorSource(key='category:5', type='category', value='5', interval_minutes=10)]
    """
    if not sources_raw or not sources_raw.strip():
        logger.debug("No monitor sources configured, returning empty list")
        return []
    
    sources: List[MonitorSource] = []
    seen_keys: set = set()
    
    # Split by comma and process each source
    raw_items = [item.strip() for item in sources_raw.split(',')]
    
    for item in raw_items:
        if not item:
            logger.debug("Skipping empty source item")
            continue
            
        try:
            source = _parse_single_source(item)
            
            # Check for duplicates
            if source.key in seen_keys:
                logger.warning(f"Duplicate source key '{source.key}' detected, skipping")
                continue
                
            seen_keys.add(source.key)
            sources.append(source)
            logger.debug(f"Parsed source: {source}")
            
        except ValueError as e:
            logger.warning(f"Invalid source specification '{item}': {e}")
            continue
    
    logger.info(f"Parsed {len(sources)} valid monitor sources")
    return sources


def _parse_single_source(item: str, default_interval: int = 10) -> MonitorSource:
    """
    Parse a single source specification string.
    
    Args:
        item: Source specification string
        default_interval: Default interval in minutes
        
    Returns:
        MonitorSource object
        
    Raises:
        ValueError: If the source specification is invalid
    """
    item = item.strip()
    
    # Check for "latest" (with typo detection)
    if item.lower() == "latest":
        return MonitorSource(
            key="latest",
            type="latest",
            value=None,
            interval_minutes=default_interval
        )
    
    # Detect common typo "lastest"
    if item.lower() == "lastest":
        logger.warning("Detected typo 'lastest', did you mean 'latest'?")
        raise ValueError("Invalid source 'lastest', did you mean 'latest'?")
    
    # Check for "tag:<slug>" format
    if item.startswith("tag:"):
        tag_slug = item[4:].strip()
        if not tag_slug:
            raise ValueError("Tag slug cannot be empty")
        if not _is_valid_slug(tag_slug):
            raise ValueError(f"Invalid tag slug format: {tag_slug}")
        return MonitorSource(
            key=item,
            type="tag",
            value=tag_slug,
            interval_minutes=default_interval
        )
    
    # Check for "category:<id>" format
    if item.startswith("category:"):
        category_id = item[9:].strip()
        if not category_id:
            raise ValueError("Category ID cannot be empty")
        if not category_id.isdigit():
            raise ValueError(f"Category ID must be numeric: {category_id}")
        return MonitorSource(
            key=item,
            type="category",
            value=category_id,
            interval_minutes=default_interval
        )
    
    # Check if it's an absolute URL
    if _is_absolute_url(item):
        return MonitorSource(
            key=item,
            type="url",
            value=item,
            interval_minutes=default_interval
        )
    
    raise ValueError(f"Unrecognized source format: {item}")


def _is_valid_slug(slug: str) -> bool:
    """
    Validate if a string is a valid slug format.
    
    Slugs should contain only lowercase letters, numbers, and hyphens.
    """
    return bool(re.match(r'^[a-z0-9-]+$', slug))


def _is_absolute_url(url: str) -> bool:
    """
    Check if a string is an absolute URL.
    
    Args:
        url: String to check
        
    Returns:
        True if the string is a valid absolute URL
    """
    try:
        parsed = urlparse(url)
        return bool(parsed.scheme and parsed.netloc)
    except Exception:
        return False


def parse_intervals(
    intervals_raw: Optional[str],
    sources: List[MonitorSource],
    default_interval: int = 10
) -> List[MonitorSource]:
    """
    Parse LINUXDO_SOURCE_INTERVALS and update source intervals.
    
    Format: "key1:interval1,key2:interval2"
    Example: "latest:5,tag:deals:15,category:5:30"
    
    Args:
        intervals_raw: Comma-separated string of key:interval pairs
        sources: List of MonitorSource objects to update
        default_interval: Default interval for sources without specific configuration
        
    Returns:
        Updated list of MonitorSource objects with configured intervals
        
    Examples:
        >>> sources = parse_sources("latest,tag:deals")
        >>> parse_intervals("latest:5,tag:deals:15", sources)
        [MonitorSource(key='latest', type='latest', value=None, interval_minutes=5),
         MonitorSource(key='tag:deals', type='tag', value='deals', interval_minutes=15)]
    """
    if not sources:
        logger.debug("No sources to update intervals for")
        return []
    
    # Parse intervals into a dictionary
    interval_map = _parse_interval_map(intervals_raw, default_interval)
    
    # Update sources with configured intervals
    updated_sources: List[MonitorSource] = []
    for source in sources:
        interval = interval_map.get(source.key, default_interval)
        
        # Create new MonitorSource with updated interval
        updated_source = MonitorSource(
            key=source.key,
            type=source.type,
            value=source.value,
            interval_minutes=interval
        )
        updated_sources.append(updated_source)
        
        if source.key in interval_map:
            logger.debug(f"Updated interval for '{source.key}' to {interval} minutes")
    
    # Warn about unused interval configurations
    configured_keys = set(interval_map.keys())
    source_keys = {s.key for s in sources}
    unused_keys = configured_keys - source_keys
    
    if unused_keys:
        logger.warning(f"Interval configurations for non-existent sources: {unused_keys}")
    
    return updated_sources


def _parse_interval_map(intervals_raw: Optional[str], default_interval: int) -> Dict[str, int]:
    """
    Parse interval configuration string into a dictionary.
    
    Args:
        intervals_raw: Raw interval configuration string
        default_interval: Default interval value
        
    Returns:
        Dictionary mapping source keys to interval values
    """
    interval_map: Dict[str, int] = {}
    
    if not intervals_raw or not intervals_raw.strip():
        logger.debug("No interval configuration provided")
        return interval_map
    
    # Split by comma and process each key:value pair
    raw_pairs = [pair.strip() for pair in intervals_raw.split(',')]
    
    for pair in raw_pairs:
        if not pair:
            continue
            
        try:
            key, interval = _parse_interval_pair(pair)
            
            # Check for duplicates
            if key in interval_map:
                logger.warning(f"Duplicate interval configuration for '{key}', using last value")
            
            interval_map[key] = interval
            logger.debug(f"Parsed interval: {key} -> {interval} minutes")
            
        except ValueError as e:
            logger.warning(f"Invalid interval specification '{pair}': {e}")
            continue
    
    logger.info(f"Parsed {len(interval_map)} interval configurations")
    return interval_map


def _parse_interval_pair(pair: str) -> Tuple[str, int]:
    """
    Parse a single key:interval pair.
    
    Args:
        pair: String in format "key:interval"
        
    Returns:
        Tuple of (key, interval)
        
    Raises:
        ValueError: If the pair format is invalid
    """
    parts = pair.split(':')
    
    if len(parts) < 2:
        raise ValueError(f"Invalid format, expected 'key:interval'")
    
    # Handle cases like "tag:deals:15" where the key itself contains colons
    # The last part is always the interval
    interval_str = parts[-1].strip()
    key = ':'.join(parts[:-1]).strip()
    
    if not key:
        raise ValueError("Key cannot be empty")
    
    if not interval_str:
        raise ValueError("Interval cannot be empty")
    
    try:
        interval = int(interval_str)
    except ValueError:
        raise ValueError(f"Interval must be an integer, got: {interval_str}")
    
    if interval < 1:
        raise ValueError(f"Interval must be at least 1 minute, got: {interval}")
    
    return key, interval


def get_source_by_key(sources: List[MonitorSource], key: str) -> Optional[MonitorSource]:
    """
    Find a source by its key.
    
    Args:
        sources: List of MonitorSource objects
        key: Source key to search for
        
    Returns:
        MonitorSource object if found, None otherwise
    """
    for source in sources:
        if source.key == key:
            return source
    return None


def validate_sources(sources: List[MonitorSource]) -> List[str]:
    """
    Validate a list of MonitorSource objects and return any errors.
    
    Args:
        sources: List of MonitorSource objects to validate
        
    Returns:
        List of error messages (empty if all valid)
    """
    errors: List[str] = []
    
    if not sources:
        return errors
    
    seen_keys = set()
    for source in sources:
        # Check for duplicates
        if source.key in seen_keys:
            errors.append(f"Duplicate source key: {source.key}")
        seen_keys.add(source.key)
        
        # Validate type-specific constraints
        if source.type == "tag" and not source.value:
            errors.append(f"Tag source '{source.key}' missing slug value")
        elif source.type == "category" and not source.value:
            errors.append(f"Category source '{source.key}' missing ID value")
        elif source.type == "url" and not source.value:
            errors.append(f"URL source '{source.key}' missing URL value")
        
        # Validate interval
        if source.interval_minutes < 1:
            errors.append(f"Source '{source.key}' has invalid interval: {source.interval_minutes}")
    
    return errors


@dataclass(frozen=True)
class EndpointCandidate:
    """
    Represents a candidate endpoint URL with its priority and type.
    
    Attributes:
        url: The full URL to try
        endpoint_type: Type of endpoint ("json" or "html")
        priority: Priority order (lower number = higher priority)
    """
    url: str
    endpoint_type: str
    priority: int


def build_candidate_urls(source: MonitorSource, base_url: str) -> List[EndpointCandidate]:
    """
    Build a list of candidate URLs for a given source with fallback strategy.
    
    The function generates multiple endpoint candidates in priority order:
    1. JSON API endpoints (higher priority)
    2. HTML page endpoints (fallback)
    
    Args:
        source: MonitorSource object to build URLs for
        base_url: Base URL of the forum (e.g., "https://linux.do")
        
    Returns:
        List of EndpointCandidate objects ordered by priority
        
    Examples:
        >>> source = MonitorSource(key="latest", type="latest", value=None, interval_minutes=10)
        >>> candidates = build_candidate_urls(source, "https://linux.do")
        >>> [c.url for c in candidates]
        ['https://linux.do/latest.json', 'https://linux.do/latest']
        
        >>> source = MonitorSource(key="tag:deals", type="tag", value="deals", interval_minutes=10)
        >>> candidates = build_candidate_urls(source, "https://linux.do")
        >>> [c.url for c in candidates]
        ['https://linux.do/tag/deals.json', 'https://linux.do/tags/deals.json', 
         'https://linux.do/tag/deals', 'https://linux.do/tags/deals']
    """
    base_url = base_url.rstrip('/')
    candidates: List[EndpointCandidate] = []
    
    if source.type == "latest":
        # Latest posts endpoints
        candidates.append(EndpointCandidate(
            url=f"{base_url}/latest.json",
            endpoint_type="json",
            priority=1
        ))
        candidates.append(EndpointCandidate(
            url=f"{base_url}/latest",
            endpoint_type="html",
            priority=2
        ))
        
    elif source.type == "tag":
        # Tag endpoints - try multiple variations
        tag_slug = source.value
        
        # Primary JSON endpoint: /tag/{slug}.json
        candidates.append(EndpointCandidate(
            url=f"{base_url}/tag/{tag_slug}.json",
            endpoint_type="json",
            priority=1
        ))
        
        # Alternative JSON endpoint: /tags/{slug}.json (some forums use plural)
        candidates.append(EndpointCandidate(
            url=f"{base_url}/tags/{tag_slug}.json",
            endpoint_type="json",
            priority=2
        ))
        
        # HTML fallback: /tag/{slug}
        candidates.append(EndpointCandidate(
            url=f"{base_url}/tag/{tag_slug}",
            endpoint_type="html",
            priority=3
        ))
        
        # Alternative HTML fallback: /tags/{slug}
        candidates.append(EndpointCandidate(
            url=f"{base_url}/tags/{tag_slug}",
            endpoint_type="html",
            priority=4
        ))
        
    elif source.type == "category":
        # Category endpoints
        category_id = source.value
        
        # Primary JSON endpoint: /c/{id}.json?order=created
        # Category monitoring tracks newly created topics; the default
        # category JSON order is activity/bump based and can surface old
        # topics above new posts.
        candidates.append(EndpointCandidate(
            url=f"{base_url}/c/{category_id}.json?order=created",
            endpoint_type="json",
            priority=1
        ))
        
        # Alternative JSON endpoint with /l/latest:
        # /c/{id}/l/latest.json?order=created
        candidates.append(EndpointCandidate(
            url=f"{base_url}/c/{category_id}/l/latest.json?order=created",
            endpoint_type="json",
            priority=2
        ))
        
        # HTML fallback: /c/{id}
        candidates.append(EndpointCandidate(
            url=f"{base_url}/c/{category_id}",
            endpoint_type="html",
            priority=3
        ))
        
    elif source.type == "url":
        # Absolute URL - determine if it's JSON or HTML
        url = source.value
        
        if url.endswith('.json'):
            # Already a JSON endpoint
            candidates.append(EndpointCandidate(
                url=url,
                endpoint_type="json",
                priority=1
            ))
            
            # Try HTML version by removing .json
            html_url = url[:-5]  # Remove '.json'
            candidates.append(EndpointCandidate(
                url=html_url,
                endpoint_type="html",
                priority=2
            ))
        else:
            # Assume HTML, try JSON version first
            candidates.append(EndpointCandidate(
                url=f"{url}.json",
                endpoint_type="json",
                priority=1
            ))
            
            # Original URL as HTML fallback
            candidates.append(EndpointCandidate(
                url=url,
                endpoint_type="html",
                priority=2
            ))
    
    # Sort by priority (lower number = higher priority)
    candidates.sort(key=lambda c: c.priority)
    
    logger.debug(f"Built {len(candidates)} candidate URLs for source '{source.key}'")
    return candidates
