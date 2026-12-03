#!/usr/bin/env python3
"""Ollama Dev Lab - lanzador. Revisa requisitos, conecta con Ollama y abre la interfaz.
No necesita instalar paquetes de Python: solo usa la biblioteca estándar."""
import json, os, shutil, subprocess, sys, time, threading, webbrowser, urllib.request, urllib.error, socket
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

AQUI = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(AQUI, "config.json")
OLLAMA = "http://127.0.0.1:11434"
SISTEMA = ("Eres un arquitecto de software. Convierte la idea del usuario en un prompt técnico "
           "para un agente de código. Responde en español con estas secciones, sin relleno: "
           "Objetivo, Stack, Módulos, Estructura de carpetas, Criterios de aceptación.")

def preguntar(texto, defecto=""):
    r = input(f"{texto}" + (f" [{defecto}]" if defecto else "") + ": ").strip()
    return r or defecto

def si_no(texto, defecto=True):
    r = input(f"{texto} [{'S/n' if defecto else 's/N'}]: ").strip().lower()
    return defecto if not r else r.startswith(("s", "y"))

def http_json(url, datos=None, timeout=10):
    req = urllib.request.Request(url, method="POST" if datos is not None else "GET",
                                 data=json.dumps(datos).encode() if datos is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))

def buscar_ollama():
    ruta = shutil.which("ollama")
    if ruta: return ruta
    local = os.environ.get("LOCALAPPDATA", "")
    cand = os.path.join(local, "Programs", "Ollama", "ollama.exe")
    return cand if os.path.exists(cand) else None

def ollama_vivo():
    try: http_json(OLLAMA + "/api/tags", timeout=3); return True
    except Exception: return False

def modelos_instalados():
    try: return [m["name"] for m in http_json(OLLAMA + "/api/tags", timeout=5).get("models", [])]
    except Exception: return []

def asegurar_ollama():
    exe = buscar_ollama()
    while not exe:
        print("\n[!] No encuentro Ollama en tu computadora.")
        print("    Descárgalo e instálalo desde https://ollama.com/download y vuelve aquí.")
        if not si_no("¿Ya lo instalaste? (n = salir)"): sys.exit(0)
        exe = buscar_ollama()
    print(f"[ok] Ollama encontrado: {exe}")
    if not ollama_vivo():
        print("[..] Ollama no está corriendo, intentando iniciarlo...")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
        for _ in range(20):
            if ollama_vivo(): break
            time.sleep(1)
    if not ollama_vivo():
        print("[!] No pude conectar con Ollama en", OLLAMA); sys.exit(1)
    print("[ok] Ollama responde.")
    return exe

def elegir_modelo(exe, etiqueta, palabra, sugerido, opcional=False):
    inst = modelos_instalados()
    coinc = [m for m in inst if palabra in m.lower()]
    if coinc:
        print(f"\nModelos de {etiqueta} instalados: {', '.join(coinc)}")
        return preguntar(f"Modelo de {etiqueta} a usar", coinc[0])
    print(f"\nNo tienes ningún modelo de {etiqueta} instalado.")
    if opcional and not si_no(f"¿Quieres configurar {etiqueta} ahora?", False): return ""
    nombre = preguntar(f"Nombre del modelo de {etiqueta} (con 16 GB de RAM conviene uno de ~7B)", sugerido)
    if si_no(f"¿Descargar '{nombre}' ahora con ollama pull? (puede tardar y pesar varios GB)"):
        subprocess.call([exe, "pull", nombre])
    return nombre

def configurar():
    if os.path.exists(CONFIG) and si_no("Encontré una configuración guardada. ¿Usarla?"):
        with open(CONFIG, encoding="utf-8") as f: return json.load(f)
    print("=== Revisión de requisitos ===")
    if sys.version_info < (3, 8):
        print("[!] Necesitas Python 3.8 o más nuevo."); sys.exit(1)
    print(f"[ok] Python {sys.version.split()[0]}")
    exe = asegurar_ollama()
    cfg = {"qwen": elegir_modelo(exe, "Qwen", "qwen", "qwen2.5-coder:7b"),
           "deepseek": elegir_modelo(exe, "DeepSeek", "deepseek", "deepseek-r1:7b", opcional=True)}
    print("\nOpenCode:", "[ok] encontrado" if shutil.which("opencode") else "[!] no está en el PATH (lo conectamos en la siguiente etapa)")
    proy = preguntar("Carpeta del proyecto donde trabajará OpenCode", os.getcwd())
    cfg["proyecto"] = proy if os.path.isdir(proy) else os.getcwd()
    with open(CONFIG, "w", encoding="utf-8") as f: json.dump(cfg, f, indent=2, ensure_ascii=False)
    print("[ok] Configuración guardada en config.json")
    return cfg

def hacer_handler(cfg):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _json(self, d, code=200):
            b = json.dumps(d, ensure_ascii=False).encode("utf-8")
            self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self):
            if self.path in ("/", "/index.html"):
                with open(os.path.join(AQUI, "index.html"), "rb") as f: b = f.read()
                self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
            elif self.path == "/api/status":
                self._json({"ok": ollama_vivo(), "modelos": modelos_instalados(), "config": cfg})
            else: self._json({"ok": False}, 404)
        def stream_chat(self, cfg, d):
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control", "no-cache"); self.end_headers()
            try:
                for ev in chat_stream(cfg, d):
                    self.wfile.write((json.dumps(ev, ensure_ascii=False) + "\n").encode("utf-8")); self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
        def do_POST(self):
            try:
                d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            except Exception:
                return self._json({"ok": False, "error": "Petición inválida."}, 400)
            if self.path == "/api/chat": return self.stream_chat(cfg, d)
            if self.path == "/api/opencode":
                return self._json({"ok": False, "error": "La conexión con OpenCode se construye en la siguiente etapa, cuando tengamos las especificaciones técnicas."})
            self._json({"ok": False}, 404)
    return H

def chat_stream(cfg, d):
    """Pide la respuesta a Ollama en streaming y la va entregando pedazo a pedazo."""
    ia = d.get("ai", "Qwen")
    if ia == "Claude Code":
        yield {"error": "Claude Code aún no está conectado. Por ahora usa Qwen o DeepSeek."}; return
    modelo = cfg.get("qwen") if ia == "Qwen" else cfg.get("deepseek")
    if not modelo:
        yield {"error": f"No hay modelo configurado para {ia}. Borra config.json y vuelve a abrir iniciar.py."}; return
    tokens = int(d.get("tokens", 1024))
    extra = {1: " Sé muy breve: solo viñetas cortas.", 3: " Sé muy detallado y explica cada decisión técnica."}.get(int(d.get("detalle", 2)), "")
    base = {"model": modelo, "stream": True, "keep_alive": "15m",
            "messages": [{"role": "system", "content": SISTEMA + extra}, {"role": "user", "content": str(d.get("text", ""))}],
            "options": {"num_predict": tokens, "temperature": float(d.get("temperature", 0.4)),
                        "top_p": float(d.get("top_p", 0.9)), "top_k": int(d.get("top_k", 40)),
                        "repeat_penalty": float(d.get("repeat", 1.1)),
                        "num_ctx": min(max(int(d.get("ctx", 4096)), tokens + 512), 32768)}}
    limite = time.time() + max(1, int(d.get("timeout", 10))) * 60
    hubo_texto = pensando = False
    for intento in (0, 1):
        cuerpo = dict(base)
        if intento == 0: cuerpo["think"] = bool(int(d.get("think", 0)))   # razonamiento apagado por defecto
        req = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(cuerpo).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=900) as r:
                for linea in r:
                    if time.time() > limite:
                        yield {"c": "\n\n[Se alcanzó el tiempo límite configurado]"}; hubo_texto = True; break
                    if not linea.strip(): continue
                    j = json.loads(linea.decode("utf-8"))
                    if j.get("error"):
                        yield {"error": "Ollama dice: " + str(j["error"])}; return
                    m = j.get("message", {})
                    if m.get("thinking"): pensando = True; yield {"think": True}
                    if m.get("content"): hubo_texto = True; yield {"c": m["content"]}
                    if j.get("done"): break
            break
        except urllib.error.HTTPError as e:
            if e.code == 400 and intento == 0: continue
            yield {"error": f"Ollama respondió {e.code}. ¿El modelo '{modelo}' está descargado? Prueba: ollama pull {modelo}"}; return
        except Exception as e:
            yield {"error": f"No pude hablar con Ollama: {e}. Si dice 'timed out', el modelo es muy pesado para tu equipo: prueba uno más pequeño (ej. qwen2.5-coder:3b)."}; return
    if not hubo_texto:
        yield {"error": ("El modelo se quedó pensando y se acabaron los tokens antes de responder. Sube los tokens máximos (ej. 4096) o usa un modelo sin razonamiento."
                         if pensando else "El modelo no devolvió texto. Prueba en una terminal: ollama run " + modelo)}
    yield {"done": True}

def chat(cfg, d):
    ia = d.get("ai", "Qwen")
    if ia == "Claude Code":
        return {"ok": False, "error": "Claude Code aún no está conectado. Por ahora usa Qwen o DeepSeek."}
    modelo = cfg.get("qwen") if ia == "Qwen" else cfg.get("deepseek")
    if not modelo:
        return {"ok": False, "error": f"No hay modelo configurado para {ia}. Borra config.json y vuelve a abrir iniciar.py."}
    cuerpo = {"model": modelo, "stream": False,
              "messages": [{"role": "system", "content": SISTEMA}, {"role": "user", "content": str(d.get("text", ""))}],
              "options": {"num_predict": int(d.get("tokens", 4096)), "temperature": float(d.get("temperature", 0.4))}}
    try:
        r = http_json(OLLAMA + "/api/chat", cuerpo, timeout=max(60, int(d.get("timeout", 10)) * 60))
        texto = r.get("message", {}).get("content", "").strip()
        if "</think>" in texto: texto = texto.split("</think>")[-1].strip()
        return {"ok": True, "text": texto or "(respuesta vacía)"}
    except urllib.error.HTTPError as e:
        return {"ok": False, "error": f"Ollama respondió {e.code}. ¿El modelo '{modelo}' está descargado?"}
    except Exception as e:
        return {"ok": False, "error": f"No pude hablar con Ollama: {e}"}

def puerto_libre(p=8765):
    while True:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", p)) != 0: return p
        p += 1

def main():
    print("=== Ollama Dev Lab ===")
    cfg = configurar()
    puerto = puerto_libre()
    srv = ThreadingHTTPServer(("127.0.0.1", puerto), hacer_handler(cfg))
    url = f"http://127.0.0.1:{puerto}"
    print(f"\n[ok] Listo. Abriendo {url}  (Ctrl+C para cerrar)")
    threading.Timer(1, lambda: webbrowser.open(url)).start()
    try: srv.serve_forever()
    except KeyboardInterrupt: print("\nCerrado.")

if __name__ == "__main__":
    main()
