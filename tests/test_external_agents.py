import asyncio
import json
import os
from unittest.mock import patch
from uuid import uuid4

from tests import test_cloud
from sdk import agentpulse


class ExternalAgents(test_cloud.unittest.TestCase):
    setUp = test_cloud.CloudApp.setUp
    respond = test_cloud.CloudApp.respond
    path = "/api/external/agents"

    def add(self):
        res = self.c.post(self.path,headers=self.auth,json={"name":"Support bot"})
        self.assertEqual(res.status_code,201)
        agent = res.json()
        return agent["id"], {"Authorization":"Bearer "+agent["key"]}

    def report(self, headers, body):
        return self.c.post("/api/external/runs",headers=headers,json=body)

    def test_key_scope_and_revocation(self):
        agent, headers = self.add()
        for path in [self.path, "/api/dashboard", "/api/external/sdk"]:
            self.assertEqual(self.c.get(path,headers=headers).status_code,401)
        self.assertEqual(self.c.post("/api/local/launch",headers=headers,json={}).status_code,401)
        self.assertIn("def monitor", self.c.get("/api/external/sdk",headers=self.auth).text)
        self.assertEqual(self.c.post(self.path,headers=self.auth,json={"name":"  "}).status_code,422)
        self.assertEqual(self.c.post(self.path+"/"+agent+"/revoke",headers=headers).status_code,401)
        self.assertEqual(self.c.post(self.path+"/"+agent+"/revoke",headers=self.auth).status_code,200)
        body = {"run_id":uuid4().hex,"status":"running"}
        self.assertEqual(self.report(headers,body).status_code,401)
        self.assertEqual(self.report({},body).status_code,401)
        self.assertTrue(self.c.get(self.path,headers=self.auth).json()[0]["revoked"])

    def test_lifecycle_and_isolation(self):
        agent, headers = self.add()
        _, other = self.add()
        body = {"run_id":uuid4().hex,"status":"running"}
        with self.c.websocket_connect("/ws",headers=self.auth|{"host":self.host,"origin":self.origin}) as ws:
            ws.receive_json()
            trace = self.report(headers,body).json()["trace_id"]
            self.assertFalse(self.report(headers,body).json()["accepted"])
            end = body | {"status":"success","duration_ms":27,"input_tokens":13,"output_tokens":8}
            self.assertEqual(self.report(other,end).status_code,409)
            self.assertTrue(self.report(headers,end).json()["accepted"])
            self.assertFalse(self.report(headers,end).json()["accepted"])
            self.assertEqual([ws.receive_json()["event_type"] for _ in range(3)],["start","finish","workflow"])
        path="/api/traces/"+trace
        self.assertEqual(self.c.get(path+"?environment=local",headers=self.auth).status_code,404)
        span=self.c.get(path+"?environment=external",headers=self.auth).json()["spans"][0]
        self.assertEqual((span["agent_id"],span["duration_ms"],span["input_tokens"],span["output_tokens"]),(agent,27,13,8))
        listing=self.c.get(self.path,headers=self.auth)
        self.assertNotIn("digest",listing.text)
        self.assertEqual(sum(a["runs"] for a in listing.json()),1)

    def test_sdk_privacy_and_errors(self):
        _, headers=self.add()
        events=[]
        def deliver(req,timeout):
            data=json.loads(req.data)
            events.append(data)
            response=self.report({"Authorization":req.get_header("Authorization")},data)
            self.assertEqual(response.status_code,202)
            from io import BytesIO
            return BytesIO(response.content)
        with patch.dict(os.environ,AGENTPULSE_URL=self.origin,AGENTPULSE_AGENT_KEY=headers["Authorization"][7:]),patch("sdk.agentpulse.build_opener") as opener:
            opener.return_value.open.side_effect=deliver
            @agentpulse.monitor
            def run(value):
                return value
            @agentpulse.monitor
            async def fail():
                raise ValueError("private content")
            self.assertEqual(run("private prompt"),"private prompt")
            with self.assertRaises(ValueError):
                asyncio.run(fail())
            with agentpulse.track() as usage:
                usage.update(input_tokens=10,output_tokens=7)
        self.assertEqual(len(events),6)
        self.assertEqual(events[-1]["output_tokens"],7)
        self.assertEqual(events[3]["error"],"ValueError")
        self.assertNotIn("private",json.dumps(events))
        with self.module.db() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM incidents WHERE environment='external'").fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT count(*) FROM executions WHERE environment='external' AND input_tokens IS NULL").fetchone()[0],2)
