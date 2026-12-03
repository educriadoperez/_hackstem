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


def _enter_workspace(selected_role: str, new_mode: str):
    """Guarda rol y modo seleccionados y limpia estados previos."""
    for key in [
        "last_result", "last_briefing", "last_context", "active_preset",
        "task_val", "site_val", "lat_val", "lon_val", "date_val"
    ]:
        st.session_state.pop(key, None)
    st.session_state["selected_role"] = selected_role
    st.session_state["app_mode"] = new_mode


# ==============================================================================
# PANTALLA 0: SELECTOR INICIAL DE ROL Y MODO (USER vs TESTER)
# ==============================================================================
if "app_mode" not in st.session_state or "selected_role" not in st.session_state:
    st.title("🌬️ WindyOps AI")
    st.caption("Role-aware operational weather safety assistant")
    st.divider()

    # 1. Selección de Rol
    st.subheader("1. Select Your Role")
    chosen_role = st.radio(
        "Operational Profile:",
        ["Site Technician", "Site Manager"],
        captions=[
            "Field execution & height safety — 24-hour lookahead horizon",
            "Maintenance scheduling & resource optimization — 5-day lookahead horizon"
        ]
    )

    st.divider()

    # 2. Selección de Workspace Mode
    st.subheader("2. Select Workspace Mode")
    col_u, col_t = st.columns(2)

    with col_u:
        st.markdown("#### 👷 Field Operations (User)")
        st.caption("Clean operational interface without benchmark presets.")
        if st.button("Enter User Mode", type="primary", use_container_width=True):
            _enter_workspace(chosen_role, "user")
            st.rerun()

    with col_t:
        st.markdown("#### 🧪 QA & Judges (Tester)")
        st.caption("Includes quick-load selectors for the official hackathon scenarios.")
        if st.button("Enter Tester Mode", use_container_width=True):
            _enter_workspace(chosen_role, "tester")
            st.rerun()

    st.stop()


# ==============================================================================
# PANTALLA PRINCIPAL (ROL Y MODO YA FIJADOS DESDE EL INICIO)
# ==============================================================================
role = st.session_state["selected_role"]
mode = st.session_state["app_mode"]

col_head1, col_head2 = st.columns([3, 1])
with col_head1:
    role_icon = "🔧" if role == "Site Technician" else "📋"
    mode_badge = "🧪 Tester Mode" if mode == "tester" else "👷 User Mode"
    st.title("🌬️ WindyOps AI")
    st.caption(f"{role_icon} **{role}**  |  **{mode_badge}**")
with col_head2:
    st.write("")
    if st.button("← Change Role / Mode", use_container_width=True):
        st.session_state.pop("app_mode", None)
        st.session_state.pop("selected_role", None)
        st.rerun()

# 1. Modo de conectividad
col_top1, col_top2 = st.columns(2)
with col_top1:
    offline_mode = st.toggle("📡 Offline Mode (cached data)", value=False)
with col_top2:
    sms_fallback = st.toggle("📲 Low-signal SMS Alert", value=True)

# 2. Carga rápida de casos oficiales filtrados por rol (EXCLUSIVO DE TESTER MODE)
if mode == "tester":
    presets = {"Custom / Free Input": None}
    for idx, (t_name, s_data) in enumerate(scenarios.items(), start=1):
        if tasks_config[t_name]["role"] != role:
            continue
        for att in ["Attempt 1", "Attempt 2"]:
            label = f"#{idx} {t_name} — {s_data['location']} ({att}: {s_data[att]['date_ini']})"
            presets[label] = {
                "task": t_name,
                "site": s_data["location"],
                "lat": s_data["lat"],
                "lon": s_data["lon"],
                "date": pd.to_datetime(s_data[att]["date_ini"]).date(),
            }

    selected_preset = st.selectbox("⚡ Quick-Load Official Benchmark Case", list(presets.keys()))

    if selected_preset != st.session_state.get("active_preset"):
        st.session_state["active_preset"] = selected_preset
        preset_data = presets[selected_preset]
        if preset_data:
            st.session_state["task_val"] = preset_data["task"]
            st.session_state["site_val"] = preset_data["site"]
            st.session_state["lat_val"] = preset_data["lat"]
            st.session_state["lon_val"] = preset_data["lon"]
            st.session_state["date_val"] = preset_data["date"]

# 3. Selección de Tarea (filtrada automáticamente según el rol elegido al inicio)
available_tasks = [t for t, cfg in tasks_config.items() if cfg["role"] == role]
saved_task = st.session_state.get("task_val")
default_task_idx = available_tasks.index(saved_task) if saved_task in available_tasks else 0
task = st.selectbox("Select Operational Task", available_tasks, index=default_task_idx)
task_info = tasks_config[task]

# Parámetros fijos según rol y tarea
duration_hours = float(task_info["window_hours"])
horizon_days = 5 if role == "Site Manager" else 1
horizon_label = "5 days" if role == "Site Manager" else "24 hours"
window_label = (
    "Full working period (9h)"
    if task == "Site Access & Authorization"
    else f"{int(duration_hours)} consecutive hours"
)

col_m1, col_m2 = st.columns(2)
with col_m1:
    st.metric("Required Weather Window", window_label)
with col_m2:
    st.metric("Lookahead Horizon", horizon_label)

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

# 5. Fecha y hora de inicio previstas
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

planned_start = pd.Timestamp.combine(planned_date, planned_time)
planned_end = planned_start + pd.Timedelta(hours=duration_hours)

date_ini = planned_date.strftime("%Y-%m-%d")
date_end = (planned_date + pd.Timedelta(days=horizon_days)).strftime("%Y-%m-%d")

st.caption(
    f"⏱️ Target slot: **{planned_start.strftime('%Y-%m-%d %H:%M')} → {planned_end.strftime('%H:%M')} UTC** "
    f"| Forecast range: **{date_ini}** to **{date_end}** (08:00–17:00 UTC)"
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
        except FileNotFoundError as e:
            st.warning(f"📡 {e}")
            st.stop()

        result_safety = evaluate_task_safety(
            weather_data=raw_data,
            task_name=task,
            planned_start=planned_start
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
    placeholder="What if we postpone the task to tomorrow morning?"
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