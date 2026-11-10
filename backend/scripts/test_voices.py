import os
import sys
import time
import wave
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
model = os.getenv("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts")
default_voice = os.getenv("GEMINI_TTS_VOICE", "Kore")

if not api_key:
    raise SystemExit("GEMINI_API_KEY not found. Check your .env file.")

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "data" / "tts_tests"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

TEXT = (
    "Muli bwanji wophunzira wanga. Lero tikuphunzira za fractions. "
    "Fraction ndi gawo la chinthu chonse."
)

VOICES = ["Kore", "Sulafat", "Achird", "Vindemiatrix", "Sadaltager", "Zephyr"]

STYLES = {
    "plain": "",
    "warm_slow": "Say in a warm, patient teacher's voice, speaking slowly and clearly: ",
    "calm_clear": "Say calmly and clearly, with even pacing, as a teacher explaining to a young learner: ",
    "conversational": "Say in a natural, relaxed, conversational way, like a friendly tutor: ",
    "southern_african": "Say with a clear Southern African accent, slowly and warmly: ",
}

client = genai.Client(api_key=api_key)


def synthesise(text, voice, path):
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
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(24000)
        wav_file.writeframes(pcm)


mode = sys.argv[1] if len(sys.argv) > 1 else ""

if mode == "voices":
    jobs = [(f"voice_{voice}.wav", voice, TEXT) for voice in VOICES]
elif mode == "styles":
    voice = sys.argv[2] if len(sys.argv) > 2 else default_voice
    jobs = [
        (f"style_{voice}_{name}.wav", voice, prefix + TEXT)
        for name, prefix in STYLES.items()
    ]
else:
    raise SystemExit(
        "Usage:\n"
        "  python scripts\\test_voices.py voices\n"
        "  python scripts\\test_voices.py styles <VoiceName>"
    )

print("Model:", model)
for index, (filename, voice, text) in enumerate(jobs):
    if index > 0:
        print("Waiting 20 seconds to stay under the rate limit...")
        time.sleep(20)
    path = OUTPUT_DIR / filename
    print("Generating:", filename)
    try:
        synthesise(text, voice, path)
        print("Saved:", path)
    except Exception as error:
        print("FAILED:", filename)
        print(error)