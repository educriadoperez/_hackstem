import os
import streamlit as st
from google import genai

MODEL = "gemini-3.5-flash-lite"

def _get_client():
    # Busca la clave en variables de entorno o en .streamlit/secrets.toml
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key and "GEMINI_API_KEY" in st.secrets:
        api_key = st.secrets["GEMINI_API_KEY"]
    return genai.Client(api_key=api_key) if api_key else None


def generate_briefing(role: str, task: str, location: str, result: dict) -> str:
    decision = result.get("decision", "UNKNOWN")
    safe_window = result.get("safe_window", "None")
    reason = result.get("reason", "No details available.")

    prompt = (
        f"You are an operational safety copilot for wind farm operations. "
        f"User role: {role}. Task: {task} at {location}. "
        f"System decision: {decision}. "
        f"Recommended safe continuous window: {safe_window}. "
        f"Technical trigger: {reason}. "
        "Explain this decision clearly in 2 concise sentences tailored to the user's role, "
        "explicitly citing the detected weather constraint and the recommended action."
    )

    try:
        client = _get_client()
        if client is None:
            raise ValueError("Missing GEMINI_API_KEY")
        response = client.models.generate_content(model=MODEL, contents=prompt)
        return response.text
    except Exception:
        # Respaldo determinista automático si estás en Modo Offline sin internet
        return (
            f"[{decision} — {location}] For {task} ({role}), {reason}. "
            f"Recommended operational window: {safe_window}."
        )


def answer_what_if(role: str, task: str, location: str, result: dict, question: str) -> str:
    windows = result.get("all_windows", [])
    windows_summary = ", ".join(
        f"{w[0].strftime('%Y-%m-%d %H:%M')} to {w[1].strftime('%H:%M')} UTC"
        for w in windows[:6]
    ) or "None available in the forecast horizon"

    prompt = (
        f"Context: Wind farm '{location}', Role: '{role}', Task: '{task}'. "
        f"Current evaluation: {result.get('decision')} — {result.get('reason')}. "
        f"All valid continuous safe windows in the forecast period: {windows_summary}. "
        f"User what-if question: {question}. "
        "Answer concisely in 2-3 practical sentences grounded strictly in the valid windows and safety limits above."
    )

    try:
        client = _get_client()
        if client is None:
            raise ValueError("Missing GEMINI_API_KEY")
        response = client.models.generate_content(model=MODEL, contents=prompt)
        return response.text
    except Exception:
        return (
            f"Offline fallback: Available safe continuous windows for {task} at {location} "
            f"are: {windows_summary}."
        )