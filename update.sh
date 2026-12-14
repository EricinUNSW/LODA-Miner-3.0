#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
[[ -z $(git status --porcelain) ]] || { echo '先保存本地源码修改'; exit 1; }
rev=${1:?指定要验收的完整提交 SHA}
[[ "$rev" =~ ^[0-9a-f]{40}$ ]]
target="$PWD-${rev:0:12}"
[[ ! -e "$target" ]]
git clone https://github.com/EricinUNSW/LODA-Miner-3.0.git "$target"
git -C "$target" checkout --detach "$rev"
"$target/deploy.sh" "$PWD"
echo "$target"
