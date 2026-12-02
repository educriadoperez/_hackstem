import streamlit as st
from risk_engine import evaluate_task_safety
from weather_service import get_weather_data
from ai_assistant import client, generate_briefing, answer_what_if
from config_loader import load_sites_from_csv
import pandas as pd
from datetime import time

st.set_page_config(page_title="WindOps AI", layout="centered")

st.title("App title")
st.caption("Operational weather decision support")

# Toggle para elegir offline mode
offline_mode = st.toggle("Offline Mode (use cached forecast)", value=True)

# 1. Elegir rol y actividad
role = st.selectbox("Role", ["Site Technician", "Site Manager"])
task = st.selectbox("Task", [
    "Blade delamination repair",
    "Crane operation",
    "Nacelle hatch inspection"
])

# AQUI DEBEMOS EXTRAER LOS NOMBRES, LAS COORDENADAS Y POSIBLEMENTE LOS INTERVALOS DE TIEMPO DE LOS SITIOS QUE NOS PROPORCIONEN EN SU ARCHIVO
# TENDREMOS QUE HACER UNA FUNCION QUE LEA DICHO ARCHIVO Y DEVUELVA UN DICCIONARIO TIPO:
SITES = {
    "Offshore North": {"lat": 52.27, "lon": 8.444, "from": "2025-01-01", "to": "2025-01-10"},
    "Onshore Site A": {"lat": 41.65, "lon": -4.72, "from": "2025-02-01", "to": "2025-02-07"},
}
# DICHA FUNCION DE MOMENTO SE ENCUENTRA EN config_loader.py

site = st.selectbox("Wind Farm Location", list(SITES.keys()))
site_data = SITES[site]
lat = site_data["lat"]
lon = site_data["lon"]
# Convertimos los límites del parque a objetos de fecha
date_ini = site_data["from"] # Ej: "2025-01-01"
date_end = site_data["to"]   # Ej: "2025-01-10"
min_date = pd.to_datetime(date_ini).date()
max_date = pd.to_datetime(date_end).date()

# 2. Selectores de ventana operativa (en 2 columnas para que quede compacto en móvil)
col1, col2 = st.columns(2)

with col1:
    planned_date = st.date_input(
        "Planned Date",
        value=min_date,
        min_value=min_date,
        max_value=max_date
    )

with col2:
    # step=600 fuerza intervalos de 10 minutos (600 segundos)
    planned_time = st.time_input(
        "Start Time (UTC)",
        value=time(8, 0),
        step=600
    )

# 3. Duración estimada de la tarea
duration_hours = st.slider("Estimated Task Duration (hours)", min_value=0.5, max_value=12.0, value=3.0, step=0.5)

# 4. Combinamos fecha + hora en Timestamps listos para filtrar tu tabla de datos
planned_start = pd.Timestamp.combine(planned_date, planned_time)
planned_end = planned_start + pd.Timedelta(hours=duration_hours)

st.caption(f"⏱️ Target window: **{planned_start.strftime('%Y-%m-%d %H:%M')}** → **{planned_end.strftime('%H:%M')} UTC**")

# 2. Evaluación
if st.button("Evaluate Safety Window", type="primary", use_container_width=True):
    # Carga de datos (por ahora desde el JSON que acabas de guardar)
    raw_data = get_weather_data(lat=lat , lon=lon , date_ini=planned_start, date_end=planned_end , offline=offline_mode)
    result_safety = evaluate_task_safety(weather_data=raw_data, task=task)
    decision = result_safety["decision"]
    safe_window = result_safety["safe_window"]
    
    if decision == "GO":
        st.success(f"✅ **GO** — Safe continuous window: {safe_window}")
    elif decision == "DELAY":
        st.warning(f"⚠️ **DELAY** — Unsafe conditions now. Next safe window: **{safe_window}**")
    else:
        st.error("🛑 **NO-GO** — No safe continuous window available.")

    briefing = generate_briefing(role, task, result_safety)
    st.info(briefing)

# 3. Preguntas What-If
st.divider()
question = st.text_input("Ask a what-if question:", placeholder="What if we postpone the task until tomorrow?")
if question:
   st.write(answer_what_if(role, task, question))