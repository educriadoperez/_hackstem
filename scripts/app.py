import streamlit as st
from risk_engine import evaluate_task_safety
from weather_service import get_weather_data
from ai_assistant import client, generate_briefing, answer_what_if
from config_loader import load_sites_from_csv, load_thresholds_from_csv
from ui_components import (
    inject_mobile_css,
    render_cache_banner,
    render_decision_card,
    render_sms_alert,
)
import pandas as pd
from datetime import time

st.set_page_config(page_title="WindOps AI", layout="centered")
inject_mobile_css()

st.title("WindOps AI")
st.caption("Operational weather decision support")

# Toggle para elegir offline mode y baja conectividad (SMS fallback)
tog1, tog2 = st.columns(2)
with tog1:
    offline_mode = st.toggle("Offline Mode (cached forecast)", value=False)
with tog2:
    low_connectivity = st.toggle("Low-Connectivity (SMS Alert)", value=True)

# Carga de ubicación y umbrales configurados en config_loader.py
SITES = load_sites_from_csv()
THRESHOLDS = load_thresholds_from_csv()

# 1. Elegir rol y actividad (Fijado en Site Technician + Blade Replacement; multi-rol comentado para Nivel 4)
role = "Site Technician"
task = "Blade Replacement After Severe Damage/Burnout"
# --- NIVEL 4: Descomentar para habilitar selector dinámico de roles y tareas ---
# role = st.selectbox("Role", ["Site Technician", "Site Manager"])
# available_tasks = [t for t, cfg in THRESHOLDS.items() if cfg.get("role", role) == role]
# task = st.selectbox("Task", available_tasks)

task_cfg = THRESHOLDS[task]
horizon_days = int(task_cfg.get("horizon_days", 1))
default_duration = float(task_cfg.get("duration_h", 5.0))
horizon_label = "Next 24 hours (+1 day)" if horizon_days == 1 else f"Up to {horizon_days} days"

st.markdown(f"**Role:** {role} · **Task:** {task}")
st.caption(f"🧭 Planning horizon: **{horizon_label}** · Working hours: **08:00–17:00 UTC**")

# AQUI DEBEMOS EXTRAER LOS NOMBRES, LAS COORDENADAS Y POSIBLEMENTE LOS INTERVALOS DE TIEMPO DE LOS SITIOS QUE NOS PROPORCIONEN EN SU ARCHIVO
# DICHA FUNCION SE ENCUENTRA EN config_loader.py
site = "Natenstedt"
# --- NIVEL 4: Descomentar para elegir entre varios parques ---
# site = st.selectbox("Wind Farm Location", list(SITES.keys()))

site_data = SITES[site]
lat = site_data["lat"]
lon = site_data["lon"]
date_ini = site_data["from"]  # "2025-01-01"
date_end = site_data["to"]    # "2025-12-31"
min_date = pd.to_datetime(date_ini).date()
max_date = pd.to_datetime(date_end).date()
default_date = pd.to_datetime(site_data.get("default_date", "2025-04-01")).date()

st.caption(f"📍 Site: **{site}** ({lat}°N, {lon}°E) · Official test dates: **2025-04-01** (Attempt 1) / **2025-06-28** (Attempt 2)")

# Selectores de fecha (todo 2025) y hora de inicio (UTC)
col1, col2 = st.columns(2)

with col1:
    planned_date = st.date_input(
        "Planned Date (2025)",
        value=default_date,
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

duration_hours = st.slider(
    "Required Continuous Window (hours)",
    min_value=1.0,
    max_value=9.0,
    value=default_duration,
    step=0.5
)

planned_start = pd.Timestamp.combine(planned_date, planned_time)
planned_end = planned_start + pd.Timedelta(hours=duration_hours)
st.caption(f"⏱️ Target window: **{planned_start.strftime('%Y-%m-%d %H:%M')}** → **{planned_end.strftime('%H:%M')} UTC**")

# 2. Evaluación
if st.button("Evaluate Safety Window", type="primary", use_container_width=True):
    # Limpiamos cualquier simulación de SMS anterior al lanzar una nueva consulta
    st.session_state.pop("simulated_sms", None)

    # Descargamos solo desde el día elegido hasta el horizonte del rol (+1 día completo para Site Technician)
    fetch_ini = planned_date.strftime("%Y-%m-%d")
    fetch_end = (pd.Timestamp(planned_date) + pd.Timedelta(days=horizon_days + 1)).strftime("%Y-%m-%d")

    weather_df, meta_info = get_weather_data(
        lat=lat,
        lon=lon,
        date_ini=fetch_ini,
        date_end=fetch_end,
        offline=offline_mode
    )
    result_safety = evaluate_task_safety(
        weather_data=weather_df,
        task=task,
        role=role,
        planned_start=planned_start,
        duration_hours=duration_hours,
        thresholds=task_cfg
    )
    briefing = generate_briefing(
        role=role,
        task=task,
        result_safety=result_safety,
        site=site,
        planned_start=planned_start,
        offline=offline_mode,
    )

    st.session_state["last_eval"] = {
        "result_safety": result_safety,
        "briefing": briefing,
        "meta_info": meta_info,
        "role": role,
        "horizon_label": horizon_label,
        "task": task,
        "site": site,
        "planned_start": planned_start,
        "task_cfg": task_cfg,
        "weather_df": weather_df,
    }

    st.session_state["last_eval"] = {
        "result_safety": result_safety,
        "briefing": briefing,
        "meta_info": meta_info,
        "role": role,
        "horizon_label": horizon_label,
        "task": task,
        "site": site,
    }

# Mostramos los resultados guardados en sesión
if "last_eval" in st.session_state:
    eval_data = st.session_state["last_eval"]
    res = eval_data["result_safety"]

    render_cache_banner(eval_data["meta_info"])
    render_decision_card(
        decision=res["decision"],
        safe_window=res["safe_window"],
        reason=res["reason"],
        role=eval_data["role"],
        horizon_label=eval_data["horizon_label"],
    )
    st.info(eval_data["briefing"])

    # Simulador de cambio repentino del clima en campo (envía SOLO SMS cuando hay poca cobertura)
    st.divider()
    st.caption("📡 **Field Weather Change Simulator** (simulates a sudden weather deterioration while on site)")
    if st.button("⚡ Simulate Sudden Weather Change", use_container_width=True):
        gust_limit = float(task_cfg.get("gust_max", 12.0))
        simulated_gust = gust_limit + 4.5
        st.session_state["simulated_sms"] = {
            "decision": "NO-GO",
            "reason": f"Gusts {simulated_gust:.1f}m/s (>{gust_limit:.0f}m/s) & lightning",
            "safe_window": "Abort & descend",
        }

    if "simulated_sms" in st.session_state:
        if low_connectivity:
            sms_data = st.session_state["simulated_sms"]
            render_sms_alert(
                decision=sms_data["decision"],
                task=eval_data["task"],
                site=eval_data["site"],
                reason=sms_data["reason"],
                safe_window=sms_data["safe_window"],
            )
        else:
            st.caption("📶 Normal data coverage active — SMS fallback is only sent when **Low-Connectivity** is enabled.")

# 3. Preguntas What-If
st.divider()
question = st.text_input("Ask a what-if question:", placeholder="What if we postpone the blade replacement until tomorrow morning?")
if question:
    st.write(
        answer_what_if(
            role=role,
            task=task,
            question=question,
            eval_data=st.session_state.get("last_eval"),
            offline=offline_mode,
        )
    )