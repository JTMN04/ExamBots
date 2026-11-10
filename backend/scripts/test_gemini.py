import os

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    raise SystemExit("GEMINI_API_KEY not found. Check your .env file.")

client = genai.Client(api_key=api_key)

instructions = (
    "You are a friendly Grade 9 Mathematics teacher in Zambia. "
    "Always answer in simple Nyanja, step by step, using a small everyday example. "
    "Keep maths terms like 'fraction' in English."
)

print("Calling Gemini...")

response = client.models.generate_content(
    model="gemini-3.5-flash-lite",
    contents="Nifotokozeleni ma fractions.",
    config=types.GenerateContentConfig(system_instruction=instructions),
)

print("Call finished.")
print("Prompt feedback:", response.prompt_feedback)
if response.candidates:
    print("Finish reason:", response.candidates[0].finish_reason)
else:
    print("No candidates returned.")
print("Text:", repr(response.text))