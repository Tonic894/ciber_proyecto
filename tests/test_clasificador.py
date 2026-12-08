"""Pruebas automáticas. Ejecutar:  python -m unittest discover -s tests -v"""

import csv
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from clasificador import (ErrorDeReporte, ErrorDeValidacion, Inventario, LEVELS,  # noqa: E402
                          clasificar_recurso, detectar_datos_prohibidos, exportar_reportes,
                          recomendaciones_para, reporte_csv_texto, resumen_estadistico)
from muestras_ficticias import MUESTRAS_EXTRA, MUESTRAS_ORIGINALES  # noqa: E402


class TestCasosOriginales(unittest.TestCase):
    """Los cinco casos del código original deben mantener su resultado esperado."""

    ESPERADO = ["PUBLICO", "INTERNO", "CONFIDENCIAL", "CRITICO", "INTERNO"]

    def test_cinco_casos(self):
        for (nombre, texto), esperado in zip(MUESTRAS_ORIGINALES, self.ESPERADO):
            with self.subTest(nombre=nombre):
                self.assertEqual(clasificar_recurso(nombre, texto).nivel, esperado)


class TestMejoras(unittest.TestCase):
    def test_sin_falsos_positivos_por_subcadena(self):
        self.assertEqual(clasificar_recurso("secretaria_horarios.docx").nivel, "INTERNO")
        self.assertEqual(clasificar_recurso("surfcamp_info.txt", "Programa de verano").nivel, "INTERNO")

    def test_acentos_y_plurales(self):
        self.assertEqual(clasificar_recurso("a.txt", "Teléfono de contacto").nivel, "CONFIDENCIAL")
        self.assertEqual(clasificar_recurso("a.txt", "lista de correos").nivel, "CONFIDENCIAL")
        self.assertEqual(clasificar_recurso("mi_contraseña.txt").nivel, "CRITICO")

    def test_palabra_clave_compuesta(self):
        self.assertEqual(clasificar_recurso("config.txt", "guarda la api_key del servicio").nivel, "CRITICO")

    def test_prioridad_critico_gana(self):
        r = clasificar_recurso("catalogo_clientes.pdf", "clientes")       # PUBLICO + CONFIDENCIAL
        self.assertEqual(r.nivel, "CONFIDENCIAL")
        r = clasificar_recurso("catalogo_publico.pdf", "respaldo de clientes")
        self.assertEqual(r.nivel, "CRITICO")

    def test_nombre_y_contenido_se_distinguen_en_el_motivo(self):
        r = clasificar_recurso("manual.docx", "incluye factura")
        self.assertEqual(r.nivel, "CONFIDENCIAL")
        self.assertIn("contenido", r.motivo)

    def test_extensiones_criticas(self):
        self.assertEqual(clasificar_recurso("servidor.pem").nivel, "CRITICO")

    def test_defecto_interno(self):
        self.assertEqual(clasificar_recurso("cosa.xyz").nivel, "INTERNO")
        self.assertIn("precaución", clasificar_recurso("cosa.xyz").motivo)

    def test_muestras_extra(self):
        esperado = ["INTERNO", "CONFIDENCIAL", "CRITICO", "PUBLICO", "CONFIDENCIAL"]
        for (nombre, texto), nivel in zip(MUESTRAS_EXTRA, esperado):
            with self.subTest(nombre=nombre):
                self.assertEqual(clasificar_recurso(nombre, texto).nivel, nivel)

    def test_recomendaciones_por_nivel(self):
        for nivel in LEVELS:
            self.assertGreaterEqual(len(recomendaciones_para(nivel)), 4)


class TestValidacion(unittest.TestCase):
    def test_entradas_invalidas(self):
        for malo in ("", "   ", None, 123, "a" * 256, "arch\x00ivo.txt"):
            with self.subTest(malo=malo):
                with self.assertRaises(ErrorDeValidacion):
                    clasificar_recurso(malo)

    def test_descripcion_larga(self):
        with self.assertRaises(ErrorDeValidacion):
            clasificar_recurso("a.txt", "x" * 1001)

    def test_rechaza_credenciales_y_datos_bancarios(self):
        casos = ["password: Hunter2", "contraseña = abc123", "api_key=ZZZ",
                 "-----BEGIN RSA PRIVATE KEY-----", "tarjeta 4111 1111 1111 1111",
                 "cuenta 012345678901234567"]
        for texto in casos:
            with self.subTest(texto=texto):
                self.assertTrue(detectar_datos_prohibidos(texto))
                with self.assertRaises(ErrorDeValidacion):
                    clasificar_recurso("a.txt", texto)

    def test_no_rechaza_descripciones_normales(self):
        self.assertEqual(detectar_datos_prohibidos("Lista de contraseñas del sistema (sin valores)"), [])
        self.assertEqual(detectar_datos_prohibidos("Ciclo 2026, grupo 3B, 45 alumnos"), [])


class TestInventario(unittest.TestCase):
    def setUp(self):
        self.inv = Inventario()

    def test_registrar_y_ids(self):
        a = self.inv.registrar("a.pdf", "folleto")
        b = self.inv.registrar("b.csv")
        self.assertEqual((a.id, b.id, len(self.inv)), (1, 2, 2))

    def test_cambio_manual_requiere_justificacion(self):
        r = self.inv.registrar("notas.txt")                       # INTERNO
        with self.assertRaises(ErrorDeValidacion):
            self.inv.modificar_nivel(r.id, "CONFIDENCIAL", "")
        self.inv.modificar_nivel(r.id, "CONFIDENCIAL", "Contiene datos de alumnos")
        self.assertEqual(r.nivel, "CONFIDENCIAL")
        self.assertTrue(r.modificado_manualmente)
        self.assertEqual(r.nivel_automatico, "INTERNO")

    def test_volver_al_nivel_automatico_quita_marca(self):
        r = self.inv.registrar("notas.txt", nivel_manual="CRITICO", justificacion="Decisión del director")
        self.inv.modificar_nivel(r.id, "INTERNO", "")
        self.assertFalse(r.modificado_manualmente)

    def test_nivel_invalido_y_id_inexistente(self):
        r = self.inv.registrar("notas.txt")
        with self.assertRaises(ErrorDeValidacion):
            self.inv.modificar_nivel(r.id, "SECRETO", "justificación larga")
        with self.assertRaises(ErrorDeValidacion):
            self.inv.eliminar(99)

    def test_eliminar_y_estadisticas(self):
        self.inv.registrar("a.pdf", "folleto")
        self.inv.registrar("b.csv")
        r = self.inv.registrar("c.sql")
        self.inv.eliminar(r.id)
        est = self.inv.estadisticas()
        self.assertEqual(est["total"], 2)
        self.assertEqual(est["conteo"], {"PUBLICO": 1, "INTERNO": 0, "CONFIDENCIAL": 1, "CRITICO": 0})

    def test_estadisticas_vacias(self):
        est = resumen_estadistico([])
        self.assertEqual(est["total"], 0)
        self.assertEqual(set(est["conteo"]), set(LEVELS))


class TestReportes(unittest.TestCase):
    def setUp(self):
        self.inv = Inventario()
        self.inv.registrar("directorio_clientes_demo.csv", "correo y teléfono")
        self.inv.registrar("=HYPERLINK(1).txt", "x")

    def test_exportar_csv_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            csv_p, json_p = exportar_reportes(self.inv.listar(), os.path.join(tmp, "rep"))
            with csv_p.open(encoding="utf-8-sig", newline="") as f:
                filas = list(csv.DictReader(f))
            datos = json.loads(json_p.read_text(encoding="utf-8"))
            self.assertEqual(len(filas), 2)
            self.assertEqual(len(datos), 2)
            self.assertEqual(datos[0]["nivel"], "CONFIDENCIAL")
            if os.name == "posix":
                self.assertEqual(oct(csv_p.stat().st_mode & 0o777), "0o600")
                self.assertEqual(oct(csv_p.parent.stat().st_mode & 0o777), "0o700")

    def test_csv_neutraliza_formulas(self):
        filas = list(csv.DictReader(reporte_csv_texto(self.inv.listar()).splitlines()))
        self.assertTrue(filas[1]["recurso"].startswith("'="))

    def test_exportar_vacio_falla(self):
        with self.assertRaises(ErrorDeValidacion):
            exportar_reportes([])

    def test_error_de_escritura(self):
        with tempfile.TemporaryDirectory() as tmp:
            archivo = Path(tmp) / "es_un_archivo"
            archivo.write_text("x")
            with self.assertRaises(ErrorDeReporte):
                exportar_reportes(self.inv.listar(), str(archivo))


if __name__ == "__main__":
    unittest.main()
