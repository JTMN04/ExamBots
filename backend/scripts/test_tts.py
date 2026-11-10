import os
import time
import wave
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
model = os.getenv("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts")
voice = os.getenv("GEMINI_TTS_VOICE", "Kore")

if not api_key:
    raise SystemExit("GEMINI_API_KEY not found. Check your .env file.")

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "data" / "tts_tests"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

TESTS = {
    "tts_nyanja.wav": (
        "Muli bwanji wophunzira wanga. Lero tikuphunzira za fractions. "
        "Fraction ndi gawo la chinthu chonse."
    ),
    "tts_english.wav": (
        "Hello student. Today we are learning about fractions. "
        "A fraction is a part of a whole."
    ),
}

client = genai.Client(api_key=api_key)


def synthesise(text, path):
    response = client.models.generate_content(
        model=model,
        contents=text,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)
                )
            ),
        ),
    )

    parts = []
    if response.candidates and response.candidates[0].content:
        parts = response.candidates[0].content.parts or []
    pcm = b"".join(
        p.inline_data.data for p in parts if p.inline_data and p.inline_data.data
    )
    if not pcm:
        raise RuntimeError("No audio came back from the model.")

    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)       # mono
        wav_file.setsampwidth(2)       # 16-bit samples
        wav_file.setframerate(24000)   # 24,000 samples per second
        wav_file.writeframes(pcm)


for index, (filename, text) in enumerate(TESTS.items()):
    if index > 0:
        print("Waiting 20 seconds to stay under the rate limit...")
        time.sleep(20)
    path = OUTPUT_DIR / filename
    print("Generating:", filename)
    try:
        synthesise(text, path)
        print("Saved:", path)
    except Exception as error:
        print("FAILED:", filename)
        print(error)