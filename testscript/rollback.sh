#!/usr/bin/env bash
set -euo pipefail
base=/home/ubuntu/project
exec 9>"$base/.leaderstock-deploy.lock"
flock -n 9
target=$(readlink -e "$base/LeaderStock-previous")
bash "$base/LeaderStock/testscript/switch-release.sh" "$target"
