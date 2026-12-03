import streamlit as st


def inject_mobile_css():
    """Inyecta estilos CSS Mobile-First para que la app se vea como una aplicación móvil."""
    st.markdown("""
        <style>
        .block-container {
            max-width: 500px;
            padding-top: 1.5rem;
            padding-bottom: 2.5rem;
        }
        div.stButton > button {
            min-height: 48px;
            font-weight: 600;
            border-radius: 10px;
        }
        .windops-card {
            padding: 16px;
            border-radius: 12px;
            margin-bottom: 12px;
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            box-shadow: 0 2px 6px rgba(0, 0, 0, 0.08);
        }
        .sms-box {
            background: #f1f5f9;
            color: #0f172a;
            border: 1px dashed #64748b;
            border-radius: 12px;
            padding: 12px 14px;
            margin-top: 10px;
            font-family: "Courier New", Courier, monospace;
            font-size: 0.88rem;
        }
        </style>
    """, unsafe_allow_html=True)


def render_cache_banner(meta_info):
    """Muestra un aviso explícito de antigüedad cuando se usan datos en caché (Nivel 4)."""
    if meta_info.get("is_cached"):
        fetched_at = meta_info.get("fetched_at", "Unknown")
        window_cached = meta_info.get("window_cached", "")
        st.markdown(f"""
            <div style="background-color:#eff6ff; border:1px solid #93c5fd; color:#1e3a8a;
                        padding:10px 14px; border-radius:10px; margin-bottom:12px; font-size:0.88rem;">
                📡 <strong>Offline / Cached Forecast Active</strong><br>
                Last sync: <code>{fetched_at}</code><br>
                Cached range: <code>{window_cached}</code>
            </div>
        """, unsafe_allow_html=True)


def render_decision_card(decision, safe_window, reason, role, horizon_label):
    """Dibuja la tarjeta principal de decisión GO / DELAY / NO-GO adaptada a móvil."""
    styles = {
        "GO": {
            "bg": "#dcfce7",
            "border": "#16a34a",
            "text": "#14532d",
            "badge": "✅ GO — PROCEED",
        },
        "DELAY": {
            "bg": "#fef3c7",
            "border": "#d97706",
            "text": "#78350f",
            "badge": "⚠️ DELAY — POSTPONE",
        },
        "NO-GO": {
            "bg": "#fee2e2",
            "border": "#dc2626",
            "text": "#7f1d1d",
            "badge": "🛑 NO-GO — UNSAFE",
        },
    }
    cfg = styles.get(decision, styles["NO-GO"])

    st.markdown(f"""
        <div class="windops-card" style="background-color:{cfg['bg']}; border-left:6px solid {cfg['border']}; color:{cfg['text']};">
            <div style="font-size:0.8rem; font-weight:600; text-transform:uppercase; opacity:0.85;">
                {role} · Horizon: {horizon_label}
            </div>
            <h3 style="margin:4px 0 8px 0; color:{cfg['text']};">{cfg['badge']}</h3>
            <p style="margin:0 0 6px 0; font-size:0.95rem;">
                <strong>Safe continuous window:</strong> {safe_window}
            </p>
            <p style="margin:0; font-size:0.9rem;">
                <strong>Trigger:</strong> {reason}
            </p>
        </div>
    """, unsafe_allow_html=True)


def render_sms_alert(decision, task, site, reason, safe_window):
    """Simula un SMS compacto (máx. 160 caracteres) exclusivamente para zonas con poca cobertura."""
    short_task = "Blade Replacement" if "Blade Replacement" in task else task
    raw_sms = f"[SE SAFETY] {decision}: {short_task} @ {site}. {reason}. Window: {safe_window}"
    sms_text = raw_sms[:157] + "..." if len(raw_sms) > 160 else raw_sms

    st.markdown(f"""
        <div class="sms-box">
            <div style="font-size:0.75rem; font-weight:700; color:#475569; margin-bottom:4px;">
                📲 LOW-CONNECTIVITY SMS ALERT ({len(sms_text)}/160 chars)
            </div>
            <div>{sms_text}</div>
        </div>
    """, unsafe_allow_html=True)


# --- NIVEL 4: Descomentar si se desea añadir notificación Push además del SMS ---
# def render_push_notification(decision, task, site, reason, safe_window):
#     st.info(f"🔔 PUSH [{decision}] {task} @ {site}: {reason} (Window: {safe_window})")