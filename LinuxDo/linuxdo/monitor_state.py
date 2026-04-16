"""
Monitor State Management Module

This module provides state persistence for multi-source monitoring,
tracking last execution times and implementing frequency-based gating.
"""

import json
import logging
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Optional

from linuxdo.monitor_source_parser import MonitorSource

logger = logging.getLogger(__name__)


@dataclass
class SourceState:
    """
    Represents the execution state of a single monitor source.
    
    Attributes:
        source_key: Unique identifier for the source
        last_run_at: ISO 8601 timestamp of last execution
        last_run_success: Whether the last run was successful
        total_runs: Total number of executions
        last_error: Last error message if any
    """
    source_key: str
    last_run_at: Optional[str] = None
    last_run_success: bool = True
    total_runs: int = 0
    last_error: Optional[str] = None
    
    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: dict) -> 'SourceState':
        """Create from dictionary."""
        return cls(**data)


class MonitorStateBackend(ABC):
    """
    Abstract base class for monitor state persistence backends.
    
    Implementations must provide methods to:
    - Load state for all sources
    - Save state for a specific source
    - Check if a source should run based on its interval
    """
    
    @abstractmethod
    def load_state(self, source_key: str) -> Optional[SourceState]:
        """
        Load the state for a specific source.
        
        Args:
            source_key: Unique identifier for the source
            
        Returns:
            SourceState object if found, None otherwise
        """
        pass
    
    @abstractmethod
    def save_state(self, state: SourceState) -> None:
        """
        Save the state for a specific source.
        
        Args:
            state: SourceState object to save
        """
        pass
    
    @abstractmethod
    def load_all_states(self) -> Dict[str, SourceState]:
        """
        Load states for all sources.
        
        Returns:
            Dictionary mapping source keys to SourceState objects
        """
        pass
    
    def should_run(self, source: MonitorSource, force: bool = False) -> bool:
        """
        Determine if a source should run based on its interval and last execution time.
        
        Args:
            source: MonitorSource object to check
            force: If True, bypass interval check and always return True
            
        Returns:
            True if the source should run, False otherwise
        """
        if force:
            logger.debug(f"Force run enabled for source '{source.key}'")
            return True
        
        state = self.load_state(source.key)
        
        # If no state exists, this is the first run
        if not state or not state.last_run_at:
            logger.debug(f"No previous run found for source '{source.key}', should run")
            return True
        
        try:
            last_run = datetime.fromisoformat(state.last_run_at)
            now = datetime.now()
            elapsed = now - last_run
            required_interval = timedelta(minutes=source.interval_minutes)
            
            should_run = elapsed >= required_interval
            
            if should_run:
                logger.debug(
                    f"Source '{source.key}' should run: "
                    f"elapsed={elapsed.total_seconds():.0f}s, "
                    f"required={required_interval.total_seconds():.0f}s"
                )
            else:
                remaining = required_interval - elapsed
                logger.debug(
                    f"Source '{source.key}' should NOT run: "
                    f"elapsed={elapsed.total_seconds():.0f}s, "
                    f"required={required_interval.total_seconds():.0f}s, "
                    f"remaining={remaining.total_seconds():.0f}s"
                )
            
            return should_run
            
        except (ValueError, TypeError) as e:
            logger.warning(
                f"Failed to parse last_run_at for source '{source.key}': {e}. "
                f"Treating as first run."
            )
            return True
    
    def record_run(
        self,
        source_key: str,
        success: bool = True,
        error: Optional[str] = None
    ) -> None:
        """
        Record a run execution for a source.
        
        Args:
            source_key: Unique identifier for the source
            success: Whether the run was successful
            error: Error message if the run failed
        """
        state = self.load_state(source_key)
        
        if state is None:
            state = SourceState(source_key=source_key)
        
        state.last_run_at = datetime.now().isoformat()
        state.last_run_success = success
        state.total_runs += 1
        
        if error:
            state.last_error = error
        elif success:
            # Clear error on successful run
            state.last_error = None
        
        self.save_state(state)
        
        logger.debug(
            f"Recorded run for source '{source_key}': "
            f"success={success}, total_runs={state.total_runs}"
        )


class JsonStateBackend(MonitorStateBackend):
    """
    JSON file-based implementation of MonitorStateBackend.
    
    Stores state in a JSON file with the following structure:
    {
        "source_key_1": {
            "source_key": "source_key_1",
            "last_run_at": "2024-01-01T12:00:00",
            "last_run_success": true,
            "total_runs": 42,
            "last_error": null
        },
        ...
    }
    """
    
    def __init__(self, state_file_path: Optional[str] = None):
        """
        Initialize the JSON state backend.
        
        Args:
            state_file_path: Path to the JSON state file.
                           Defaults to 'data/monitor_state.json'
        """
        if state_file_path is None:
            state_file_path = os.path.join('data', 'monitor_state.json')
        
        self.state_file_path = Path(state_file_path)
        self._ensure_state_file()
        
        logger.info(f"Initialized JsonStateBackend with file: {self.state_file_path}")
    
    def _ensure_state_file(self) -> None:
        """Ensure the state file and its directory exist."""
        # Create directory if it doesn't exist
        self.state_file_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Create empty state file if it doesn't exist
        if not self.state_file_path.exists():
            self._write_states({})
            logger.debug(f"Created new state file: {self.state_file_path}")
    
    def _read_states(self) -> Dict[str, dict]:
        """
        Read all states from the JSON file.
        
        Returns:
            Dictionary mapping source keys to state dictionaries
        """
        try:
            with open(self.state_file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                
            if not isinstance(data, dict):
                logger.warning(f"Invalid state file format, expected dict, got {type(data)}")
                return {}
            
            return data
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse state file: {e}")
            return {}
        except Exception as e:
            logger.error(f"Failed to read state file: {e}")
            return {}
    
    def _write_states(self, states: Dict[str, dict]) -> None:
        """
        Write all states to the JSON file.
        
        Args:
            states: Dictionary mapping source keys to state dictionaries
        """
        try:
            with open(self.state_file_path, 'w', encoding='utf-8') as f:
                json.dump(states, f, indent=2, ensure_ascii=False)
                
        except Exception as e:
            logger.error(f"Failed to write state file: {e}")
            raise
    
    def load_state(self, source_key: str) -> Optional[SourceState]:
        """
        Load the state for a specific source.
        
        Args:
            source_key: Unique identifier for the source
            
        Returns:
            SourceState object if found, None otherwise
        """
        states = self._read_states()
        state_dict = states.get(source_key)
        
        if state_dict is None:
            logger.debug(f"No state found for source '{source_key}'")
            return None
        
        try:
            state = SourceState.from_dict(state_dict)
            logger.debug(f"Loaded state for source '{source_key}': {state}")
            return state
        except Exception as e:
            logger.error(f"Failed to deserialize state for source '{source_key}': {e}")
            return None
    
    def save_state(self, state: SourceState) -> None:
        """
        Save the state for a specific source.
        
        Args:
            state: SourceState object to save
        """
        states = self._read_states()
        states[state.source_key] = state.to_dict()
        self._write_states(states)
        
        logger.debug(f"Saved state for source '{state.source_key}'")
    
    def load_all_states(self) -> Dict[str, SourceState]:
        """
        Load states for all sources.
        
        Returns:
            Dictionary mapping source keys to SourceState objects
        """
        states_dict = self._read_states()
        states = {}
        
        for key, state_dict in states_dict.items():
            try:
                states[key] = SourceState.from_dict(state_dict)
            except Exception as e:
                logger.error(f"Failed to deserialize state for source '{key}': {e}")
                continue
        
        logger.debug(f"Loaded {len(states)} states from file")
        return states


def create_state_backend(backend_type: str = "json", **kwargs) -> MonitorStateBackend:
    """
    Factory function to create a state backend.
    
    Args:
        backend_type: Type of backend to create ("json" is currently the only option)
        **kwargs: Additional arguments to pass to the backend constructor
        
    Returns:
        MonitorStateBackend instance
        
    Raises:
        ValueError: If backend_type is not supported
    """
    if backend_type == "json":
        return JsonStateBackend(**kwargs)
    else:
        raise ValueError(f"Unsupported backend type: {backend_type}")
