import pandas as pd
from pathlib import Path

# Apunta a la carpeta tablas_csv situada en la raíz del proyecto (_hackstem/tablas_csv/)
CSV_DIR = Path(__file__).resolve().parent.parent / "tablas_csv"


def load_sites_from_csv(filename="locations.csv"):
    ruta = CSV_DIR / filename

    # Usamos las coordenadas oficiales del documento mientras los CSV no estén listos.
    # Para escalar a Nivel 4 con todos los parques, descomenta las líneas inferiores:
    if True or not ruta.exists():
        return {
            "Natenstedt": {
                "lat": 52.8,
                "lon": 8.5,
                "from": "2025-01-01",
                "to": "2025-12-31",
                "default_date": "2025-04-01",  # Attempt 1 oficial (Blade Replacement)
                "attempt_2": "2025-06-28",     # Attempt 2 oficial (Blade Replacement)
            },
            # --- NIVEL 4: Descomentar para habilitar el resto de parques oficiales ---
            # "Schonwohld": {"lat": 54.3, "lon": 10.0, "from": "2025-01-01", "to": "2025-12-31", "default_date": "2025-01-10", "attempt_2": "2025-10-08"},
            # "Suderdeich": {"lat": 54.2, "lon": 8.9, "from": "2025-01-01", "to": "2025-12-31", "default_date": "2025-01-02", "attempt_2": "2025-10-10"},
            # "Leiferde":   {"lat": 52.2, "lon": 10.5, "from": "2025-01-01", "to": "2025-12-31", "default_date": "2025-01-09", "attempt_2": "2025-03-27"},
        }

    # sep=None y engine='python' detectan automáticamente si usa ',' o ';'
    df = pd.read_csv(ruta, sep=None, engine="python")

    # Limpia espacios extra en los nombres de las columnas por si acaso
    df.columns = df.columns.str.strip().str.lower()

    # Imprime columnas en consola la primera vez para verificar nombres
    print("Columnas detectadas:", list(df.columns))

    sites_dict = {}
    for _, row in df.iterrows():
        # Ajusta 'site_name', 'lat' y 'lon' si mañana se llaman distinto
        nombre = str(row["site_name"]).strip()
        sites_dict[nombre] = {
            "lat": float(str(row["lat"]).replace(",", ".")),
            "lon": float(str(row["lon"]).replace(",", ".")),
            # Si el CSV trae fechas por parque, las guardas aquí también:
            "from": str(row.get("date_ini", "2025-01-01")).strip(),
            "to": str(row.get("date_end", "2025-12-31")).strip(),
        }
    return sites_dict


def load_thresholds_from_csv(filename="task_thresholds.csv"):
    ruta = CSV_DIR / filename

    # Forzamos el respaldo oficial porque los CSV actuales están mal configurados.
    # Cuando arregléis los CSV, cambia 'if True or not ruta.exists():' por 'if not ruta.exists():'
    if True or not ruta.exists():
        return {
            "Blade Replacement After Severe Damage/Burnout": {
                "role": "Site Technician",
                "horizon_days": 1,     # 24 hours ahead (Site Technician)
                "duration_h": 5.0,     # At least 5 consecutive suitable hours
                "ws_max": 11.0,        # ws_100m <= 11 m/s
                "gust_max": 12.0,      # wg_100m <= 12 m/s
                "lpi_max": 25.0,       # lpi < 25 %
                "tp_max": 0.5,         # tp < 0.5 mm/h
                "ice_max": 0.0,        # ia_bld1 == 0 (no icing)
                "temp_min": -5.0,      # t_2m > -5 °C
                "temp_max": 30.0,      # t_2m < 30 °C
                "rh_max": 92.0,        # r_100m < 92 %
            },
            # --- NIVEL 4: Descomentar para escalar a las 6 tareas oficiales ---
            # "Blade Delamination Repair": {
            #     "role": "Site Technician", "horizon_days": 1, "duration_h": 3.0,
            #     "ws_max": 11.0, "gust_max": 12.0, "lpi_max": 25.0, "tp_max": 0.5,
            #     "ice_max": 0.0, "temp_min": -7.0, "temp_max": 30.0, "rh_max": 92.0,
            # },
            # "Tower/Nacelle Inspection & Troubleshooting": {
            #     "role": "Site Technician", "horizon_days": 1, "duration_h": 2.0,
            #     "ws_max": 12.0, "gust_max": 15.0, "lpi_max": 25.0, "tp_max": 2.0,
            #     "ice_max": 0.0, "temp_min": -10.0, "temp_max": 32.0, "rh_max": 95.0,
            # },
            # "Site Access & Work Authorization": {
            #     "role": "Site Manager", "horizon_days": 5, "duration_h": 9.0,
            #     "ws_max": 15.0, "gust_max": 20.0, "lpi_max": 75.0, "tp_max": 2.0,
            #     "ice_max": 0.0, "temp_min": -10.0, "temp_max": 32.0, "rh_max": 99.0,
            # },
            # "Major Corrective Maintenance": {
            #     "role": "Site Manager", "horizon_days": 5, "duration_h": 5.0,
            #     "ws_max": 12.0, "gust_max": 15.0, "lpi_max": 25.0, "tp_max": 1.0,
            #     "ice_max": 0.0, "temp_min": -5.0, "temp_max": 32.0, "rh_max": 95.0,
            # },
            # "Crane Operation": {
            #     "role": "Site Manager", "horizon_days": 5, "duration_h": 4.0,
            #     "ws_max": 11.0, "gust_max": 12.0, "lpi_max": 25.0, "tp_max": 0.5,
            #     "ice_max": 0.0, "temp_min": -5.0, "temp_max": 32.0, "rh_max": 95.0,
            # },
        }

    # sep=None y engine='python' detectan automáticamente si usa ',' o ';'
    df = pd.read_csv(ruta, sep=None, engine="python")
    df.columns = df.columns.str.strip().str.lower()
    return df.set_index("task").to_dict(orient="index")


if __name__ == "__main__":
    print(load_sites_from_csv())
    print(load_thresholds_from_csv())