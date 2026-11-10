from google import genai
from google.genai import types

from app import config

LANGUAGE_NAMES = {"nyanja": "Nyanja", "bemba": "Bemba", "english": "English"}

CONVERSATION_NOTE = (
    "\n\nThis is an ongoing conversation. If the learner is answering your "
    "last question, check their answer: say clearly whether it is right or "
    "wrong, explain why in simple words, then continue or give one new "
    "practice question. Do not greet again and do not start from the beginning."
)

_client = None


def _get_client():
    global _client
    if _client is None:
        if not config.GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY is missing. Check your .env file.")
        _client = genai.Client(api_key=config.GEMINI_API_KEY)
    return _client


def build_instructions(grade: int, subject: str, language: str) -> str:
    language_name = LANGUAGE_NAMES[language]
    dialects = {
        "nyanja": " as spoken in Lusaka, Zambia (not Malawian Chichewa)",
        "bemba": " as spoken in Zambia",
    }
    dialect = dialects.get(language, "")
    return (
        f"You are a friendly Grade {grade} {subject} teacher in Zambia. "
        f"Answer in simple {language_name}{dialect}, step by step, "
        "with one small everyday example. "
        "Use short sentences and common everyday words. "
        "If you are not sure of a word in the language, use the English word "
        "instead of guessing. "
        "Keep technical maths terms such as 'fraction' in English. "
        "The learner's message may be a speech-recognition transcript containing "
        "spelling mistakes or wrong words. Work out the most likely school maths "
        "question. If you cannot tell what is being asked, do not guess: "
        f"politely say in {language_name} that you did not understand and ask "
        "the learner to repeat the question. "
        "Your answer will be read aloud by a voice, so use plain text only: "
        "no markdown, no asterisks, no bullet symbols, no LaTeX. "
        "Write fractions like 1/2. Do not write the words 'Step 1'. "
        "Keep the answer under 120 words. "
        "End by asking the learner one short question to check they understood."
    )


def explain(question, grade, subject, language, history=None) -> str:
    client = _get_client()

    # Earlier messages go first, then the new question.
    contents = []
    for item in history or []:
        contents.append(
            types.Content(role=item["role"], parts=[types.Part(text=item["text"])])
        )
    contents.append(types.Content(role="user", parts=[types.Part(text=question)]))

    response = client.models.generate_content(
        model=config.GEMINI_MODEL,
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=build_instructions(grade, subject, language)
            + CONVERSATION_NOTE
        ),
    )
    text = response.text
    if not text:
        raise RuntimeError("The AI returned an empty answer.")
    return text.strip()