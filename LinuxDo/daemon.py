#!/usr/bin/env python3
"""
Simple daemon to run LinuxDo monitor at regular intervals.
"""
import time
import subprocess
import sys
import os
from datetime import datetime
from pathlib import Path

# Configuration
INTERVAL_MINUTES = 5  # Run every 5 minutes
LOG_FILE = "logs/daemon.log"

def log_message(message):
    """Log message with timestamp."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    log_entry = f"[{timestamp}] {message}\n"
    
    # Ensure logs directory exists
    os.makedirs("logs", exist_ok=True)
    
    # Write to log file
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(log_entry)
    
    # Also print to console
    print(log_entry.strip())

def run_monitor():
    """Run the monitor once."""
    try:
        log_message("Starting monitor run...")
        
        # Run the monitor command
        result = subprocess.run([
            sys.executable, "-m", "linuxdo.cli", "run"
        ], capture_output=True, text=True, timeout=300)  # 5 minute timeout
        
        if result.returncode == 0:
            log_message("Monitor run completed successfully")
            if result.stdout:
                log_message(f"Output: {result.stdout.strip()}")
        else:
            log_message(f"Monitor run failed with code {result.returncode}")
            if result.stderr:
                log_message(f"Error: {result.stderr.strip()}")
                
    except subprocess.TimeoutExpired:
        log_message("Monitor run timed out after 5 minutes")
    except Exception as e:
        log_message(f"Unexpected error: {e}")

def main():
    """Main daemon loop."""
    log_message("LinuxDo Monitor Daemon started")
    log_message(f"Running every {INTERVAL_MINUTES} minutes")
    
    try:
        while True:
            run_monitor()
            
            # Wait for next interval
            sleep_seconds = INTERVAL_MINUTES * 60
            log_message(f"Sleeping for {INTERVAL_MINUTES} minutes...")
            time.sleep(sleep_seconds)
            
    except KeyboardInterrupt:
        log_message("Daemon stopped by user")
    except Exception as e:
        log_message(f"Daemon crashed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()