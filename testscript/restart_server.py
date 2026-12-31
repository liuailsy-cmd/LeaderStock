"""Windows launcher for restart.cmd. Only manage the local project on port 8774."""
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from urllib.request import build_opener, ProxyHandler

from database.paths import ROOT, USERS, MARKET_DB, DATA, PORT
from tools.agent.runtime import runtime
from tools.server.main import build_app  # Verify server imports before stopping the current service.

PYTHON = ROOT / ".venv/Scripts/python.exe"
URL = f"http://127.0.0.1:{PORT}"
LOGS = DATA / "logs"


def powershell(code):
    result = subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",
        "$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.Encoding]::UTF8; "+code],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=25)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "无法读取进程信息")
    return result.stdout.strip()


def listener():
    raw = powershell(r"""
        $owners = @(Get-NetTCPConnection -State Listen | Where-Object {
            $_.LocalPort -eq 8774 -and $_.LocalAddress -in @('127.0.0.1','0.0.0.0','::')
        } | Select-Object -ExpandProperty OwningProcess -Unique)
        if ($owners.Count -gt 1) { throw 'Multiple listeners on port 8774' }
        if ($owners.Count) {
            $p = Get-CimInstance Win32_Process -Filter "ProcessId=$($owners[0])"
            if (!$p) { throw 'Cannot identify listener' }
            $parent = Get-CimInstance Win32_Process -Filter "ProcessId=$($p.ParentProcessId)"
            @{pid=$p.ProcessId; parent=$p.ParentProcessId; cmd=$p.CommandLine;
              launcher=$parent.CommandLine; created=$p.CreationDate.Ticks} | ConvertTo-Json -Compress
        }
    """.replace("8774", str(PORT)))
    return json.loads(raw) if raw else None


def belongs_to_project(info):
    args = r"\s+(?:-X\s*utf8\s+)?-m\s+tools\.server\.main(?:\s+--port(?:=|\s+)8774)?\s*".replace("8774", str(PORT))
    direct = r'"?' + re.escape(str(PYTHON)) + r'"?' + args
    command = info["cmd"] or ""
    return bool(re.fullmatch(direct,command,re.I) or (
        re.fullmatch(r'(?:"[^"]*\\python\.exe"|[^\s"]*\\python\.exe|python\.exe)' + args,command,re.I)
        and re.fullmatch(direct,info["launcher"] or "",re.I)))


def busy():
    for path in USERS.glob("*.sqlite"):
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as c:
            if c.execute("SELECT 1 FROM research_workspaces WHERE state='running' AND updated>=unixepoch()-?",
                         (runtime.daily_stale_seconds,)).fetchone():
                return True
    if MARKET_DB.exists():
        with closing(sqlite3.connect(MARKET_DB.as_uri()+"?mode=ro",uri=True)) as c:
            if c.execute("SELECT 1 FROM daily_collection WHERE state='running'").fetchone():
                return True
    return False


def main():
    print("正在检查 LeaderStock 配置和端口…",flush=True)
    LOGS.mkdir(parents=True,exist_ok=True)
    info = listener()
    if info:
        if not belongs_to_project(info):
            raise RuntimeError(f"{PORT} 端口由其他服务或无法核实的进程占用（PID {info['pid']}），已保留该进程。")
        if busy() and input("检测到运行中的研究或采集，重启可能中断任务。输入 Y 继续，回车取消：").strip().lower()!="y":
            print("已取消，原服务保持运行。")
            return
    # Check log access before stopping. Inherit files, not the launcher's console.
    with (LOGS/"server.log").open("ab") as log, open(os.devnull,"rb") as stdin:
        if info:
            print(f"正在停止旧服务（PID {info['pid']}）…",flush=True)
            powershell(f"""
                $p = Get-CimInstance Win32_Process -Filter "ProcessId={int(info['pid'])}"
                if ($p.CreationDate.Ticks -ne {int(info['created'])}) {{ throw 'Process changed' }}
                $proc = Get-Process -Id $p.ProcessId
                Stop-Process -InputObject $proc
                if (!$proc.WaitForExit(10000)) {{ throw 'Stop timeout' }}
            """)
        proc = subprocess.Popen([str(PYTHON),"-X","utf8","-m","tools.server.main"],cwd=ROOT,
            stdin=stdin,stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW)
    opener = build_opener(ProxyHandler({}))
    deadline = time.monotonic()+30
    while proc.poll() is None and time.monotonic()<deadline:
        try:
            with opener.open(URL+"/login",timeout=1) as response:
                if response.status==200 and b"LeaderStock" in response.read():
                    live = listener()
                    if live and proc.pid in (live["pid"],live["parent"]) and belongs_to_project(live):
                        print(f"LeaderStock 已启动（PID {live['pid']}）  {URL}")
                        return
        except OSError:
            pass
        time.sleep(.4)
    raise RuntimeError(f"服务未通过启动检查，请查看 {LOGS/'server.log'}")


if __name__=="__main__":
    try:
        main()
    except Exception as error:
        print(f"启动失败：{error}",file=sys.stderr)
        sys.exit(1)
