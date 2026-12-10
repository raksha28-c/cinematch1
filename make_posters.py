import csv
import json
import os
import re
import urllib.parse
import urllib.request

os.makedirs("frontend/posters", exist_ok=True)

WIKI_TITLES = {
    "KGF Chapter 2": "KGF:_Chapter_2",
    "Lucia": "Lucia_(film)",
    "Inception": "Inception",
    "Interstellar": "Interstellar_(film)",
    "Superbad": "Superbad",
    "3 Idiots": "3_Idiots",
    "Vikram": "Vikram_(2022_film)",
    "Sita Ramam": "Sita_Ramam",
    "Drishyam": "Drishyam",
    "The Conjuring": "The_Conjuring",
    "Kantara": "Kantara_(film)",
    "12th Fail": "12th_Fail_(film)",
    "RRR": "RRR",
    "Premalu": "Premalu",
    "Garuda Gamana Vrishabha Vahana": "Garuda_Gamana_Vrishabha_Vahana",
    "777 Charlie": "777_Charlie",
    "U Turn": "U_Turn_(2016_film)",
    "Ulidavaru Kandanthe": "Ulidavaru_Kandanthe",
    "Andhadhun": "Andhadhun",
    "Tumbbad": "Tumbbad",
    "Gangs of Wasseypur": "Gangs_of_Wasseypur",
    "Zindagi Na Milegi Dobara": "Zindagi_Na_Milegi_Dobara",
    "96": "96_(2018_film)",
    "Soorarai Pottru": "Soorarai_Pottru",
    "Jersey": "Jersey_(2019_film)",
    "Eega": "Eega",
    "Kumbalangi Nights": "Kumbalangi_Nights",
    "The Dark Knight": "The_Dark_Knight",
}

HEADERS = {"User-Agent": "CineMatchStudentApp/1.0 (https://localhost)"}


def ensure_fallback() -> None:
    fallback_path = os.path.join("frontend", "posters", "fallback.svg")
    if os.path.exists(fallback_path):
        return
    fallback_svg = """<svg xmlns="http://www.w3.org/2000/svg" width="400" height="600" viewBox="0 0 400 600">
  <rect width="400" height="600" fill="#18181f"/>
  <rect x="20" y="20" width="360" height="560" rx="16" fill="none" stroke="#d49a9f" stroke-width="2"/>
  <text x="200" y="290" text-anchor="middle" fill="#d49a9f" font-family="Arial, sans-serif" font-size="24" font-weight="bold">CINEMATCH</text>
  <text x="200" y="325" text-anchor="middle" fill="#a5a1a1" font-family="Arial, sans-serif" font-size="14">Movie Poster</text>
</svg>"""
    with open(fallback_path, "w", encoding="utf-8") as fb:
        fb.write(fallback_svg)


def slugify_filename(title: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "", title.lower()) or "movie"
    return f"/posters/{clean}.jpg"


def download_single_poster(title: str, poster_url: str) -> bool:
    ensure_fallback()
    filename = os.path.basename(poster_url.lstrip("/"))
    save_path = os.path.join("frontend", "posters", filename)
    candidates = []
    if title in WIKI_TITLES:
        candidates.append(WIKI_TITLES[title])
    base = title.strip().replace(" ", "_")
    candidates.extend([f"{base}_(film)", base])

    for slug in dict.fromkeys(candidates):
        try:
            api_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(slug)}"
            req = urllib.request.Request(api_url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            thumb = data.get("originalimage", {}).get("source") or data.get("thumbnail", {}).get("source")
            if not thumb:
                continue
            img_req = urllib.request.Request(thumb, headers=HEADERS)
            with urllib.request.urlopen(img_req, timeout=15) as img_resp, open(save_path, "wb") as out:
                out.write(img_resp.read())
            return True
        except Exception:
            continue
    return False


if __name__ == "__main__":
    ensure_fallback()
    with open("data/movies.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            title = row["title"].strip()
            url = row.get("poster_url", "").strip()
            if not url:
                continue
            ok = download_single_poster(title, url)
            print(f"{'Downloaded' if ok else 'Fallback used for'}: {title}")
    print("Poster sync complete!")