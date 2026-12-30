import json
import unittest

from tools.agent.agent_stream import Activity


class ActivityTests(unittest.TestCase):
    def test_parallel(self):
        state = Activity()
        def tool(key,name,kind,**rest):
            return state.accept(dict(type="tool_execution_"+kind,toolCallId=key,toolName=name,**rest))
        a = tool("one","analyze_limit_up","start",args={"day":"2026-12-25","token":"not-public"})
        b = tool("two","search_metaso","start",args={"query":"not-public"})
        failed = tool("two","search_metaso","end",isError=True,result={"content":"not-public"})
        ok = tool("one","analyze_limit_up","end",durationMs=52,result={"details":{
            "data":{"sealed":24,"broken":15,"height":4,"private":"not-public"},
            "sources":[{"cached":True},{"cached":False}]}})
        self.assertEqual(a["id"],ok["id"])
        self.assertEqual(b["id"],failed["id"])
        self.assertNotEqual(a["id"],b["id"])
        self.assertTrue(failed["failed"])
        self.assertIn("24",ok["note"])
        self.assertIn("1/2",ok["note"])
        self.assertEqual(ok["ms"],52)
        self.assertNotIn("not-public",json.dumps([a,b,ok,failed]))

    def test_public_only(self):
        s = Activity()
        for e in [{"type":"message_update","assistantMessageEvent":{"type":"thinking_delta","delta":"private"}},
                  {"type":"message_end","message":{"role":"assistant","stopReason":"toolUse",
                    "content":[{"type":"text","text":"not final"}]}},
                  {"type":"tool_execution_start","toolName":"unknown"},
                  {"type":"message_end","message":{"role":"user","content":"private"}}]:
            self.assertIsNone(s.accept(e))
        self.assertEqual(s.answer,"")
        s.accept({"type":"message_end","message":{"role":"assistant","stopReason":"stop",
                  "content":[{"type":"thinking","thinking":"private"},{"type":"text","text":"public"}]}})
        self.assertEqual(s.answer,"public")

    def test_overflow(self):
        from tools.agent.agent_stream import failure_reason
        self.assertEqual(failure_reason("maximum context length exceeded"),"context")
        self.assertEqual(failure_reason("HTTP 429 too many requests"),"rate_limit")

    def test_abort(self):
        state = Activity()
        self.assertIsNone(state.accept({"type":"message_end","message":{"role":"assistant",
              "stopReason":"aborted","content":[{"type":"text","text":"unfinished"}]}}))
        self.assertEqual(state.stopped,"aborted")
        self.assertEqual(state.answer,"")
