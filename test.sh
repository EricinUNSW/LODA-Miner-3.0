#!/usr/bin/env bash
export PYTHONUTF8=1
set -euo pipefail
cd -- "$(dirname -- "$0")"
[[ -x bin/worker ]] || { printf '请先运行 ./install.sh\n' >&2; exit 1; }
python3 regression3.py
python3 regression32.py
exec nice -n 10 python3 tests.py "$@"
