import pandas as pd
from pathlib import Path

def load_sites_from_csv(filename="locations.csv"):
    ruta = Path(__file__).parent / filename
    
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
            "from": str(row.get("date_ini", "2025-01-01")),
            "to": str(row.get("date_end", "2025-01-10")),
        }
    return sites_dict

if __name__ == "__main__":
    print(load_sites_from_csv())