# ClasificaData — Sistema de clasificación de información en Python

Herramienta **defensiva y educativa** que ayuda a una pequeña empresa, escuela o comercio a
clasificar su información en cuatro niveles (PUBLICO, INTERNO, CONFIDENCIAL, CRITICO) y a
conocer las medidas de protección de cada nivel.

> **Solo información ficticia.** No escribas contraseñas, claves ni datos bancarios reales
> (el programa los rechaza). La clasificación es automática por reglas simples, **no detecta
> todos los datos sensibles** y debe revisarla una persona. No escanea equipos ni carpetas y
> no envía nada a servidores externos.

## Estructura
```
clasificadata/
├── app.py                    # Interfaz Streamlit
├── clasificador.py           # Núcleo: políticas, clasificación, inventario, reportes
├── muestras_ficticias.py     # 5 casos originales + 5 casos nuevos (ficticios)
├── demo_consola.py           # Demo por consola (main original mejorado)
├── requirements.txt
├── tests/
│   ├── test_clasificador.py  # Pruebas unitarias (solo librería estándar)
│   └── test_app_smoke.py     # Pruebas de la interfaz (requieren streamlit)
```

## Instalación y ejecución
Requiere Python 3.9 o superior.
```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py             # interfaz gráfica
python demo_consola.py           # demo por consola (genera ./reporte_clasificacion/)
python -m unittest discover -s tests -v   # pruebas
```
El núcleo (`clasificador.py`) usa solo la librería estándar; Streamlit es necesario únicamente
para la interfaz.

## Ejemplos para probar en la interfaz
| Nombre | Descripción | Nivel esperado |
|---|---|---|
| catalogo_temporada_2026.pdf | Lista de precios pública y promociones | PUBLICO |
| manual_atencion_mostrador.docx | Procedimiento interno de caja | INTERNO |
| directorio_clientes_demo.csv | Correo electrónico y teléfono de seguimiento | CONFIDENCIAL |
| respaldo_bd_ventas.sql | Dump de base de datos | CRITICO |
| catalogo_clientes_2026.pdf | Lista de clientes frecuentes | CONFIDENCIAL (prioridad) |
| config.txt | `password: algo` | **Rechazado** (credencial) |

## Protección de los reportes
Los reportes se descargan desde la interfaz o se guardan con `exportar_reportes()` en una carpeta
con permisos 700 y archivos 600 (en Windows estos permisos tienen efecto limitado). El CSV
neutraliza celdas que empiezan con `= + - @` para evitar inyección de fórmulas en Excel. Trata
los reportes como información CONFIDENCIAL.
