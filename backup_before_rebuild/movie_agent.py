import json
import os
import re

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()
MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

ALLOWED_INTENTS = {"recommendations", "title_search", "movie_details", "similar_movies", "general"}


def _get_client():
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing from the root .env file.")
    return genai.Client(api_key=api_key)


def _history_to_text(history):
    lines = []
    for item in (history or [])[-10:]:
        role = str(item.get("role", "user")).lower()
        content = str(item.get("content", ""))[:1200]
        if role in ("user", "assistant") and content:
            lines.append(f"{role.upper()}: {content}")
    return "\n".join(lines)


def _parse_json_response(text):
    raw = (text or "").strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        if not match:
            raise ValueError("Gemini did not return valid JSON intent.")
        value = json.loads(match.group(0))
    if not isinstance(value, dict):
        raise ValueError("Gemini intent must be a JSON object.")
    return value


def _clean_intent(value, message):
    intent = {
        "intent_type": value.get("intent_type", "recommendations"),
        "title_query": value.get("title_query"),
        "similar_to": value.get("similar_to"),
        "genres": value.get("genres") or [],
        "exclude_genres": value.get("exclude_genres") or [],
        "original_language": value.get("original_language"),
        "year": value.get("year"),
        "year_from": value.get("year_from"),
        "year_to": value.get("year_to"),
        "min_rating": value.get("min_rating"),
        "max_runtime": value.get("max_runtime"),
        "sort_by": value.get("sort_by") or "popularity.desc",
        "popularity_preference": value.get("popularity_preference"),
        "keywords": value.get("keywords") or [],
        "explanation": str(value.get("explanation") or ""),
    }
    if intent["intent_type"] not in ALLOWED_INTENTS:
        intent["intent_type"] = "recommendations"
    for key in ("genres", "exclude_genres", "keywords"):
        intent[key] = [str(x).strip().lower() for x in intent[key] if str(x).strip()][:8]
    for key in ("year", "year_from", "year_to", "max_runtime"):
        try:
            intent[key] = int(intent[key]) if intent[key] not in (None, "") else None
        except (TypeError, ValueError):
            intent[key] = None
    try:
        intent["min_rating"] = float(intent["min_rating"]) if intent["min_rating"] not in (None, "") else None
    except (TypeError, ValueError):
        intent["min_rating"] = None
    for key in ("title_query", "similar_to", "original_language"):
        if intent[key] is not None:
            intent[key] = str(intent[key]).strip() or None

    # Keep a clear movie title when the model classifies a title-specific request.
    if intent["intent_type"] in {"title_search", "movie_details"} and not intent["title_query"]:
        intent["title_query"] = message.strip()
    if intent["intent_type"] == "similar_movies" and not intent["similar_to"]:
        intent["similar_to"] = intent["title_query"] or message.strip()
    return intent


def extract_movie_intent(message: str, history=None) -> dict:
    client = _get_client()
    prompt = f"""
You are CineMatch's movie-intent parser. Interpret the latest user message
using the recent conversation. Users may write informally, make typos, or
use Kannada, Hindi, English, or another language you understand.

Return ONLY valid JSON with these keys:
{{
 "intent_type":"recommendations | title_search | movie_details | similar_movies | general",
 "title_query":null,"similar_to":null,"genres":[],"exclude_genres":[],
 "original_language":null,"year":null,"year_from":null,"year_to":null,
 "min_rating":null,"max_runtime":null,"sort_by":"popularity.desc",
 "popularity_preference":null,"keywords":[],"explanation":""
}}

Rules:
- recommendations: asks for suggestions or movies matching preferences.
- title_search: asks to find a named movie.
- movie_details: asks for facts/details about a named movie.
- similar_movies: asks for films like a named movie or a previously recommended movie.
- general: greetings or general questions unrelated to finding movies.
- Genres: action, adventure, animation, comedy, crime, documentary, drama,
  family, fantasy, history, horror, music, mystery, romance, science fiction,
  thriller, war, western.
- Do not treat moods as titles. Put themes such as feel-good, survival,
  revenge, mind-bending, friendship, inspiring, or true-story in keywords.
- Convert language names to TMDB ISO-639-1 codes when confident:
  Kannada=kn, Hindi=hi, English=en, Tamil=ta, Telugu=te, Malayalam=ml,
  Korean=ko, Japanese=ja, Spanish=es, French=fr.
- Understand follow-ups using history: "only Kannada", "no horror",
  "make it newer", "above 8 rating", "under 2 hours", "more like the second one".
- For "more like the second one", identify the second movie title from history
  when it is present; otherwise ask a brief clarification in explanation.
- Never invent a movie title. Null is allowed.
- max_runtime is minutes; min_rating is on TMDB's 0-10 scale.
- sort_by must be a valid TMDB sort value such as popularity.desc,
  vote_average.desc, primary_release_date.desc, revenue.desc.
Recent conversation:
{_history_to_text(history)}
Latest user message:
{message}
"""
    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.1,
            response_mime_type="application/json",
        ),
    )
    return _clean_intent(_parse_json_response(response.text), message)


def generate_movie_answer(message: str, movie_context=None, history=None, intent=None) -> str:
    movies = movie_context or []
    if not movies:
        context = "TMDB returned no matching movie results. Do not invent titles."
    else:
        compact = []
        for movie in movies[:10]:
            compact.append({
                "title": movie.get("title"),
                "release_date": movie.get("release_date"),
                "rating": movie.get("rating"),
                "overview": (movie.get("overview") or "")[:350],
                "language": movie.get("language"),
                "genre": movie.get("genre"),
                "tmdb_id": movie.get("tmdb_id") or movie.get("id"),
            })
        context = json.dumps(compact, ensure_ascii=False)
    prompt = f"""
You are CineMatch, a helpful and conversational movie discovery assistant.
Answer the user's latest message using ONLY the movie facts in the TMDB
context below. Do not fabricate movies, ratings, release dates, or plot facts.
If no results were found, say so clearly and suggest a useful adjustment.
Keep the answer concise and friendly. Mention why results fit the request.
If the user asks a general question, answer generally and do not force movie
recommendations. Do not claim a feature/action happened unless the context says so.

Recent conversation:
{_history_to_text(history)}
Latest user message: {message}
Interpreted intent: {json.dumps(intent or {}, ensure_ascii=False)}
TMDB movie context: {context}
"""
    client = _get_client()
    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(temperature=0.45),
    )
    answer = (response.text or "").strip()
    return answer or "I couldn't generate a response just now. Please try again."

