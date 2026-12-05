#!/bin/bash
# Harbor verifier for a task-factory task (generated - do not edit by hand).
# 1. Restores the upstream test suite at the base commit (drops any edits or new
#    test files the agent made under tests/).
# 2. Copies in the hidden feature tests.
# 3. Runs the suite once and grades it with /tests/grade.py:
#      any pass_to_pass failure -> 0.0
#      otherwise reward = share of fail_to_pass tests that pass.
set -u
cd /app
mkdir -p /logs/verifier

git checkout -q cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 -- tests 2>/dev/null || true
git clean -fdq -- tests 2>/dev/null || true
cp -r /tests/feature/. tests/

python -m pytest -p no:cacheprovider -q --continue-on-collection-errors -o addopts="-m 'not stress'" --json-report --json-report-file=/logs/verifier/report.json --json-report-omit=log tests > /logs/verifier/test_output.log 2>&1
echo "test runner exit code: $?" >> /logs/verifier/test_output.log

python3 /tests/grade.py \
  --report /logs/verifier/report.json \
  --fail-to-pass /tests/fail_to_pass.json \
  --pass-to-pass /tests/pass_to_pass.json \
  --out-dir /logs/verifier
