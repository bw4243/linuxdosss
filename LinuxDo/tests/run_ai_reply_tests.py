#!/usr/bin/env python3
"""
Comprehensive test runner for AI reply functionality.

This script runs all AI reply tests and provides a summary of results.
"""

import sys
import os
import subprocess
import time
from pathlib import Path

# Add the project root to Python path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

def run_test_file(test_file):
    """Run a single test file and return results."""
    print(f"\n{'='*60}")
    print(f"Running {test_file}")
    print('='*60)
    
    try:
        # Run pytest on the specific file
        result = subprocess.run([
            sys.executable, '-m', 'pytest', 
            str(test_file), 
            '-v',  # Verbose output
            '--tb=short',  # Short traceback format
            '--no-header',  # No header
            '--disable-warnings'  # Disable warnings for cleaner output
        ], capture_output=True, text=True, cwd=project_root)
        
        print(result.stdout)
        if result.stderr:
            print("STDERR:", result.stderr)
        
        return result.returncode == 0, result.stdout, result.stderr
    
    except Exception as e:
        print(f"Error running {test_file}: {e}")
        return False, "", str(e)

def extract_test_summary(stdout):
    """Extract test summary from pytest output."""
    lines = stdout.split('\n')
    summary_line = None
    
    for line in lines:
        if 'passed' in line or 'failed' in line or 'error' in line:
            if any(word in line for word in ['passed', 'failed', 'errors', 'warnings']):
                summary_line = line.strip()
    
    return summary_line or "No summary found"

def main():
    """Run all AI reply tests."""
    print("🧪 AI Reply Functionality - Comprehensive Test Suite")
    print("=" * 60)
    
    # List of test files to run
    test_files = [
        'tests/test_lottery_detector.py',
        'tests/test_topic_content_fetcher.py', 
        'tests/test_ai_reply_generator.py',
        'tests/test_reply_publisher.py',
        'tests/test_ai_reply_manager.py',
        'tests/test_ai_reply_errors.py',
        'tests/test_ai_reply_edge_cases.py',
        'tests/test_ai_reply_integration.py',
    ]
    
    results = {}
    total_start_time = time.time()
    
    for test_file in test_files:
        test_path = project_root / test_file
        
        if not test_path.exists():
            print(f"⚠️  Test file not found: {test_file}")
            results[test_file] = (False, "File not found", "")
            continue
        
        start_time = time.time()
        success, stdout, stderr = run_test_file(test_path)
        end_time = time.time()
        
        results[test_file] = (success, extract_test_summary(stdout), stderr)
        
        status = "✅ PASSED" if success else "❌ FAILED"
        duration = end_time - start_time
        print(f"\n{status} - {test_file} ({duration:.2f}s)")
    
    total_end_time = time.time()
    total_duration = total_end_time - total_start_time
    
    # Print final summary
    print("\n" + "="*60)
    print("📊 TEST SUMMARY")
    print("="*60)
    
    passed_count = 0
    failed_count = 0
    
    for test_file, (success, summary, stderr) in results.items():
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"{status} {test_file}")
        if summary:
            print(f"     {summary}")
        if stderr and not success:
            print(f"     Error: {stderr[:100]}...")
        
        if success:
            passed_count += 1
        else:
            failed_count += 1
    
    print(f"\n📈 Overall Results:")
    print(f"   ✅ Passed: {passed_count}")
    print(f"   ❌ Failed: {failed_count}")
    print(f"   ⏱️  Total time: {total_duration:.2f}s")
    
    if failed_count == 0:
        print("\n🎉 All tests passed! AI reply functionality is working correctly.")
        return 0
    else:
        print(f"\n⚠️  {failed_count} test file(s) failed. Please check the output above.")
        return 1

if __name__ == "__main__":
    sys.exit(main())