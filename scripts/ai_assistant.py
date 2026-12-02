from google import genai

client = genai.Client(api_key="AQ.Ab8RN6KfpkH4O3Uxmg5IM4O4N2jLu3Z9xX0mx8rfZhEQuUEzLg")
def generate_briefing(role, task, result):
    prompt = (
            f"Role: {role}. Task: {task}. Decision: {result['decision']}. "
            f"Safe window: {result['safe_window']}. Reason: {result['reason']}. "
            "Give a concise 2-sentence operational summary."
        )
    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents="Explain in 2 short sentences why wind gusts of 18 m/s are unsafe for wind turbine blade repair."
    )
    return response.text

def answer_what_if(role, task, question):
    prompt = f"Context: Wind farm {task} for a {role}. Question: {question}. Answer briefly."
    response = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
    return response.text