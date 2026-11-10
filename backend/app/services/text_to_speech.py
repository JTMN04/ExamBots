import uuid
import wave

from google.genai import types

from app import config
from app.services import ai_tutor


def synthesise(text: str) -> str:
    """Turn text into a WAV file in the audio folder and return the file name."""
    client = ai_tutor._get_client()
    response = client.models.generate_content(
        model=config.GEMINI_TTS_MODEL,
        contents=text,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=config.GEMINI_TTS_VOICE
                    )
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

    config.AUDIO_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.wav"
    with wave.open(str(config.AUDIO_OUTPUT_DIR / filename), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(24000)
        wav_file.writeframes(pcm)
    return filename