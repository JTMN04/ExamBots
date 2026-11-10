import os

from google.genai import types

from app import config
from app.services import ai_tutor

AUDIO_TYPES = {
    ".aac": "audio/aac",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".ogg": "audio/ogg",
    ".flac": "audio/flac",
}

# Extra words that help the model guess correctly. Add checked Bemba words here.
LANGUAGE_HINTS = {
    "nyanja": (
        "Common Nyanja question words: kodi, fotokozani, nifotokozeleni, bwanji, "
        "ndingapeze, ndingachotse, chani, ntchito, ma. "
    ),
    "bemba": "",
    "english": "",
}


def build_prompt(language: str) -> str:
    language_name = ai_tutor.LANGUAGE_NAMES.get(language, "the learner's language")
    return (
        "Transcribe this audio exactly as spoken. The speaker is a school learner "
        f"asking a Grade 9 maths question in {language_name}, usually mixed with "
        "English maths words. Do not translate anything into English. "
        "Common English maths words: fraction, fractions, decimal, percentage, "
        "algebra, equation, ratio, proportion, area, rectangle, triangle, "
        "numerator, denominator. "
        f"{LANGUAGE_HINTS.get(language, '')}"
        "Only write digits if the speaker actually said a number. "
        "Output only the transcript."
    )


def transcribe(audio_bytes: bytes, filename: str, language: str = "nyanja") -> str:
    extension = os.path.splitext(filename)[1].lower()
    mime_type = AUDIO_TYPES.get(extension)
    if mime_type is None:
        raise ValueError(
            f"Unsupported audio type '{extension}'. Use one of: {list(AUDIO_TYPES)}"
        )

    client = ai_tutor._get_client()
    response = client.models.generate_content(
        model=config.GEMINI_MODEL,
        contents=[
            build_prompt(language),
            types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
        ],
    )

    text = (response.text or "").strip()
    if not text:
        raise RuntimeError("No speech could be transcribed.")
    return text