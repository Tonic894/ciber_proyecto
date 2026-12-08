"""Demostración por consola (equivale al main() del código original, mejorado)."""

from clasificador import (ErrorDeReporte, ErrorDeValidacion, Inventario, exportar_reportes,
                          formatear_resumen)
from muestras_ficticias import MUESTRAS_PRUEBA


def main() -> None:
    inventario = Inventario()
    for nombre, texto in MUESTRAS_PRUEBA:
        try:
            inventario.registrar(nombre, texto)
        except ErrorDeValidacion as e:
            print(f"[RECHAZADO] {nombre}: {e}")

    print("=== REPORTE DE CLASIFICACIÓN DE INFORMACIÓN ===\n")
    for r in inventario.listar():
        print(f"[{r.nivel}] {r.recurso}")
        print(f"  Motivo : {r.motivo}")
        print(f"  Acción : {r.accion_recomendada}\n")

    print("=== RESUMEN ESTADÍSTICO ===")
    print(formatear_resumen(inventario.estadisticas()))

    try:
        csv_path, json_path = exportar_reportes(inventario.listar())
        print(f"\nReportes guardados (permisos restringidos) en:\n  {csv_path}\n  {json_path}")
    except (ErrorDeReporte, ErrorDeValidacion) as e:
        print(f"\nNo se pudieron guardar los reportes: {e}")


if __name__ == "__main__":
    main()
