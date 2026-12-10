import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

FALLBACK_POSTER = "/posters/fallback.svg"


def load_movies(csv_path: str = "data/movies.csv") -> pd.DataFrame:
    df = pd.read_csv(csv_path).fillna("")
    if "poster_url" not in df.columns:
        df["poster_url"] = FALLBACK_POSTER
    if "video_url" not in df.columns:
        df["video_url"] = ""
    df["id"] = df.index
    df["combined"] = (
        df["title"] + " " +
        df["genre"] + " " +
        df["language"] + " " +
        df["mood"] + " " +
        df["tags"]
    )
    return df


def _serialize_movie(row, extra: dict | None = None) -> dict:
    poster = str(row.get("poster_url", "")).strip() or FALLBACK_POSTER
    item = {
        "id": int(row["id"]),
        "title": row["title"],
        "genre": row["genre"],
        "language": row["language"],
        "mood": row["mood"],
        "duration": row["duration"],
        "rating": row["rating"],
        "overview": row["overview"],
        "poster_url": poster,
        "video_url": str(row.get("video_url", "")).strip(),
    }
    if extra:
        item.update(extra)
    return item


def get_similar_movies(movie_title: str, df: pd.DataFrame, top_n: int = 4) -> list[dict]:
    if df.empty:
        return []
    vec = TfidfVectorizer(stop_words="english")
    mat = vec.fit_transform(df["combined"])
    sim = cosine_similarity(mat)
    matches = df[df["title"].str.lower() == movie_title.lower()]
    if matches.empty:
        return []
    idx = int(matches.index[0])
    ranked = sorted(enumerate(sim[idx]), key=lambda x: x[1], reverse=True)
    out = []
    for r_idx, score in ranked:
        if r_idx == idx:
            continue
        row = df.iloc[r_idx]
        out.append(_serialize_movie(row, {"match_score": round(float(score) * 100, 1)}))
        if len(out) >= top_n:
            break
    return out


def recommend_from_quiz(prefs: dict, df: pd.DataFrame) -> list[dict]:
    if df.empty:
        return []
    genres = [g.lower() for g in prefs.get("genres", [])]
    lang = prefs.get("language", "").lower()
    mood = prefs.get("mood", "").lower()
    dur = prefs.get("duration", "").lower()
    scored = []
    for _, row in df.iterrows():
        s = 0
        if genres and any(g in str(row["genre"]).lower() for g in genres):
            s += 3
        if lang and lang != "any language" and lang in str(row["language"]).lower():
            s += 2
        if mood and mood in str(row["mood"]).lower():
            s += 2
        if dur and dur != "no preference" and dur in str(row["duration"]).lower():
            s += 1
        r_val = pd.to_numeric(row["rating"], errors="coerce")
        scored.append((s, float(r_val) if pd.notna(r_val) else 0.0, row))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [_serialize_movie(r) for _, _, r in scored[:6]]