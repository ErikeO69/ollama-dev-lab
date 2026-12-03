"""Pruebas del servidor (iniciar.py): conexión con Ollama, respuestas, errores y configuración.
Ejecutar:  py -m unittest pruebas.test_backend -v   (desde la carpeta ollama-dev-lab)"""
import json, os, socket, sys, tempfile, threading, time, unittest, urllib.request, urllib.error
from types import SimpleNamespace
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import iniciar
from fake_ollama import FakeOllama, ok

CFG = {"qwen": "qwen2.5-coder:7b", "deepseek": "deepseek-r1:7b", "proyecto": "."}

class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fake = FakeOllama().start()
        cls._old = iniciar.OLLAMA; iniciar.OLLAMA = cls.fake.url
        cls.srv = iniciar.ThreadingHTTPServer(("127.0.0.1", 0), iniciar.hacer_handler(dict(CFG)))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.fake.stop(); iniciar.OLLAMA = cls._old
    def setUp(self): self.fake.reset()
    def chat(self, **d):
        d.setdefault("ai", "Qwen"); d.setdefault("text", "hola")
        r = urllib.request.Request(self.base + "/api/chat", data=json.dumps(d).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=20) as x:
            return [json.loads(l) for l in x.read().decode("utf-8").splitlines() if l.strip()]
    def texto(self, ev): return "".join(e.get("c", "") for e in ev)
    def error(self, ev): return next((e["error"] for e in ev if "error" in e), None)

class TestServidor(Base):
    def test_sirve_la_pagina(self):
        b = urllib.request.urlopen(self.base + "/").read().decode("utf-8")
        self.assertIn("Ollama Dev Lab", b); self.assertIn('id="ai"', b)
    def test_ruta_desconocida_404(self):
        with self.assertRaises(urllib.error.HTTPError) as c: urllib.request.urlopen(self.base + "/nada")
        self.assertEqual(c.exception.code, 404)
    def test_status_con_ollama(self):
        d = json.loads(urllib.request.urlopen(self.base + "/api/status").read())
        self.assertTrue(d["ok"]); self.assertIn("qwen2.5-coder:7b", d["modelos"]); self.assertEqual(d["config"]["qwen"], CFG["qwen"])
    def test_status_sin_ollama(self):
        with mock.patch.object(iniciar, "OLLAMA", "http://127.0.0.1:1"):
            d = json.loads(urllib.request.urlopen(self.base + "/api/status").read())
        self.assertFalse(d["ok"]); self.assertEqual(d["modelos"], [])
    def test_post_json_invalido(self):
        r = urllib.request.Request(self.base + "/api/chat", data=b"{no es json", headers={"Content-Type": "application/json"})
        with self.assertRaises(urllib.error.HTTPError) as c: urllib.request.urlopen(r)
        self.assertEqual(c.exception.code, 400)
    def test_opencode_pendiente_responde_ordenado(self):
        r = urllib.request.Request(self.base + "/api/opencode", data=json.dumps({"text": "x"}).encode(), headers={"Content-Type": "application/json"})
        d = json.loads(urllib.request.urlopen(r).read()); self.assertFalse(d["ok"]); self.assertIn("OpenCode", d["error"])

class TestRespuestasIA(Base):
    def test_qwen_responde_en_streaming(self):
        ev = self.chat(); self.assertEqual(self.texto(ev), "Objetivo: app de tareas"); self.assertEqual(ev[-1], {"done": True}); self.assertIsNone(self.error(ev))
    def test_usa_modelo_y_sistema_correctos(self):
        self.chat(); b = self.fake.bodies[0]
        self.assertEqual(b["model"], CFG["qwen"]); self.assertTrue(b["stream"]); self.assertIn("arquitecto de software", b["messages"][0]["content"]); self.assertEqual(b["messages"][1]["content"], "hola")
    def test_deepseek_usa_su_modelo(self):
        self.chat(ai="DeepSeek"); self.assertEqual(self.fake.bodies[0]["model"], CFG["deepseek"])
    def test_deepseek_sin_configurar(self):
        with mock.patch.dict(CFG, {"deepseek": ""}):
            srv = iniciar.ThreadingHTTPServer(("127.0.0.1", 0), iniciar.hacer_handler({**CFG, "deepseek": ""}))
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                r = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/api/chat", data=json.dumps({"ai": "DeepSeek", "text": "x"}).encode())
                t = urllib.request.urlopen(r).read().decode()
            finally: srv.shutdown(); srv.server_close()
        self.assertIn("No hay modelo configurado", t); self.assertEqual(self.fake.calls, 0)
    def test_claude_code_aun_no_conectado(self):
        ev = self.chat(ai="Claude Code"); self.assertIn("aún no está conectado", self.error(ev)); self.assertEqual(self.fake.calls, 0)
    def test_acentos_y_enes(self):
        self.fake.script = lambda b, n: ok("Diseño: señal ", "áéíóú ñ ¿qué?")
        self.assertEqual(self.texto(self.chat()), "Diseño: señal áéíóú ñ ¿qué?")
    def test_texto_largo_y_muchos_pedazos(self):
        self.fake.script = lambda b, n: ok(*["x" * 50] * 200)
        self.assertEqual(len(self.texto(self.chat())), 10000)

class TestAjustes(Base):
    def test_valores_por_defecto(self):
        self.chat(); o = self.fake.bodies[0]["options"]; self.assertIs(self.fake.bodies[0]["think"], False)
        self.assertEqual((o["num_predict"], o["temperature"], o["top_p"], o["top_k"], o["repeat_penalty"], o["num_ctx"]), (1024, 0.4, 0.9, 40, 1.1, 4096))
    def test_todos_los_ajustes_llegan_a_ollama(self):
        self.chat(tokens=2048, temperature=0.2, top_p=0.5, top_k=10, repeat=1.3, ctx=8192, think=1)
        b = self.fake.bodies[0]; o = b["options"]
        self.assertEqual((o["num_predict"], o["temperature"], o["top_p"], o["top_k"], o["repeat_penalty"], o["num_ctx"]), (2048, 0.2, 0.5, 10, 1.3, 8192)); self.assertIs(b["think"], True)
    def test_contexto_nunca_menor_que_tokens(self):
        self.chat(tokens=10240, ctx=2048); self.assertGreaterEqual(self.fake.bodies[0]["options"]["num_ctx"], 10240 + 512)
    def test_detalle_cambia_la_instruccion(self):
        self.chat(detalle=1); self.chat(detalle=2); self.chat(detalle=3)
        s = [b["messages"][0]["content"] for b in self.fake.bodies]
        self.assertIn("muy breve", s[0]); self.assertNotIn("muy breve", s[1]); self.assertNotIn("detallado", s[1]); self.assertIn("muy detallado", s[2])
    def test_limite_de_tiempo(self):
        _dormir = time.sleep
        class T:
            n = 0
            def time(self): T.n += 1; return 1000 + (0 if T.n < 3 else 99999)
            sleep = staticmethod(_dormir)
        self.fake.script = lambda b, n: ok("uno ", "dos ", "tres ")
        with mock.patch.object(iniciar, "time", T()): ev = self.chat(timeout=1)
        self.assertIn("tiempo límite", self.texto(ev)); self.assertNotIn("tres", self.texto(ev))

class TestErrores(Base):
    def test_razonamiento_no_soportado_reintenta_sin_think(self):
        self.fake.script = lambda b, n: {"status": 400, "error": "does not support thinking"} if "think" in b else ok("listo")
        ev = self.chat(); self.assertEqual(self.texto(ev), "listo"); self.assertEqual(self.fake.calls, 2); self.assertNotIn("think", self.fake.bodies[1])
    def test_modelo_no_descargado(self):
        self.fake.script = lambda b, n: {"status": 404, "error": "model not found"}
        e = self.error(self.chat()); self.assertIn("ollama pull qwen2.5-coder:7b", e)
    def test_solo_pensando_sin_respuesta(self):
        self.fake.script = lambda b, n: {"status": 200, "lines": [{"message": {"thinking": "hmm", "content": ""}, "done": False}, {"message": {"content": ""}, "done": True}]}
        ev = self.chat(); self.assertIn("se quedó pensando", self.error(ev)); self.assertTrue(any(e.get("think") for e in ev))
    def test_respuesta_vacia(self):
        self.fake.script = lambda b, n: ok()
        self.assertIn("no devolvió texto", self.error(self.chat()))
    def test_error_dentro_del_stream(self):
        self.fake.script = lambda b, n: {"status": 200, "lines": [{"error": "model requires more system memory"}]}
        self.assertIn("Ollama dice: model requires more system memory", self.error(self.chat()))
    def test_ollama_apagado(self):
        with mock.patch.object(iniciar, "OLLAMA", "http://127.0.0.1:1"): ev = self.chat()
        self.assertIn("No pude hablar con Ollama", self.error(ev))
    def test_cliente_se_desconecta_y_el_servidor_sigue(self):
        self.fake.script = lambda b, n: ok(*["a"] * 8, delay=0.2)
        s = socket.create_connection(("127.0.0.1", self.srv.server_address[1])); body = json.dumps({"ai": "Qwen", "text": "x"}).encode()
        s.sendall(b"POST /api/chat HTTP/1.0\r\nContent-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body); s.recv(200); s.close(); time.sleep(.5)
        self.fake.reset(); self.assertEqual(self.texto(self.chat()), "Objetivo: app de tareas")
    def test_peticiones_simultaneas(self):
        res = []; self.fake.script = lambda b, n: ok("a", "b", delay=0.05)
        ts = [threading.Thread(target=lambda: res.append(self.texto(self.chat()))) for _ in range(6)]
        [t.start() for t in ts]; [t.join() for t in ts]; self.assertEqual(res, ["ab"] * 6)

class TestConfiguracion(Base):
    def setUp(self):
        super().setUp(); self.tmp = tempfile.mkdtemp(); self._c = iniciar.CONFIG; iniciar.CONFIG = os.path.join(self.tmp, "config.json")
        self.p = [mock.patch.object(iniciar, "buscar_ollama", return_value="ollama"), mock.patch("builtins.print")]; [p.start() for p in self.p]
    def tearDown(self): [p.stop() for p in self.p]; iniciar.CONFIG = self._c
    def test_primera_vez_guarda_config(self):
        self.fake.models = ["qwen2.5-coder:7b"]
        with mock.patch("builtins.input", side_effect=["", "n", self.tmp]): cfg = iniciar.configurar()
        self.assertEqual(cfg["qwen"], "qwen2.5-coder:7b"); self.assertEqual(cfg["deepseek"], ""); self.assertEqual(cfg["proyecto"], self.tmp)
        with open(iniciar.CONFIG, encoding="utf-8") as f: self.assertEqual(json.load(f)["qwen"], "qwen2.5-coder:7b")
    def test_reutiliza_config_guardada(self):
        with open(iniciar.CONFIG, "w", encoding="utf-8") as f: json.dump({"qwen": "a", "deepseek": "b", "proyecto": "."}, f)
        with mock.patch("builtins.input", side_effect=["s"]): self.assertEqual(iniciar.configurar()["qwen"], "a")
    def test_modelo_faltante_se_descarga(self):
        self.fake.models = []
        with mock.patch("builtins.input", side_effect=["", "s", "n", self.tmp]), mock.patch.object(iniciar.subprocess, "call") as call:
            cfg = iniciar.configurar()
        call.assert_called_once_with(["ollama", "pull", "qwen2.5-coder:7b"]); self.assertEqual(cfg["qwen"], "qwen2.5-coder:7b")
    def test_carpeta_invalida_cae_a_la_actual(self):
        self.fake.models = ["qwen2.5-coder:7b"]
        with mock.patch("builtins.input", side_effect=["", "n", "/ruta/que/no/existe"]): cfg = iniciar.configurar()
        self.assertEqual(cfg["proyecto"], os.getcwd())
    def test_ollama_no_instalado_espera_instalacion(self):
        self.fake.models = ["qwen2.5-coder:7b"]
        with mock.patch.object(iniciar, "buscar_ollama", side_effect=[None, "ollama", "ollama"]), mock.patch("builtins.input", side_effect=["s", "", "n", self.tmp]):
            self.assertEqual(iniciar.configurar()["qwen"], "qwen2.5-coder:7b")
    def test_puerto_libre_salta_ocupados(self):
        s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen(); p = s.getsockname()[1]
        try: self.assertNotEqual(iniciar.puerto_libre(p), p)
        finally: s.close()

if __name__ == "__main__":
    unittest.main(verbosity=2)
