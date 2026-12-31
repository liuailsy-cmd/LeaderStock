"""Fast-forward dev -> main and deploy the identical Git commit over SSH."""
from pathlib import Path
import subprocess
import sys
import tempfile

from database.paths import ROOT

HOST = "tx-jianmu-01"
BASE = "/home/ubuntu/project"


def run(*args):
    subprocess.run(args,cwd=ROOT,check=True)


def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT,text=True).strip()


def deploy():
    if git("branch","--show-current")!="dev" or git("status","--porcelain"):
        raise SystemExit("请先在 dev 分支提交全部代码修改")
    run("git","fetch","origin")
    for ref in ("main","origin/main","origin/dev"):
        if ref=="origin/dev" and not git("branch","-r","--list",ref):
            continue
        run("git","merge-base","--is-ancestor",ref,"dev")
    revision = git("rev-parse","HEAD")
    run(sys.executable,"-X","utf8","testscript/verify.py","offline")
    if git("status","--porcelain") or git("rev-parse","HEAD")!=revision:
        raise SystemExit("验收时工作区有变化，请核对后重试")
    run("git","switch","main")
    try:
        run("git","merge","--ff-only","dev")
    finally:
        run("git","switch","dev")
    run("git","push","--atomic","origin","dev","main")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/"release.bundle"
        run("git","bundle","create",str(path),"refs/heads/main")
        remote = f"{BASE}/.leaderstock-{revision}.bundle"
        run("scp","-q","-o","BatchMode=yes",str(path),HOST+":"+remote)
        script = (ROOT/"testscript/deploy.sh").read_text(encoding="utf8")
        subprocess.run(["ssh","-T","-o","BatchMode=yes",HOST,"bash","-s","--",revision],
                       input=script.encode(),check=True)


if __name__=="__main__":
    deploy()
