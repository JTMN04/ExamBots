import csv
import difflib
import os
import re
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
stt_model = os.getenv("GEMINI_STT_MODEL", "gemini-3.5-transcribe")
llm_model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

if not api_key:
    raise SystemExit("GEMINI_API_KEY not found. Check your .env file.")

BASE = Path(__file__).resolve().parent.parent / "data" / "speech_tests"
AUDIO_DIR = BASE / "audio"
SENTENCES_CSV = BASE / "test_sentences.csv"
RESULTS_CSV = BASE / "results_gemini.csv"
AUDIO_TYPES = {".aac", ".m4a", ".mp3", ".wav"}
FILENAME_PATTERN = re.compile(r"^(speaker\d+)_(\d+)\.", re.IGNORECASE)

PROMPT = (
    "Transcribe this audio exactly as spoken. The speaker is asking a school "
    "maths question, probably in Nyanja with some English words. "
    "Output only the transcript."
)

client = genai.Client(api_key=api_key)


def load_sentences():
    with open(SENTENCES_CSV, newline="", encoding="utf-8") as f:
        return {int(row["id"]): row["sentence"] for row in csv.DictReader(f)}


def normalise(text):
    text = re.sub(r"[^\w\s]", "", text.lower())
    return " ".join(text.split())


def similarity(expected, heard):
    return round(
        difflib.SequenceMatcher(None, normalise(expected), normalise(heard)).ratio(), 2
    )


def transcribe_a(audio_file):
    response = client.models.generate_content(model=stt_model, contents=[audio_file])
    pieces = []
    for part in response.candidates[0].content.parts:
        if getattr(part, "audio_transcription", None):
            pieces.append(part.audio_transcription.text)
        elif part.text:
            pieces.append(part.text)
    return " ".join(pieces).strip()


def transcribe_b(audio_file):
    response = client.models.generate_content(
        model=llm_model, contents=[PROMPT, audio_file]
    )
    return (response.text or "").strip()


def main():
    sentences = load_sentences()
    files = sorted(p for p in AUDIO_DIR.iterdir() if p.suffix.lower() in AUDIO_TYPES)
    if not files:
        raise SystemExit(f"No audio files found in {AUDIO_DIR}")

    rows = []
    for path in files:
        match = FILENAME_PATTERN.match(path.name)
        if not match:
            print(f"Skipping {path.name}: name should look like speaker1_01.aac")
            continue
        speaker, sentence_id = match.group(1), int(match.group(2))
        expected = sentences.get(sentence_id)
        if expected is None:
            print(f"Skipping {path.name}: no sentence with id {sentence_id}")
            continue

        print(f"Processing {path.name} ...")
        result = {"file": path.name, "speaker": speaker, "id": sentence_id,
                  "expected": expected}
        try:
            audio_file = client.files.upload(file=str(path))
            for label, func in (("a", transcribe_a), ("b", transcribe_b)):
                try:
                    heard = func(audio_file)
                    if not heard:
                        raise ValueError("empty transcript")
                    result[f"method_{label}"] = heard
                    result[f"score_{label}"] = similarity(expected, heard)
                except Exception as error:
                    result[f"method_{label}"] = f"ERROR: {error}"
                    result[f"score_{label}"] = ""
                time.sleep(2)
        except Exception as error:
            result["method_a"] = result["method_b"] = f"UPLOAD ERROR: {error}"
            result["score_a"] = result["score_b"] = ""
        rows.append(result)

    columns = ["file", "speaker", "id", "expected",
               "method_a", "score_a", "method_b", "score_b"]
    with open(RESULTS_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    for label in ("a", "b"):
        scores = [r[f"score_{label}"] for r in rows if r[f"score_{label}"] != ""]
        if scores:
            print(f"Method {label.upper()}: average similarity "
                  f"{sum(scores) / len(scores):.2f} over {len(scores)} files")
    print("Saved:", RESULTS_CSV)


main()