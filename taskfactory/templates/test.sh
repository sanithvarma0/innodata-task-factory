#!/bin/bash
# Harbor verifier for a task-factory task (generated - do not edit by hand).
# 1. Restores the upstream test suite at the base commit (drops any edits or new
#    test files the agent made under {{TESTS_DIR}}/).
# 2. Copies in the hidden feature tests.
# 3. Runs the suite once and grades it with /tests/grade.py:
#      any pass_to_pass failure -> 0.0
#      otherwise reward = share of fail_to_pass tests that pass.
set -u
cd {{WORKDIR}}
mkdir -p /logs/verifier

git checkout -q {{BASE_COMMIT}} -- {{TESTS_DIR}} 2>/dev/null || true
git clean -fdq -- {{TESTS_DIR}} 2>/dev/null || true
cp -r /tests/feature/. {{TESTS_DIR}}/

{{TEST_COMMAND}} > /logs/verifier/test_output.log 2>&1
echo "test runner exit code: $?" >> /logs/verifier/test_output.log

python3 /tests/grade.py \
  --report /logs/verifier/report.json \
  --fail-to-pass /tests/fail_to_pass.json \
  --pass-to-pass /tests/pass_to_pass.json \
  --out-dir /logs/verifier
