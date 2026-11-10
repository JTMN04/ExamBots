import os
import sys

from dotenv import load_dotenv
from google import genai

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
stt_model = os.getenv("GEMINI_STT_MODEL", "gemini-3.5-transcribe")
llm_model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

if not api_key:
    raise SystemExit("GEMINI_API_KEY not found. Check your .env file.")

if len(sys.argv) != 2:
    raise SystemExit("Usage: python scripts\\test_stt_one.py <path to audio file>")

path = sys.argv[1]
if not os.path.isfile(path):
    raise SystemExit(f"File not found: {path}")

client = genai.Client(api_key=api_key)

print("Uploading:", path)
audio_file = client.files.upload(file=path)
print("Uploaded. MIME type:", audio_file.mime_type)


def show(label, response):
    print(f"\n--- {label} ---")
    print("Text:", repr(response.text))
    print("Prompt feedback:", response.prompt_feedback)
    if response.candidates:
        candidate = response.candidates[0]
        print("Finish reason:", candidate.finish_reason)
        parts = candidate.content.parts if candidate.content and candidate.content.parts else []
        print("Number of parts:", len(parts))
        for part in parts:
            print("Part:", part)
    else:
        print("No candidates returned.")


# Method A: the dedicated transcription model
try:
    response_a = client.models.generate_content(model=stt_model, contents=[audio_file])
    show(f"Method A: {stt_model}", response_a)
except Exception as error:
    print(f"\n--- Method A: {stt_model} failed ---")
    print(error)

# Method B: a general Gemini model asked to transcribe
prompt = (
    "Transcribe this audio exactly as spoken. The speaker is asking a school "
    "maths question, probably in Nyanja with some English words. "
    "Output only the transcript."
)
try:
    response_b = client.models.generate_content(
        model=llm_model, contents=[prompt, audio_file]
    )
    show(f"Method B: {llm_model}", response_b)
except Exception as error:
    print(f"\n--- Method B: {llm_model} failed ---")
    print(error)