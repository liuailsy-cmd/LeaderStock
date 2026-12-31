#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
mkdir -p .runtime
export PATH="$PWD/.runtime/bin:$PWD/.venv/bin:$PATH"
if [[ ! -x .venv/bin/python ]]; then python3 -m venv .venv; fi
.venv/bin/python -m pip install --timeout 45 -r testscript/requirements.txt
if [[ ! -x .runtime/bin/pnpm || ! -x .runtime/bin/node ]]; then
  .venv/bin/python testscript/linux_node.py
fi
node -v
pnpm -v
CI=true pnpm --dir testscript install --frozen-lockfile --ignore-scripts --node-linker=hoisted --modules-dir=../pi-main/node_modules
target=pi-main/packages/ai/src/providers/data
mkdir -p "$target"
cp -a pi-main/node_modules/@earendil-works/pi-ai/dist/providers/data/. "$target/"
node pi-main/packages/ai/scripts/check-model-data.ts
if [[ ! -f database/.env ]]; then install -m 600 database/.env.example database/.env; fi
.venv/bin/python -m tools.agent.runtime
.venv/bin/python -X utf8 testscript/verify.py offline
