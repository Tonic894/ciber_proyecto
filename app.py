"""
ClasificaData - Interfaz gráfica con Streamlit.
Ejecutar con:  streamlit run app.py

Todo ocurre en la memoria de tu navegador/sesión: no se guarda nada en disco
ni se envía a ningún servidor. Solo se descargan los reportes que tú pidas.
"""

import pandas as pd
import streamlit as st

from clasificador import (ICONOS, LEVELS, POLITICAS, ErrorDeValidacion, Inventario,
                          MAX_DESCRIPCION, MAX_NOMBRE, clasificar_recurso,
                          recomendaciones_para, reporte_csv_texto, reporte_json_texto)
from muestras_ficticias import MUESTRAS_PRUEBA

st.set_page_config(page_title="ClasificaData", page_icon="🛡️", layout="wide")

# --- Estado de la sesión (el inventario vive solo mientras la pestaña está abierta)
if "inventario" not in st.session_state:
    st.session_state.inventario = Inventario()
if "vista_previa" not in st.session_state:
    st.session_state.vista_previa = None
inv: Inventario = st.session_state.inventario

# --- Barra lateral: datos de demostración
with st.sidebar:
    st.header("🛡️ ClasificaData")
    st.caption("Clasificación de información · uso defensivo y educativo")
    if st.button("Cargar casos de prueba ficticios"):
        for nombre, texto in MUESTRAS_PRUEBA:
            inv.registrar(nombre, texto)
        st.session_state.flash = f"Se cargaron {len(MUESTRAS_PRUEBA)} casos ficticios."
        st.rerun()
    if st.button("Vaciar inventario", disabled=len(inv) == 0):
        inv.vaciar()
        st.session_state.vista_previa = None
        st.session_state.flash = "Inventario vaciado."
        st.rerun()

st.title("🛡️ ClasificaData")
st.warning("**Usa solo información ficticia.** No escribas contraseñas, claves ni datos "
           "bancarios reales: la herramienta los rechaza. La clasificación es una ayuda "
           "basada en reglas simples; **no detecta todos los datos sensibles** y debe "
           "ser revisada por una persona.")

if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))

tab_reg, tab_inv, tab_est, tab_rep, tab_info = st.tabs(
    ["➕ Registrar", "📋 Inventario", "📊 Estadísticas", "⬇️ Reportes", "ℹ️ Niveles y límites"])

# ===================== REGISTRAR =====================
with tab_reg:
    with st.form("form_registro"):
        nombre = st.text_input("Nombre del recurso (archivo o ruta ficticia)", max_chars=MAX_NOMBRE,
                               placeholder="directorio_clientes_demo.csv")
        descripcion = st.text_area("Descripción o muestra del contenido (ficticia)",
                                   max_chars=MAX_DESCRIPCION, height=100,
                                   placeholder="Nombre de contacto, correo electrónico y teléfono...")
        detectar = st.form_submit_button("🔍 Detectar clasificación")

    if detectar:
        try:
            st.session_state.vista_previa = clasificar_recurso(nombre, descripcion)
        except ErrorDeValidacion as e:
            st.session_state.vista_previa = None
            st.error(str(e))

    prev = st.session_state.vista_previa
    if prev:
        st.markdown(f"### Propuesta automática: {ICONOS[prev.nivel]} {prev.nivel}")
        st.write(f"**Recurso:** {prev.recurso}")
        st.write(f"**Motivo:** {prev.motivo}")
        with st.expander("Recomendaciones de seguridad para este nivel", expanded=True):
            for rec in recomendaciones_para(prev.nivel):
                st.markdown(f"- {rec}")

        st.markdown("**Revisión manual (opcional)**")
        clave = f"{prev.recurso}|{prev.fecha_evaluacion}"      # reinicia los campos por cada propuesta
        nivel_final = st.selectbox("Nivel final", LEVELS, index=LEVELS.index(prev.nivel),
                                   key=f"nivel_{clave}")
        justificacion = st.text_input("Justificación (obligatoria si cambias el nivel)",
                                      key=f"just_{clave}")
        if st.button("💾 Guardar en el inventario"):
            try:
                inv.registrar(prev.recurso, prev.descripcion, nivel_manual=nivel_final,
                              justificacion=justificacion)
                st.session_state.vista_previa = None
                st.session_state.flash = f"'{prev.recurso}' guardado como {nivel_final}."
                st.rerun()
            except ErrorDeValidacion as e:
                st.error(str(e))

# ===================== INVENTARIO =====================
with tab_inv:
    if len(inv) == 0:
        st.info("El inventario está vacío. Registra un recurso o carga los casos de prueba.")
    else:
        filas = [{"id": r.id, "recurso": r.recurso,
                  "nivel": f"{ICONOS[r.nivel]} {r.nivel}", "nivel_automatico": r.nivel_automatico,
                  "ajustado_a_mano": r.modificado_manualmente, "motivo": r.motivo,
                  "fecha": r.fecha_evaluacion} for r in inv.listar()]
        df = pd.DataFrame(filas)
        filtro = st.multiselect("Filtrar por nivel", LEVELS, default=list(LEVELS))
        mostrar = df[df["nivel"].str.split().str[-1].isin(filtro)]
        st.dataframe(mostrar, hide_index=True)

        st.markdown("#### Modificar o eliminar un recurso")
        ids = [r.id for r in inv.listar()]
        por_id = {r.id: r for r in inv.listar()}
        id_sel = st.selectbox("Recurso", ids, format_func=lambda i: f"{i} · {por_id[i].recurso}")
        nuevo = st.selectbox("Nuevo nivel", LEVELS, index=LEVELS.index(por_id[id_sel].nivel),
                             key=f"nuevo_{id_sel}_{por_id[id_sel].nivel}")
        just = st.text_input("Justificación del cambio", key=f"j_{id_sel}_{por_id[id_sel].nivel}")
        c1, c2 = st.columns(2)
        if c1.button("Aplicar cambio de nivel"):
            try:
                inv.modificar_nivel(id_sel, nuevo, just)
                st.session_state.flash = f"Recurso {id_sel} actualizado a {nuevo}."
                st.rerun()
            except ErrorDeValidacion as e:
                st.error(str(e))
        if c2.button("Eliminar del inventario"):
            inv.eliminar(id_sel)
            st.session_state.flash = f"Recurso {id_sel} eliminado."
            st.rerun()

# ===================== ESTADÍSTICAS =====================
with tab_est:
    resumen = inv.estadisticas()
    if resumen["total"] == 0:
        st.info("Aún no hay datos para mostrar.")
    else:
        cols = st.columns(len(LEVELS))
        for col, nivel in zip(cols, LEVELS):
            col.metric(f"{ICONOS[nivel]} {nivel}", resumen["conteo"][nivel],
                       f"{resumen['porcentaje'][nivel]} %", delta_color="off")
        st.bar_chart(pd.DataFrame({"recursos": [resumen["conteo"][n] for n in LEVELS]}, index=list(LEVELS)))
        st.caption(f"Total: {resumen['total']} recursos · "
                   f"ajustados manualmente: {resumen['modificados_manualmente']}")

# ===================== REPORTES =====================
with tab_rep:
    st.markdown("Los reportes contienen la lista de tus recursos y sus niveles; trátalos "
                "como información **CONFIDENCIAL**: guárdalos en una carpeta con acceso "
                "restringido y no los envíes por canales abiertos.")
    if len(inv) == 0:
        st.info("No hay recursos para exportar.")
    else:
        datos = inv.listar()
        st.download_button("⬇️ Descargar CSV", reporte_csv_texto(datos).encode("utf-8-sig"),
                           file_name="clasificacion_informacion.csv", mime="text/csv")
        st.download_button("⬇️ Descargar JSON", reporte_json_texto(datos).encode("utf-8"),
                           file_name="clasificacion_informacion.json", mime="application/json")

# ===================== NIVELES Y LÍMITES =====================
with tab_info:
    for nivel in reversed(LEVELS):
        st.markdown(f"#### {ICONOS[nivel]} {nivel}")
        st.write(POLITICAS[nivel]["descripcion"])
    st.markdown("""
#### Límites de la clasificación automática
- Se basa en palabras completas del nombre y de la descripción, y en la extensión. Un
  nombre engañoso o una descripción incompleta producen resultados incorrectos.
- **No lee el contenido real de los archivos** ni escanea equipos o carpetas.
- No detecta todos los datos sensibles; siempre se necesita revisión humana.
- Si no hay coincidencias, asigna INTERNO por precaución.
- Rechaza texto que parezca contraseña, clave privada o número bancario, pero esa
  revisión tampoco es infalible: no escribas datos reales.
""")
