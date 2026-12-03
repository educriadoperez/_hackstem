import pandas as pd


def _check_intervals_safety(df, thresholds):
    """Evalúa fila a fila (cada 10 min) si se cumplen los 7 umbrales meteorológicos oficiales."""
    ws_max = float(thresholds.get("ws_max", 11.0))
    gust_max = float(thresholds.get("gust_max", 12.0))
    lpi_max = float(thresholds.get("lpi_max", 25.0))
    tp_max = float(thresholds.get("tp_max", 0.5))
    ice_max = float(thresholds.get("ice_max", 0.0))
    temp_min = float(thresholds.get("temp_min", -5.0))
    temp_max = float(thresholds.get("temp_max", 30.0))
    rh_max = float(thresholds.get("rh_max", 92.0))

    cond = pd.Series(True, index=df.index)
    if "ws_100m" in df.columns:
        cond &= df["ws_100m"] <= ws_max
    if "wg_100m" in df.columns:
        cond &= df["wg_100m"] <= gust_max
    if "lpi" in df.columns:
        cond &= df["lpi"] < lpi_max
    if "tp" in df.columns:
        cond &= df["tp"] < tp_max
    if "ia_bld1" in df.columns:
        cond &= df["ia_bld1"] <= ice_max
    if "t_2m" in df.columns:
        cond &= (df["t_2m"] > temp_min) & (df["t_2m"] < temp_max)
    if "r_100m" in df.columns:
        cond &= df["r_100m"] < rh_max

    return cond


def _describe_hazards(df_slice, thresholds):
    """Identifica qué variables superan el umbral para explicar claramente el motivo."""
    reasons = []
    if "ws_100m" in df_slice.columns and (df_slice["ws_100m"] > float(thresholds.get("ws_max", 11.0))).any():
        reasons.append(f"mean wind > {thresholds.get('ws_max', 11.0)} m/s")
    if "wg_100m" in df_slice.columns and (df_slice["wg_100m"] > float(thresholds.get("gust_max", 12.0))).any():
        reasons.append(f"wind gusts > {thresholds.get('gust_max', 12.0)} m/s")
    if "lpi" in df_slice.columns and (df_slice["lpi"] >= float(thresholds.get("lpi_max", 25.0))).any():
        reasons.append(f"lightning prob >= {thresholds.get('lpi_max', 25.0)}%")
    if "tp" in df_slice.columns and (df_slice["tp"] >= float(thresholds.get("tp_max", 0.5))).any():
        reasons.append(f"precipitation >= {thresholds.get('tp_max', 0.5)} mm/h")
    if "ia_bld1" in df_slice.columns and (df_slice["ia_bld1"] > float(thresholds.get("ice_max", 0.0))).any():
        reasons.append("ice detected on blades")
    if "t_2m" in df_slice.columns:
        if (df_slice["t_2m"] <= float(thresholds.get("temp_min", -5.0))).any():
            reasons.append(f"low temp <= {thresholds.get('temp_min', -5.0)}°C")
        if (df_slice["t_2m"] >= float(thresholds.get("temp_max", 30.0))).any():
            reasons.append(f"high temp >= {thresholds.get('temp_max', 30.0)}°C")
    if "r_100m" in df_slice.columns and (df_slice["r_100m"] >= float(thresholds.get("rh_max", 92.0))).any():
        reasons.append(f"humidity >= {thresholds.get('rh_max', 92.0)}%")

    return ", ".join(reasons).capitalize() if reasons else "Weather thresholds exceeded"


def evaluate_task_safety(weather_data, task, role=None, planned_start=None, duration_hours=5.0, thresholds=None):
    # Lógica real con los 7 umbrales oficiales y búsqueda de la primera ventana continua segura.
    # Debemmos devolver la primera ventana de tiempo segura dentro del intervalo de tiempo considerado
    if weather_data is None or weather_data.empty:
        return {
            "decision": "NO-GO",
            "safe_window": "Unavailable",
            "reason": "No weather forecast data available for the selected date"
        }

    thresholds = thresholds or {}
    start_ts = pd.Timestamp(planned_start)
    if start_ts.tzinfo is None:
        start_ts = start_ts.tz_localize("UTC")
    end_ts = start_ts + pd.Timedelta(hours=float(duration_hours))

    horizon_days = int(thresholds.get("horizon_days", 1))
    day_start = start_ts.floor("D")
    horizon_end = day_start + pd.Timedelta(days=horizon_days + 1)

    df_horizon = weather_data.loc[(weather_data.index >= day_start) & (weather_data.index < horizon_end)].copy()
    if df_horizon.empty:
        return {
            "decision": "NO-GO",
            "safe_window": "Unavailable",
            "reason": "Forecast dates do not match the selected date (check Offline Mode)"
        }

    # Filtramos estrictamente al horario laboral oficial: 08:00 a 17:00 UTC
    df_work = df_horizon[(df_horizon.index.hour >= 8) & (df_horizon.index.hour < 17)].copy()
    df_work["is_safe"] = _check_intervals_safety(df_work, thresholds)

    required_steps = max(1, int(round(float(duration_hours) * 6)))  # 6 pasos por hora (resolución 10 min)

    # 1. Comprobamos si la ventana solicitada por el usuario entra en horario laboral (08:00-17:00) y es segura
    within_working_hours = (start_ts.hour >= 8) and (
        end_ts.hour < 17 or (end_ts.hour == 17 and end_ts.minute == 0 and end_ts.date() == start_ts.date())
    )
    target_slice = df_work.loc[(df_work.index >= start_ts) & (df_work.index < end_ts)]

    if within_working_hours and len(target_slice) >= required_steps and target_slice["is_safe"].all():
        return {
            "decision": "GO",
            "safe_window": f"{start_ts.strftime('%Y-%m-%d %H:%M')} – {end_ts.strftime('%H:%M UTC')}",
            "reason": f"All 7 thresholds met continuously for {duration_hours:.1f}h"
        }

    # 2. Si no es segura o sale del horario laboral, identificamos el motivo y buscamos la primera ventana continua
    if not within_working_hours:
        hazard_msg = "Planned window falls outside working hours (08:00–17:00 UTC)"
    elif not target_slice.empty:
        hazard_msg = _describe_hazards(target_slice, thresholds)
    else:
        hazard_msg = "Insufficient forecast coverage for target window"

    # Buscamos dentro de cada día laboral del horizonte (desde start_ts en adelante)
    for _, day_group in df_work[df_work.index >= day_start].groupby(df_work[df_work.index >= day_start].index.date):
        safe_flags = day_group["is_safe"].tolist()
        timestamps = day_group.index.tolist()

        for i in range(len(safe_flags) - required_steps + 1):
            if timestamps[i] < start_ts:
                continue
            if all(safe_flags[i : i + required_steps]):
                win_start = timestamps[i]
                win_end = win_start + pd.Timedelta(hours=float(duration_hours))
                return {
                    "decision": "DELAY",
                    "safe_window": f"{win_start.strftime('%Y-%m-%d %H:%M')} – {win_end.strftime('%H:%M UTC')}",
                    "reason": f"{hazard_msg}. Next continuous {duration_hours:.1f}h window found"
                }

    # 3. Si no existe ninguna ventana continua de 5h en todo el horizonte
    horizon_text = "24h" if horizon_days == 1 else f"{horizon_days}d"
    return {
        "decision": "NO-GO",
        "safe_window": f"None in {horizon_text} horizon",
        "reason": f"{hazard_msg}. No continuous {duration_hours:.1f}h safe window available"
    }