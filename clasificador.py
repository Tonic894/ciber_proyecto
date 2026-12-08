"""
ClasificaData - Núcleo de clasificación de información (uso defensivo y educativo).

Este módulo conserva la lógica del código original (diccionario POLITICAS,
dataclass ClasificacionResultado, clasificar_recurso y exportar_reportes) y le
agrega: coincidencia por palabras completas, normalización de acentos,
análisis separado de nombre y contenido, inventario con revisión manual,
estadísticas, validación de entradas y reportes protegidos.

IMPORTANTE (límites):
  * La clasificación automática es una AYUDA basada en reglas simples. NO
    detecta todos los datos sensibles y debe ser revisada por una persona.
  * El programa NO escanea equipos ni carpetas: solo analiza lo que la persona
    escribe a mano. Nunca envía información a servidores externos.
  * Rechaza (no clasifica ni guarda) texto que parezca una contraseña real,
    una clave privada o un número de tarjeta/cuenta bancaria.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import unicodedata
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# 1. Niveles y políticas
# ---------------------------------------------------------------------------

# Orden de menor a mayor criticidad. El índice sirve como "prioridad".
LEVELS = ("PUBLICO", "INTERNO", "CONFIDENCIAL", "CRITICO")
PRIORIDAD = {nivel: i for i, nivel in enumerate(LEVELS)}

# Se conserva la estructura original (palabras_clave, extensiones, accion) y se
# agregan "descripcion" y "recomendaciones" (medidas específicas por nivel).
POLITICAS: Dict[str, dict] = {
    "CRITICO": {
        "descripcion": "Su filtración o pérdida causaría daño grave: acceso a sistemas, "
                       "fraude o paro de la operación.",
        "palabras_clave": [
            "password", "passwd", "secret", "secreto", "api_key", "private_key",
            "backup", "respaldo", "nomina", "clave_sat", "contrasena",
        ],
        "extensiones": {".pem", ".key", ".pfx", ".sql", ".bak", ".env"},
        "accion": "Cifrar en reposo y tránsito, restringir acceso estricto y mantener "
                  "respaldo offline (3-2-1).",
        "recomendaciones": [
            "Cifrar el archivo en reposo y en tránsito (por ejemplo, contenedor cifrado).",
            "Acceso solo para personas autorizadas expresamente, con autenticación en dos pasos.",
            "Guardar respaldos con la regla 3-2-1, incluyendo una copia offline.",
            "Nunca enviar por correo, mensajería ni nubes públicas.",
            "Registrar quién accede y revisar esos accesos periódicamente.",
        ],
    },
    "CONFIDENCIAL": {
        "descripcion": "Contiene datos personales o comerciales privados; su difusión "
                       "afectaría a personas o a la organización.",
        "palabras_clave": [
            "cliente", "clientes", "curp", "rfc", "telefono", "correo",
            "contrato", "factura", "cotizacion_privada", "historial",
        ],
        "extensiones": {".xlsx", ".csv"},
        "accion": "Restringir por rol, evitar envío por canales no cifrados y aplicar "
                  "control de acceso.",
        "recomendaciones": [
            "Restringir el acceso por rol (solo quien lo necesita para su trabajo).",
            "Evitar enviarlo por canales no cifrados; preferir enlaces con permisos.",
            "Proteger con contraseña de apertura o cifrado cuando se comparta.",
            "Conservar solo el tiempo necesario y borrar de forma segura después.",
            "Informar a las personas sobre el uso de sus datos (aviso de privacidad).",
        ],
    },
    "INTERNO": {
        "descripcion": "Útil para la operación diaria; no es sensible, pero no debe "
                       "salir de la organización.",
        "palabras_clave": [
            "manual", "procedimiento", "inventario", "horario", "borrador", "minuta",
        ],
        "extensiones": {".docx", ".pptx", ".md"},
        "accion": "Compartir solo dentro de la organización; no publicar en sitios o "
                  "redes abiertas.",
        "recomendaciones": [
            "Compartir solo dentro de la organización (correo o carpeta institucional).",
            "No publicar en redes sociales ni en sitios abiertos.",
            "Mantener versiones y respaldo periódico.",
            "Revisar antes de enviar a terceros por si contiene datos que suban de nivel.",
        ],
    },
    "PUBLICO": {
        "descripcion": "Información pensada para difusión abierta; su publicación "
                       "no genera riesgo.",
        "palabras_clave": [
            "catalogo", "promocion", "publico", "menu", "aviso", "folleto",
        ],
        "extensiones": {".pdf", ".png", ".jpg", ".jpeg", ".html"},
        "accion": "Apto para difusión pública previa validación de que no incluya datos "
                  "personales o internos.",
        "recomendaciones": [
            "Revisar que no incluya datos personales, internos ni metadatos ocultos.",
            "Publicar solo desde canales oficiales de la organización.",
            "Conservar una versión original protegida contra modificaciones.",
            "Vigilar que nadie altere el contenido ya publicado.",
        ],
    },
}

ICONOS = {"PUBLICO": "🟢", "INTERNO": "🟡", "CONFIDENCIAL": "🟠", "CRITICO": "🔴"}

# Límites de validación
MAX_NOMBRE = 255
MAX_DESCRIPCION = 1000
MIN_JUSTIFICACION = 10


# ---------------------------------------------------------------------------
# 2. Errores y modelo de datos
# ---------------------------------------------------------------------------

class ErrorDeValidacion(ValueError):
    """Entrada no válida o no permitida (mensaje apto para mostrarse a la persona)."""


class ErrorDeReporte(Exception):
    """No se pudo generar o guardar un reporte."""


@dataclass
class ClasificacionResultado:
    # Campos originales (se conservan)
    recurso: str
    nivel: str                      # nivel FINAL (puede haber sido ajustado a mano)
    motivo: str
    accion_recomendada: str
    fecha_evaluacion: str
    # Campos nuevos
    descripcion: str = ""
    nivel_automatico: str = ""      # lo que propuso el programa
    modificado_manualmente: bool = False
    justificacion_manual: str = ""
    id: int = 0                     # lo asigna el inventario

    def __post_init__(self) -> None:
        if not self.nivel_automatico:
            self.nivel_automatico = self.nivel


# ---------------------------------------------------------------------------
# 3. Normalización y coincidencia de palabras clave
# ---------------------------------------------------------------------------

def normalizar(texto: str) -> str:
    """Minúsculas y sin acentos: 'Teléfono' -> 'telefono', 'contraseña' -> 'contrasena'."""
    descompuesto = unicodedata.normalize("NFKD", texto)
    sin_acentos = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return sin_acentos.lower()


def tokenizar(texto: str) -> List[str]:
    """Divide en palabras (letras/números). '_', '-', '.', '/' y espacios separan."""
    return re.findall(r"[a-z0-9]+", normalizar(texto))


def _coincide_token(token: str, clave: str) -> bool:
    """Palabra completa, admitiendo plural simple (cliente/clientes, correo/correos)."""
    return token in (clave, clave + "s", clave + "es")


def _contiene_frase(tokens: List[str], frase: Tuple[str, ...]) -> bool:
    """¿Aparece la frase (una o varias palabras seguidas) en la lista de tokens?"""
    n = len(frase)
    for i in range(len(tokens) - n + 1):
        if all(_coincide_token(tokens[i + j], frase[j]) for j in range(n)):
            return True
    return False


def _buscar_palabras_clave(texto: str, nivel: str) -> List[str]:
    """Palabras clave del nivel presentes en el texto (como palabras completas).

    Esto evita falsos positivos del código original, que usaba 'kw in texto':
    p. ej. 'secret' dentro de 'secretaria' o 'rfc' dentro de 'perfecto'.
    """
    tokens = tokenizar(texto)
    encontradas = []
    for kw in POLITICAS[nivel]["palabras_clave"]:
        frase = tuple(tokenizar(kw))          # 'api_key' -> ('api', 'key')
        if frase and _contiene_frase(tokens, frase):
            encontradas.append(kw)
    return encontradas


# ---------------------------------------------------------------------------
# 4. Validación de entradas y protección contra datos prohibidos
# ---------------------------------------------------------------------------

_CTRL_NOMBRE = re.compile(r"[\x00-\x1f\x7f]")
_CTRL_TEXTO = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")  # permite \n y \t

# (patrón, descripción). Se aplican sobre texto normalizado (sin acentos).
_PATRONES_PROHIBIDOS = [
    (re.compile(r"-----begin [a-z ]*private key-----"),
     "parece contener una clave privada"),
    (re.compile(r"\b(password|passwd|pwd|contrasena|secret|secreto|api[_ -]?key|token)"
                r"\s*[:=]\s*\S+"),
     "parece contener una contraseña, token o clave con su valor"),
    (re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)"),
     "parece contener un número de tarjeta o de cuenta bancaria"),
]


def detectar_datos_prohibidos(texto: str) -> List[str]:
    """Lista de motivos por los que el texto no debe registrarse (vacía si está bien)."""
    normal = normalizar(texto)
    return [msg for patron, msg in _PATRONES_PROHIBIDOS if patron.search(normal)]


def validar_nombre(nombre: object) -> str:
    if not isinstance(nombre, str):
        raise ErrorDeValidacion("El nombre del recurso debe ser texto.")
    nombre = nombre.strip()
    if not nombre:
        raise ErrorDeValidacion("El nombre del recurso no puede estar vacío.")
    if len(nombre) > MAX_NOMBRE:
        raise ErrorDeValidacion(f"El nombre excede {MAX_NOMBRE} caracteres.")
    if _CTRL_NOMBRE.search(nombre):
        raise ErrorDeValidacion("El nombre contiene caracteres de control no permitidos.")
    return nombre


def validar_descripcion(descripcion: object) -> str:
    if descripcion is None:
        return ""
    if not isinstance(descripcion, str):
        raise ErrorDeValidacion("La descripción debe ser texto.")
    descripcion = descripcion.strip()
    if len(descripcion) > MAX_DESCRIPCION:
        raise ErrorDeValidacion(f"La descripción excede {MAX_DESCRIPCION} caracteres.")
    if _CTRL_TEXTO.search(descripcion):
        raise ErrorDeValidacion("La descripción contiene caracteres de control no permitidos.")
    return descripcion


def validar_nivel(nivel: object) -> str:
    if not isinstance(nivel, str) or nivel.strip().upper() not in LEVELS:
        raise ErrorDeValidacion(f"Nivel no válido. Opciones: {', '.join(LEVELS)}.")
    return nivel.strip().upper()


def validar_entrada(nombre: object, descripcion: object = "") -> Tuple[str, str]:
    """Valida nombre y descripción y rechaza datos que no deben almacenarse."""
    nombre = validar_nombre(nombre)
    descripcion = validar_descripcion(descripcion)
    motivos = detectar_datos_prohibidos(f"{nombre}\n{descripcion}")
    if motivos:
        raise ErrorDeValidacion(
            "Entrada rechazada: " + "; ".join(motivos) + ". Esta herramienta no registra "
            "credenciales, claves ni datos bancarios: describe el recurso sin incluirlos."
        )
    return nombre, descripcion


# ---------------------------------------------------------------------------
# 5. Clasificación automática
# ---------------------------------------------------------------------------

def recomendaciones_para(nivel: str) -> List[str]:
    """Medidas de seguridad específicas del nivel indicado."""
    return list(POLITICAS[validar_nivel(nivel)]["recomendaciones"])


def clasificar_recurso(nombre_o_ruta: str, contenido_muestra: str = "") -> ClasificacionResultado:
    """Clasifica un recurso por su nombre y por una muestra/descripción de su contenido.

    Se evalúa de MAYOR a MENOR criticidad y se devuelve el primer nivel con
    evidencia, de modo que CRITICO siempre gana (no se subclasifica).
    """
    nombre_o_ruta, contenido_muestra = validar_entrada(nombre_o_ruta, contenido_muestra)
    ext = Path(nombre_o_ruta).suffix.lower()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    for nivel in reversed(LEVELS):                       # CRITICO -> PUBLICO
        reglas = POLITICAS[nivel]
        kw_nombre = _buscar_palabras_clave(nombre_o_ruta, nivel)
        kw_contenido = _buscar_palabras_clave(contenido_muestra, nivel)
        coincidencia_ext = ext in reglas["extensiones"]

        # Regla original: la extensión solo cuenta como evidencia en CRITICO y
        # CONFIDENCIAL (un .pdf o .docx por sí solo no basta para PUBLICO/INTERNO).
        if kw_nombre or kw_contenido or (coincidencia_ext and nivel in ("CRITICO", "CONFIDENCIAL")):
            motivos = []
            if kw_nombre:
                motivos.append(f"palabras clave en el nombre: {', '.join(kw_nombre)}")
            if kw_contenido:
                motivos.append(f"palabras clave en el contenido: {', '.join(kw_contenido)}")
            if coincidencia_ext:
                motivos.append(f"extensión '{ext}'")
            return ClasificacionResultado(
                recurso=nombre_o_ruta, nivel=nivel, motivo="; ".join(motivos),
                accion_recomendada=reglas["accion"], fecha_evaluacion=ahora,
                descripcion=contenido_muestra,
            )

    # Sin coincidencias: INTERNO por precaución (principio de mínimo privilegio).
    return ClasificacionResultado(
        recurso=nombre_o_ruta, nivel="INTERNO",
        motivo="sin coincidencia explícita; asignado por precaución",
        accion_recomendada=POLITICAS["INTERNO"]["accion"], fecha_evaluacion=ahora,
        descripcion=contenido_muestra,
    )


# ---------------------------------------------------------------------------
# 6. Inventario con revisión manual
# ---------------------------------------------------------------------------

def _validar_justificacion(justificacion: str) -> str:
    justificacion = (justificacion or "").strip()
    if len(justificacion) < MIN_JUSTIFICACION:
        raise ErrorDeValidacion(
            f"Para cambiar el nivel automático escribe una justificación "
            f"(mínimo {MIN_JUSTIFICACION} caracteres)."
        )
    if len(justificacion) > MAX_DESCRIPCION or _CTRL_TEXTO.search(justificacion):
        raise ErrorDeValidacion("La justificación no es válida.")
    if detectar_datos_prohibidos(justificacion):
        raise ErrorDeValidacion("La justificación no debe contener credenciales ni datos bancarios.")
    return justificacion


class Inventario:
    """Lista en memoria de recursos clasificados (no escribe nada en disco)."""

    def __init__(self) -> None:
        self._items: List[ClasificacionResultado] = []
        self._siguiente_id = 1

    def __len__(self) -> int:
        return len(self._items)

    def listar(self) -> List[ClasificacionResultado]:
        return list(self._items)

    def _buscar(self, id_: int) -> ClasificacionResultado:
        for item in self._items:
            if item.id == id_:
                return item
        raise ErrorDeValidacion(f"No existe un recurso con id {id_}.")

    def registrar(self, nombre: str, descripcion: str = "",
                  nivel_manual: Optional[str] = None,
                  justificacion: str = "") -> ClasificacionResultado:
        """Clasifica, permite ajustar manualmente el nivel y guarda en el inventario."""
        res = clasificar_recurso(nombre, descripcion)
        if nivel_manual is not None:
            self._aplicar_nivel_manual(res, nivel_manual, justificacion)
        res.id = self._siguiente_id
        self._siguiente_id += 1
        self._items.append(res)
        return res

    def modificar_nivel(self, id_: int, nuevo_nivel: str, justificacion: str) -> ClasificacionResultado:
        """Cambia manualmente el nivel de un recurso ya registrado."""
        res = self._buscar(id_)
        self._aplicar_nivel_manual(res, nuevo_nivel, justificacion)
        return res

    @staticmethod
    def _aplicar_nivel_manual(res: ClasificacionResultado, nivel: str, justificacion: str) -> None:
        nivel = validar_nivel(nivel)
        if nivel == res.nivel_automatico:       # vuelve a lo automático: se quita la marca
            res.nivel, res.modificado_manualmente, res.justificacion_manual = nivel, False, ""
        else:
            res.justificacion_manual = _validar_justificacion(justificacion)
            res.nivel, res.modificado_manualmente = nivel, True
        res.accion_recomendada = POLITICAS[res.nivel]["accion"]
        if res.modificado_manualmente:
            res.motivo = (res.motivo.split(" | ajuste manual")[0]
                          + f" | ajuste manual: {res.nivel_automatico} -> {res.nivel}")

    def eliminar(self, id_: int) -> None:
        self._items.remove(self._buscar(id_))

    def vaciar(self) -> None:
        self._items.clear()

    def estadisticas(self) -> dict:
        return resumen_estadistico(self._items)


# ---------------------------------------------------------------------------
# 7. Estadísticas
# ---------------------------------------------------------------------------

def resumen_estadistico(resultados: List[ClasificacionResultado]) -> dict:
    """Cantidad y porcentaje de recursos por nivel (los cuatro niveles siempre aparecen)."""
    total = len(resultados)
    conteo = {nivel: 0 for nivel in LEVELS}
    for r in resultados:
        conteo[r.nivel] += 1
    return {
        "total": total,
        "conteo": conteo,
        "porcentaje": {n: (round(100 * c / total, 1) if total else 0.0) for n, c in conteo.items()},
        "modificados_manualmente": sum(1 for r in resultados if r.modificado_manualmente),
    }


def formatear_resumen(resumen: dict) -> str:
    """Resumen estadístico en texto para la consola."""
    lineas = [f"Total de recursos: {resumen['total']}"]
    for nivel in reversed(LEVELS):
        lineas.append(f"  {nivel:<13}: {resumen['conteo'][nivel]:>3}  ({resumen['porcentaje'][nivel]}%)")
    lineas.append(f"Ajustados manualmente: {resumen['modificados_manualmente']}")
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
# 8. Reportes CSV / JSON (protegidos)
# ---------------------------------------------------------------------------

CAMPOS_REPORTE = ["id", "recurso", "nivel", "nivel_automatico", "modificado_manualmente",
                  "justificacion_manual", "motivo", "accion_recomendada",
                  "descripcion", "fecha_evaluacion"]


def _neutralizar_celda(valor):
    """Evita 'inyección de fórmulas': Excel ejecuta celdas que empiezan con = + - @."""
    if isinstance(valor, str) and valor[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + valor
    return valor


def _filas(resultados: List[ClasificacionResultado]) -> List[dict]:
    return [{k: asdict(r)[k] for k in CAMPOS_REPORTE} for r in resultados]


def reporte_csv_texto(resultados: List[ClasificacionResultado]) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=CAMPOS_REPORTE, lineterminator="\n")
    writer.writeheader()
    for fila in _filas(resultados):
        writer.writerow({k: _neutralizar_celda(v) for k, v in fila.items()})
    return buffer.getvalue()


def reporte_json_texto(resultados: List[ClasificacionResultado]) -> str:
    return json.dumps(_filas(resultados), ensure_ascii=False, indent=2)


def exportar_reportes(resultados: List[ClasificacionResultado],
                      carpeta_salida: str = "reporte_clasificacion") -> Tuple[Path, Path]:
    """Guarda los reportes CSV y JSON con permisos restringidos (solo el usuario actual).

    En Windows los permisos POSIX tienen efecto limitado: protege además la
    carpeta con los permisos del sistema o con una unidad cifrada.
    """
    if not resultados:
        raise ErrorDeValidacion("No hay recursos clasificados que exportar.")
    salida = Path(carpeta_salida)
    csv_path = salida / "clasificacion_informacion.csv"
    json_path = salida / "clasificacion_informacion.json"
    try:
        salida.mkdir(parents=True, exist_ok=True)
        _chmod(salida, 0o700)
        # utf-8-sig: Excel en español muestra bien los acentos
        csv_path.write_text(reporte_csv_texto(resultados), encoding="utf-8-sig", newline="")
        json_path.write_text(reporte_json_texto(resultados), encoding="utf-8")
        _chmod(csv_path, 0o600)
        _chmod(json_path, 0o600)
    except OSError as e:
        raise ErrorDeReporte(f"No se pudieron guardar los reportes: {e}") from e
    return csv_path, json_path


def _chmod(ruta: Path, modo: int) -> None:
    try:
        os.chmod(ruta, modo)
    except OSError:
        pass  # sistemas de archivos sin permisos POSIX
