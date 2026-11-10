from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import config
from app.routes import speak, tutor

# Make sure the folder for generated voice files exists.
config.AUDIO_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="ExamBots Zambia")

# Each router adds a group of addresses (routes) to the app.
app.include_router(tutor.router)
app.include_router(speak.router)

# Lets the phone download generated voice files from /audio/<name>.wav
app.mount("/audio", StaticFiles(directory=config.AUDIO_OUTPUT_DIR), name="audio")


@app.get("/")
def home():
    return {"message": "ExamBots backend is running"}