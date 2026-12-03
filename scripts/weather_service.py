import requests
import pandas as pd
import json
from pathlib import Path

url_api = "https://fnsbxsrvsdsdojwe01-g3d8a4ajdmg4dtaw.westeurope-01.azurewebsites.net/api/timeseries/simulation/json"


def _cache_covers_request(data: dict, lat: float, lon: float, req_from_ms: int, req_to_ms: int) -> bool:
    """Verifica que el JSON cacheado pertenezca a las mismas coordenadas y cubra todo el rango temporal pedido."""
    try:
        cached_from = int(data.get("from", 0))
        cached_to = int(data.get("to", 0))
        coord = data.get("data", [{}])[0].get("coordinate", {})
        same_coords = (
            abs(float(coord.get("lat", -999)) - float(lat)) < 1e-4
            and abs(float(coord.get("lon", -999)) - float(lon)) < 1e-4
        )
        covers_time = (cached_from <= req_from_ms) and (cached_to >= req_to_ms)
        return same_coords and covers_time
    except Exception:
        return False


def get_weather_data(lat, lon, date_ini, date_end, offline=False):
    cache_dir = Path(__file__).parent.parent / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_path = cache_dir / f"cache_{lat}_{lon}_{date_ini}_{date_end}.json"

    # Convertir a timestamp en milisegundos (UTC) cubriendo todo el día final
    from_timestamp = int(pd.Timestamp(date_ini, tz="UTC").timestamp() * 1000)
    to_timestamp = int((pd.Timestamp(date_end, tz="UTC") + pd.Timedelta(days=1)).timestamp() * 1000)

    if offline:
        # 1. Coincidencia exacta por nombre de archivo
        if cache_path.exists():
            with open(cache_path, "r", encoding="utf-8") as f:
                return json.load(f)

        # 2. Coincidencia parcial: algún caché de esas coordenadas cubre un periodo más amplio que incluye estas fechas
        for candidate in cache_dir.glob(f"cache_{lat}_{lon}_*.json"):
            with open(candidate, "r", encoding="utf-8") as f:
                candidate_data = json.load(f)
            if _cache_covers_request(candidate_data, lat, lon, from_timestamp, to_timestamp):
                return candidate_data

        # 3. Sin datos válidos en caché: lanzar error explícito para no mezclar ubicaciones ni fechas
        raise FileNotFoundError(
            f"No cached forecast found for ({lat}, {lon}) from {date_ini} to {date_end}. "
            "Turn off Offline Mode once to download and cache this scenario."
        )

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

    # Guarda copia local específica para esta ubicación y ventana temporal
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(weather_data, f, indent=2)

    return weather_data