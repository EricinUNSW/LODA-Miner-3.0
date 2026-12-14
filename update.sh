#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
[[ -z $(git status --porcelain) ]] || { echo '先保存本地源码修改'; exit 1; }
repo=https://github.com/EricinUNSW/LODA-Miner-3.0.git
rev=${1:-$(git ls-remote "$repo" refs/heads/main | cut -f1)}
[[ "$rev" != "$(git rev-parse HEAD)" ]] || { echo "已是最新版本"; exit 0; }
[[ "$rev" =~ ^[0-9a-f]{40}$ ]]
target="$PWD-${rev:0:12}"
[[ ! -e "$target" ]]
git clone https://github.com/EricinUNSW/LODA-Miner-3.0.git "$target"
git -C "$target" checkout --detach "$rev"
"$target/deploy.sh" "$PWD"
echo "$target"
