import os
import json
from typing import Optional
import streamlit as st
from google import genai
from google.genai import types
from pydantic import BaseModel

MODEL = "gemini-3.5-flash-lite"


class VoiceCommand(BaseModel):
    is_clear: bool
    retry_prompt: str
    role: Optional[str] = None
    task: Optional[str] = None
    location: Optional[str] = None
    custom_lat: Optional[float] = None
    custom_lon: Optional[float] = None
    date: Optional[str] = None  # YYYY-MM-DD
    time: Optional[str] = None  # HH:MM (24h)

def _get_client():
    # Busca la clave en variables de entorno o en .streamlit/secrets.toml
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key and "GEMINI_API_KEY" in st.secrets:
        api_key = st.secrets["GEMINI_API_KEY"]
    return genai.Client(api_key=api_key) if api_key else None

def parse_voice_command(audio_bytes: bytes, valid_tasks: list[str], valid_sites: list[str]) -> dict:
    """Interpreta el comando de voz o pide repetirlo si es ambiguo o incompleto."""
    client = _get_client()
    if client is None:
        raise ValueError("Missing GEMINI_API_KEY (Voice recognition requires online AI).")

    prompt = (
        "Listen to this wind farm operator voice command (may be in English or Spanish) and extract the parameters.\n"
        f"- Allowed tasks (MUST map to the closest exact string in this list): {valid_tasks}\n"
        f"- Allowed locations (map to the closest exact string in this list, or 'Custom Coordinates' if lat/lon are spoken): {valid_sites}\n"
        "- If coordinates are spoken, fill custom_lat and custom_lon as decimal numbers; otherwise leave them null.\n"
        "- Allowed roles: ['Site Technician', 'Site Manager']\n"
        "- Date format: YYYY-MM-DD. IMPORTANT: Always use year 2025 unless another year is explicitly stated.\n"
        "- Time format: HH:MM in 24-hour UTC format (default to '08:00' if omitted).\n\n"
        "CRITICAL SAFETY RULE:\n"
        "- Do NOT guess or invent values if the audio is noisy, unintelligible, or missing the task, location, or date.\n"
        "- If any of those three (task, location, or date) is missing or unclear, set is_clear = false and write a short, polite spoken sentence in retry_prompt (in the same language the user spoke) explaining what wasn't understood and asking them to tap the microphone and repeat.\n"
        "- Only set is_clear = true when task, location, and date are clearly identified."
    )

    response = client.models.generate_content(
        model=MODEL,
        contents=[
            types.Part.from_bytes(data=audio_bytes, mime_type="audio/wav"),
            prompt,
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=VoiceCommand,
        ),
    )
    return json.loads(response.text)

def generate_briefing(role: str, task: str, location: str, result: dict) -> str:
    decision = result.get("decision", "UNKNOWN")
    safe_window = result.get("safe_window", "None")
    reason = result.get("reason", "No details available.")
    differentiator = result.get("key_differentiator", "")
    rationales = "; ".join(result.get("rationales", [])) or "Standard operational limits."

    prompt = (
        f"You are an operational safety copilot for wind farm operations. "
        f"User role: {role}. Task: {task} at {location}. "
        f"Task operational profile (key differentiator): {differentiator} "
        f"System decision: {decision}. "
        f"Recommended safe continuous window: {safe_window}. "
        f"Technical trigger: {reason}. "
        f"Safety rationale: {rationales}. "
        "Explain this decision clearly in 2 concise sentences tailored to the user's role, "
        "connecting the detected weather constraint with the task's specific sensitivity and the recommended action."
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


def answer_what_if(
    role: str,
    task: str,
    location: str,
    result: dict,
    question: str = "",
    audio_bytes: bytes = None
) -> str:
    windows = result.get("all_windows", [])
    windows_summary = ", ".join(
        f"{w[0].strftime('%Y-%m-%d %H:%M')} to {w[1].strftime('%H:%M')} UTC"
        for w in windows[:6]
    ) or "None available in the forecast horizon"

    differentiator = result.get("key_differentiator", "")
    user_query = question if question else "Listen to the attached voice question from the field operator."

    prompt = (
        f"Context: Wind farm '{location}', Role: '{role}', Task: '{task}'. "
        f"Task operational profile: {differentiator} "
        f"Current evaluation: {result.get('decision')} — {result.get('reason')}. "
        f"All valid continuous safe windows in the forecast period: {windows_summary}. "
        f"User what-if question: {user_query}. "
        "Answer concisely in 2-3 practical sentences suitable to be read aloud, "
        "grounded strictly in the valid windows and safety limits above."
    )

    try:
        client = _get_client()
        if client is None:
            raise ValueError("Missing GEMINI_API_KEY")

        if audio_bytes:
            contents = [
                types.Part.from_bytes(data=audio_bytes, mime_type="audio/wav"),
                prompt,
            ]
        else:
            contents = prompt

        response = client.models.generate_content(model=MODEL, contents=contents)
        return response.text
    except Exception:
        return (
            f"Offline fallback: Available safe continuous windows for {task} at {location} "
            f"are: {windows_summary}."
        )

def summarize_team_schedule(
    location: str,
    num_techs: int,
    horizon_days: int,
    schedule_result: dict,
) -> str:
    scheduled = schedule_result.get("scheduled", [])
    unscheduled = schedule_result.get("unscheduled", [])

    sched_lines = [
        f"- {r['Date']} ({r['Time Window (UTC)']} UTC): {r['Technician']} -> {r['Job ID']}"
        for r in scheduled[:15]
    ]
    unsched_lines = [
        f"- {u['Job ID']}: {u['Reason']}"
        for u in unscheduled[:10]
    ]

    prompt = (
        f"You are an offshore/onshore wind farm Site Manager copilot at {location}. "
        f"We planned a {horizon_days}-day roster for {num_techs} technicians.\n"
        f"Scheduled tasks ({len(scheduled)}):\n" + ("\n".join(sched_lines) or "None") + "\n"
        f"Unscheduled tasks ({len(unscheduled)}):\n" + ("\n".join(unsched_lines) or "None") + "\n"
        "Write a crisp 3-sentence operational summary highlighting crew utilization, "
        "key weather windows leveraged, and any deferred tasks due to safety thresholds."
    )

    try:
        client = _get_client()
        if client is None:
            raise ValueError("Missing GEMINI_API_KEY")
        response = client.models.generate_content(model=MODEL, contents=prompt)
        return response.text
    except Exception:
        return (
            f"Scheduled {len(scheduled)} of {len(scheduled) + len(unscheduled)} technician jobs "
            f"across {horizon_days} days at {location} using {num_techs} technicians. "
            f"{len(unscheduled)} tasks remained unscheduled due to weather limits or crew capacity."
        )