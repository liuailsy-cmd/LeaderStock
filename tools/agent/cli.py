import os
import shutil
import subprocess
import sys
from database.paths import RESOLVER, ROOT
from tools.agent.providers.settings import settings, pi_options, CLI

if __name__ == "__main__":
    options, env = pi_options(settings())
    args = [shutil.which("node") or "node", "--import", RESOLVER, str(CLI), "-ne", "-e", "tools/agent/extensions/leaders.ts",
            "--no-skills", *options, *sys.argv[1:]]
    sys.exit(subprocess.call(args, cwd=ROOT,env={**os.environ,**env,"LEADER_PYTHON":sys.executable}))
