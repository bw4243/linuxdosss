#!/bin/bash

# Setup cron job for LinuxDo Monitor
# Usage: ./setup_cron.sh

set -e

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_PATH="$PROJECT_DIR/run_monitor.sh"

echo "Setting up LinuxDo Monitor cron job..."
echo "Project directory: $PROJECT_DIR"

# Make sure run script is executable
chmod +x "$SCRIPT_PATH"

# Test the script first
echo "Testing monitor script..."
if ! "$SCRIPT_PATH"; then
    echo "❌ Script test failed. Please check your configuration."
    exit 1
fi

echo "✅ Script test passed."

# Add to crontab
CRON_JOB="*/5 * * * * $SCRIPT_PATH"

# Check if cron job already exists
if crontab -l 2>/dev/null | grep -q "$SCRIPT_PATH"; then
    echo "⚠️  Cron job already exists. Current crontab:"
    crontab -l | grep "$SCRIPT_PATH"
else
    # Add new cron job
    (crontab -l 2>/dev/null; echo "$CRON_JOB") | crontab -
    echo "✅ Cron job added successfully!"
    echo "Schedule: Every 5 minutes"
    echo "Command: $SCRIPT_PATH"
fi

echo ""
echo "Current crontab:"
crontab -l

echo ""
echo "📋 Next steps:"
echo "1. Monitor logs: tail -f $PROJECT_DIR/logs/monitor.log"
echo "2. Check cron logs: tail -f $PROJECT_DIR/logs/cron.log"
echo "3. View system cron logs: sudo tail -f /var/log/syslog | grep CRON"
echo "4. Remove cron job: crontab -e (then delete the line)"

echo ""
echo "🎉 Setup complete! Monitor will run every 5 minutes."