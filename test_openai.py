import os
import asyncio
from google import genai
from google.genai import types

def test_api():
    api_key = os.environ.get("GEMINI_API_KEY", "AIzaSyAgai79WPKTNQ0vp0z4eDiY_m8waNujVTA")
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

    print(f"Testing Gemini with: model={model}")
    client = genai.Client(api_key=api_key)

    # Replicate server.py logic
    msg_content = "Hello, I need help generating an RTSP URL."
    contents = [
        types.Content(role="user", parts=[types.Part.from_text(text=msg_content)])
    ]
    
    SYSTEM_PROMPT = "You are a helpful assistant."

    try:
        response = client.models.generate_content(
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0.2,
                max_output_tokens=512,
            )
        )
        print("SUCCESS! Response:", response.text)
    except Exception as e:
        import traceback
        print("API ERROR:")
        traceback.print_exc()

if __name__ == "__main__":
    test_api()
