import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from tools.server.api import personal, research
from tools.server.main import build_app
from testscript.fixtures_market import seed
from tools.registry import TOOLS


class Application(unittest.TestCase):
    def test_web_assets_and_offline_dashboard(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        market = root / "market.sqlite"
        seed(market)
        self.enterContext(patch.dict("os.environ", LEADER_MARKET_DB=str(market)))
        self.enterContext(patch.object(research, "DB", market))
        self.enterContext(patch.object(research, "install",
            lambda app, users: personal.install(app, users, root / "users")))
        with TestClient(build_app(scheduled=False, market_path=market)) as client:
            self.assertIn("登录研究账号",client.get("/").text)
            for path in ("me","status","tasks","users","daily","daily/1"):
                self.assertEqual(client.get("/api/v3/"+path,headers={"X-Profile":"0"}).status_code,401)
            login = "/api/v3/login"
            codes = root/"users"/"activation"
            self.assertFalse((codes/"system.txt").exists())
            code = (codes/"local.txt").read_text()
            body = dict(name="local",password="a-temporary-password")
            self.assertEqual(client.post(login,json=body).status_code,401)
            self.assertEqual(client.post(login,json={**body,"code":code},headers={"Origin":"http://other"}).status_code,403)
            auth = client.post(login,json={**body,"code":code})
            self.assertEqual(auth.status_code,200,auth.text)
            self.assertIn("HttpOnly",auth.headers["set-cookie"])
            self.assertFalse((codes/"local.txt").exists())
            self.assertEqual(client.get("/api/v3/me",headers={"X-Profile":"1"}).json()["user"],"local")
            cookie = auth.headers["set-cookie"].split(";")[0]
            client.post("/api/v3/logout").raise_for_status()
            self.assertEqual(client.get("/api/v3/me",headers={"Cookie":cookie}).status_code,401)
            self.assertEqual(client.post(login,json={**body,"code":code}).status_code,401)
            client.post(login,json=body).raise_for_status()
            html = client.get("/").raise_for_status().text
            self.assertNotIn("研究工具箱",html)
            self.assertEqual(client.get("/assets/pages/toolbox.js").status_code,404)
            self.assertIn("定时任务", html)
            shortcuts = html.split('<div id="suggestions">',1)[1].split('</div>',1)[0]
            self.assertEqual(re.findall(r'<strong>(.*?)</strong>',shortcuts),
                             ["龙头报告","当前龙头未来几天上涨评分"])
            self.assertEqual([s["question"] for s in client.get("/api/v3/status").json()["suggestions"]],
                             re.findall(r'<strong>(.*?)</strong>',shortcuts))
            self.assertNotIn('id="search"',html)
            self.assertIn('id="dailyOpen"',html)
            self.assertEqual(client.get("/api/v3/daily").json(),dict(reports=[],notice=None))
            self.assertEqual(client.get("/api/v3/daily/1").status_code,404)
            with patch("tools.server.services.daily.published",return_value=[dict(id=1,version="1-1")]):
                self.assertEqual(client.get("/api/v3/daily").json()["notice"]["id"],1)
                self.assertEqual(client.post("/api/v3/daily/seen",json={"version":"old"}).status_code,409)
                client.post("/api/v3/daily/seen",json={"version":"1-1"}).raise_for_status()
                self.assertIsNone(client.get("/api/v3/daily").json()["notice"])
                self.assertIsNone(client.app.state.accounts.daily_seen("tester"))
            self.assertNotIn("联网补数", html)
            self.assertEqual(client.get("/api/v3/tasks").json()["runs"], [])
            self.assertEqual(client.post("/api/v3/tasks").status_code, 405)
            self.assertNotIn("研究工作区",html)
            self.assertNotIn("workspace.js",html)
            self.assertEqual(client.get("/assets/pages/workspace.js").status_code,404)
            assets = re.findall(r'(?:src|href)="(/assets/[^"]+)"', html)
            self.assertIn("/assets/pages/chat.js", [a.split("?")[0] for a in assets])
            for path in assets:
                self.assertEqual(client.get(path).status_code, 200, path)
            self.assertEqual(client.get("/api/v3/status").json()["days"][0], "2020-12-25")
            response = client.post("/api/v3/run",
                                   json={"action":"dashboard","offline":False})
            self.assertEqual(response.status_code, 200, response.text[:200])
            data = response.json()["data"]
            self.assertEqual(len(data["indices"]), 4)
            self.assertEqual(data["ranking"]["eligible"], 6)
            self.assertEqual(data["board"]["sealed"], 4)
            self.assertEqual(len(TOOLS), 9)
