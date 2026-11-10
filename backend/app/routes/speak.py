from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.services import text_to_speech

router = APIRouter(prefix="/tutor", tags=["tutor"])


class SpeakRequest(BaseModel):
    text: str


@router.post("/speak")
def speak(body: SpeakRequest, request: Request):
    text = body.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Nothing to read aloud.")
    if len(text) > 2000:
        raise HTTPException(status_code=400, detail="That text is too long to read aloud.")
    try:
        filename = text_to_speech.synthesise(text)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Could not create the voice: {e}")
    return {"audio_url": f"{request.base_url}audio/{filename}"}