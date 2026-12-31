#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")/.."
export PATH="$PWD/.runtime/bin:$PWD/.venv/bin:$PATH" TZ=Asia/Shanghai
exec .venv/bin/python -X utf8 -u -m testscript.rerun_daily "$@"
