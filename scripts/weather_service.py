import requests
import pandas as pd
import json
from pathlib import Path

url_api = "https://fnsbxsrvsdsdojwe01-g3d8a4ajdmg4dtaw.westeurope-01.azurewebsites.net/api/timeseries/simulation/json"

def get_weather_data(lat, lon, date_ini, date_end, offline=False):
    # Guarda un caché específico por ubicación y fechas (y usa sample_weather.json como respaldo)
    cache_dir = Path(__file__).parent.parent
    cache_path = cache_dir / f"cache_{lat}_{lon}_{date_ini}_{date_end}.json"
    fallback_path = cache_dir / "sample_weather.json"

    if offline:
        if cache_path.exists():
            with open(cache_path, "r", encoding="utf-8") as f:
                return json.load(f)
        elif fallback_path.exists():
            with open(fallback_path, "r", encoding="utf-8") as f:
                return json.load(f)

    # Convertir a timestamp en milisegundos (UTC) cubriendo todo el día final
    from_timestamp = int(pd.Timestamp(date_ini, tz="UTC").timestamp() * 1000)
    to_timestamp = int((pd.Timestamp(date_end, tz="UTC") + pd.Timedelta(days=1)).timestamp() * 1000)

    params = {
        "from": from_timestamp,
        "to": to_timestamp,
        "coordinates": [{"lat": lat, "lon": lon}],
        "variables": []
    }

    response = requests.post(url_api, json=params, timeout=20)
    if not response.ok:
        print("API Error:", response.status_code, response.text)
        response.raise_for_status()

    weather_data = response.json()

    # Guarda copia local tanto específica como general
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(weather_data, f, indent=2)
    with open(fallback_path, "w", encoding="utf-8") as f:
        json.dump(weather_data, f, indent=2)

    return weather_data