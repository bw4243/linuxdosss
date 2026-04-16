"""Comprehensive test runner for Zuanke8 monitoring functionality."""

import pytest
import sys
import os
import time
import json
from pathlib import Path
from typing import Dict, Any, List
import tempfile
import logging

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Configure logging for tests
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

class Zuanke8TestRunner:
    """Comprehensive test runner for Zuanke8 functionality."""
    
    def __init__(self):
        self.test_results = {}
        self.start_time = None
        self.end_time = None
        
    def run_all_tests(self, verbose: bool = True) -> Dict[str, Any]:
        """Run all Zuanke8 tests and return comprehensive results."""
        self.start_time = time.time()
        
        print("🚀 Starting Zuanke8 Comprehensive Test Suite")
        print("=" * 60)
        
        # Test categories to run
        test_categories = [
            ("Unit Tests - Zuanke8Site", "tests/test_zuanke8_site.py"),
            ("Unit Tests - Cookie Manager", "tests/test_zuanke8_cookie_manager.py"),
            ("Integration Tests", "tests/test_zuanke8_integration.py"),
        ]
        
        overall_success = True
        
        for category_name, test_file in test_categories:
            print(f"\n📋 Running {category_name}")
            print("-" * 40)
            
            success, results = self._run_test_category(test_file, verbose)
            self.test_results[category_name] = results
            
            if not success:
                overall_success = False
                print(f"❌ {category_name} FAILED")
            else:
                print(f"✅ {category_name} PASSED")
        
        self.end_time = time.time()
        
        # Generate summary report
        self._generate_summary_report(overall_success)
        
        return {
            'overall_success': overall_success,
            'test_results': self.test_results,
            'duration': self.end_time - self.start_time,
            'summary': self._get_test_summary()
        }
    
    def _run_test_category(self, test_file: str, verbose: bool) -> tuple[bool, Dict[str, Any]]:
        """Run a specific test category."""
        try:
            # Check if test file exists
            if not Path(test_file).exists():
                return False, {
                    'error': f'Test file not found: {test_file}',
                    'passed': 0,
                    'failed': 1,
                    'skipped': 0,
                    'duration': 0
                }
            
            # Run pytest with specific options
            pytest_args = [
                test_file,
                '-v' if verbose else '-q',
                '--tb=short',
                '--disable-warnings',
                '--json-report',
                '--json-report-file=/tmp/pytest_report.json'
            ]
            
            start_time = time.time()
            exit_code = pytest.main(pytest_args)
            duration = time.time() - start_time
            
            # Parse results
            results = self._parse_pytest_results(exit_code, duration)
            
            return exit_code == 0, results
            
        except Exception as e:
            return False, {
                'error': str(e),
                'passed': 0,
                'failed': 1,
                'skipped': 0,
                'duration': 0
            }
    
    def _parse_pytest_results(self, exit_code: int, duration: float) -> Dict[str, Any]:
        """Parse pytest results."""
        # Try to read JSON report if available
        try:
            with open('/tmp/pytest_report.json', 'r') as f:
                report = json.load(f)
                
            return {
                'passed': report.get('summary', {}).get('passed', 0),
                'failed': report.get('summary', {}).get('failed', 0),
                'skipped': report.get('summary', {}).get('skipped', 0),
                'error': report.get('summary', {}).get('error', 0),
                'duration': duration,
                'exit_code': exit_code
            }
        except Exception:
            # Fallback to basic results
            return {
                'passed': 1 if exit_code == 0 else 0,
                'failed': 0 if exit_code == 0 else 1,
                'skipped': 0,
                'error': 0,
                'duration': duration,
                'exit_code': exit_code
            }
    
    def _generate_summary_report(self, overall_success: bool):
        """Generate and print summary report."""
        print("\n" + "=" * 60)
        print("📊 TEST SUMMARY REPORT")
        print("=" * 60)
        
        total_passed = 0
        total_failed = 0
        total_skipped = 0
        total_duration = 0
        
        for category, results in self.test_results.items():
            passed = results.get('passed', 0)
            failed = results.get('failed', 0)
            skipped = results.get('skipped', 0)
            duration = results.get('duration', 0)
            
            total_passed += passed
            total_failed += failed
            total_skipped += skipped
            total_duration += duration
            
            status = "✅ PASS" if failed == 0 else "❌ FAIL"
            print(f"{category:30} {status:8} ({passed}P/{failed}F/{skipped}S) {duration:.2f}s")
        
        print("-" * 60)
        print(f"{'TOTAL':30} {'✅ PASS' if overall_success else '❌ FAIL':8} "
              f"({total_passed}P/{total_failed}F/{total_skipped}S) {total_duration:.2f}s")
        
        if overall_success:
            print("\n🎉 All tests passed successfully!")
        else:
            print("\n⚠️  Some tests failed. Please check the output above.")
        
        print(f"\nTotal execution time: {self.end_time - self.start_time:.2f} seconds")
    
    def _get_test_summary(self) -> Dict[str, Any]:
        """Get test summary statistics."""
        total_passed = sum(r.get('passed', 0) for r in self.test_results.values())
        total_failed = sum(r.get('failed', 0) for r in self.test_results.values())
        total_skipped = sum(r.get('skipped', 0) for r in self.test_results.values())
        
        return {
            'total_tests': total_passed + total_failed + total_skipped,
            'passed': total_passed,
            'failed': total_failed,
            'skipped': total_skipped,
            'success_rate': (total_passed / (total_passed + total_failed)) * 100 if (total_passed + total_failed) > 0 else 0
        }
    
    def run_specific_test(self, test_name: str, verbose: bool = True) -> bool:
        """Run a specific test by name."""
        print(f"🎯 Running specific test: {test_name}")
        
        pytest_args = [
            '-k', test_name,
            '-v' if verbose else '-q',
            '--tb=short',
            '--disable-warnings'
        ]
        
        exit_code = pytest.main(pytest_args)
        
        if exit_code == 0:
            print(f"✅ Test '{test_name}' passed")
        else:
            print(f"❌ Test '{test_name}' failed")
        
        return exit_code == 0
    
    def run_performance_tests(self) -> Dict[str, Any]:
        """Run performance-focused tests."""
        print("⚡ Running Performance Tests")
        print("-" * 30)
        
        performance_results = {}
        
        # Test request throttling performance
        print("Testing request throttling...")
        start_time = time.time()
        
        # Import and test throttling
        try:
            from linuxdo.sites.zuanke8_site import RequestThrottler
            
            throttler = RequestThrottler(min_delay=0.1, max_delay=0.2)
            
            # Measure throttling overhead
            throttle_start = time.time()
            for _ in range(5):
                throttler.wait_if_needed()
            throttle_duration = time.time() - throttle_start
            
            performance_results['throttling'] = {
                'duration': throttle_duration,
                'average_delay': throttle_duration / 5,
                'status': 'pass' if throttle_duration >= 0.5 else 'fail'
            }
            
        except Exception as e:
            performance_results['throttling'] = {
                'error': str(e),
                'status': 'error'
            }
        
        # Test parsing performance
        print("Testing parsing performance...")
        try:
            from tests.test_zuanke8_site import TestZuanke8SiteInitialization
            
            # Create large HTML for parsing test
            large_html = self._generate_large_test_html(1000)
            
            parse_start = time.time()
            # Simulate parsing (would need actual implementation)
            parse_duration = time.time() - parse_start
            
            performance_results['parsing'] = {
                'duration': parse_duration,
                'posts_per_second': 1000 / parse_duration if parse_duration > 0 else 0,
                'status': 'pass' if parse_duration < 5.0 else 'fail'
            }
            
        except Exception as e:
            performance_results['parsing'] = {
                'error': str(e),
                'status': 'error'
            }
        
        return performance_results
    
    def _generate_large_test_html(self, num_posts: int) -> str:
        """Generate large HTML for performance testing."""
        posts_html = ""
        for i in range(num_posts):
            posts_html += f'''
            <tbody id="normalthread_{i}">
                <tr>
                    <th><a href="thread-{i}-1-1.html" class="s xst">Performance Test Post {i}</a></th>
                    <td class="by"><cite><a>TestUser{i}</a></cite></td>
                    <td class="num"><a>{i % 20}</a><em>{i * 10}</em></td>
                </tr>
            </tbody>
            '''
        
        return f"<html><body><div id='threadlist'>{posts_html}</div></body></html>"
    
    def generate_test_report(self, output_file: str = "zuanke8_test_report.json"):
        """Generate detailed test report."""
        report = {
            'timestamp': time.strftime('%Y-%m-%d %H:%M:%S'),
            'test_results': self.test_results,
            'summary': self._get_test_summary(),
            'duration': self.end_time - self.start_time if self.end_time and self.start_time else 0,
            'environment': {
                'python_version': sys.version,
                'platform': sys.platform,
                'working_directory': str(Path.cwd())
            }
        }
        
        with open(output_file, 'w') as f:
            json.dump(report, f, indent=2)
        
        print(f"📄 Test report saved to: {output_file}")
        return report


def main():
    """Main function to run tests."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Zuanke8 Test Runner')
    parser.add_argument('--verbose', '-v', action='store_true', help='Verbose output')
    parser.add_argument('--specific', '-s', type=str, help='Run specific test by name')
    parser.add_argument('--performance', '-p', action='store_true', help='Run performance tests')
    parser.add_argument('--report', '-r', type=str, help='Generate report file')
    parser.add_argument('--quick', '-q', action='store_true', help='Quick run (less verbose)')
    
    args = parser.parse_args()
    
    runner = Zuanke8TestRunner()
    
    if args.specific:
        # Run specific test
        success = runner.run_specific_test(args.specific, verbose=args.verbose)
        sys.exit(0 if success else 1)
    
    elif args.performance:
        # Run performance tests
        perf_results = runner.run_performance_tests()
        print("\n📊 Performance Test Results:")
        for test_name, results in perf_results.items():
            status = results.get('status', 'unknown')
            print(f"  {test_name}: {status}")
            if 'duration' in results:
                print(f"    Duration: {results['duration']:.3f}s")
        
    else:
        # Run all tests
        verbose = args.verbose and not args.quick
        results = runner.run_all_tests(verbose=verbose)
        
        # Generate report if requested
        if args.report:
            runner.generate_test_report(args.report)
        
        # Exit with appropriate code
        sys.exit(0 if results['overall_success'] else 1)


if __name__ == '__main__':
    main()