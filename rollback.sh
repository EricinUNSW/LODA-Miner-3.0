#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
if [[ -f backups/last || -f backups/incomplete ]]; then exec python3 releases.py rollback; fi
old=$(cat .previous)
./stop.sh
if [[ -f backups/legacy/move.json ]]; then python3 relocate.py restore; fi
[[ -x "$old/start.sh" && "$old" != "$PWD" ]]
echo '恢复旧版断点，3.0 新进展仍留在本目录。'
"$old/start.sh"
if [[ -f "${XDG_DATA_HOME:-$HOME/.local/share}/applications/loda-miner-3.desktop" ]]; then "$old/install-desktop.sh"; fi
