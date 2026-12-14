#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
old=$(cat .previous)
[[ -x "$old/start.sh" && "$old" != "$PWD" ]]
./stop.sh
echo '恢复旧版断点，3.0 新进展仍留在本目录。'
"$old/start.sh"
