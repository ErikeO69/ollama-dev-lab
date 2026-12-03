"""Ollama de mentira para las pruebas: responde como el real pero con guiones controlados."""
import json, threading, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

def ok(*textos, delay=0):
    """Guion normal: pedacitos de texto y al final done."""
    return {"status": 200, "delay": delay,
            "lines": [{"message": {"content": t}, "done": False} for t in textos] + [{"message": {"content": ""}, "done": True}]}

class FakeOllama:
    def __init__(self):
        self.models = ["qwen2.5-coder:7b", "deepseek-r1:7b"]
        self.bodies = []
        self.script = None          # función (body, nº_de_llamada) -> guion
        self.calls = 0
        outer = self
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                if self.path == "/api/tags":
                    b = json.dumps({"models": [{"name": m} for m in outer.models]}).encode()
                    self.send_response(200); self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
                else:
                    self.send_response(404); self.end_headers()
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                outer.bodies.append(body); outer.calls += 1
                g = outer.script(body, outer.calls) if outer.script else ok("Objetivo: ", "app de tareas")
                if g["status"] != 200:
                    b = json.dumps({"error": g.get("error", "x")}).encode()
                    self.send_response(g["status"]); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
                self.send_response(200); self.send_header("Content-Type", "application/x-ndjson"); self.end_headers()
                try:
                    for ln in g["lines"]:
                        self.wfile.write((json.dumps(ln, ensure_ascii=False) + "\n").encode("utf-8")); self.wfile.flush()
                        if g.get("delay"): time.sleep(g["delay"])
                except (BrokenPipeError, ConnectionResetError): pass
        self.H = H; self.srv = None; self.port = 0
        self.url = None
    def start(self):
        self.srv = ThreadingHTTPServer(("127.0.0.1", self.port), self.H); self.port = self.srv.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start(); return self
    def stop(self):
        if self.srv: self.srv.shutdown(); self.srv.server_close(); self.srv = None
    def reset(self):
        self.models = ["qwen2.5-coder:7b", "deepseek-r1:7b"]; self.bodies = []; self.script = None; self.calls = 0
