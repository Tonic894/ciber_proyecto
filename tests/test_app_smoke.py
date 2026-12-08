"""Prueba de humo de la interfaz Streamlit (se omite si Streamlit no está instalado)."""
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

try:
    from streamlit.testing.v1 import AppTest
except ImportError:  # pragma: no cover
    AppTest = None


@unittest.skipIf(AppTest is None, "Streamlit no instalado")
class TestAppHumo(unittest.TestCase):
    def nueva(self):
        return AppTest.from_file(str(RAIZ / "app.py"), default_timeout=30).run()

    def test_arranca_sin_errores(self):
        at = self.nueva()
        self.assertFalse(at.exception)

    def test_cargar_muestras_actualiza_inventario(self):
        at = self.nueva()
        at.sidebar.button[0].click().run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.session_state["inventario"]), 10)

    def test_detectar_y_guardar(self):
        at = self.nueva()
        at.text_input[0].set_value("directorio_clientes_demo.csv")
        at.text_area[0].set_value("correo y teléfono")
        at.button[0].click().run()                       # Detectar clasificación
        self.assertEqual(at.session_state["vista_previa"].nivel, "CONFIDENCIAL")
        guardar = [b for b in at.button if "Guardar" in b.label][0]
        guardar.click().run()
        self.assertEqual(len(at.session_state["inventario"]), 1)

    def test_rechaza_credencial(self):
        at = self.nueva()
        at.text_input[0].set_value("config.txt")
        at.text_area[0].set_value("password: Hunter2")
        at.button[0].click().run()
        self.assertTrue(at.error)
        self.assertIsNone(at.session_state["vista_previa"])


if __name__ == "__main__":
    unittest.main()
