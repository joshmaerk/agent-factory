"""Exercise the actual SDK against a controlled loopback HTTP JSON-RPC fixture."""
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from app.tools_gateway import Tool,execute

class MCPFixture(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_POST(self):
        message=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        method=message["method"]
        self.server.methods.append(method)
        if method=="notifications/initialized":
            self.send_response(202);self.end_headers();return
        if method=="initialize":
            result={"protocolVersion":message["params"]["protocolVersion"],"capabilities":{"tools":{}},"serverInfo":{"name":"fixture","version":"1"}}
        elif method=="tools/list":
            result={"tools":[{"name":"lookup","description":"Synthetic lookup","inputSchema":{"type":"object","properties":{"text":{"type":"string"}},"required":["text"]},"annotations":{"readOnlyHint":self.server.read_only}}]}
        elif method=="tools/call":
            assert message["params"]["name"]=="lookup" and message["params"]["arguments"]=={"text":"synthetic"}
            result={"content":[{"type":"text","text":"fixture response"}],"isError":False}
        else:
            self.send_response(400);self.end_headers();return
        raw=json.dumps({"jsonrpc":"2.0","id":message["id"],"result":result}).encode()
        self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        self.send_response(405);self.end_headers()

class MCPProtocolTest(unittest.TestCase):
    def setUp(self):
        self.server=ThreadingHTTPServer(("127.0.0.1",0),MCPFixture)
        self.server.methods=[];self.server.read_only=True
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.tool=Tool("lookup","Lookup","fixture",f"http://127.0.0.1:{self.server.server_port}/mcp","lookup","text")
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join()
    def test_read_only_call(self):
        self.assertEqual(execute(self.tool,"synthetic"),"fixture response")
        self.assertIn("initialize",self.server.methods)
        self.assertEqual(self.server.methods.count("tools/call"),1)
    def test_non_read_only_denied(self):
        self.server.read_only=False
        with self.assertRaises(Exception): execute(self.tool,"synthetic")
        self.assertIn("tools/list",self.server.methods)
        self.assertNotIn("tools/call",self.server.methods)
