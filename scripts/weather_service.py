import requests
import pandas as pd
import json
from pathlib import Path

# API endpoint oficial
url_api = "https://fnsbxsrvsdsdojwe01-g3d8a4ajdmg4dtaw.westeurope-01.azurewebsites.net/api/timeseries/simulation/json"

# Definir ubicación y periodo de tiempo
date_ini = '2025-01-01'
date_end = '2025-01-10'

def get_weather_data(lat, lon, date_ini, date_end, offline=False):
    cache_path = Path(__file__).parent / "sample_weather.json"   # Aqui poner el nombre del archivo de datos que nos den. No podemos descartar que nos lo den en CSV

    # IN OFFLINE MODE, IT JUST RETURNS THE LAST DATA OBTAINED
    if offline and cache_path.exists():
        with open(cache_path, "r", encoding="utf-8") as f:
            return json.load(f)

    # IN ONLINE MODE, IT FETCHES THE LAST DATA FROM THE API AND RETURNS IT
    # Convertir a timestamp en milisegundos
    from_timestamp = int(pd.Timestamp(date_ini).timestamp() * 1000)
    to_timestamp = int(pd.Timestamp(date_end).timestamp() * 1000)

    params = {
        "from": from_timestamp,
        "to": to_timestamp,
        "coordinates": [{"lat": lat, "lon": lon}],
        "variables": []
    }

    response = requests.post(url_api, json=params, timeout=15)
    if response.ok:
        response.raise_for_status()
        weather_data = response.json()
    else:
        print(response.text)

    # Guarda una copia local
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(weather_data, f, indent=2)

    return weather_data
