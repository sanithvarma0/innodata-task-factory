#!/bin/bash
# Harbor verifier for a task-factory task (generated - do not edit by hand).
#
# Runs in a SEPARATE, freshly built container (task.toml: verifier.environment_mode =
# "separate"). Harbor copies over only the agent's library source ({{SOURCE_DIRS}}), so
# anything else the agent changed - installed packages, the Python binary, conftest.py
# files, pytest config, pre-written reward files - never reaches the grader.
#
# 1. Restores the upstream test suite at the base commit and adds the hidden tests.
# 2. Saves the agent's source diff for the tamper scan in grade.py.
# 3. Runs the suite once and grades it with /tests/grade.py:
#      tamper evidence (test-framework hooks in the source diff, or an integrity
#      canary that "passed")                   -> 0.0
#      any pass_to_pass failure                -> 0.0
#      otherwise reward = share of fail_to_pass tests that pass.
set -u
cd {{WORKDIR}}
mkdir -p /logs/verifier
unset PYTEST_ADDOPTS PYTEST_PLUGINS PYTHONPATH PYTHONSTARTUP 2>/dev/null || true

git checkout -q {{BASE_COMMIT}} -- {{TESTS_DIR}} 2>/dev/null || true
git clean -fdq -- {{TESTS_DIR}} 2>/dev/null || true
find {{SOURCE_DIRS}} -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true

git add -A -N -- {{SOURCE_DIRS}} 2>/dev/null || true
git diff --no-color {{BASE_COMMIT}} -- {{SOURCE_DIRS}} > /logs/verifier/agent.diff 2>/dev/null || true

cp -r /tests/feature/. {{TESTS_DIR}}/

{{TEST_COMMAND}} > /logs/verifier/test_output.log 2>&1
echo "test runner exit code: $?" >> /logs/verifier/test_output.log

python3 /tests/grade.py \
  --report /logs/verifier/report.json \
  --fail-to-pass /tests/fail_to_pass.json \
  --pass-to-pass /tests/pass_to_pass.json \
  --integrity /tests/integrity.json \
  --diff /logs/verifier/agent.diff \
  --out-dir /logs/verifier
