import re
import operator
from pathlib import Path
import pandas as pd
import numpy as np

# Ajusta DATA_DIR si moviste los CSV a una subcarpeta (ej. Path(__file__).parent.parent / "data")
DATA_DIR  = Path(__file__).parent.parent / "tablas_csv"

TASK_FILES = {
    "Site Access & Authorization": "01_site_manager_tarea1_acceso_autorizacion.csv",
    "Major Corrective": "02_site_manager_tarea2_mantenimiento_correctivo.csv",
    "Crane Operation": "03_site_manager_tarea3_operacion_grua.csv",
    "Blade Replacement": "04_technician_tarea1_sustitucion_pala.csv",
    "Blade Delamination Repair": "05_technician_tarea2_reparacion_delaminacion.csv",
    "Tower/Nacelle Inspection": "06_technician_tarea3_inspeccion_torre_nacelle.csv",
}

OPS = {
    "<=": operator.le,
    ">=": operator.ge,
    "<": operator.lt,
    ">": operator.gt,
    "==": operator.eq,
}

KEY_DIFFERENTIATORS = {
    "Site Access & Authorization": "Critical baseline check covering the entire working period for general personnel safety.",
    "Major Corrective": "Requires a long 5-hour continuous window combining multi-hazard limits for heavy maintenance.",
    "Crane Operation": "Highly sensitive to sustained wind and gusts at hub height during lifting operations.",
    "Blade Replacement": "The most wind-sensitive task in the challenge; weather windows acceptable for other activities must be rejected here.",
    "Blade Delamination Repair": "The shortest and least weather-restrictive technician task, allowing shorter operational windows when other jobs cannot run.",
    "Tower/Nacelle Inspection": "Short 2-hour safe-access window focused on personnel exposure and rapid exit safety.",
}

def _parse_threshold(acronym: str, thresh_str: str):
    s = str(thresh_str).strip().replace("−", "-")
    if acronym == "ia_bld1":
        return ("==", 0.0)
    m = re.match(r"^(<=|>=|≤|≥|<|>)\s*(-?\d+(?:\.\d+)?)", s)
    if not m:
        raise ValueError(f"Umbral no reconocido: {thresh_str}")
    op_map = {"≤": "<=", "≥": ">=", "<=": "<=", ">=": ">=", "<": "<", ">": ">"}
    return (op_map[m.group(1)], float(m.group(2)))

def _parse_coords(coord_str: str):
    parts = [p.strip() for p in str(coord_str).split(",")]
    lat_m = re.match(r"(-?\d+(?:\.\d+)?)°?\s*([NS])", parts[0], re.I)
    lon_m = re.match(r"(-?\d+(?:\.\d+)?)°?\s*([EW])", parts[1], re.I)
    lat = float(lat_m.group(1)) * (-1 if lat_m.group(2).upper() == "S" else 1)
    lon = float(lon_m.group(1)) * (-1 if lon_m.group(2).upper() == "W" else 1)
    return lat, lon

def load_configs():
    """Carga reglas y escenarios desde los CSV oficiales."""
    df_summary = pd.read_csv(DATA_DIR / "07_resumen_escenarios_roles_tareas.csv")
    df_slots = pd.read_csv(DATA_DIR / "08_franjas_horarias_y_ubicaciones.csv")

    tasks_config = {}
    for _, row in df_summary.iterrows():
        task_name = row["Task"].strip()
        role = row["Role"].strip()
        win_str = str(row["Weather window"]).strip()
        win_hours = 9.0 if "working" in win_str.lower() else float(re.search(r"\d+(?:\.\d+)?", win_str).group())
        horizon_days = 5 if role == "Site Manager" else 1

        df_rules = pd.read_csv(DATA_DIR / TASK_FILES[task_name])
        rules = []
        for _, r_row in df_rules.iterrows():
            acro = r_row["Acronym"].strip()
            op, val = _parse_threshold(acro, r_row["Threshold"])
            rules.append({
                "variable": r_row["Variable"].strip(),
                "acronym": acro,
                "op": op,
                "value": val,
                "raw_threshold": str(r_row["Threshold"]).strip(),
                "rationale": str(r_row["Rationale"]).strip()
            })

        tasks_config[task_name] = {
            "role": role,
            "window_hours": win_hours,
            "horizon_days": horizon_days,
            "main_constraint": str(row["Main constraint"]).strip(),
            "rules": rules
        }

    scenarios = {}
    for _, row in df_slots.iterrows():
        t_name = row["Task"].strip()
        lat, lon = _parse_coords(row["Coordinates"])
        h_days = tasks_config[t_name]["horizon_days"]

        a1_start = pd.to_datetime(row["Attempt 1"])
        a2_start = pd.to_datetime(row["Attempt 2"])

        scenarios[t_name] = {
            "location": row["Location"].strip(),
            "lat": lat,
            "lon": lon,
            "Attempt 1": {
                "date_ini": a1_start.strftime("%Y-%m-%d"),
                "date_end": (a1_start + pd.Timedelta(days=h_days)).strftime("%Y-%m-%d"),
            },
            "Attempt 2": {
                "date_ini": a2_start.strftime("%Y-%m-%d"),
                "date_end": (a2_start + pd.Timedelta(days=h_days)).strftime("%Y-%m-%d"),
            },
        }

    return tasks_config, scenarios

def parse_weather_json(weather_data) -> pd.DataFrame:
    """Convierte el JSON de get_weather_data() en un DataFrame indexado por timestamp UTC."""
    records = {}
    locations_list = weather_data.get("data", []) if isinstance(weather_data, dict) else weather_data

    for loc_entry in locations_list:
        for var_entry in loc_entry.get("variables", []):
            var_name = var_entry.get("name")
            for point in var_entry.get("series", []):
                val = point.get("value")
                if val is not None:
                    ts = pd.to_datetime(point["date"], utc=True)
                    records.setdefault(ts, {})[var_name] = float(val)

    if not records:
        return pd.DataFrame()

    return pd.DataFrame.from_dict(records, orient="index").sort_index()

def evaluate_task_safety(weather_data, task_name: str, planned_start=None, custom_hours=None) -> dict:
    """
    Evalúa si una tarea puede realizarse de forma segura (GO / DELAY / NO-GO).
    Acepta directamente el JSON devuelto por get_weather_data() o un DataFrame ya parseado.
    """
    tasks_config, _ = load_configs()
    task_cfg = tasks_config[task_name]
    diff_text = KEY_DIFFERENTIATORS.get(task_name, task_cfg["main_constraint"])  # <-- AÑADIR ESTA LÍNEA

    df = weather_data if isinstance(weather_data, pd.DataFrame) else parse_weather_json(weather_data)

    if df.empty or not isinstance(df.index, pd.DatetimeIndex):
        return {
            "decision": "NO-GO",
            "safe_window": "None",
            "reason": "No valid timeseries returned by the weather API.",
            "all_windows": [],
            "work_df": pd.DataFrame()
        }
    
    req_hours = float(custom_hours) if custom_hours else float(task_cfg["window_hours"])
    req_steps = int(round(req_hours * 6))  # 6 intervalos de 10 min por hora

    # Filtrar estrictamente el turno operativo: 08:00 a 16:50 UTC (cierra a las 17:00)
    work_df = df[(df.index.hour >= 8) & (df.index.hour < 17)].copy()
    if work_df.empty:
        return {
            "decision": "NO-GO",
            "safe_window": "None",
            "reason": "No weather data available inside working hours (08:00-17:00 UTC).",
            "all_windows": [],
            "work_df": work_df
        }

    # Evaluar los 8 umbrales en cada paso de 10 minutos
    overall_safe = pd.Series(True, index=work_df.index)
    for rule in task_cfg["rules"]:
        col = rule["acronym"]
        if col in work_df.columns:
            overall_safe = overall_safe & OPS[rule["op"]](work_df[col], rule["value"])

    work_df["is_safe"] = overall_safe

    # Buscar bloques continuos sin interrupción dentro de cada día laboral
    valid_windows = []
    for _, day_df in work_df.groupby(work_df.index.date):
        safe_arr = day_df["is_safe"].to_numpy()
        times = day_df.index
        for i in range(len(safe_arr) - req_steps + 1):
            if np.all(safe_arr[i : i + req_steps]):
                w_start = times[i]
                w_end = times[i + req_steps - 1] + pd.Timedelta(minutes=10)
                valid_windows.append((w_start, w_end))

    if planned_start is None:
        planned_start = work_df.index[0]
    else:
        planned_start = pd.to_datetime(planned_start, utc=True)

    # Diagnosticar qué variables incumplen umbral en el tramo inicialmente previsto
    target_end = planned_start + pd.Timedelta(hours=req_hours)
    planned_slice = work_df[(work_df.index >= planned_start) & (work_df.index < target_end)]

    breaches = []
    breach_rationales = []
    if not planned_slice.empty:
        for rule in task_cfg["rules"]:
            col = rule["acronym"]
            if col not in planned_slice.columns:
                continue
            bad_mask = ~OPS[rule["op"]](planned_slice[col], rule["value"])
            if bad_mask.any():
                worst_val = (
                    planned_slice.loc[bad_mask, col].min()
                    if rule["op"] in (">", ">=")
                    else planned_slice.loc[bad_mask, col].max()
                )
                breaches.append(f"{rule['variable']} ({col}) reached {worst_val:.1f} [limit {rule['raw_threshold']}]")
                breach_rationales.append(f"{rule['variable']}: {rule['rationale']}")

    breaches = list(dict.fromkeys(breaches))
    breach_rationales = list(dict.fromkeys(breach_rationales))
    reason_text = "; ".join(breaches) if breaches else "All 8 safety thresholds met continuously."

    # 1. GO: la ventana prevista cumple todo de forma continua
    immediate_go = next(
        (w for w in valid_windows if w[0] <= planned_start and (w[1] - planned_start) >= pd.Timedelta(hours=req_hours)),
        None
    )
    if immediate_go:
        end_show = planned_start + pd.Timedelta(hours=req_hours)
        return {
            "decision": "GO",
            "safe_window": f"{planned_start.strftime('%Y-%m-%d %H:%M')} – {end_show.strftime('%H:%M')} UTC",
            "reason": reason_text,
            "key_differentiator": diff_text,
            "rationales": breach_rationales,
            "all_windows": valid_windows,
            "work_df": work_df
        }

    # 2. DELAY: hay una ventana segura continua más adelante en el horizonte
    future_windows = [w for w in valid_windows if w[0] > planned_start]
    if future_windows:
        best = future_windows[0]
        return {
            "decision": "DELAY",
            "safe_window": f"{best[0].strftime('%Y-%m-%d %H:%M')} – {best[1].strftime('%H:%M')} UTC",
            "reason": reason_text,
            "key_differentiator": diff_text,
            "rationales": breach_rationales,
            "all_windows": valid_windows,
            "work_df": work_df
        }

    # 3. NO-GO: ninguna ventana continua viable en todo el periodo
    return {
        "decision": "NO-GO",
        "safe_window": "None available in forecast horizon",
        "reason": reason_text,
        "key_differentiator": diff_text,
        "rationales": breach_rationales,
        "all_windows": [],
        "work_df": work_df
    }
def generate_team_schedule(
    weather_data,
    num_techs: int,
    start_date,
    horizon_days: int,
    task_counts: dict[str, int],
) -> dict:
    """
    Organiza a N técnicos a lo largo de 5-7 días para completar una lista de tareas
    técnicas respetando estrictamente los umbrales climáticos (08:00-17:00 UTC)
    y evitando solapamientos por técnico.
    """
    tasks_config, _ = load_configs()
    df = weather_data if isinstance(weather_data, pd.DataFrame) else parse_weather_json(weather_data)

    if df.empty or not isinstance(df.index, pd.DatetimeIndex):
        return {
            "scheduled": [],
            "unscheduled": [],
            "summary": "No valid weather timeseries available for the selected dates.",
        }

    # Filtrar estrictamente horario operativo 08:00 - 17:00 UTC
    work_df = df[(df.index.hour >= 8) & (df.index.hour < 17)].copy()
    start_ts = pd.to_datetime(start_date, utc=True).normalize()
    end_ts = start_ts + pd.Timedelta(days=horizon_days)
    work_df = work_df[(work_df.index >= start_ts) & (work_df.index < end_ts)]

    if work_df.empty:
        return {
            "scheduled": [],
            "unscheduled": [],
            "summary": "No weather records found inside working hours (08:00-17:00 UTC).",
        }

    # Precalcular todas las ventanas continuas seguras para cada tipo de tarea
    candidate_windows_by_task = {}
    task_diagnostics = {}

    for t_name, count in task_counts.items():
        if count <= 0 or t_name not in tasks_config:
            continue
        t_cfg = tasks_config[t_name]
        req_hours = float(t_cfg["window_hours"])
        req_steps = int(round(req_hours * 6))

        is_safe = pd.Series(True, index=work_df.index)
        breach_notes = []
        for rule in t_cfg["rules"]:
            col = rule["acronym"]
            if col in work_df.columns:
                cond = OPS[rule["op"]](work_df[col], rule["value"])
                is_safe = is_safe & cond
                if (~cond).any():
                    worst = (
                        work_df.loc[~cond, col].min()
                        if rule["op"] in (">", ">=")
                        else work_df.loc[~cond, col].max()
                    )
                    breach_notes.append(f"{col}={worst:.1f} (limit {rule['raw_threshold']})")

        task_diagnostics[t_name] = ", ".join(breach_notes[:3]) if breach_notes else "All thresholds met"

        windows = []
        for _, day_df in work_df.groupby(work_df.index.date):
            safe_arr = is_safe.loc[day_df.index].to_numpy()
            times = day_df.index
            for i in range(len(safe_arr) - req_steps + 1):
                if np.all(safe_arr[i : i + req_steps]):
                    w_start = times[i]
                    w_end = times[i + req_steps - 1] + pd.Timedelta(minutes=10)
                    windows.append((w_start, w_end))
        candidate_windows_by_task[t_name] = windows

    # Expandir lista de órdenes de trabajo y ordenar: primero las tareas más largas/restrictivas
    jobs = []
    for t_name, count in task_counts.items():
        if count > 0 and t_name in tasks_config:
            for idx in range(1, count + 1):
                jobs.append({
                    "job_id": f"{t_name} #{idx}",
                    "task": t_name,
                    "duration_h": float(tasks_config[t_name]["window_hours"]),
                })

    jobs.sort(key=lambda j: (-j["duration_h"], j["task"], j["job_id"]))

    # Registro de intervalos ocupados por técnico: { "Tech 1": [(start, end), ...], ... }
    tech_names = [f"Tech {i}" for i in range(1, num_techs + 1)]
    tech_busy = {t: [] for t in tech_names}

    scheduled = []
    unscheduled = []

    for job in jobs:
        t_name = job["task"]
        assigned = False

        for w_start, w_end in candidate_windows_by_task.get(t_name, []):
            # Buscar un técnico disponible en toda la franja [w_start, w_end)
            for tech in tech_names:
                has_overlap = any(
                    not (w_end <= busy_start or w_start >= busy_end)
                    for busy_start, busy_end in tech_busy[tech]
                )
                if not has_overlap:
                    tech_busy[tech].append((w_start, w_end))
                    day_num = (w_start.normalize() - start_ts).days + 1
                    scheduled.append({
                        "Day": f"Day {day_num}",
                        "Date": w_start.strftime("%Y-%m-%d"),
                        "Start_UTC": w_start,
                        "End_UTC": w_end,
                        "Time Window (UTC)": f"{w_start.strftime('%H:%M')} – {w_end.strftime('%H:%M')}",
                        "Technician": tech,
                        "Task": t_name,
                        "Job ID": job["job_id"],
                        "Duration (h)": job["duration_h"],
                    })
                    assigned = True
                    break
            if assigned:
                break

        if not assigned:
            has_any_weather_window = len(candidate_windows_by_task.get(t_name, [])) > 0
            reason = (
                "Safe weather windows exist, but all technicians are occupied during those slots."
                if has_any_weather_window
                else f"No safe continuous {job['duration_h']:.0f}h weather window ({task_diagnostics.get(t_name, 'threshold breach')})."
            )
            unscheduled.append({
                "Job ID": job["job_id"],
                "Task": t_name,
                "Duration (h)": job["duration_h"],
                "Reason": reason,
            })

    scheduled.sort(key=lambda r: (r["Start_UTC"], r["Technician"]))

    return {
        "scheduled": scheduled,
        "unscheduled": unscheduled,
        "tech_names": tech_names,
    }
# Bloque de prueba rápida ejecutando: python risk_engine.py
if __name__ == "__main__":
    from weather_service import get_weather_data

    tasks_cfg, scens = load_configs()

    print("=" * 75)
    print("1. AUDITORÍA DE REGLAS Y UMBRALES PARSEADOS DESDE LOS CSV")
    print("=" * 75)
    all_acronyms = set()

    for task_name, cfg in tasks_cfg.items():
        print(
            f"\n▶ {task_name} | Rol: {cfg['role']} | "
            f"Ventana: {cfg['window_hours']}h | Horizonte: {cfg['horizon_days']}d"
        )
        for r in cfg["rules"]:
            all_acronyms.add(r["acronym"])
            print(
                f"   - {r['acronym']:<8} {r['op']:<2} {r['value']:>6.1f}  "
                f"(CSV: '{r['raw_threshold']}' -> {r['variable']})"
            )

    print("\n" + "=" * 75)
    print("2. AUDITORÍA DE ESCENARIOS Y COORDENADAS")
    print("=" * 75)
    for task_name, s in scens.items():
        print(
            f"- {task_name:<28} | {s['location']:<11} ({s['lat']}°N, {s['lon']}°E) | "
            f"A1: {s['Attempt 1']['date_ini']}..{s['Attempt 1']['date_end']} | "
            f"A2: {s['Attempt 2']['date_ini']}..{s['Attempt 2']['date_end']}"
        )

    print("\n" + "=" * 75)
    print("3. VERIFICACIÓN CRUZADA DE ACRÓNIMOS CONTRA LA API")
    print("=" * 75)
    test_task = "Blade Replacement"
    s = scens[test_task]
    raw = get_weather_data(
        s["lat"], s["lon"], s["Attempt 1"]["date_ini"], s["Attempt 1"]["date_end"], offline=False
    )
    df_test = parse_weather_json(raw)

    missing_cols = all_acronyms - set(df_test.columns)
    print("Acrónimos exigidos por los CSV:", sorted(all_acronyms))
    print("Acrónimos ausentes en la API:  ", missing_cols if missing_cols else "Ninguno (100% coincidencia)")

    res = evaluate_task_safety(df_test, test_task, planned_start=f"{s['Attempt 1']['date_ini']} 08:00:00")
    print(f"\nPrueba ({test_task}): {res['decision']} | {res['safe_window']} | {res['reason']}")