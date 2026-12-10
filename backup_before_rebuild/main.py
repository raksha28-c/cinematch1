from pathlib import Path
from urllib.parse import quote_plus
import traceback
import re

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from recommender import (
    _serialize_movie,
    get_similar_movies,
    load_movies,
    recommend_from_quiz,
)
from services.tmdb_service import (
    tmdb_request,
    normalize_movies,
    get_trending_movies,
    get_popular_movies,
    search_movies,
    get_upcoming_movies,
    get_now_playing_movies,
    get_movie_details,
    get_movie_videos,
    get_similar_movies as get_tmdb_similar_movies,
)
from agents.movie_agent import generate_movie_answer, extract_movie_intent
from database.db import get_connection, initialize_database
from database.models import ChatRequest, UserMovie, FeedbackRequest, BookingSearchRequest

BASE_DIR = Path(__file__).resolve().parent
CSV_PATH = BASE_DIR / "data" / "movies.csv"
FRONTEND_PATH = BASE_DIR / "frontend"

app = FastAPI(
    title="CineMatch API",
    description="AI-powered movie discovery and recommendations",
    version="3.2.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

df = load_movies(str(CSV_PATH)) if CSV_PATH.exists() else load_movies()


class QuizPreferences(BaseModel):
    genres: list[str] = Field(default_factory=list)
    language: str = ""
    mood: str = ""
    duration: str = ""
    priority: str = ""


@app.on_event("startup")
def startup():
    initialize_database()


def handle_tmdb_error(error: Exception):
    print("\n========== TMDB ERROR ==========")
    print(f"{type(error).__name__}: {error!r}")
    traceback.print_exc()
    print("================================\n")
    raise HTTPException(status_code=502, detail=f"TMDB request failed: {error}") from error


def _row_dict(row):
    return dict(row) if row is not None else None


def _validate_email(email: str):
    email = (email or "").strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(status_code=422, detail="A valid user_email is required.")
    return email


def _db_movies(table: str, email: str):
    if table not in {"watchlist", "watched"}:
        raise ValueError("Invalid table")
    with get_connection() as conn:
        rows = conn.execute(
            f"SELECT * FROM {table} WHERE user_email = ? ORDER BY id DESC",
            (email,),
        ).fetchall()
    return [_row_dict(row) for row in rows]


def _genre_ids(names):
    mapping = {
        "action": 28, "adventure": 12, "animation": 16, "comedy": 35,
        "crime": 80, "documentary": 99, "drama": 18, "family": 10751,
        "fantasy": 14, "history": 36, "horror": 27, "music": 10402,
        "mystery": 9648, "romance": 10749, "science fiction": 878,
        "sci-fi": 878, "thriller": 53, "war": 10752, "western": 37,
    }
    return [mapping[g.lower().strip()] for g in (names or []) if g.lower().strip() in mapping]


async def _keyword_ids(keywords):
    ids = []
    for word in (keywords or [])[:4]:
        try:
            data = await tmdb_request("search/keyword", {"query": word})
            results = data.get("results", [])
            if results:
                ids.append(str(results[0]["id"]))
        except Exception as exc:
            print(f"Keyword lookup skipped for {word!r}: {exc}")
    return ids


async def _discover_from_intent(intent):
    params = {"page": 1, "include_adult": False, "sort_by": intent.get("sort_by") or "popularity.desc"}
    genres = _genre_ids(intent.get("genres"))
    excluded = _genre_ids(intent.get("exclude_genres"))
    if genres:
        params["with_genres"] = ",".join(map(str, genres))
    if excluded:
        params["without_genres"] = ",".join(map(str, excluded))
    language = intent.get("original_language")
    if language:
        params["with_original_language"] = language
    if intent.get("year"):
        params["primary_release_year"] = int(intent["year"])
    else:
        if intent.get("year_from"):
            params["primary_release_date.gte"] = f'{int(intent["year_from"])}-01-01'
        if intent.get("year_to"):
            params["primary_release_date.lte"] = f'{int(intent["year_to"])}-12-31'
    if intent.get("min_rating") is not None:
        params["vote_average.gte"] = float(intent["min_rating"])
        params["vote_count.gte"] = 20
    if intent.get("max_runtime"):
        params["with_runtime.lte"] = int(intent["max_runtime"])
    keywords = await _keyword_ids(intent.get("keywords"))
    if keywords:
        params["with_keywords"] = ",".join(keywords)

    data = await tmdb_request("discover/movie", params)
    results = data.get("results", [])
    # If optional mood keywords over-constrain the search, retry without them.
    if not results and "with_keywords" in params:
        params.pop("with_keywords", None)
        data = await tmdb_request("discover/movie", params)
    return normalize_movies(data.get("results", []))


async def get_agent_movie_context(message: str, history=None):
    intent = await run_in_threadpool(extract_movie_intent, message, history)
    intent_type = intent.get("intent_type", "recommendations")
    results = []

    if intent_type in {"title_search", "movie_details"}:
        query = (intent.get("title_query") or message).strip()
        result = await search_movies(query, page=1)
        results = result.get("results", [])
        if intent_type == "movie_details" and results:
            results = [await get_movie_details(int(results[0]["tmdb_id"]))]

    elif intent_type == "similar_movies":
        seed = (intent.get("similar_to") or intent.get("title_query") or "").strip()
        found = await search_movies(seed or message, page=1)
        seeds = found.get("results", [])
        if seeds:
            similar = await get_tmdb_similar_movies(int(seeds[0]["tmdb_id"]), page=1)
            results = similar.get("results", [])

    elif intent_type == "recommendations":
        results = await _discover_from_intent(intent)

    intent["intent_type"] = intent_type
    return results, intent


@app.get("/api/health")
@app.get("/health")
def health():
    return {"status": "ok", "service": "CineMatch API", "version": "3.2.0"}


@app.get("/")
def home():
    index_file = FRONTEND_PATH / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    return {"message": "CineMatch API is running", "docs": "/docs"}


@app.get("/api/search")
async def local_search(q: str = Query(default=""), query: str = Query(default="")):
    term = (q or query).strip()
    if not term:
        return {"results": []}
    if df.empty:
        return {"results": []}
    mask = df["combined"].str.contains(re.escape(term), case=False, na=False)
    results = [_serialize_movie(row) for _, row in df[mask].head(30).iterrows()]
    return {"results": results}


@app.post("/api/quiz")
@app.post("/api/recommend/quiz")
def quiz_recommendations(payload: QuizPreferences):
    return {"results": recommend_from_quiz(payload.model_dump(), df)}


@app.get("/api/tmdb/trending")
async def tmdb_trending(page: int = Query(default=1, ge=1)):
    try:
        return await get_trending_movies(page)
    except Exception as exc:
        handle_tmdb_error(exc)


@app.get("/api/tmdb/popular")
async def tmdb_popular(page: int = Query(default=1, ge=1)):
    try:
        return await get_popular_movies(page)
    except Exception as exc:
        handle_tmdb_error(exc)


@app.get("/api/tmdb/search")
async def tmdb_search(query: str = Query(default=""), page: int = Query(default=1, ge=1)):
    try:
        return await search_movies(query, page)
    except Exception as exc:
        handle_tmdb_error(exc)


@app.get("/api/tmdb/upcoming")
async def tmdb_upcoming(page: int = Query(default=1, ge=1)):
    try:
        return await get_upcoming_movies(page)
    except Exception as exc:
        handle_tmdb_error(exc)


@app.get("/api/tmdb/now-playing")
@app.get("/api/tmdb/now_playing")
async def tmdb_now_playing(page: int = Query(default=1, ge=1)):
    try:
        return await get_now_playing_movies(page)
    except Exception as exc:
        handle_tmdb_error(exc)


@app.get("/api/tmdb/movie/{tmdb_id}")
@app.get("/api/tmdb/details/{tmdb_id}")
async def tmdb_details(tmdb_id: int):
    try:
        return await get_movie_details(tmdb_id)
    except Exception as exc:
        handle_tmdb_error(exc)


@app.get("/api/tmdb/movie/{tmdb_id}/videos")
@app.get("/api/tmdb/videos/{tmdb_id}")
async def tmdb_videos(tmdb_id: int):
    try:
        return await get_movie_videos(tmdb_id)
    except Exception as exc:
        handle_tmdb_error(exc)


@app.get("/api/tmdb/movie/{tmdb_id}/similar")
@app.get("/api/tmdb/similar/{tmdb_id}")
async def tmdb_similar(tmdb_id: int, page: int = Query(default=1, ge=1)):
    try:
        return await get_tmdb_similar_movies(tmdb_id, page)
    except Exception as exc:
        handle_tmdb_error(exc)


@app.post("/api/agent/chat")
async def agent_chat(payload: ChatRequest):
    try:
        movies, intent = await get_agent_movie_context(payload.message, payload.history)
        reply = await run_in_threadpool(
            generate_movie_answer, payload.message, movies[:10], payload.history, intent
        )
        return {
            "reply": reply,
            "intent": intent,
            "movies": movies[:10],
            "results": movies[:10],
        }
    except Exception as exc:
        print("\n========== AGENT ERROR ==========")
        traceback.print_exc()
        print("=================================\n")
        # Return a useful response rather than a server crash; do not fabricate results.
        if isinstance(exc, HTTPException):
            raise
        return {
            "reply": f"I couldn't complete that request just now: {exc}. Please try again.",
            "intent": {"intent_type": "error"},
            "movies": [],
            "results": [],
        }


@app.get("/api/watchlist")
def get_watchlist(user_email: str = Query(...)):
    email = _validate_email(user_email)
    return {"results": _db_movies("watchlist", email), "watchlist": _db_movies("watchlist", email)}


@app.post("/api/watchlist")
def add_watchlist(movie: UserMovie):
    email = _validate_email(movie.user_email)
    with get_connection() as conn:
        conn.execute(
            """INSERT OR IGNORE INTO watchlist
            (user_email, tmdb_id, title, poster_url, release_date)
            VALUES (?, ?, ?, ?, ?)""",
            (email, movie.tmdb_id, movie.title, movie.poster_url, movie.release_date),
        )
    return {"success": True, "message": "Added to watchlist."}


@app.delete("/api/watchlist/{tmdb_id}")
def delete_watchlist(tmdb_id: int, user_email: str = Query(...)):
    email = _validate_email(user_email)
    with get_connection() as conn:
        cursor = conn.execute(
            "DELETE FROM watchlist WHERE user_email = ? AND tmdb_id = ?",
            (email, tmdb_id),
        )
    return {"success": cursor.rowcount > 0, "message": "Removed from watchlist."}


@app.get("/api/watched")
def get_watched(user_email: str = Query(...)):
    email = _validate_email(user_email)
    results = _db_movies("watched", email)
    return {"results": results, "watched": results}


@app.post("/api/watched")
def add_watched(movie: UserMovie):
    email = _validate_email(movie.user_email)
    with get_connection() as conn:
        conn.execute(
            """INSERT OR IGNORE INTO watched
            (user_email, tmdb_id, title, poster_url)
            VALUES (?, ?, ?, ?)""",
            (email, movie.tmdb_id, movie.title, movie.poster_url),
        )
        conn.execute(
            "DELETE FROM watchlist WHERE user_email = ? AND tmdb_id = ?",
            (email, movie.tmdb_id),
        )
    return {"success": True, "message": "Marked as watched."}


@app.delete("/api/watched/{tmdb_id}")
def delete_watched(tmdb_id: int, user_email: str = Query(...)):
    email = _validate_email(user_email)
    with get_connection() as conn:
        cursor = conn.execute(
            "DELETE FROM watched WHERE user_email = ? AND tmdb_id = ?",
            (email, tmdb_id),
        )
    return {"success": cursor.rowcount > 0, "message": "Removed from watched."}


@app.post("/api/feedback")
def save_feedback(payload: FeedbackRequest):
    email = _validate_email(payload.user_email)
    with get_connection() as conn:
        conn.execute(
            """INSERT INTO feedback (user_email, tmdb_id, title, rating)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_email, tmdb_id) DO UPDATE SET
            title = excluded.title, rating = excluded.rating,
            created_at = CURRENT_TIMESTAMP""",
            (email, payload.tmdb_id, payload.title, payload.rating),
        )
    return {"success": True, "message": "Feedback saved."}


@app.get("/api/for-you")
@app.get("/api/recommendations/for-you")
async def for_you(user_email: str = Query(...)):
    email = _validate_email(user_email)
    with get_connection() as conn:
        feedback = conn.execute(
            "SELECT tmdb_id, rating FROM feedback WHERE user_email = ? ORDER BY created_at DESC",
            (email,),
        ).fetchall()
    if not feedback:
        data = await get_popular_movies(1)
        return {"results": data.get("results", [])}
    # Use movies rated positively as seeds; TMDB provides the recommendation catalogue.
    candidates = []
    for item in feedback:
        if int(item["rating"]) >= 4:
            try:
                similar = await get_tmdb_similar_movies(int(item["tmdb_id"]), 1)
                candidates.extend(similar.get("results", []))
            except Exception as exc:
                print(f"For-you seed skipped: {exc}")
    seen, results = set(), []
    for movie in candidates:
        mid = movie.get("tmdb_id") or movie.get("id")
        if mid and mid not in seen:
            seen.add(mid)
            results.append(movie)
        if len(results) >= 20:
            break
    return {"results": results}


@app.post("/api/booking/search")
def booking_search(payload: BookingSearchRequest):
    title = quote_plus(payload.title.strip())
    city = quote_plus(payload.city.strip())
    return {
        "results": [
            {"name": "BookMyShow", "url": f"https://in.bookmyshow.com/explore/movies-{city}"},
            {"name": "Google search", "url": f"https://www.google.com/search?q={title}+movie+tickets+{city}"},
        ]
    }


# Serve frontend assets after API routes so they do not shadow /api.
if FRONTEND_PATH.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_PATH), html=True), name="frontend")

