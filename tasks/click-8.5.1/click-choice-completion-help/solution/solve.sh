#!/bin/bash
# Reference solution: apply the oracle patch to the repository at the base commit.
set -euo pipefail
cd /app
git apply --whitespace=nowarn /solution/solution.patch
