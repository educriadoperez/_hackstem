import json
import pandas as pd
from pathlib import Path

ruta_json = Path(__file__).parent / "sample_weather.json"

with open(ruta_json, "r", encoding="utf-8") as f:
    data = json.load(f)

# Imprimimos las claves del primer nivel para ver cómo viene estructurado
print("Claves:", data.keys() if isinstance(data, dict) else type(data))

# Si data es una lista de registros o tiene una clave tipo 'data'/'timeseries', lo vemos rápido:
print(str(data)[:600])