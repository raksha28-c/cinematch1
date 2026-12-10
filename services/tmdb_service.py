
import os
import asyncio
from pathlib import Path

import httpx
from dotenv import load_dotenv


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent

load_dotenv(
    PROJECT_ROOT / ".env",
    override=False,
)

TMDB_BASE_URL = "https://api.themoviedb.org/3"

TMDB_IMAGE_BASE_URL = "https://image.tmdb.org/t/p/w500"

TMDB_BACKDROP_BASE_URL = "https://image.tmdb.org/t/p/w1280"


GENRE_MAP = {
    28: "Action",
    12: "Adventure",
    16: "Animation",
    35: "Comedy",
    80: "Crime",
    99: "Documentary",
    18: "Drama",
    10751: "Family",
    14: "Fantasy",
    36: "History",
    27: "Horror",
    10402: "Music",
    9648: "Mystery",
    10749: "Romance",
    878: "Science Fiction",
    10770: "TV Movie",
    53: "Thriller",
    10752: "War",
    37: "Western",
}


# --------------------------------------------------
# TMDB HEADERS
# --------------------------------------------------

def get_tmdb_headers():
    token = os.getenv(
        "TMDB_ACCESS_TOKEN",
        "",
    ).strip()

    if not token:
        raise RuntimeError(
            "TMDB_ACCESS_TOKEN is missing. "
            "Check the root .env file."
        )

    return {
        "Authorization": f"Bearer {token}",
        "accept": "application/json",
    }


# --------------------------------------------------
# TMDB REQUEST
# --------------------------------------------------

async def tmdb_request(
    endpoint: str,
    params: dict = None,
):
    url = (
        f"{TMDB_BASE_URL}/"
        f"{endpoint.lstrip('/')}"
    )

    headers = get_tmdb_headers()

    for attempt in range(3):
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(
                    30.0,
                    connect=15.0,
                ),
                follow_redirects=True,
            ) as client:

                response = await client.get(
                    url,
                    headers=headers,
                    params=params or {},
                )

                response.raise_for_status()

                return response.json()

        except httpx.HTTPStatusError as error:
            raise RuntimeError(
                f"TMDB API returned HTTP "
                f"{error.response.status_code}: "
                f"{error.response.text[:500]}"
            ) from error

        except (
            httpx.ConnectError,
            httpx.TimeoutException,
        ) as error:

            if attempt < 2:
                await asyncio.sleep(attempt + 1)

            else:
                raise RuntimeError(
                    "TMDB connection failed after "
                    "3 attempts. "
                    f"Error type: {type(error).__name__}; "
                    f"Details: {repr(error)}"
                ) from error

        except httpx.RequestError as error:
            raise RuntimeError(
                "TMDB request error: "
                f"{type(error).__name__}: {repr(error)}"
            ) from error


# --------------------------------------------------
# NORMALIZE ONE MOVIE
# --------------------------------------------------

def normalize_movie(movie: dict):
    if not isinstance(movie, dict):
        return None

    movie_id = movie.get("id")

    if not movie_id:
        return None

    poster_path = movie.get("poster_path")

    backdrop_path = movie.get("backdrop_path")

    genres = movie.get("genres", [])

    if genres and isinstance(genres[0], dict):

        genre_names = [
            genre.get("name")
            for genre in genres
            if genre.get("name")
        ]

        genre_ids = [
            genre.get("id")
            for genre in genres
            if genre.get("id")
        ]

    else:
        genre_ids = movie.get("genre_ids", [])

        genre_names = [
            GENRE_MAP[genre_id]
            for genre_id in genre_ids
            if genre_id in GENRE_MAP
        ]

    return {
        "id": movie_id,
        "tmdb_id": movie_id,
        "source": "tmdb",

        "title": (
            movie.get("title")
            or movie.get("name")
            or "Unknown"
        ),

        "genre": ", ".join(genre_names),

        "genre_ids": genre_ids,

        "language": movie.get(
            "original_language",
            "",
        ),

        "rating": (
            movie.get("vote_average", 0) or 0
        ),

        "overview": movie.get(
            "overview",
            "",
        ),

        "poster_url": (
            f"{TMDB_IMAGE_BASE_URL}{poster_path}"
            if poster_path
            else None
        ),

        "backdrop_url": (
            f"{TMDB_BACKDROP_BASE_URL}{backdrop_path}"
            if backdrop_path
            else None
        ),

        "release_date": (
            movie.get("release_date")
            or movie.get("first_air_date")
            or ""
        ),

        "duration": movie.get("runtime"),

        "video_url": None,
    }


# --------------------------------------------------
# NORMALIZE MOVIE LIST
# --------------------------------------------------

def normalize_movies(movies):
    normalized = []

    for movie in movies or []:
        item = normalize_movie(movie)

        # Keep only movies with an actual TMDB poster.
        if item and item["poster_url"]:
            normalized.append(item)

    return normalized


# --------------------------------------------------
# NORMALIZE TMDB RESPONSE
# --------------------------------------------------

def normalize_response(data):
    return {
        "page": data.get("page", 1),

        "total_pages": data.get(
            "total_pages",
            1,
        ),

        "total_results": data.get(
            "total_results",
            0,
        ),

        "results": normalize_movies(
            data.get("results", [])
        ),
    }


# --------------------------------------------------
# TRENDING MOVIES
# --------------------------------------------------

async def get_trending_movies(page: int = 1):
    data = await tmdb_request(
        "trending/movie/week",
        {
            "page": page,
        },
    )

    return normalize_response(data)


# --------------------------------------------------
# POPULAR MOVIES
# --------------------------------------------------

async def get_popular_movies(page: int = 1):
    data = await tmdb_request(
        "movie/popular",
        {
            "page": page,
        },
    )

    return normalize_response(data)


# --------------------------------------------------
# SEARCH MOVIES
# --------------------------------------------------

async def search_movies(
    query: str,
    page: int = 1,
):
    query = (query or "").strip()

    if not query:
        return {
            "page": 1,
            "total_pages": 0,
            "total_results": 0,
            "results": [],
        }

    data = await tmdb_request(
        "search/movie",
        {
            "query": query,
            "page": page,
            "include_adult": False,
        },
    )

    return normalize_response(data)


# --------------------------------------------------
# UPCOMING MOVIES
# --------------------------------------------------

async def get_upcoming_movies(page: int = 1):
    data = await tmdb_request(
        "movie/upcoming",
        {
            "page": page,
            "region": "IN",
        },
    )

    return normalize_response(data)


# --------------------------------------------------
# NOW PLAYING MOVIES IN INDIA
# --------------------------------------------------

async def get_now_playing_movies(page: int = 1):
    data = await tmdb_request(
        "movie/now_playing",
        {
            "page": page,
            "region": "IN",
        },
    )

    return normalize_response(data)


# --------------------------------------------------
# MOVIE DETAILS
# --------------------------------------------------

async def get_movie_details(tmdb_id: int):
    data = await tmdb_request(
        f"movie/{tmdb_id}",
        {
            "append_to_response": "videos,similar",
        },
    )

    movie = normalize_movie(data)

    if not movie:
        raise RuntimeError(
            "Could not normalize movie details "
            f"for ID {tmdb_id}"
        )

    return movie


# --------------------------------------------------
# MOVIE TRAILERS
# --------------------------------------------------

async def get_movie_videos(tmdb_id: int):
    data = await tmdb_request(
        f"movie/{tmdb_id}/videos",
    )

    videos = data.get("results", [])

    # Prefer official YouTube trailers.
    candidates = [
        video
        for video in videos
        if video.get("site") == "YouTube"
        and video.get("type") == "Trailer"
        and video.get("key")
    ]

    official = [
        video
        for video in candidates
        if video.get("official")
    ]

    selected = (
        official[0]
        if official
        else candidates[0]
        if candidates
        else None
    )

    # If no trailer exists, try an official teaser.
    if not selected:
        teasers = [
            video
            for video in videos
            if video.get("site") == "YouTube"
            and video.get("type") == "Teaser"
            and video.get("key")
        ]

        official_teasers = [
            video
            for video in teasers
            if video.get("official")
        ]

        selected = (
            official_teasers[0]
            if official_teasers
            else teasers[0]
            if teasers
            else None
        )

    trailer_url = None

    if selected:
        trailer_url = (
            "https://www.youtube.com/watch?v="
            f"{selected['key']}"
        )

    return {
        "trailer_url": trailer_url,
        "videos": videos,
    }


# --------------------------------------------------
# SIMILAR MOVIES
# --------------------------------------------------

async def get_similar_movies(
    tmdb_id: int,
    page: int = 1,
):
    data = await tmdb_request(
        f"movie/{tmdb_id}/similar",
        {
            "page": page,
        },
    )

    return normalize_response(data)
