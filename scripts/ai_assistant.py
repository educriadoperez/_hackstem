import os
from google import genai

MODEL = "gemini-3.5-flash-lite"
# Lee la clave de forma segura desde el entorno o Streamlit secrets
client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY", "AQ.Ab8RN6KfpkH4O3Uxmg5IM4O4N2jLu3Z9xX0mx8rfZhEQuUEzLg"))

def generate_briefing(role, task, result):
    prompt = (
        f"You are an operational safety assistant for a wind farm. "
        f"User role: {role}. Task: {task}. "
        f"System decision: {result['decision']}. "
        f"Next safe continuous window: {result['safe_window']}. "
        f"Technical trigger: {result['reason']}. "
        "Explain this decision clearly in 2 concise sentences tailored to the user's role, "
        "explicitly referencing the detected weather risk and the recommended action."
    )
    
    response = client.models.generate_content(
        model=MODEL,
        contents=prompt  # <-- Aquí le pasamos la variable dinámica con los datos reales
    )
    return response.text

def answer_what_if(role, task, question):
    prompt = f"Context: Wind farm {task} for a {role}. Question: {question}. Answer briefly."
    response = client.models.generate_content(model=MODEL, contents=prompt)
    return response.text