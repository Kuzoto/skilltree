#!/usr/bin/env python3
import argparse
import json
import subprocess
import sys
import tempfile
import os
from typing import Any


def parse_test_cases(ground_truth_path: str) -> list[dict[str, Any]]:
    with open(ground_truth_path, 'r') as f:
        data = json.load(f)
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and 'test_cases' in data:
        return data['test_cases']
    if isinstance(data, dict):
        return [data]
    return []


def run_code(code: str, input_data: Any, language: str = 'python') -> tuple[str, str, int]:
    with tempfile.NamedTemporaryFile(mode='w', suffix=get_suffix(language), delete=False) as f:
        f.write(code)
        f.flush()
        temp_path = f.name
    
    try:
        if language == 'python':
            result = subprocess.run(
                ['python3', temp_path],
                input=str(input_data) if not isinstance(input_data, str) else input_data,
                capture_output=True,
                text=True,
                timeout=30
            )
        elif language == 'javascript':
            result = subprocess.run(
                ['node', temp_path],
                capture_output=True,
                text=True,
                timeout=30
            )
        elif language == 'bash':
            with tempfile.NamedTemporaryFile(mode='w', suffix='.sh', delete=False) as sh_f:
                sh_f.write(code)
                sh_f.flush()
                sh_path = sh_f.name
            result = subprocess.run(
                ['bash', sh_path],
                capture_output=True,
                text=True,
                timeout=30
            )
            os.unlink(sh_path)
        else:
            return '', 'Unsupported language: {}'.format(language), 1
        
        stdout = result.stdout.strip() if result.stdout else ''
        stderr = result.stderr.strip() if result.stderr else ''
        return stdout, stderr, result.returncode
    finally:
        os.unlink(temp_path)


def get_suffix(language: str) -> str:
    suffixes = {'python': '.py', 'javascript': '.js', 'bash': '.sh'}
    return suffixes.get(language, '.txt')


def normalize_output(output: str) -> str:
    return output.strip()


def compare_outputs(actual: str, expected: str) -> bool:
    return normalize_output(actual) == normalize_output(expected)


def verify_code(
    code: str,
    ground_truth_path: str,
    language: str = 'python',
    verbose: bool = False
) -> dict[str, Any]:
    test_cases = parse_test_cases(ground_truth_path)
    results = {
        'total': len(test_cases),
        'passed': 0,
        'failed': 0,
        'details': []
    }
    
    for i, tc in enumerate(test_cases):
        input_data = tc.get('input', tc.get('args', []))
        expected = tc.get('expected', tc.get('output'))
        
        if isinstance(input_data, list):
            input_str = '\n'.join(str(x) for x in input_data)
        elif isinstance(input_data, dict):
            input_str = json.dumps(input_data)
        else:
            input_str = str(input_data)
        
        actual, stderr, returncode = run_code(code, input_str, language)
        
        if returncode != 0:
            results['details'].append({
                'test': i + 1,
                'status': 'error',
                'input': input_data,
                'expected': expected,
                'actual': None,
                'stderr': stderr
            })
            results['failed'] += 1
            continue
        
        if expected is None:
            results['details'].append({
                'test': i + 1,
                'status': 'error',
                'input': input_data,
                'expected': None,
                'actual': actual,
                'stderr': 'Missing expected output in test case'
            })
            results['failed'] += 1
            continue
        
        if compare_outputs(actual, str(expected)):
            results['passed'] += 1
            results['details'].append({
                'test': i + 1,
                'status': 'passed',
                'input': input_data,
                'expected': expected,
                'actual': actual
            })
        else:
            results['failed'] += 1
            results['details'].append({
                'test': i + 1,
                'status': 'failed',
                'input': input_data,
                'expected': expected,
                'actual': actual,
                'discrepancy': 'Expected {!r}, got {!r}'.format(expected, actual)
            })
        
        if verbose:
            last_detail = results['details'][-1]
            print('Test {}: {}'.format(i + 1, last_detail['status']))
            print('  Input: {}'.format(input_data))
            print('  Expected: {}'.format(expected))
            print('  Actual: {}'.format(actual))
            if stderr:
                print('  Stderr: {}'.format(stderr))
    
    return results


def main():
    parser = argparse.ArgumentParser(description='Verify code against test cases')
    parser.add_argument('code', help='Path to code file or code string')
    parser.add_argument('ground_truth', help='Path to ground truth test cases JSON')
    parser.add_argument('--code-file', action='store_true', help='First arg is a file path')
    parser.add_argument('--language', default='python', choices=['python', 'javascript', 'bash'])
    parser.add_argument('--verbose', '-v', action='store_true')
    parser.add_argument('--output', '-o', help='Output results to JSON file')
    
    args = parser.parse_args()
    
    if args.code_file:
        with open(args.code, 'r') as f:
            code = f.read()
    else:
        code = args.code
    
    results = verify_code(code, args.ground_truth, args.language, args.verbose)
    
    print('\nResults: {}/{} passed'.format(results['passed'], results['total']))
    
    if results['failed'] > 0:
        print('\nFailed tests:')
        for detail in results['details']:
            if detail['status'] != 'passed':
                disc = detail.get('discrepancy', detail.get('stderr', 'Unknown error'))
                print('  Test {}: {}'.format(detail['test'], disc))
    
    if args.output:
        with open(args.output, 'w') as f:
            json.dump(results, f, indent=2)
    
    sys.exit(0 if results['failed'] == 0 else 1)


if __name__ == '__main__':
    main()
