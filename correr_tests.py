"""Corre todas las pruebas. Uso:  py correr_tests.py
Siempre corre las del servidor; las de la interfaz solo si tienes Playwright instalado."""
import sys, unittest, importlib.util, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
mods = ["pruebas.test_backend"]
if importlib.util.find_spec("playwright"): mods.append("pruebas.test_frontend")
else: print("(Sin Playwright: se omiten las pruebas de la interfaz. Para activarlas: pip install playwright && playwright install chromium)")
r = unittest.TextTestRunner(verbosity=1).run(unittest.TestLoader().loadTestsFromNames(mods))
sys.exit(0 if r.wasSuccessful() else 1)
