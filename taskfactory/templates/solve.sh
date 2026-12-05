#!/bin/bash
# Reference solution: apply the oracle patch to the repository at the base commit.
# CRs are stripped defensively in case the package was checked out with CRLF endings.
set -euo pipefail
cd {{WORKDIR}}
tr -d '\r' < /solution/solution.patch > /tmp/solution.patch
git apply --whitespace=nowarn /tmp/solution.patch
