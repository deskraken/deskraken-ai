"""Servidor falso compatible con OpenAI para probar Deskraken sin API real."""
import json, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        body = json.dumps({"data": [{"id": "fake-1"}, {"id": "fake-2:free"}]}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.end_headers(); self.wfile.write(body)

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        last = req["messages"][-1]
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()

        def send(delta):
            self.wfile.write(f"data: {json.dumps({'choices': [{'delta': delta}]})}\n\n".encode())
            self.wfile.flush(); time.sleep(0.05)
        for w in "Necesito ver el sistema primero".split():
            send({"reasoning_content": w + " "})
        if last["role"] == "user":
            send({"tool_calls": [{"index": 0, "id": "call_1", "function": {"name": "bash", "arguments": ""}}]})
            send({"tool_calls": [{"index": 0, "function": {"arguments": '{"command": '}}]})
            send({"tool_calls": [{"index": 0, "function": {"arguments": '"echo desde-bash && uname -s"}'}}]})
        else:
            for w in ["El ", "comando ", "devolvió:\n", "```\n", last["content"], "\n```\n", "**Listo.**"]:
                send({"content": w})
        self.wfile.write(b"data: [DONE]\n\n")


HTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
