# 🌬️ WindyOps AI

WindyOps AI is a role-aware operational weather-safety assistant for wind-farm teams. It combines task-specific safety rules, weather forecasts, an offline Germany map, continuous weather-window analysis, and optional Gemini AI explanations in a Streamlit interface.

## Features

- **Role-aware workflows**: Site Technician and Site Manager profiles.
- **Safety decisions**: `GO`, `DELAY`, or `NO-GO` based on continuous safe working windows.
- **Operational tasks**:
  - Site Manager: site access, major corrective maintenance, and crane operation
  - Site Technician: blade replacement, blade delamination repair, and tower/nacelle inspection.
      - The technician role also incorporates the Crew & Multi-Day Roster Planner feature to schedule a desired amount of tasks ordered for a specified team of           technicians in a risk-free, optimal way.
- **Three workspace modes**:
  - **User**: manually select a task, location, date, and time.
  - **Tester**: quickly load official benchmark scenarios.
  - **Hands-Free**: provide a voice command and receive a spoken safety readout.
- **Offline support**: cached weather forecasts and a 100% offline vector map.
- **What-if assistance**: ask about alternative dates or times.
- **SMS fallback**: generates a compact low-signal alert payload.
- **AI briefings**: Gemini generates role-tailored explanations and deterministic fallback text is available without an API key.

## How It Works

1. Select a role and workspace mode.
2. Choose a task, wind farm, and planned start time.
3. Fetch live weather data or use a matching cached forecast.
4. The risk engine applies the task's CSV-defined thresholds at 10-minute intervals.
5. It finds continuous safe windows between 08:00 and 17:00 UTC.
6. The app reports `GO`, `DELAY`, or `NO-GO`, with a recommended window and technical rationale.

Safety rules and benchmark scenarios are loaded from `tablas_csv/`, while weather responses are cached under `cache/`.

## Requirements

- Python 3.10 or newer
- Internet access for live forecasts and Gemini features
- A Gemini API key only for AI voice recognition and online AI answers

## Installation

From the project root in Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Run the App

```powershell
streamlit run scripts/app.py
```

Streamlit normally opens the app at `http://localhost:8501`.

## Optional Gemini Configuration

For voice commands and AI-generated briefings, set the API key as an environment variable:

```powershell
$env:GEMINI_API_KEY="your-api-key"
streamlit run scripts/app.py
```

Alternatively, create `.streamlit/secrets.toml`:

```toml
GEMINI_API_KEY = "your-api-key"
```

The app can still perform deterministic weather-risk checks without Gemini. Voice recognition, however, requires the API key.

## Offline Mode

Enable **Offline Mode (cached data)** in the app. The app will only accept cache entries that:

- match the selected coordinates, and
- cover the requested forecast period.

If a suitable cache is unavailable, switch offline mode off and run the scenario once while online to download and save it.

The root-level cache JSON files and the `cache/` directory contain example cached forecasts.

## Project Structure

```text
scripts/
  app.py             Streamlit user interface
  ai_assistant.py    Gemini voice, briefing, and what-if assistance
  risk_engine.py     Safety thresholds and continuous-window evaluation
  weather_service.py Live forecast retrieval and local caching

tablas_csv/          Official task rules and benchmark scenarios
cache/               Cached weather forecasts
requirements.txt     Python dependencies
```

## Important Safety Note

This application is a decision-support prototype. It does not replace approved site procedures, trained personnel, supervisor authorization, or real-time safety systems.
