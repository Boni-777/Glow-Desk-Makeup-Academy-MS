"""Save the website photos into static/img so they also show without internet.

Run once:  python tools/download_images.py
"""
import re
import urllib.request
from pathlib import Path

root = Path(__file__).resolve().parent.parent
out = root / "static" / "img"
out.mkdir(exist_ok=True)
block = (root / "static" / "js" / "core.js").read_text(encoding="utf-8").split("const PHOTOS = {")[1].split("};")[0]
for key, slug in re.findall(r'(\w+): "([^"]+)"', block):
    url = f"https://burst.shopifycdn.com/photos/{slug}.jpg?width=1000&format=pjpg"
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        (out / f"{key}.jpg").write_bytes(urllib.request.urlopen(request, timeout=30).read())
        print("saved", key)
    except OSError as error:
        print("could not download", key, "-", error)
