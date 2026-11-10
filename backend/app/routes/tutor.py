import json
import logging
from typing import Literal, Optional

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

from app.services import ai_tutor, speech_to_text, text_to_speech

logger = logging.getLogger("uvicorn.error")

router = APIRouter(prefix="/tutor", tags=["tutor"])

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_HISTORY = 10  # only the most recent messages are sent to the AI


class HistoryItem(BaseModel):
    role: Literal["user", "model"]
    text: str


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1)
    grade: int = Field(default=9, ge=8, le=12)
    subject: str = "Mathematics"
    language: str = "nyanja"
    history: list[HistoryItem] = []


class AskResponse(BaseModel):
    success: bool
    answer: str
    language: str


class AskAudioResponse(BaseModel):
    success: bool
    transcript: str
    answer: str
    language: str
    audio_url: Optional[str] = None


def check_language(language: str) -> str:
    language = language.lower()
    if language not in ai_tutor.LANGUAGE_NAMES:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported language. Use one of: {list(ai_tutor.LANGUAGE_NAMES)}",
        )
    return language


def clean_history(items) -> list[dict]:
    """Keep only the most recent messages, as plain dictionaries."""
    cleaned = [{"role": i.role, "text": i.text} for i in items if i.text.strip()]
    return cleaned[-MAX_HISTORY:]


def parse_history(raw: str) -> list[dict]:
    """The voice endpoint receives history as a JSON string inside a form."""
    try:
        items = [HistoryItem(**entry) for entry in json.loads(raw or "[]")]
    except Exception:
        return []  # a damaged history should never break the question
    return clean_history(items)


def get_answer(question, grade, subject, language, history) -> str:
    try:
        return ai_tutor.explain(
            question=question,
            grade=grade,
            subject=subject,
            language=language,
            history=history,
        )
    except Exception:
        logger.exception("AI tutor failed")
        raise HTTPException(
            status_code=502,
            detail="The AI service could not answer right now. Please try again.",
        )


@router.post("/ask", response_model=AskResponse)
def ask(body: AskRequest):
    language = check_language(body.language)
    answer = get_answer(
        body.question, body.grade, body.subject, language, clean_history(body.history)
    )
    return AskResponse(success=True, answer=answer, language=language)


@router.post("/ask-audio", response_model=AskAudioResponse)
def ask_audio(
    request: Request,
    audio: UploadFile = File(...),
    grade: int = Form(default=9, ge=8, le=12),
    subject: str = Form(default="Mathematics"),
    language: str = Form(default="nyanja"),
    history: str = Form(default="[]"),
):
    language = check_language(language)

    audio_bytes = audio.file.read(MAX_AUDIO_BYTES + 1)
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="The audio file is empty.")
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio file is too large (limit 10 MB).")

    try:
        transcript = speech_to_text.transcribe(
            audio_bytes, audio.filename or "", language
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    except Exception:
        logger.exception("Transcription failed")
        raise HTTPException(
            status_code=502,
            detail="Could not understand the audio right now. Please try again.",
        )

    answer = get_answer(transcript, grade, subject, language, parse_history(history))

    # The voice is optional: if it fails, the learner still gets the text.
    audio_url = None
    try:
        filename = text_to_speech.synthesise(answer)
        audio_url = f"{request.base_url}audio/{filename}"
    except Exception:
        logger.exception("Text-to-speech failed")

    return AskAudioResponse(
        success=True,
        transcript=transcript,
        answer=answer,
        language=language,
        audio_url=audio_url,
    )