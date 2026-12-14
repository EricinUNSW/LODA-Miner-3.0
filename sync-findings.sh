#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
exec nice -n 10 python3 sync_findings.py "$@"
