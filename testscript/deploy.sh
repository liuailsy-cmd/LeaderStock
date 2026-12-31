#!/usr/bin/env bash
# Run from publish.py over SSH. Build and test in a new directory before stopping production.
set -euo pipefail
umask 077
base=/home/ubuntu/project
rev="${1:?commit required}"
[[ "$rev" =~ ^[0-9a-f]{40}$ ]]
cd "$base"
exec 9>"$base/.leaderstock-deploy.lock"
flock -n 9 || { echo "Another deployment is active"; exit 1; }
bundle="$base/.leaderstock-$rev.bundle"
mkdir -p LeaderStock-releases
release=$(mktemp -d "$base/LeaderStock-releases/${rev:0:12}-XXXXXXXX")
git clone --quiet --branch main "$bundle" "$release"
cd "$release"
[[ "$(git rev-parse HEAD)" == "$rev" ]]
git remote set-url origin https://github.com/liuailsy-cmd/LeaderStock.git
git branch --set-upstream-to=origin/main main
if [[ -d "$base/LeaderStock/.git" ]]; then
    old=$(git -C "$base/LeaderStock" rev-parse HEAD)
    git merge-base --is-ancestor "$old" HEAD
    [[ -z "$(git -C "$base/LeaderStock" status --porcelain --untracked-files=no)" ]]
fi
export PIP_INDEX_URL=https://mirrors.cloud.tencent.com/pypi/simple
export NPM_CONFIG_REGISTRY=https://mirrors.cloud.tencent.com/npm/
mkdir .runtime
if cmp -s testscript/linux_node.py "$base/LeaderStock/testscript/linux_node.py" && [[ -x "$base/LeaderStock/.runtime/bin/node" ]]; then
    cp -a "$base/LeaderStock/.runtime/"{bin,node,pnpm} .runtime/
fi
echo "Building $release"
bash testscript/build-linux.sh >.runtime/build.log 2>&1 || { tail -45 .runtime/build.log; exit 1; }
grep -E 'Ran [0-9]+ tests|^OK' .runtime/build.log
sudo -n systemd-analyze verify testscript/leaderstock{,-backup}.service testscript/leaderstock-backup.timer
for unit in leaderstock.service leaderstock-backup.service leaderstock-backup.timer; do
    sudo -n install -m 644 "testscript/$unit" "/etc/systemd/system/$unit"
done
sudo -n systemctl daemon-reload
bash testscript/switch-release.sh "$release"
sudo -n systemctl enable --now leaderstock-backup.timer
systemctl is-active leaderstock leaderstock-backup.timer
