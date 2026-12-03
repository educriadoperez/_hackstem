import streamlit as st
import pandas as pd
from datetime import date, time

from risk_engine import evaluate_task_safety, load_configs
from weather_service import get_weather_data
from ai_assistant import generate_briefing, answer_what_if

st.set_page_config(page_title="WindyOps AI", page_icon="🌬️", layout="centered")

# Cargamos reglas y escenarios oficiales desde los CSV
tasks_config, scenarios = load_configs()

KNOWN_SITES = {
    "Suderdeich": (54.2, 8.9),
    "Schonwohld": (54.3, 10.0),
    "Natenstedt": (52.8, 8.5),
    "Leiferde": (52.2, 10.5),
    "Custom Coordinates": (53.5, 9.0),
}

# Construimos lista de presets oficiales para los jueces (6 tareas x 2 intentos)
PRESETS = {"Custom / Free Input": None}
for idx, (t_name, s_data) in enumerate(scenarios.items(), start=1):
    for att in ["Attempt 1", "Attempt 2"]:
        label = f"#{idx} {t_name} — {s_data['location']} ({att}: {s_data[att]['date_ini']})"
        PRESETS[label] = {
            "role": tasks_config[t_name]["role"],
            "task": t_name,
            "site": s_data["location"],
            "lat": s_data["lat"],
            "lon": s_data["lon"],
            "date": pd.to_datetime(s_data[att]["date_ini"]).date(),
            "horizon": tasks_config[t_name]["horizon_days"],
            "duration": float(tasks_config[t_name]["window_hours"]),
        }

st.title("WindyOps AI")
st.caption("Role-aware operational weather safety assistant")

# 1. Modo de conectividad (Online / Offline caché local)
col_top1, col_top2 = st.columns(2)
with col_top1:
    offline_mode = st.toggle("📡 Offline Mode (cached data)", value=False)
with col_top2:
    sms_fallback = st.toggle("📲 Low-signal SMS Alert", value=True)

# 2. Carga rápida opcional de los casos oficiales del hackathon
selected_preset = st.selectbox("⚡ Quick-Load Official Benchmark Case (Optional)", list(PRESETS.keys()))

if selected_preset != st.session_state.get("active_preset"):
    st.session_state["active_preset"] = selected_preset
    preset_data = PRESETS[selected_preset]
    if preset_data:
        st.session_state["role_val"] = preset_data["role"]
        st.session_state["task_val"] = preset_data["task"]
        st.session_state["site_val"] = preset_data["site"]
        st.session_state["lat_val"] = preset_data["lat"]
        st.session_state["lon_val"] = preset_data["lon"]
        st.session_state["date_val"] = preset_data["date"]
        st.session_state["horizon_val"] = preset_data["horizon"]
        st.session_state["duration_val"] = preset_data["duration"]

# 3. Selección libre de Rol y Tarea
roles_list = ["Site Technician", "Site Manager"]
default_role_idx = roles_list.index(st.session_state.get("role_val", "Site Technician"))
role = st.selectbox("Select Role", roles_list, index=default_role_idx)

available_tasks = [t for t, cfg in tasks_config.items() if cfg["role"] == role]
saved_task = st.session_state.get("task_val")
default_task_idx = available_tasks.index(saved_task) if saved_task in available_tasks else 0
task = st.selectbox("Select Operational Task", available_tasks, index=default_task_idx)
task_info = tasks_config[task]

# 4. Ubicación (fija para parques conocidos; editable solo en "Custom Coordinates")
site_names = list(KNOWN_SITES.keys())
saved_site = st.session_state.get("site_val", "Suderdeich")
default_site_idx = site_names.index(saved_site) if saved_site in site_names else 0
site_choice = st.selectbox("Wind Farm / Location", site_names, index=default_site_idx)

if site_choice == "Custom Coordinates":
    col_lat, col_lon = st.columns(2)
    with col_lat:
        lat = st.number_input("Latitude (°N)", min_value=51.90, max_value=54.50, value=53.50, step=0.05, format="%.4f")
    with col_lon:
        lon = st.number_input("Longitude (°E)", min_value=5.90, max_value=11.10, value=9.00, step=0.05, format="%.4f")
    location_label = f"Custom ({lat:.2f}°N, {lon:.2f}°E)"
else:
    lat, lon = KNOWN_SITES[site_choice]
    location_label = f"{site_choice} ({lat:.2f}°N, {lon:.2f}°E)"
    st.caption(f"📍 Fixed site coordinates: **{lat:.4f}°N, {lon:.4f}°E**")
# 5. Fecha, hora, duración y horizonte de búsqueda totalmente configurables
col1, col2 = st.columns(2)
with col1:
    planned_date = st.date_input(
        "Planned Start Date",
        value=st.session_state.get("date_val", date(2025, 1, 2)),
        min_value=date(2025, 1, 1),
        max_value=date(2025, 12, 31)
    )
with col2:
    planned_time = st.time_input(
        "Start Time (UTC)",
        value=time(8, 0),
        step=600  # Pasos de 10 minutos
    )

col_dur, col_hor = st.columns(2)
with col_dur:
    default_dur = float(st.session_state.get("duration_val", task_info["window_hours"]))
    duration_hours = st.slider(
        "Task Duration (hours)",
        min_value=1.0,
        max_value=9.0,
        value=default_dur,
        step=0.5
    )
with col_hor:
    default_hor = int(st.session_state.get("horizon_val", task_info["horizon_days"]))
    horizon_days = st.slider(
        "Lookahead Horizon (days)",
        min_value=1,
        max_value=7,
        value=default_hor,
        step=1
    )

# Calculamos ventana objetivo y rango a descargar de la API
planned_start = pd.Timestamp.combine(planned_date, planned_time)
planned_end = planned_start + pd.Timedelta(hours=duration_hours)

date_ini = planned_date.strftime("%Y-%m-%d")
date_end = (planned_date + pd.Timedelta(days=horizon_days)).strftime("%Y-%m-%d")

st.caption(
    f"⏱️ Target slot: **{planned_start.strftime('%Y-%m-%d %H:%M')} → {planned_end.strftime('%H:%M')} UTC** "
    f"| Forecast window: **{date_ini}** to **{date_end}** (08:00–17:00 UTC)"
)

# 6. Evaluación
if st.button("Evaluate Safety Window", type="primary", use_container_width=True):
    with st.spinner("Fetching forecast & evaluating 8 safety thresholds..."):
        try:
            raw_data = get_weather_data(
                lat=lat,
                lon=lon,
                date_ini=date_ini,
                date_end=date_end,
                offline=offline_mode
            )
        except FileNotFoundError as e: # En caso de que se pruebe un escenario sin cachear en modo offline
            st.warning(f" {e}")
            st.stop()
        result_safety = evaluate_task_safety(
            weather_data=raw_data,
            task_name=task,
            planned_start=planned_start,
            custom_hours=duration_hours
        )
        briefing = generate_briefing(role, task, location_label, result_safety)

        st.session_state["last_result"] = result_safety
        st.session_state["last_briefing"] = briefing
        st.session_state["last_context"] = (role, task, location_label)

# 7. Resultados
if "last_result" in st.session_state:
    res = st.session_state["last_result"]
    decision = res["decision"]
    safe_window = res["safe_window"]

    if decision == "GO":
        st.success(f"✅ **GO** — Safe continuous window confirmed: **{safe_window}**")
    elif decision == "DELAY":
        st.warning(f"⚠️ **DELAY** — Unsafe conditions at planned time.\n\n👉 Next safe window: **{safe_window}**")
    else:
        st.error(f"🛑 **NO-GO** — No safe continuous window found ({date_ini} to {date_end}).")

    st.markdown("### 🤖 AI Operational Briefing")
    st.info(st.session_state["last_briefing"])

    with st.expander("🔍 Technical Threshold Breakdown & Wind Profile"):
        st.write(f"**Trigger details:** {res['reason']}")
        work_df = res.get("work_df")
        if work_df is not None and not work_df.empty and {"ws_100m", "wg_100m"}.issubset(work_df.columns):
            st.line_chart(work_df[["ws_100m", "wg_100m"]], height=200)

    if sms_fallback:
        st.caption(f"📲 *SMS Payload Ready (142 chars):* `[{decision}] {task[:18]} @ {site_choice}: {safe_window}`")

# 8. Preguntas What-If
st.divider()
st.markdown("### 💬 Operational What-If Assistant")
question = st.text_input(
    "Ask a scenario question:",
    placeholder="What if we postpone the task to tomorrow morning or need 1 hour less?"
)

if question:
    if "last_result" not in st.session_state:
        st.warning("Click **Evaluate Safety Window** first so I have the forecast loaded.")
    else:
        with st.spinner("Analyzing alternative windows..."):
            ctx_role, ctx_task, ctx_loc = st.session_state["last_context"]
            ans = answer_what_if(
                ctx_role,
                ctx_task,
                ctx_loc,
                st.session_state["last_result"],
                question
            )
            st.write(ans)