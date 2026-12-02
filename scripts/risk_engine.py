

def evaluate_task_safety(weather_data, task):
    # Aquí mañana meteremos la lógica real con los umbrales del CSV.
    # Debemmos devolver la primera ventana de tiempo segura dentro del intervalo de tiempo considerado
    return {
        "decision": "DELAY",
        "safe_window": "14:00 – 17:30",
        "reason": "Wind gusts exceed threshold until 13:50"
    }