"""Configuration contract across the Python runner and pi provider. No network."""
import json
import os
import subprocess
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from database.paths import ROOT
from tools.agent.providers.settings import pi_options
from tools.agent.runtime import Runtime, runtime


class RuntimeSettings(unittest.TestCase):
    def test_invalid_settings_fail_before_a_run(self):
        for change in (dict(thinking_level="typo"),dict(tool_timeout_seconds=-1),
                       dict(sdk_retry_enabled="false"),dict(timeout=20),
                       dict(max_output_tokens=runtime.context_window_tokens)):
            with self.subTest(change=change), self.assertRaises(ValidationError):
                Runtime.model_validate({**runtime.model_dump(),**change})

    def test_worker_and_cli_share_options(self):
        script = """
            import { registerSiliconFlow } from './tools/agent/providers/siliconflow.ts';
            import { runtime } from './tools/agent/runtime.mjs';
            let model, before;
            registerSiliconFlow({
              registerProvider:(_,config)=>{model=config.models[0]},
              on:(_,fn)=>{before=fn}
            });
            const request=before({payload:{}},{model:{provider:'siliconflow'}});
            console.log(JSON.stringify([runtime.thinking_level,request.enable_thinking,
              model.contextWindow,model.maxTokens,runtime.tool_timeout_seconds]));
        """
        for level in ("off","high"):
            config = Runtime.model_validate({**runtime.model_dump(),"thinking_level":level,
                "context_window_tokens":64000,"max_output_tokens":4096,"tool_timeout_seconds":42,
                "analysis_timeout_seconds":900})
            self.assertGreater(config.daily_stale_seconds,900)
            with patch("tools.agent.providers.settings.runtime",config):
                args,env = pi_options(dict(silicon="fixture",model="deepseek-ai/DeepSeek-V4-test",
                                           base="https://api.siliconflow.cn/v1"))
            self.assertEqual(args[args.index("--thinking")+1],level)
            self.assertNotIn("fixture",env["LEADER_RUNTIME_JSON"])
            output = subprocess.check_output(["node","--input-type=module","-e",script],
                                             cwd=ROOT,env={**os.environ,**env})
            self.assertEqual(json.loads(output),[level,level!="off",64000,4096,42])
