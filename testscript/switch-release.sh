#!/usr/bin/env bash
# Called under the deployment lock, after building and testing.
set -euo pipefail
umask 077
base=/home/ubuntu/project
app="$base/LeaderStock"
data="$base/LeaderStock-data"
conf="$base/LeaderStock-config"
target=$(realpath -e "$1")
old=$(realpath -e "$app")
[[ "$target" == "$base"/LeaderStock-releases/* && "$old" != "$target" ]]
[[ -x "$target/.venv/bin/python" && -x "$target/.runtime/bin/node" ]]
cd "$app"
.venv/bin/python -c 'from testscript.restart_server import busy; raise SystemExit("研究或采集中，请稍后发布" if busy() else 0)'
sudo -n true
first=0
if [[ ! -L "$app" ]]; then
    [[ ! -e "$data" && -f database/data/market.sqlite && -s database/.env ]]
    first=1
    mkdir -p "$conf"
    if [[ ! -e "$conf/.env" ]]; then
        install -m 600 database/.env "$conf/.env"
        printf '\nLEADER_ENV=production\nLEADER_DATA_DIR=%s\nLEADER_SCHEDULER=true\nLEADER_DAILY=true\nLEADER_PORT=8774\n' "$data" >> "$conf/.env"
    fi
    old="$base/LeaderStock-releases/legacy-$(date +%s)"
fi
[[ -s "$conf/.env" ]]
if [[ ! -L "$target/database/.env" ]]; then
    ln -sfn "$conf/.env" "$target/database/.env"
fi
if [[ -f "$target/testscript/backup.py" ]]; then
    (cd "$target"; .venv/bin/python -c 'from database.paths import DATA,ENV; from tools.agent.providers.settings import settings; assert ENV=="production" and str(DATA)=="/home/ubuntu/project/LeaderStock-data"; settings()')
fi
link_release(){
    ln -s "$1" "$app.next-$$"
    mv -Tf "$app.next-$$" "$app"
}
health(){
    for i in {1..30}; do
        if curl --max-time 2 -fsS http://127.0.0.1:8774/login 2>/dev/null | grep -q LeaderStock &&
           [[ $(curl --max-time 2 -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8774/api/v3/me) == 401 ]] &&
           systemctl is-active --quiet leaderstock; then return 0; fi
        sleep 1
    done
    return 1
}
recover(){
    trap - EXIT
    set +e
    echo "Deployment failed; restoring previous application"
    sudo -n systemctl stop leaderstock
    if [[ -d "$old" ]]; then link_release "$old"; fi
    if [[ "$first" == 1 && -d "$data" && ! -e "$app/database/data" ]]; then
        ln -s "$data" "$app/database/data"
    fi
    sudo -n systemctl start leaderstock
    health && echo "Previous service healthy"
    exit 1
}
sudo -n systemctl stop leaderstock
trap recover EXIT
if [[ "$first" == 1 ]]; then
    mv -T database/data "$data"
    ln -s "$data" database/data
    mv -T "$app" "$old"
fi
if [[ -f "$target/testscript/backup.py" ]]; then
    (cd "$target"; .venv/bin/python -m testscript.backup)
else
    (cd "$old"; .venv/bin/python -m testscript.backup)
fi
link_release "$target"
sudo -n systemctl start leaderstock
health
ln -sfn "$old" "$base/LeaderStock-previous"
trap - EXIT
echo "Active release: $target"
