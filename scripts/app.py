import json
import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
from datetime import date, time

from risk_engine import evaluate_task_safety, load_configs, generate_team_schedule
from weather_service import get_weather_data
from ai_assistant import generate_briefing, answer_what_if, parse_voice_command, summarize_team_schedule

def speak_aloud(text: str):
    """Lee en voz alta el resultado usando la síntesis de voz del navegador."""
    safe_text = json.dumps(text)
    components.html(
        f"""
        <script>
            window.speechSynthesis.cancel();
            const msg = new SpeechSynthesisUtterance({safe_text});
            msg.lang = 'en-US';
            msg.rate = 1.03;
            window.speechSynthesis.speak(msg);
        </script>
        """,
        height=0,
    )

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

import plotly.graph_objects as go

def render_offline_germany_map(current_site: str) -> str | None:
    """
    Dibuja un mapa vectorial 100% offline del norte de Alemania con tierra verde,
    agua azul y marcadores limpios sin emoji de chincheta.
    """
    sites_only = {k: v for k, v in KNOWN_SITES.items() if k != "Custom Coordinates"}
    names = list(sites_only.keys())
    lats = [sites_only[n][0] for n in names]
    lons = [sites_only[n][1] for n in names]

    # Resaltar el parque actualmente seleccionado
    colors = ["#E63946" if n == current_site else "#FFB703" for n in names]
    sizes = [18 if n == current_site else 13 for n in names]
    symbols = ["star" if n == current_site else "circle" for n in names]

    fig = go.Figure()

    # 1. Recuadro oficial de la región de previsión [54.50, 51.9, 5.9, 11.10]
    fig.add_trace(go.Scattergeo(
        lat=[51.9, 54.5, 54.5, 51.9, 51.9],
        lon=[5.9, 5.9, 11.1, 11.1, 5.9],
        mode="lines",
        line=dict(width=1.5, color="rgba(230, 57, 70, 0.75)", dash="dot"),
        hoverinfo="skip",
        showlegend=False
    ))

    # 2. Marcadores clicables de los parques eólicos (sin chincheta en el texto)
    fig.add_trace(go.Scattergeo(
        lat=lats,
        lon=lons,
        text=[f"<b>{n}</b>" for n in names],
        customdata=names,
        mode="markers+text",
        textposition="top center",
        textfont=dict(size=9, color="#0B0F19", family="Arial Black, sans-serif"),
        marker=dict(
            size=sizes,
            color=colors,
            symbol=symbols,
            line=dict(width=2, color="#0B0F19")
        ),
        hovertemplate="<b>%{customdata}</b><br>Lat: %{lat:.2f}°N, Lon: %{lon:.2f}°E<br><i>Click to select</i><extra></extra>",
        showlegend=False
    ))

    fig.update_geos(
        scope="europe",
        resolution=50,
        lataxis_range=[51.5, 55.1],
        lonaxis_range=[5.5, 11.8],
        showcountries=True,
        countrycolor="#2D6A4F",
        showcoastlines=True,
        coastlinecolor="#1B4332",
        showland=True,
        landcolor="#74C69D",      # Tierra en verde
        showocean=True,
        oceancolor="#4EA8DE",     # Océano y mar en azul
        showlakes=True,
        lakecolor="#4EA8DE",      # Lagos en azul
        bgcolor="#4EA8DE"
    )

    fig.update_layout(
        margin=dict(l=0, r=0, t=5, b=5),
        height=310,
        paper_bgcolor="#0E1117",
        clickmode="event+select"
    )

    event = st.plotly_chart(
        fig,
        use_container_width=True,
        on_select="rerun",
        selection_mode="points",
        key="germany_offline_map",
        config={"displayModeBar": False}
    )

    if event and event.selection and event.selection.points:
        pt = event.selection.points[0]
        if pt.get("curve_number") == 1:
            pt_idx = pt.get("point_index")
            if pt_idx is not None and 0 <= pt_idx < len(names):
                return names[pt_idx]

    return None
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
    col_u, col_t, col_hf = st.columns(3)

    with col_u:
        st.markdown("#### 👷 User Mode")
        st.caption("Standard manual selection for field & planning.")
        if st.button("Enter User Mode", type="primary", use_container_width=True):
            _enter_workspace(chosen_role, "user")
            st.rerun()

    with col_t:
        st.markdown("#### 🧪 Tester Mode")
        st.caption("Quick-load official hackathon benchmark cases.")
        if st.button("Enter Tester Mode", use_container_width=True):
            _enter_workspace(chosen_role, "tester")
            st.rerun()

    with col_hf:
        st.markdown("#### 🎙️ Hands-Free")
        st.caption("One-sentence voice command with spoken safety readout.")
        if st.button("Enter Hands-Free Mode", use_container_width=True):
            _enter_workspace(chosen_role, "hands_free")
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

# ==============================================================================
# FLUJO EXCLUSIVO: HANDS-FREE VOICE MODE
# ==============================================================================
if mode == "hands_free":
    st.info(
        "🎙️ **Hands-Free Voice Mode Active**\n\n"
        "Speak freely in English or Spanish stating the **task, wind farm (or coordinates), date, and time**.\n"
        "*Example:* *\"Site Technician working on Blade Delamination Repair in Suderdeich the 13th of January at 09:00\"*"
    )

    voice_clip = st.audio_input("Tap to speak your operational check")

    if voice_clip is not None:
        audio_bytes = voice_clip.getvalue()
        clip_hash = hash(audio_bytes)

        if st.session_state.get("last_voice_hash") != clip_hash:
            with st.spinner("Understanding voice command & checking safety thresholds..."):
                try:
                    valid_tasks = list(tasks_config.keys())
                    valid_sites = list(KNOWN_SITES.keys())
                    parsed = parse_voice_command(audio_bytes, valid_tasks, valid_sites)

                    parsed_task = parsed.get("task")
                    parsed_site = parsed.get("location")
                    parsed_date = parsed.get("date")

                    # SALVAGUARDA: si no se entiende o falta tarea, parque o fecha, pedir repetición por voz
                    if (
                        not parsed.get("is_clear")
                        or parsed_task not in tasks_config
                        or parsed_site not in KNOWN_SITES
                        or not parsed_date
                    ):
                        retry_msg = parsed.get("retry_prompt") or (
                            "I could not clearly understand the task, wind farm, or date. "
                            "Please tap the microphone and repeat your command."
                        )
                        st.session_state["last_voice_hash"] = clip_hash
                        st.session_state.pop("hf_parsed", None)
                        st.session_state.pop("last_result", None)
                        st.warning(f"🎙️ **Please repeat:** {retry_msg}")
                        speak_aloud(retry_msg)
                        st.stop()

                    # 1. Rol oficial deducido automáticamente desde los CSV
                    parsed_role = tasks_config[parsed_task]["role"]

                    # 2. Ubicación (parque conocido o coordenadas dictadas por voz)
                    if parsed_site == "Custom Coordinates":
                        if parsed.get("custom_lat") is None or parsed.get("custom_lon") is None:
                            retry_msg = "I heard custom coordinates, but missed the numbers. Please repeat the latitude and longitude."
                            st.session_state["last_voice_hash"] = clip_hash
                            st.session_state.pop("hf_parsed", None)
                            st.session_state.pop("last_result", None)
                            st.warning(f"🎙️ **Please repeat:** {retry_msg}")
                            speak_aloud(retry_msg)
                            st.stop()
                        lat = min(max(float(parsed["custom_lat"]), 51.90), 54.50)
                        lon = min(max(float(parsed["custom_lon"]), 5.90), 11.10)
                        location_label = f"Custom ({lat:.2f}°N, {lon:.2f}°E)"
                    else:
                        lat, lon = KNOWN_SITES[parsed_site]
                        location_label = f"{parsed_site} ({lat:.2f}°N, {lon:.2f}°E)"

                    # 3. Fecha (forzada en 2025) y hora exacta
                    parsed_time = parsed.get("time") or "08:00"
                    ts = pd.to_datetime(f"{parsed_date} {parsed_time}")
                    if ts.year != 2025:
                        ts = ts.replace(year=2025)
                    planned_start = ts

                    horizon_days = 5 if parsed_role == "Site Manager" else 1
                    date_ini = planned_start.strftime("%Y-%m-%d")
                    date_end = (planned_start + pd.Timedelta(days=horizon_days)).strftime("%Y-%m-%d")

                    raw_data = get_weather_data(
                        lat=lat, lon=lon, date_ini=date_ini, date_end=date_end, offline=offline_mode
                    )
                    res_safety = evaluate_task_safety(
                        weather_data=raw_data, task_name=parsed_task, planned_start=planned_start
                    )
                    briefing = generate_briefing(parsed_role, parsed_task, location_label, res_safety)

                    st.session_state["last_voice_hash"] = clip_hash
                    st.session_state["hf_parsed"] = {
                        "role": parsed_role,
                        "task": parsed_task,
                        "site": location_label,
                        "site_short": parsed_site,
                        "start": planned_start.strftime("%Y-%m-%d %H:%M UTC"),
                    }
                    st.session_state["last_result"] = res_safety
                    st.session_state["last_briefing"] = briefing
                    st.session_state["last_context"] = (parsed_role, parsed_task, location_label)

                    speak_aloud(f"Decision: {res_safety['decision']}. {briefing}")

                except Exception as e:
                    err_msg = "Sorry, I had trouble understanding that audio. Please tap the microphone and repeat your command."
                    st.session_state["last_voice_hash"] = clip_hash
                    st.session_state.pop("hf_parsed", None)
                    st.session_state.pop("last_result", None)
                    st.warning(f"🎙️ **Please repeat:** {err_msg}")
                    speak_aloud(err_msg)

    # Resultado visual + lectura en voz alta + repregunta What-If por voz
    if "hf_parsed" in st.session_state and "last_result" in st.session_state:
        p = st.session_state["hf_parsed"]
        res = st.session_state["last_result"]

        st.caption(f"✅ **Understood:** `{p['role']}` · **{p['task']}** @ **{p['site']}** · `{p['start']}`")

        if res["decision"] == "GO":
            st.success(f"✅ **GO** — Safe window confirmed: **{res['safe_window']}**")
        elif res["decision"] == "DELAY":
            st.warning(f"⚠️ **DELAY** — Unsafe at planned time. Next safe window: **{res['safe_window']}**")
        else:
            st.error("🛑 **NO-GO** — No safe continuous window found.")

        st.info(st.session_state["last_briefing"])

        if sms_fallback:
            st.caption(f"📲 *SMS Payload Ready:* `[{res['decision']}] {p['task'][:18]} @ {p['site_short']}: {res['safe_window']}`")

        if st.button("🔊 Repeat Voice Readout"):
            speak_aloud(f"Decision: {res['decision']}. {st.session_state['last_briefing']}")

        st.divider()
        st.markdown("#### 💬 Voice Follow-Up (What-If)")
        followup_clip = st.audio_input("Ask a follow-up question by voice (e.g., 'What if we move it to tomorrow?')")
        if followup_clip is not None:
            f_bytes = followup_clip.getvalue()
            f_hash = hash(f_bytes)
            if st.session_state.get("last_hf_followup_hash") != f_hash:
                with st.spinner("Analyzing alternative windows..."):
                    ctx_role, ctx_task, ctx_loc = st.session_state["last_context"]
                    ans = answer_what_if(ctx_role, ctx_task, ctx_loc, res, audio_bytes=f_bytes)
                    st.session_state["last_hf_followup_hash"] = f_hash
                    st.session_state["last_hf_followup_ans"] = ans
                    speak_aloud(ans)
            if "last_hf_followup_ans" in st.session_state:
                st.write(st.session_state["last_hf_followup_ans"])

    st.stop()

# ==============================================================================
# FLUJO EXCLUSIVO SITE MANAGER: PLANIFICADOR DE EQUIPO (5-7 DÍAS)
# ==============================================================================
if role == "Site Manager":
    manager_view = st.radio(
        "Manager Workspace View:",
        ["📋 Single Task Safety Check", "👥 Crew & Multi-Day Roster Planner (5–7 Days)"],
        horizontal=True
    )
    st.divider()

    if manager_view == "👥 Crew & Multi-Day Roster Planner (5–7 Days)":
        st.subheader("👥 Crew & Multi-Day Roster Planner")
        st.caption("Assign technicians across a 5 to 7-day forecast window while strictly enforcing 10-minute weather safety thresholds.")

        # 1. Selección de parque en el mapa offline
        st.markdown("**1. Select Wind Farm Location**")
        current_site = st.session_state.get("site_val", "Suderdeich")
        clicked_site = render_offline_germany_map(current_site)
        if clicked_site and clicked_site != current_site:
            st.session_state["site_val"] = clicked_site
            st.rerun()

        site_names = list(KNOWN_SITES.keys())
        default_site_idx = site_names.index(st.session_state.get("site_val", "Suderdeich"))
        site_choice = st.selectbox("Selected Wind Farm", site_names, index=default_site_idx, key="mgr_site")

        if site_choice != st.session_state.get("site_val"):
            st.session_state["site_val"] = site_choice
            st.rerun()

        if site_choice == "Custom Coordinates":
            c_lat, c_lon = st.columns(2)
            with c_lat:
                lat = st.number_input("Latitude (°N)", min_value=51.90, max_value=54.50, value=53.50, step=0.05, format="%.4f", key="mgr_lat")
            with c_lon:
                lon = st.number_input("Longitude (°E)", min_value=5.90, max_value=11.10, value=9.00, step=0.05, format="%.4f", key="mgr_lon")
            location_label = f"Custom ({lat:.2f}°N, {lon:.2f}°E)"
        else:
            lat, lon = KNOWN_SITES[site_choice]
            location_label = f"{site_choice} ({lat:.2f}°N, {lon:.2f}°E)"
            st.caption(f"📍 Active Site: **{site_choice}** (`{lat:.4f}°N, {lon:.4f}°E`)")

        # 2. Parámetros del equipo y horizonte (5 a 7 días)
        st.markdown("**2. Team Size & Planning Horizon**")
        col_p1, col_p2, col_p3 = st.columns(3)
        with col_p1:
            plan_start_date = st.date_input(
                "Start Date",
                value=date(2025, 1, 2),
                min_value=date(2025, 1, 1),
                max_value=date(2025, 12, 24),
                key="mgr_start_date"
            )
        with col_p2:
            plan_horizon = st.selectbox("Planning Horizon (days)", [5, 6, 7], index=0, key="mgr_horizon")
        with col_p3:
            num_techs = st.number_input("Number of Technicians", min_value=1, max_value=12, value=3, step=1, key="mgr_techs")

        # 3. Carga de tareas técnicas a asignar durante esos días
        st.markdown("**3. Technician Tasks to Schedule**")
        tech_tasks = [t for t, cfg in tasks_config.items() if cfg["role"] == "Site Technician"]
        task_counts = {}
        cols_tasks = st.columns(len(tech_tasks))
        default_counts = [1, 2, 3]

        for idx, t_name in enumerate(tech_tasks):
            win_h = int(tasks_config[t_name]["window_hours"])
            with cols_tasks[idx]:
                task_counts[t_name] = st.number_input(
                    f"{t_name} ({win_h}h)",
                    min_value=0,
                    max_value=15,
                    value=default_counts[idx] if idx < len(default_counts) else 1,
                    step=1,
                    key=f"cnt_{t_name}"
                )

        date_ini = plan_start_date.strftime("%Y-%m-%d")
        date_end = (plan_start_date + pd.Timedelta(days=plan_horizon)).strftime("%Y-%m-%d")
        st.caption(f"🗓️ Forecasting window: **{date_ini}** to **{date_end}** (Working shift: `08:00–17:00 UTC`)")

        # 4. Botón de planificación
        if st.button("🗓️ Generate Crew Schedule", type="primary", use_container_width=True):
            if sum(task_counts.values()) == 0:
                st.warning("Add at least 1 task to generate a schedule.")
                st.stop()

            with st.spinner("Evaluating multi-day weather thresholds & optimizing crew shifts..."):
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

                sched_res = generate_team_schedule(
                    weather_data=raw_data,
                    num_techs=int(num_techs),
                    start_date=plan_start_date,
                    horizon_days=int(plan_horizon),
                    task_counts=task_counts,
                )
                ai_summary = summarize_team_schedule(
                    location=location_label,
                    num_techs=int(num_techs),
                    horizon_days=int(plan_horizon),
                    schedule_result=sched_res,
                )

                st.session_state["mgr_schedule_res"] = sched_res
                st.session_state["mgr_schedule_summary"] = ai_summary

        # 5. Visualización del cuadrante generado
        if "mgr_schedule_res" in st.session_state:
            s_res = st.session_state["mgr_schedule_res"]
            scheduled = s_res["scheduled"]
            unscheduled = s_res["unscheduled"]
            total_jobs = len(scheduled) + len(unscheduled)

            st.divider()
            m1, m2, m3 = st.columns(3)
            m1.metric("Scheduled Jobs", f"{len(scheduled)} / {total_jobs}")
            m2.metric("Active Crew", f"{num_techs} Technicians")
            m3.metric("Weather-Deferred", f"{len(unscheduled)} Jobs")

            st.markdown("### 🤖 AI Roster Briefing")
            st.info(st.session_state["mgr_schedule_summary"])

            if scheduled:
                df_sched = pd.DataFrame(scheduled)

                # Gráfico de barras horizontales (Timeline por técnico y día)
                st.markdown("### 📊 Crew Shift Timeline (UTC)")
                fig_gantt = go.Figure()
                task_colors = {
                    "Blade Replacement": "#EF4444",
                    "Blade Delamination Repair": "#F59E0B",
                    "Tower/Nacelle Inspection": "#10B981",
                }
                for t_name in df_sched["Task"].unique():
                    sub = df_sched[df_sched["Task"] == t_name]
                    durations_ms = (sub["End_UTC"] - sub["Start_UTC"]).dt.total_seconds() * 1000
                    fig_gantt.add_trace(go.Bar(
                        name=t_name,
                        y=sub["Technician"] + " (" + sub["Day"] + ")",
                        x=durations_ms,
                        base=sub["Start_UTC"],
                        orientation="h",
                        marker_color=task_colors.get(t_name, "#38BDF8"),
                        text=sub["Job ID"] + " [" + sub["Time Window (UTC)"] + "]",
                        textposition="inside",
                        hovertemplate="<b>%{y}</b><br>%{text}<extra></extra>",
                    ))

                fig_gantt.update_xaxes(type="date", tickformat="%b %d\n%H:%M")
                fig_gantt.update_layout(
                    barmode="overlay",
                    height=max(260, len(df_sched) * 34),
                    margin=dict(l=10, r=10, t=20, b=20),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
                )
                st.plotly_chart(fig_gantt, use_container_width=True)

                st.markdown("### 📋 Detailed Daily Assignment Table")
                display_cols = ["Day", "Date", "Time Window (UTC)", "Technician", "Job ID", "Duration (h)"]
                st.dataframe(df_sched[display_cols], use_container_width=True, hide_index=True)

            if unscheduled:
                st.markdown("### ⚠️ Unscheduled / Deferred Tasks")
                st.dataframe(pd.DataFrame(unscheduled), use_container_width=True, hide_index=True)

        st.stop()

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

# 4. Ubicación mediante mapa offline clicable (sincronizado con selector / Custom)
st.markdown("**Select Wind Farm Location** *(click a pin on the map)*")

current_site = st.session_state.get("site_val", "Suderdeich")
clicked_site = render_offline_germany_map(current_site)

if clicked_site and clicked_site != current_site:
    st.session_state["site_val"] = clicked_site
    st.rerun()

site_names = list(KNOWN_SITES.keys())
default_site_idx = site_names.index(st.session_state.get("site_val", "Suderdeich"))
site_choice = st.selectbox("Selected Location (or switch to Custom Coordinates)", site_names, index=default_site_idx)

if site_choice != st.session_state.get("site_val"):
    st.session_state["site_val"] = site_choice
    st.rerun()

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
    st.caption(f"📍 Active Site: **{site_choice}** — Fixed coordinates: **{lat:.4f}°N, {lon:.4f}°E**")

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