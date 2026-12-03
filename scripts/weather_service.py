import requests
import pandas as pd
import json
import os
from datetime import datetime, timezone
from pathlib import Path

# API endpoint oficial
url_api = "https://fnsbxsrvsdsdojwe01-g3d8a4ajdmg4dtaw.westeurope-01.azurewebsites.net/api/timeseries/simulation/json"

# Definir ubicación y periodo de tiempo (por defecto: Attempt 1 de Blade Replacement en Natenstedt + 1 día)
date_ini = '2025-04-01'
date_end = '2025-04-02'

# Las 7 variables meteorológicas oficiales requeridas por los umbrales de tarea
WEATHER_VARIABLES = [
    "ws_100m",  # Mean wind speed (m/s)
    "wg_100m",  # Wind gusts (m/s)
    "lpi",      # Lightning probability (%)
    "tp",       # Precipitation (mm/h)
    "ia_bld1",  # Ice on blades (kg/m2)
    "t_2m",     # Temperature at 2 m (°C)
    "r_100m",   # Relative humidity (%)
]


def _parse_weather_json_to_df(raw_json):
    """Convierte el JSON de la API o de sample_weather.json en una tabla ordenada por fecha UTC."""
    records = raw_json if isinstance(raw_json, list) else raw_json.get("data", [])
    if not records or "variables" not in records[0]:
        return pd.DataFrame()

    series_dict = {}
    for var in records[0]["variables"]:
        var_name = var.get("id") or var.get("name")
        for point in var.get("series", []):
            ts = pd.to_datetime(point["date"], utc=True)
            series_dict.setdefault(ts, {})[var_name] = point["value"]

    df = pd.DataFrame.from_dict(series_dict, orient="index").sort_index()
    df.index.name = "timestamp_utc"
    return df


def get_weather_data(lat, lon, date_ini, date_end, offline=False):
    cache_path = Path(__file__).parent / "sample_weather.json"   # Aqui poner el nombre del archivo de datos que nos den. No podemos descartar que nos lo den en CSV

    weather_data = None
    source = "offline_cache"

    # IN OFFLINE MODE, IT JUST RETURNS THE LAST DATA OBTAINED
    if offline and cache_path.exists():
        with open(cache_path, "r", encoding="utf-8") as f:
            weather_data = json.load(f)

    # IN ONLINE MODE, IT FETCHES THE LAST DATA FROM THE API AND RETURNS IT
    if weather_data is None:
        # Convertir a timestamp en milisegundos
        from_timestamp = int(pd.Timestamp(date_ini).timestamp() * 1000)
        to_timestamp = int(pd.Timestamp(date_end).timestamp() * 1000)

        params = {
            "from": from_timestamp,
            "to": to_timestamp,
            "coordinates": [{"lat": lat, "lon": lon}],
            "variables": WEATHER_VARIABLES,
        }

        try:
            response = requests.post(url_api, json=params, timeout=15)
            if response.ok:
                response.raise_for_status()
                weather_data = response.json()
                source = "live_api"

                # Guarda una copia local
                with open(cache_path, "w", encoding="utf-8") as f:
                    json.dump(weather_data, f, indent=2)
            else:
                print(response.text)
        except requests.RequestException as err:
            print(f"Error de conexión con la API: {err}")

        # Respaldo offline si falla la conexión en campo
        if weather_data is None and cache_path.exists():
            with open(cache_path, "r", encoding="utf-8") as f:
                weather_data = json.load(f)
            source = "offline_cache"

    if weather_data is None:
        return pd.DataFrame(), {
            "source": "none",
            "fetched_at": "No cached file",
            "is_cached": True,
            "window_cached": f"{date_ini} → {date_end}",
        }

    mtime = os.path.getmtime(cache_path)
    fetched_dt = datetime.fromtimestamp(mtime, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    weather_df = _parse_weather_json_to_df(weather_data)

    # Extraemos el rango real de fechas que contiene la tabla (útil si offline_mode carga un JSON antiguo)
    if not weather_df.empty:
        cached_range = f"{weather_df.index.min().strftime('%Y-%m-%d %H:%M')} → {weather_df.index.max().strftime('%Y-%m-%d %H:%M')} UTC"
    else:
        cached_range = f"{date_ini} → {date_end}"

    meta_info = {
        "source": source,
        "fetched_at": fetched_dt,
        "is_cached": source != "live_api",
        "window_cached": cached_range,
    }
    return weather_df, meta_info