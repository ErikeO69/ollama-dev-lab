"""Pruebas de la interfaz en un navegador real (Playwright + Chromium) contra el servidor y un Ollama falso.
Requiere:  pip install playwright && playwright install chromium"""
import json, os, sys, threading, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import iniciar
from fake_ollama import FakeOllama, ok
from playwright.sync_api import sync_playwright

CFG = {"qwen": "qwen2.5-coder:7b", "deepseek": "deepseek-r1:7b", "proyecto": "."}
MOVIL = {"width": 390, "height": 844}

class UI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fake = FakeOllama().start(); cls._old = iniciar.OLLAMA; iniciar.OLLAMA = cls.fake.url
        cls.srv = iniciar.ThreadingHTTPServer(("127.0.0.1", 0), iniciar.hacer_handler(dict(CFG)))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}/"
        cls.pw = sync_playwright().start(); cls.br = cls.pw.chromium.launch()
    @classmethod
    def tearDownClass(cls):
        cls.br.close(); cls.pw.stop(); cls.srv.shutdown(); cls.srv.server_close()
        cls.fake.stop()
        iniciar.OLLAMA = cls._old
    def abrir(self, viewport=MOVIL, init=None):
        self.fake.reset(); self.errs = []
        self.ctx = self.br.new_context(viewport=viewport)
        self.ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith("http://127.0.0.1") else r.abort())
        if init: self.ctx.add_init_script(init)
        self.pg = self.ctx.new_page(); self.pg.set_default_timeout(8000)
        self.pg.on("pageerror", lambda e: self.errs.append(str(e)))
        self.pg.on("console", lambda m: m.type == "error" and "Failed to load resource" not in m.text and self.errs.append(m.text))
        self.pg.goto(self.url); self.pg.wait_for_function("document.querySelectorAll('#ai option')[0].textContent.includes('✓')")
        return self.pg
    def tearDown(self):
        if hasattr(self, "ctx"): self.ctx.close()
        self.assertEqual(self.errs, [], "errores de consola/JS") if hasattr(self, "errs") else None
    def listo(self):  # espera a que termine de responder (sin barra de carga)
        self.pg.wait_for_function("document.querySelectorAll('#chat .pg').length==0 && document.querySelectorAll('#chat .r').length>0")
    def enviar(self, texto="Quiero una app", tecla=True):
        self.pg.fill("#t", texto); self.pg.press("#t", "Enter") if tecla else self.pg.click("#s")
    def barra(self, o, valor):
        self.pg.locator(f'input[data-o="{o}"]').evaluate("(e,v)=>{e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}))}", valor)
    def menu(self):
        self.pg.click("#mb"); self.pg.wait_for_selector("#menu.open")
    def aplicar(self): self.pg.click("#ap")
    def tabla(self, nombre): self.pg.click(f'.tab[data-t="{nombre}"]')

class TestPantalla(UI):
    def test_carga_sin_errores_y_elementos(self):
        self.abrir()
        for s in ["#mb", "#ai", "#gb", "#t", "#s", "#em", "#menu", "#ap", "#co", "#estilo"]: self.assertEqual(self.pg.locator(s).count(), 1, s)
        self.assertEqual(self.pg.locator("#ai option").count(), 3)
    def test_sin_scroll_horizontal_movil_y_escritorio(self):
        for vp in (MOVIL, {"width": 1280, "height": 800}, {"width": 360, "height": 640}):
            self.abrir(vp); self.menu()
            self.assertLessEqual(self.pg.evaluate("document.documentElement.scrollWidth"), vp["width"], vp)
            box = self.pg.locator("#menu").bounding_box(); self.assertGreaterEqual(box["x"], 0); self.assertLessEqual(box["x"] + box["width"], vp["width"] + 1)
            self.ctx.close()
    def test_encabezado_cabe_en_pantalla(self):
        self.abrir({"width": 360, "height": 640})
        for s in ["#mb", "#ai", "#gb"]:
            b = self.pg.locator(s).bounding_box(); self.assertLessEqual(b["x"] + b["width"], 360, s); self.assertGreaterEqual(b["x"], 0, s)
    def test_personajes_no_tapan_numeros(self):
        for vp in (MOVIL, {"width": 1280, "height": 800}):
            self.abrir(vp); self.menu(); self.tabla("Qwen")
            secs = self.pg.locator(".menu .sec:has(.dec)"); self.assertGreaterEqual(secs.count(), 3)
            for i in range(secs.count()):
                s = secs.nth(i); d = s.locator(".dec").bounding_box()
                for j in range(s.locator(".set b").count()):
                    b = s.locator(".set b").nth(j).bounding_box()
                    solapa = d["x"] < b["x"] + b["width"] and b["x"] < d["x"] + d["width"] and d["y"] < b["y"] + b["height"] and b["y"] < d["y"] + d["height"]
                    self.assertFalse(solapa, f"sección {i} valor {j} tapado ({vp})")
            self.ctx.close()

class TestBotonEnviar(UI):
    def test_erik_vacio_y_cat_con_texto(self):
        self.abrir(); vacio = self.pg.get_attribute("#si", "src"); self.assertNotIn("ready", self.pg.get_attribute("#s", "class") or "")
        self.pg.fill("#t", "hola"); self.assertIn("ready", self.pg.get_attribute("#s", "class")); self.assertNotEqual(self.pg.get_attribute("#si", "src"), vacio)
        self.pg.fill("#t", ""); self.assertEqual(self.pg.get_attribute("#si", "src"), vacio)
    def test_enter_envia(self):
        self.abrir(); self.enviar(); self.listo(); self.assertEqual(self.pg.locator(".u").inner_text(), "Quiero una app"); self.assertEqual(self.fake.calls, 1)
    def test_shift_enter_no_envia(self):
        self.abrir(); self.pg.fill("#t", "linea1"); self.pg.press("#t", "Shift+Enter"); self.pg.type("#t", "linea2")
        self.assertEqual(self.fake.calls, 0); self.assertEqual(self.pg.input_value("#t"), "linea1\nlinea2")
    def test_enter_vacio_no_hace_nada(self):
        self.abrir(); self.pg.press("#t", "Enter"); self.pg.fill("#t", "   "); self.pg.press("#t", "Enter")
        self.assertEqual(self.fake.calls, 0); self.assertEqual(self.pg.locator(".u").count(), 0)
    def test_clic_en_boton_envia(self):
        self.abrir(); self.enviar(tecla=False); self.listo(); self.assertEqual(self.fake.calls, 1)
    def test_se_limpia_la_caja_y_desaparece_el_saludo(self):
        self.abrir(); self.enviar(); self.listo(); self.assertEqual(self.pg.input_value("#t"), ""); self.assertEqual(self.pg.locator("#em").count(), 0)
    def test_varios_mensajes_seguidos(self):
        self.abrir()
        for i in range(3): self.enviar(f"mensaje {i}"); self.listo()
        self.assertEqual(self.pg.locator(".u").count(), 3); self.assertEqual(self.pg.locator("#chat .r").count(), 3)

class TestRespuestas(UI):
    def test_respuesta_de_qwen_con_botones(self):
        self.abrir(); self.enviar(); self.listo()
        self.assertEqual(self.pg.locator("#chat .r").inner_text(), "Objetivo: app de tareas"); self.assertEqual(self.pg.locator(".act .ed").count(), 1); self.assertEqual(self.pg.locator(".act .go").inner_text(), "Enviar a OpenCode")
    def test_barra_de_carga_y_contador_mientras_responde(self):
        self.abrir(); self.fake.script = lambda b, n: {"status": 200, "delay": 0.6, "lines": [{"message": {"thinking": "x", "content": ""}, "done": False}] + ok("a" * 5, "b" * 5, "c" * 5, "d" * 5)["lines"]}
        self.enviar(); self.pg.wait_for_selector("#chat .pg"); self.assertIn("pensando", self.pg.locator(".who").inner_text())
        self.pg.wait_for_function("document.querySelector('.stat') && /caracteres/.test(document.querySelector('.stat').textContent)")
        self.pg.wait_for_function("/escribiendo/.test(document.querySelector('.who').textContent)")
        t1 = self.pg.locator(".stat").inner_text(); self.pg.wait_for_timeout(1300); self.assertNotEqual(self.pg.locator(".stat").inner_text(), t1)
        self.listo(); self.assertEqual(self.pg.locator("#chat .pg").count(), 0); self.assertEqual(self.pg.locator("#chat .r").inner_text(), "aaaaabbbbbcccccddddd")
    def test_quita_el_razonamiento_think(self):
        self.abrir(); self.fake.script = lambda b, n: ok("<think>", "pienso", "</think>", "Hola ", "listo")
        self.enviar(); self.listo(); self.assertEqual(self.pg.locator("#chat .r").inner_text(), "Hola listo")
    def test_respuesta_vacia_muestra_aviso_no_en_blanco(self):
        self.abrir(); self.fake.script = lambda b, n: ok(); self.enviar(); self.listo()
        self.assertIn("no devolvió texto", self.pg.locator("#chat .r").inner_text()); self.assertEqual(self.pg.locator(".act").count(), 0)
    def test_solo_razonamiento_muestra_aviso(self):
        self.abrir(); self.fake.script = lambda b, n: {"status": 200, "lines": [{"message": {"thinking": "x", "content": ""}, "done": False}, {"message": {"content": ""}, "done": True}]}
        self.enviar(); self.listo(); self.assertIn("se quedó pensando", self.pg.locator("#chat .r").inner_text())
    def test_error_de_ollama_visible(self):
        self.abrir(); self.fake.script = lambda b, n: {"status": 200, "lines": [{"error": "model requires more system memory"}]}
        self.enviar(); self.listo(); self.assertIn("model requires more system memory", self.pg.locator("#chat .r").inner_text())
    def test_servidor_caido_muestra_aviso(self):
        self.abrir(); self.ctx.route("**/api/chat", lambda r: r.abort())
        self.enviar(); self.listo(); self.assertIn("No hay conexión con el servidor local", self.pg.locator("#chat .r").inner_text())
    def test_texto_con_html_no_se_ejecuta(self):
        self.abrir(); self.fake.script = lambda b, n: ok("<img src=x onerror=window.__x=1>"); self.enviar("<b>hola</b>"); self.listo()
        self.assertIsNone(self.pg.evaluate("window.__x")); self.assertEqual(self.pg.locator(".u").inner_text(), "<b>hola</b>"); self.assertEqual(self.pg.locator("#chat .r img").count(), 0)

class TestBotonesResultado(UI):
    def test_editar_y_enviar_texto_editado_a_opencode(self):
        self.abrir(); cuerpos = []
        self.ctx.route("**/api/opencode", lambda r: (cuerpos.append(r.request.post_data), r.continue_()))
        self.enviar(); self.listo(); self.pg.click(".act .ed"); self.assertEqual(self.pg.get_attribute("#chat .r", "contenteditable"), "true"); self.assertEqual(self.pg.locator(".act .ed").inner_text(), "Listo")
        self.pg.locator("#chat .r").fill("TEXTO EDITADO"); self.pg.click(".act .ed"); self.assertEqual(self.pg.get_attribute("#chat .r", "contenteditable"), "false")
        self.pg.click(".act .go"); self.pg.wait_for_function("document.querySelectorAll('#chat .r').length==2 && document.querySelectorAll('#chat .dots').length==0")
        self.assertEqual(json.loads(cuerpos[0])["text"], "TEXTO EDITADO")
    def test_enviar_a_opencode_muestra_estado_pendiente(self):
        self.abrir(); self.enviar(); self.listo(); self.pg.click(".act .go")
        self.pg.wait_for_function("document.querySelectorAll('#chat .r').length==2 && document.querySelectorAll('#chat .dots').length==0")
        self.assertIn("OpenCode", self.pg.locator("#chat .r").nth(1).inner_text())

class TestAjustes(UI):
    def test_menu_abre_y_tabs_cambian(self):
        self.abrir(); self.menu()
        for n in ["Claude Code", "DeepSeek", "Qwen"]:
            self.tabla(n); self.assertEqual(self.pg.input_value("#ai"), n); self.assertIn(n, self.pg.locator("#mt").text_content())
    def test_selector_cambia_la_pestana(self):
        self.abrir(); self.pg.select_option("#ai", "DeepSeek"); self.menu(); self.assertIn("on", self.pg.get_attribute('.tab[data-t="DeepSeek"]', "class"))
    def test_formato_de_valores(self):
        self.abrir(); self.menu()
        for o, v, t in [("o1", 12, "12 GB"), ("o2", 2048, "2048"), ("o3", 0.7, "0.7"), ("o4", 20, "20 min"), ("o5", 1, "Encendido"), ("o5", 0, "Apagado"), ("o6", 1, "Breve"), ("o6", 3, "Detallado"), ("o7", 0.5, "0.5"), ("o8", 10, "10"), ("o9", 1.3, "1.3"), ("o10", 8192, "8192"), ("o11", 1.5, "1.5x")]:
            self.barra(o, v); self.assertEqual(self.pg.locator(f"#{o}").inner_text(), t, o)
    def test_cada_ia_guarda_sus_ajustes(self):
        self.abrir(); self.menu(); self.barra("o2", 3072); self.barra("o5", 1)
        self.tabla("DeepSeek"); self.assertEqual(self.pg.locator("#o2").inner_text(), "1024"); self.assertEqual(self.pg.locator("#o5").inner_text(), "Apagado"); self.assertEqual(self.pg.input_value('input[data-o="o2"]'), "1024")
        self.tabla("Qwen"); self.assertEqual(self.pg.locator("#o2").inner_text(), "3072"); self.assertEqual(self.pg.locator("#o5").inner_text(), "Encendido")
    def test_aplicar_y_continuar(self):
        self.abrir(); self.menu(); self.assertTrue(self.pg.is_disabled("#co"))
        self.aplicar(); self.assertFalse(self.pg.is_disabled("#co")); self.assertIn("Aplicado", self.pg.locator("#ap").inner_text())
        self.barra("o3", 0.9); self.assertTrue(self.pg.is_disabled("#co")); self.assertEqual(self.pg.locator("#ap").inner_text(), "Aplicar")
        self.aplicar(); self.pg.click("#co"); self.assertEqual(self.pg.locator("#menu.open").count(), 0)
    def test_sin_aplicar_no_cambia_lo_que_se_envia(self):
        self.abrir(); self.menu(); self.barra("o2", 2048); self.pg.click("#co", force=True) if False else None
        self.pg.evaluate("document.getElementById('menu').classList.remove('open')"); self.enviar(); self.listo()
        self.assertEqual(self.fake.bodies[0]["options"]["num_predict"], 1024)
    def test_todos_los_ajustes_aplicados_llegan_a_ollama(self):
        self.abrir(); self.menu()
        for o, v in [("o2", 2048), ("o3", 0.2), ("o5", 1), ("o6", 3), ("o7", 0.5), ("o8", 10), ("o9", 1.3), ("o10", 8192)]: self.barra(o, v)
        self.aplicar(); self.pg.click("#co"); self.enviar(); self.listo()
        b = self.fake.bodies[0]; o = b["options"]
        self.assertEqual((o["num_predict"], o["temperature"], o["top_p"], o["top_k"], o["repeat_penalty"], o["num_ctx"]), (2048, 0.2, 0.5, 10, 1.3, 8192)); self.assertIs(b["think"], True); self.assertIn("muy detallado", b["messages"][0]["content"])
    def test_ajustes_por_ia_se_envian_al_modelo_correcto(self):
        self.abrir(); self.menu(); self.tabla("DeepSeek"); self.barra("o2", 4096); self.aplicar(); self.pg.click("#co")
        self.enviar(); self.listo(); self.assertEqual(self.fake.bodies[0]["model"], "deepseek-r1:7b"); self.assertEqual(self.fake.bodies[0]["options"]["num_predict"], 4096)
        self.pg.select_option("#ai", "Qwen"); self.enviar("otra"); self.pg.wait_for_function("document.querySelectorAll('#chat .r').length==2 && !document.querySelector('#chat .pg')")
        self.assertEqual(self.fake.bodies[1]["model"], "qwen2.5-coder:7b"); self.assertEqual(self.fake.bodies[1]["options"]["num_predict"], 1024)
    def test_boton_engrane_abre_estilo_de_la_ia(self):
        self.abrir(); self.pg.click("#gb"); self.pg.wait_for_selector("#menu.open"); self.assertTrue(self.pg.locator("#estilo").is_visible())
        self.assertEqual(self.pg.locator("#estilo input[type=range]").count(), 6)

class TestSelectorEstado(UI):
    def estados(self): return self.pg.evaluate("Array.from(document.querySelectorAll('#ai option')).map(o=>o.textContent)")
    def test_palomitas_y_taches(self):
        self.abrir(); self.assertEqual(self.estados(), ["✓ Qwen", "✗ Claude Code", "✓ DeepSeek"])
    def test_modelo_no_descargado_sale_con_tache(self):
        self.abrir(); self.fake.models = ["qwen2.5-coder:7b"]; self.pg.evaluate("marcar()")
        self.pg.wait_for_function("document.querySelectorAll('#ai option')[2].textContent.startsWith('✗')"); self.assertEqual(self.estados()[0], "✓ Qwen")
    def test_ollama_apagado_todo_con_tache_y_vuelve(self):
        self.abrir(); self.fake.stop(); self.pg.evaluate("marcar()")
        self.pg.wait_for_function("Array.from(document.querySelectorAll('#ai option')).every(o=>o.textContent.startsWith('✗'))")
        self.fake.start(); self.pg.evaluate("marcar()"); self.pg.wait_for_function("document.querySelectorAll('#ai option')[0].textContent.startsWith('✓')")
    def test_claude_code_avisa_que_no_esta_conectado(self):
        self.abrir(); self.pg.select_option("#ai", "Claude Code"); self.enviar(); self.listo()
        self.assertIn("aún no está conectado", self.pg.locator("#chat .r").inner_text()); self.assertEqual(self.fake.calls, 0)
    def test_la_seleccion_se_conserva_al_actualizar_estados(self):
        self.abrir(); self.pg.select_option("#ai", "DeepSeek"); self.pg.evaluate("marcar()"); self.pg.wait_for_timeout(400); self.assertEqual(self.pg.input_value("#ai"), "DeepSeek")

VOZ_FALSA = """window.__habla=[];window.__cancel=0;
Object.defineProperty(window,'speechSynthesis',{configurable:true,value:{speak:function(u){window.__habla.push({text:u.text,lang:u.lang,voice:u.voice&&u.voice.name,rate:u.rate});window.__u=u},cancel:function(){window.__cancel++},getVoices:function(){return [{name:'Zira',lang:'en-US'},{name:'Sabina',lang:'es-MX'}]}}});
window.SpeechSynthesisUtterance=function(t){this.text=t};"""
SIN_VOZ = "Object.defineProperty(window,'speechSynthesis',{configurable:true,value:undefined});"

class TestVoz(UI):
    def contestar(self, texto="Quiero una app"):
        self.enviar(texto); self.listo()
    def habla(self): return self.pg.evaluate("window.__habla")
    def test_boton_escuchar_lee_con_voz_en_espanol(self):
        self.abrir(init=VOZ_FALSA); self.contestar(); self.assertEqual(self.pg.locator(".act .lis").inner_text(), "Escuchar")
        self.pg.click(".act .lis"); h = self.habla()
        self.assertEqual(h[0]["voice"], "Sabina"); self.assertEqual(h[0]["lang"], "es-MX"); self.assertIn("Objetivo", h[0]["text"]); self.assertEqual(self.pg.locator(".act .lis").inner_text(), "Detener")
    def test_al_terminar_vuelve_a_escuchar_y_detener_cancela(self):
        self.abrir(init=VOZ_FALSA); self.contestar(); self.pg.click(".act .lis"); self.pg.evaluate("window.__u.onend()")
        self.assertEqual(self.pg.locator(".act .lis").inner_text(), "Escuchar")
        self.pg.click(".act .lis"); self.pg.click(".act .lis"); self.assertEqual(self.pg.locator(".act .lis").inner_text(), "Escuchar"); self.assertGreaterEqual(self.pg.evaluate("window.__cancel"), 1)
    def test_lee_el_texto_editado(self):
        self.abrir(init=VOZ_FALSA); self.contestar(); self.pg.click(".act .ed"); self.pg.locator("#chat .r").fill("TEXTO NUEVO"); self.pg.click(".act .ed"); self.pg.click(".act .lis")
        self.assertEqual(self.habla()[0]["text"], "TEXTO NUEVO")
    def test_velocidad_se_aplica(self):
        self.abrir(init=VOZ_FALSA); self.menu(); self.barra("o11", 1.5); self.aplicar(); self.pg.click("#co"); self.contestar(); self.pg.click(".act .lis")
        self.assertEqual(self.habla()[0]["rate"], 1.5)
    def test_textos_largos_se_leen_por_trozos(self):
        self.abrir(init=VOZ_FALSA); largo = " ".join(f"Esta es la oración número {i} del prompt técnico." for i in range(20)); self.fake.script = lambda b, n: ok(largo)
        self.contestar(); self.pg.click(".act .lis"); self.assertLessEqual(len(self.habla()[0]["text"]), 200)
        for _ in range(60):
            if self.pg.locator(".act .lis").inner_text() == "Escuchar": break
            self.pg.evaluate("window.__u.onend()")
        self.assertGreater(len(self.habla()), 3); self.assertEqual(self.pg.locator(".act .lis").inner_text(), "Escuchar")
        self.assertEqual(" ".join(x["text"] for x in self.habla()).count("oración número"), 20)
    def test_una_sola_lectura_a_la_vez(self):
        self.abrir(init=VOZ_FALSA); self.contestar("uno"); self.contestar("dos"); b = self.pg.locator(".act .lis")
        b.nth(0).click(); b.nth(1).click(); self.assertEqual(b.nth(0).inner_text(), "Escuchar"); self.assertEqual(b.nth(1).inner_text(), "Detener")
    def test_sin_voz_en_el_navegador_no_hay_boton(self):
        self.abrir(init=SIN_VOZ); self.contestar(); self.assertEqual(self.pg.locator(".act .lis").count(), 0); self.assertEqual(self.pg.locator(".act .ed").count(), 1)
    def test_tres_botones_caben_en_pantalla_chica(self):
        self.abrir({"width": 320, "height": 640}, init=VOZ_FALSA); self.contestar()
        self.assertLessEqual(self.pg.evaluate("document.documentElement.scrollWidth"), 320)
        for s in [".act .ed", ".act .lis", ".act .go"]: b = self.pg.locator(s).bounding_box(); self.assertLessEqual(b["x"] + b["width"], 320, s)

if __name__ == "__main__":
    unittest.main(verbosity=2)
