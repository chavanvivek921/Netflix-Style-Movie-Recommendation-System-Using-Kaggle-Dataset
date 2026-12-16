"""Fetch public Kaggle archives. Reuse complete files only."""

from pathlib import Path
import urllib.request as request
import shutil, zipfile, time

raw = Path(__file__).resolve().parents[1] / "data/raw"
raw.mkdir(parents=True, exist_ok=True)
for slug in (
    "shivamb/netflix-shows",
    "grouplens/movielens-20m-dataset",
    "rounakbanik/the-movies-dataset",
):
    dest = raw / (slug.split("/")[-1] + ".zip")
    if not zipfile.is_zipfile(dest):
        for attempt in range(3):
            try:
                tmp = dest.with_suffix(".tmp")
                with (
                    request.urlopen(
                        "https://api.kaggle.com/v1/datasets/download/" + slug,
                        timeout=120,
                    ) as src,
                    tmp.open("wb") as out,
                ):
                    shutil.copyfileobj(src, out, 1024**2)
                if not zipfile.is_zipfile(tmp):
                    raise ValueError(
                        "Expected a ZIP. See data/README.md for authenticated downloads."
                    )
                tmp.replace(dest)
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(2)
    with zipfile.ZipFile(dest) as z:
        for name in z.namelist():
            if name.endswith(".csv"):
                print(name, z.open(name).readline().decode("utf-8-sig").strip())
