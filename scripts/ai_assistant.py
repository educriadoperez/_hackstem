import os
from pathlib import Path
import pandas as pd
from google import genai

# Lee el archivo .env de la raíz usando solo Python estándar (sin librerías externas)
env_path = Path(__file__).resolve().parent.parent / ".env"
if env_path.exists():
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            key, val = line.strip().split("=", 1)
            os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))

api_key = os.environ.get("GEMINI_API_KEY")
client = genai.Client(api_key=api_key) if api_key else None


def summarize_weather_for_ai(weather_df):
    """Convierte el DataFrame de 10 minutos en un resumen horario legible para el asistente."""
    if weather_df is None or weather_df.empty:
        return "No forecast timeseries available."

    # Agrupamos en bloques de 3 horas dentro del horario laboral (08:00-17:00 UTC) para no saturar el prompt
    work_df = weather_df[(weather_df.index.hour >= 8) & (weather_df.index.hour < 17)]
    if work_df.empty:
        work_df = weather_df

    agg_rules = {}
    if "ws_100m" in work_df.columns:
        agg_rules["ws_100m"] = "max"
    if "wg_100m" in work_df.columns:
        agg_rules["wg_100m"] = "max"
    if "lpi" in work_df.columns:
        agg_rules["lpi"] = "max"
    if "tp" in work_df.columns:
        agg_rules["tp"] = "max"
    if "ia_bld1" in work_df.columns:
        agg_rules["ia_bld1"] = "max"
    if "t_2m" in work_df.columns:
        agg_rules["t_2m"] = "mean"
    if "r_100m" in work_df.columns:
        agg_rules["r_100m"] = "max"

    resampled = work_df.resample("3h").agg(agg_rules).dropna(how="all")
    lines = []
    for ts, row in resampled.iterrows():
        parts = [f"{ts.strftime('%Y-%m-%d %H:%M UTC')}:"]
        if "ws_100m" in row:
            parts.append(f"wind={row['ws_100m']:.1f}m/s")
        if "wg_100m" in row:
            parts.append(f"gust={row['wg_100m']:.1f}m/s")
        if "lpi" in row:
            parts.append(f"lightning={row['lpi']:.0f}%")
        if "tp" in row:
            parts.append(f"rain={row['tp']:.2f}mm/h")
        if "ia_bld1" in row:
            parts.append(f"ice={row['ia_bld1']:.2f}")
        if "t_2m" in row:
            parts.append(f"temp={row['t_2m']:.1f}C")
        if "r_100m" in row:
            parts.append(f"rh={row['r_100m']:.0f}%")
        lines.append(" ".join(parts))

    return "\n".join(lines[:16])


def generate_briefing(role, task, result_safety, site="Natenstedt", planned_start=None, offline=False):
    decision = result_safety.get("decision", "NO-GO")
    safe_window = result_safety.get("safe_window", "Unavailable")
    reason = result_safety.get("reason", "Weather conditions exceed task limits")

    # Respaldo inmediato si estamos en modo offline o no hay API Key configurada
    fallback_text = (
        f"**[{decision}] Operational Guidance for {role}:** {reason}. "
        f"Recommended continuous working window: **{safe_window}**."
    )
    if offline or client is None:
        return fallback_text

    prompt = f"""
    You are an operational safety AI assistant for wind farm field operations.
    Write a concise, mobile-friendly briefing in English (maximum 3 short sentences) for a {role}.

    Context:
    - Site: {site}
    - Task: {task}
    - Planned Start: {planned_start}
    - Safety Engine Decision: {decision}
    - Primary Reason: {reason}
    - Safe Continuous Window: {safe_window}

    Explain clearly why this decision was made and what concrete action the {role} should take now.
    Do not invent meteorological numbers not provided above.
    """

    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
        )
        return response.text
    except Exception as err:
        print(f"Error llamando a Gemini en generate_briefing: {err}")
        return fallback_text


def answer_what_if(role, task, question, eval_data=None, offline=False):
    if offline or client is None:
        return "⚠️ **Offline Mode active:** AI What-If chat requires an active connection. Check the safe continuous window displayed above."

    context_block = "No active safety evaluation loaded yet."
    if eval_data:
        res = eval_data.get("result_safety", {})
        weather_summary = summarize_weather_for_ai(eval_data.get("weather_df"))
        context_block = f"""
        - Site: {eval_data.get('site', 'Natenstedt')}
        - Planned Start: {eval_data.get('planned_start')}
        - Task Thresholds: {eval_data.get('task_cfg')}
        - Current Safety Verdict: {res.get('decision')} ({res.get('reason')})
        - Best Continuous Safe Window Found: {res.get('safe_window')}
        - Working-Hours Weather Forecast Summary (08:00-17:00 UTC):
        {weather_summary}
        """

    prompt = f"""
    You are an AI wind-farm safety assistant helping a {role} with the task "{task}".
    Answer the user's what-if question in English concisely (3-4 sentences max) based strictly on the operational context and forecast summary below.
    Remember: working hours are 08:00 to 17:00 UTC, and all 7 weather thresholds must be met continuously for the entire task duration.

    Operational Context:
    {context_block}

    User Question: "{question}"
    """

    try:
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
        )
        return response.text
    except Exception as err:
        print(f"Error llamando a Gemini en answer_what_if: {err}")
        return f"⚠️ Could not reach AI service ({err}). Rely on the deterministic safety window shown above."