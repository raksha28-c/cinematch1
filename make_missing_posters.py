import os
import pandas as pd
from PIL import Image, ImageDraw

os.makedirs("frontend/posters", exist_ok=True)
df = pd.read_csv("data/movies.csv").fillna("")

created = 0
for _, row in df.iterrows():
    poster_url = str(row.get("poster_url", "")).strip()
    if not poster_url:
        continue

    filename = os.path.basename(poster_url)
    out_path = os.path.join("frontend/posters", filename)

    if os.path.exists(out_path):
        continue

    img = Image.new("RGB", (400, 600), (28, 32, 52))
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, 380, 580], outline=(229, 9, 20), width=3)

    title = str(row.get("title", "CineMatch")).strip()[:28]
    meta = f"{str(row.get('language', '')).strip()} | {str(row.get('genre', '')).strip()}".strip(" |")

    draw.text((35, 240), title, fill=(255, 255, 255))
    if meta:
        draw.text((35, 275), meta, fill=(200, 200, 210))

    img.save(out_path)
    created += 1

print(f"Created {created} missing poster(s) in frontend/posters.")