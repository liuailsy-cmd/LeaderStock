"""Run the offline CI suite, local historical integration or explicit live smoke."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite",choices=["offline","history","live"],default="offline",nargs="?")
    suite = parser.parse_args().suite
    env = {**os.environ,"LEADER_PYTHON":sys.executable,"PYTHONUTF8":"1"}
    for name in ("LEADER_HISTORY","LEADER_MARKET_DB","LEADER_USER_DB","LEADER_SEARCH"):
        env.pop(name,None)

    def run(*args,cwd=ROOT):
        print(">",*args,flush=True)
        subprocess.run(args,cwd=cwd,env=env,check=True)

    if suite=="history":
        env["LEADER_HISTORY"]="1"
        run(sys.executable,"-m","unittest","testscript.test_engine")
        return
    with tempfile.TemporaryDirectory() as tmp:
        env["LEADER_MARKET_DB"] = str(Path(tmp)/"market.sqlite")
        if suite=="live":
            run(sys.executable,"-m","tools.market")
            return
        env.update(LEADER_ENV="development",LEADER_DATA_DIR=tmp,LEADER_DAILY="false",LEADER_SCHEDULER="false",
                   PI_CODING_AGENT_DIR=tmp,PI_OFFLINE="1",SILICONFLOW_API_KEY="",
                   SILICONFLOW_MODEL="",METASO_API_KEY="",LEADER_AGENT="sdk")
        run(sys.executable,"-m","unittest","discover","-s","testscript","-t",".")
        run(sys.executable,"-m","testscript.memory_cases")
        run("node","--import","./pi-main/packages/coding-agent/src/experimental/source-resolver.ts","testscript/verify.mjs")
        run("node","testscript/report_view.mjs")
        run("node","testscript/research_hooks.mjs")
        for script in sorted((ROOT/"frontend/public").rglob("*.js")):
            run("node","--check",str(script))


if __name__=="__main__":
    main()
