"""
Unit tests for monitor state management module.
"""

import json
import os
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from linuxdo.monitor_source_parser import MonitorSource
from linuxdo.monitor_state import (
    JsonStateBackend,
    MonitorStateBackend,
    SourceState,
    create_state_backend,
)


class TestSourceState:
    """Tests for SourceState dataclass."""
    
    def test_create_source_state(self):
        """Test creating a SourceState object."""
        state = SourceState(
            source_key="latest",
            last_run_at="2024-01-01T12:00:00",
            last_run_success=True,
            total_runs=5,
            last_error=None
        )
        
        assert state.source_key == "latest"
        assert state.last_run_at == "2024-01-01T12:00:00"
        assert state.last_run_success is True
        assert state.total_runs == 5
        assert state.last_error is None
    
    def test_source_state_defaults(self):
        """Test SourceState with default values."""
        state = SourceState(source_key="tag:deals")
        
        assert state.source_key == "tag:deals"
        assert state.last_run_at is None
        assert state.last_run_success is True
        assert state.total_runs == 0
        assert state.last_error is None
    
    def test_source_state_to_dict(self):
        """Test converting SourceState to dictionary."""
        state = SourceState(
            source_key="latest",
            last_run_at="2024-01-01T12:00:00",
            last_run_success=True,
            total_runs=5,
            last_error="Some error"
        )
        
        state_dict = state.to_dict()
        
        assert state_dict == {
            'source_key': 'latest',
            'last_run_at': '2024-01-01T12:00:00',
            'last_run_success': True,
            'total_runs': 5,
            'last_error': 'Some error'
        }
    
    def test_source_state_from_dict(self):
        """Test creating SourceState from dictionary."""
        state_dict = {
            'source_key': 'category:5',
            'last_run_at': '2024-01-01T12:00:00',
            'last_run_success': False,
            'total_runs': 10,
            'last_error': 'Network error'
        }
        
        state = SourceState.from_dict(state_dict)
        
        assert state.source_key == 'category:5'
        assert state.last_run_at == '2024-01-01T12:00:00'
        assert state.last_run_success is False
        assert state.total_runs == 10
        assert state.last_error == 'Network error'


class TestJsonStateBackend:
    """Tests for JsonStateBackend."""
    
    @pytest.fixture
    def temp_state_file(self):
        """Create a temporary state file."""
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.json') as f:
            temp_path = f.name
        
        yield temp_path
        
        # Cleanup
        if os.path.exists(temp_path):
            os.unlink(temp_path)
    
    @pytest.fixture
    def backend(self, temp_state_file):
        """Create a JsonStateBackend with temporary file."""
        return JsonStateBackend(state_file_path=temp_state_file)
    
    def test_init_creates_file(self, temp_state_file):
        """Test that initialization creates the state file."""
        # Remove the file first
        if os.path.exists(temp_state_file):
            os.unlink(temp_state_file)
        
        backend = JsonStateBackend(state_file_path=temp_state_file)
        
        assert os.path.exists(temp_state_file)
        
        # Verify it's valid JSON
        with open(temp_state_file, 'r') as f:
            data = json.load(f)
            assert data == {}
    
    def test_init_creates_directory(self):
        """Test that initialization creates parent directories."""
        with tempfile.TemporaryDirectory() as temp_dir:
            state_path = os.path.join(temp_dir, 'subdir', 'state.json')
            
            backend = JsonStateBackend(state_file_path=state_path)
            
            assert os.path.exists(state_path)
            assert os.path.isdir(os.path.dirname(state_path))
    
    def test_save_and_load_state(self, backend):
        """Test saving and loading a state."""
        state = SourceState(
            source_key="latest",
            last_run_at="2024-01-01T12:00:00",
            last_run_success=True,
            total_runs=5
        )
        
        backend.save_state(state)
        loaded_state = backend.load_state("latest")
        
        assert loaded_state is not None
        assert loaded_state.source_key == "latest"
        assert loaded_state.last_run_at == "2024-01-01T12:00:00"
        assert loaded_state.last_run_success is True
        assert loaded_state.total_runs == 5
    
    def test_load_nonexistent_state(self, backend):
        """Test loading a state that doesn't exist."""
        state = backend.load_state("nonexistent")
        assert state is None
    
    def test_save_multiple_states(self, backend):
        """Test saving multiple states."""
        state1 = SourceState(source_key="latest", total_runs=1)
        state2 = SourceState(source_key="tag:deals", total_runs=2)
        state3 = SourceState(source_key="category:5", total_runs=3)
        
        backend.save_state(state1)
        backend.save_state(state2)
        backend.save_state(state3)
        
        loaded1 = backend.load_state("latest")
        loaded2 = backend.load_state("tag:deals")
        loaded3 = backend.load_state("category:5")
        
        assert loaded1.total_runs == 1
        assert loaded2.total_runs == 2
        assert loaded3.total_runs == 3
    
    def test_update_existing_state(self, backend):
        """Test updating an existing state."""
        state = SourceState(source_key="latest", total_runs=1)
        backend.save_state(state)
        
        # Update the state
        state.total_runs = 5
        state.last_run_at = "2024-01-02T12:00:00"
        backend.save_state(state)
        
        loaded = backend.load_state("latest")
        assert loaded.total_runs == 5
        assert loaded.last_run_at == "2024-01-02T12:00:00"
    
    def test_load_all_states(self, backend):
        """Test loading all states."""
        state1 = SourceState(source_key="latest", total_runs=1)
        state2 = SourceState(source_key="tag:deals", total_runs=2)
        
        backend.save_state(state1)
        backend.save_state(state2)
        
        all_states = backend.load_all_states()
        
        assert len(all_states) == 2
        assert "latest" in all_states
        assert "tag:deals" in all_states
        assert all_states["latest"].total_runs == 1
        assert all_states["tag:deals"].total_runs == 2
    
    def test_load_all_states_empty(self, backend):
        """Test loading all states when file is empty."""
        all_states = backend.load_all_states()
        assert all_states == {}
    
    def test_corrupted_state_file(self, temp_state_file):
        """Test handling of corrupted state file."""
        # Write invalid JSON
        with open(temp_state_file, 'w') as f:
            f.write("{ invalid json }")
        
        backend = JsonStateBackend(state_file_path=temp_state_file)
        
        # Should handle gracefully
        state = backend.load_state("latest")
        assert state is None
        
        all_states = backend.load_all_states()
        assert all_states == {}
    
    def test_invalid_state_format(self, temp_state_file):
        """Test handling of invalid state format in file."""
        # Write valid JSON but wrong format
        with open(temp_state_file, 'w') as f:
            json.dump(["not", "a", "dict"], f)
        
        backend = JsonStateBackend(state_file_path=temp_state_file)
        
        state = backend.load_state("latest")
        assert state is None


class TestMonitorStateBackendShouldRun:
    """Tests for MonitorStateBackend.should_run() method."""
    
    @pytest.fixture
    def backend(self):
        """Create a backend with temporary file."""
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.json') as f:
            temp_path = f.name
        
        backend = JsonStateBackend(state_file_path=temp_path)
        
        yield backend
        
        # Cleanup
        if os.path.exists(temp_path):
            os.unlink(temp_path)
    
    def test_should_run_first_time(self, backend):
        """Test should_run returns True for first run."""
        source = MonitorSource(
            key="latest",
            type="latest",
            value=None,
            interval_minutes=10
        )
        
        assert backend.should_run(source) is True
    
    def test_should_run_after_interval(self, backend):
        """Test should_run returns True after interval has passed."""
        source = MonitorSource(
            key="latest",
            type="latest",
            value=None,
            interval_minutes=1  # 1 minute interval
        )
        
        # Record a run 2 minutes ago
        past_time = datetime.now() - timedelta(minutes=2)
        state = SourceState(
            source_key="latest",
            last_run_at=past_time.isoformat(),
            total_runs=1
        )
        backend.save_state(state)
        
        assert backend.should_run(source) is True
    
    def test_should_not_run_before_interval(self, backend):
        """Test should_run returns False before interval has passed."""
        source = MonitorSource(
            key="latest",
            type="latest",
            value=None,
            interval_minutes=10  # 10 minute interval
        )
        
        # Record a run 5 minutes ago
        past_time = datetime.now() - timedelta(minutes=5)
        state = SourceState(
            source_key="latest",
            last_run_at=past_time.isoformat(),
            total_runs=1
        )
        backend.save_state(state)
        
        assert backend.should_run(source) is False
    
    def test_should_run_exactly_at_interval(self, backend):
        """Test should_run at exactly the interval boundary."""
        source = MonitorSource(
            key="latest",
            type="latest",
            value=None,
            interval_minutes=5
        )
        
        # Record a run exactly 5 minutes ago
        past_time = datetime.now() - timedelta(minutes=5)
        state = SourceState(
            source_key="latest",
            last_run_at=past_time.isoformat(),
            total_runs=1
        )
        backend.save_state(state)
        
        # Should run (>= interval)
        assert backend.should_run(source) is True
    
    def test_should_run_with_force(self, backend):
        """Test should_run with force=True always returns True."""
        source = MonitorSource(
            key="latest",
            type="latest",
            value=None,
            interval_minutes=10
        )
        
        # Record a run 1 minute ago (should not run normally)
        past_time = datetime.now() - timedelta(minutes=1)
        state = SourceState(
            source_key="latest",
            last_run_at=past_time.isoformat(),
            total_runs=1
        )
        backend.save_state(state)
        
        # Without force
        assert backend.should_run(source, force=False) is False
        
        # With force
        assert backend.should_run(source, force=True) is True
    
    def test_should_run_with_invalid_timestamp(self, backend):
        """Test should_run handles invalid timestamp gracefully."""
        source = MonitorSource(
            key="latest",
            type="latest",
            value=None,
            interval_minutes=10
        )
        
        # Save state with invalid timestamp
        state = SourceState(
            source_key="latest",
            last_run_at="invalid-timestamp",
            total_runs=1
        )
        backend.save_state(state)
        
        # Should treat as first run
        assert backend.should_run(source) is True
    
    def test_should_run_different_sources(self, backend):
        """Test should_run with different sources and intervals."""
        source1 = MonitorSource(key="latest", type="latest", value=None, interval_minutes=5)
        source2 = MonitorSource(key="tag:deals", type="tag", value="deals", interval_minutes=15)
        
        # Record runs at different times
        time1 = datetime.now() - timedelta(minutes=6)
        time2 = datetime.now() - timedelta(minutes=10)
        
        backend.save_state(SourceState(source_key="latest", last_run_at=time1.isoformat()))
        backend.save_state(SourceState(source_key="tag:deals", last_run_at=time2.isoformat()))
        
        # source1: 6 minutes elapsed, 5 minute interval -> should run
        assert backend.should_run(source1) is True
        
        # source2: 10 minutes elapsed, 15 minute interval -> should not run
        assert backend.should_run(source2) is False


class TestMonitorStateBackendRecordRun:
    """Tests for MonitorStateBackend.record_run() method."""
    
    @pytest.fixture
    def backend(self):
        """Create a backend with temporary file."""
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.json') as f:
            temp_path = f.name
        
        backend = JsonStateBackend(state_file_path=temp_path)
        
        yield backend
        
        # Cleanup
        if os.path.exists(temp_path):
            os.unlink(temp_path)
    
    def test_record_first_run(self, backend):
        """Test recording the first run."""
        backend.record_run("latest", success=True)
        
        state = backend.load_state("latest")
        
        assert state is not None
        assert state.source_key == "latest"
        assert state.last_run_at is not None
        assert state.last_run_success is True
        assert state.total_runs == 1
        assert state.last_error is None
    
    def test_record_multiple_runs(self, backend):
        """Test recording multiple runs."""
        backend.record_run("latest", success=True)
        backend.record_run("latest", success=True)
        backend.record_run("latest", success=True)
        
        state = backend.load_state("latest")
        
        assert state.total_runs == 3
        assert state.last_run_success is True
    
    def test_record_failed_run(self, backend):
        """Test recording a failed run."""
        backend.record_run("latest", success=False, error="Network timeout")
        
        state = backend.load_state("latest")
        
        assert state.last_run_success is False
        assert state.last_error == "Network timeout"
        assert state.total_runs == 1
    
    def test_record_run_clears_error_on_success(self, backend):
        """Test that successful run clears previous error."""
        # First, record a failed run
        backend.record_run("latest", success=False, error="Network error")
        
        state = backend.load_state("latest")
        assert state.last_error == "Network error"
        
        # Then record a successful run
        backend.record_run("latest", success=True)
        
        state = backend.load_state("latest")
        assert state.last_error is None
        assert state.last_run_success is True
    
    def test_record_run_updates_timestamp(self, backend):
        """Test that record_run updates the timestamp."""
        backend.record_run("latest", success=True)
        
        state1 = backend.load_state("latest")
        time1 = datetime.fromisoformat(state1.last_run_at)
        
        # Wait a bit
        time.sleep(0.1)
        
        backend.record_run("latest", success=True)
        
        state2 = backend.load_state("latest")
        time2 = datetime.fromisoformat(state2.last_run_at)
        
        # Second timestamp should be later
        assert time2 > time1
    
    def test_record_run_different_sources(self, backend):
        """Test recording runs for different sources."""
        backend.record_run("latest", success=True)
        backend.record_run("tag:deals", success=True)
        backend.record_run("category:5", success=False, error="API error")
        
        state1 = backend.load_state("latest")
        state2 = backend.load_state("tag:deals")
        state3 = backend.load_state("category:5")
        
        assert state1.total_runs == 1
        assert state1.last_run_success is True
        
        assert state2.total_runs == 1
        assert state2.last_run_success is True
        
        assert state3.total_runs == 1
        assert state3.last_run_success is False
        assert state3.last_error == "API error"


class TestCreateStateBackend:
    """Tests for create_state_backend factory function."""
    
    def test_create_json_backend(self):
        """Test creating a JSON backend."""
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.json') as f:
            temp_path = f.name
        
        try:
            backend = create_state_backend("json", state_file_path=temp_path)
            
            assert isinstance(backend, JsonStateBackend)
            assert isinstance(backend, MonitorStateBackend)
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)
    
    def test_create_invalid_backend(self):
        """Test creating an invalid backend type."""
        with pytest.raises(ValueError, match="Unsupported backend type"):
            create_state_backend("invalid_type")
    
    def test_create_backend_with_kwargs(self):
        """Test creating backend with additional kwargs."""
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.json') as f:
            temp_path = f.name
        
        try:
            backend = create_state_backend("json", state_file_path=temp_path)
            
            assert backend.state_file_path == Path(temp_path)
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)


class TestIntegrationScenarios:
    """Integration tests for realistic usage scenarios."""
    
    @pytest.fixture
    def backend(self):
        """Create a backend with temporary file."""
        with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.json') as f:
            temp_path = f.name
        
        backend = JsonStateBackend(state_file_path=temp_path)
        
        yield backend
        
        # Cleanup
        if os.path.exists(temp_path):
            os.unlink(temp_path)
    
    def test_typical_monitoring_cycle(self, backend):
        """Test a typical monitoring cycle."""
        source = MonitorSource(
            key="latest",
            type="latest",
            value=None,
            interval_minutes=5
        )
        
        # First run - should run
        assert backend.should_run(source) is True
        backend.record_run("latest", success=True)
        
        # Immediate second check - should not run
        assert backend.should_run(source) is False
        
        # Simulate time passing (we can't actually wait, so we'll manipulate the state)
        state = backend.load_state("latest")
        past_time = datetime.now() - timedelta(minutes=6)
        state.last_run_at = past_time.isoformat()
        backend.save_state(state)
        
        # Should run again
        assert backend.should_run(source) is True
        backend.record_run("latest", success=True)
        
        # Check total runs
        final_state = backend.load_state("latest")
        assert final_state.total_runs == 2
    
    def test_multi_source_monitoring(self, backend):
        """Test monitoring multiple sources with different intervals."""
        sources = [
            MonitorSource(key="latest", type="latest", value=None, interval_minutes=5),
            MonitorSource(key="tag:deals", type="tag", value="deals", interval_minutes=10),
            MonitorSource(key="category:5", type="category", value="5", interval_minutes=15),
        ]
        
        # First run - all should run
        for source in sources:
            assert backend.should_run(source) is True
            backend.record_run(source.key, success=True)
        
        # Manipulate times to simulate different elapsed times
        now = datetime.now()
        
        # latest: 6 minutes ago (should run, interval=5)
        state1 = backend.load_state("latest")
        state1.last_run_at = (now - timedelta(minutes=6)).isoformat()
        backend.save_state(state1)
        
        # tag:deals: 8 minutes ago (should not run, interval=10)
        state2 = backend.load_state("tag:deals")
        state2.last_run_at = (now - timedelta(minutes=8)).isoformat()
        backend.save_state(state2)
        
        # category:5: 16 minutes ago (should run, interval=15)
        state3 = backend.load_state("category:5")
        state3.last_run_at = (now - timedelta(minutes=16)).isoformat()
        backend.save_state(state3)
        
        # Check which sources should run
        assert backend.should_run(sources[0]) is True   # latest
        assert backend.should_run(sources[1]) is False  # tag:deals
        assert backend.should_run(sources[2]) is True   # category:5
    
    def test_error_recovery_scenario(self, backend):
        """Test error recovery scenario."""
        source = MonitorSource(
            key="latest",
            type="latest",
            value=None,
            interval_minutes=5
        )
        
        # First run fails
        backend.record_run("latest", success=False, error="Network timeout")
        
        state = backend.load_state("latest")
        assert state.last_run_success is False
        assert state.last_error == "Network timeout"
        
        # Simulate time passing
        state.last_run_at = (datetime.now() - timedelta(minutes=6)).isoformat()
        backend.save_state(state)
        
        # Should run again (retry)
        assert backend.should_run(source) is True
        
        # Second run succeeds
        backend.record_run("latest", success=True)
        
        state = backend.load_state("latest")
        assert state.last_run_success is True
        assert state.last_error is None  # Error cleared
        assert state.total_runs == 2
