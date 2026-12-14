#!/usr/bin/env bash
# Stage before stopping the prior service. Run in a fresh checkout only.
set -euo pipefail
cd -- "$(dirname -- "$0")"
old=$(realpath -- "${1:?usage: ./deploy.sh /path/to/previous-release}")
[[ "$old" != "$PWD" && -x "$old/stop.sh" && -x "$old/start.sh" && -f "$old/config.json" && ! -e run && ! -e config.json ]] || { echo "需要旧版路径和全新的目标目录"; exit 1; }
state=$(cd "$old" && python3 engine.py state)
snapshot=$(cd "$old" && python3 -c 'import json,pathlib;print(pathlib.Path(json.load(open("config.json"))["snapshot"]).resolve())')
[[ -f "$state/search.sqlite3" && -f "$snapshot/index.sqlite3" ]] || exit 1
./install.sh
if [[ -f "$old/.cuda/nvidia/cuda_nvrtc/lib/libnvrtc.so.12" ]]; then cp -aL "$old/.cuda" .cuda; fi
./test.sh --index "$snapshot"
python3 migrate.py --rehearse-db "$state/search.sqlite3"
resume=0
if ! flock -n "$state/worker.lock" true; then resume=1; fi
recover(){
  code=$?
  trap - EXIT
  if ((code)); then
    if [[ -e run/worker.lock ]]; then ./stop.sh || exit "$code"; fi
    if [[ -f backups/legacy/move.json ]]; then python3 relocate.py restore || exit 1; fi
    if ((resume)); then "$old/start.sh"; fi
  fi
  exit "$code"
}
trap recover EXIT
"$old/stop.sh"
python3 migrate.py "$old"
python3 collection.py
if [[ ${2:-} == --consolidate ]]; then python3 relocate.py "$old"; fi
printf '%s\n' "$old" > .previous
./start.sh
python3 - <<'PY'
import sqlite3, time
db=sqlite3.connect('file:run/search.sqlite3?mode=ro',uri=True)
def cursor():return int(db.execute("SELECT value FROM meta WHERE key='cursor'").fetchone()[0])
n=cursor()
for _ in range(180):
    time.sleep(1)
    if cursor()>n:
        print("3.2 checkpoints",n,cursor())
        break
else: raise SystemExit('checkpoint stalled')
PY
./status.sh
if [[ -f "${XDG_DATA_HOME:-$HOME/.local/share}/applications/loda-miner-3.desktop" ]]; then ./install-desktop.sh || echo "请手动更新桌面入口"; fi
trap - EXIT
if [[ -f backups/legacy/move.json ]]; then
  icon="${XDG_DATA_HOME:-$HOME/.local/share}/applications/loda-miner-2.desktop"
  if [[ -f "$icon" ]] && grep -Fq "${PWD%/*}/LODA-Miner-2.0" "$icon"; then mv "$icon" backups/legacy/; fi
fi
