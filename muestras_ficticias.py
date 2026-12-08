"""Casos de prueba 100 % ficticios (no contienen datos reales)."""

# Los cinco casos del código original, sin cambios.
MUESTRAS_ORIGINALES = [
    ("catalogo_temporada_2026.pdf", "Lista de precios pública y promociones de temporada."),
    ("manual_atencion_mostrador.docx", "Procedimiento interno para apertura y cierre de caja."),
    ("directorio_clientes_demo.csv", "Nombre de contacto, correo electrónico y teléfono de seguimiento."),
    ("respaldo_bd_ventas.sql", "Dump de base de datos y configuración de acceso."),
    ("notas_reunion_semanal.txt", "Pendientes generales del equipo."),
]

# Casos nuevos: ponen a prueba las mejoras (falsos positivos, prioridad, extensiones).
MUESTRAS_EXTRA = [
    ("secretaria_horarios_grupo_3B.docx", "Horario de la secretaría escolar para el ciclo 2026."),
    ("lista_contactos_demo.xlsx", "Hoja con nombres ficticios de contacto."),
    ("llaves_servidor_demo.pem", "Archivo de ejemplo sin contenido real."),
    ("folleto_promocion_navidad.pdf", "Folleto con promociones abiertas al público."),
    ("catalogo_clientes_2026.pdf", "Catálogo con lista de clientes frecuentes."),
]

MUESTRAS_PRUEBA = MUESTRAS_ORIGINALES + MUESTRAS_EXTRA
