from pathlib import Path
import re, unicodedata, zipfile, ast, json
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data/raw"
OUT = ROOT / "data/processed"
ART = ROOT / "backend/ml/artifacts"
DOC = ROOT / "docs"


def key(title):
    t = unicodedata.normalize("NFKC", str(title)).casefold()
    return re.sub(r"[\W_]+", "", t)


def clean(rows):
    d = rows.copy().fillna("").map(lambda x: x.strip() if isinstance(x, str) else x)
    d = d[d.type.str.casefold().eq("movie") & d.title.ne("")].copy()
    d["year"] = pd.to_numeric(d.release_year, errors="coerce")
    d["id"] = pd.to_numeric(d.show_id.str.extract(r"^s(\d+)$")[0], errors="coerce")
    d = d[d.year.between(1880, 2100) & d.id.gt(0)].drop_duplicates("id").copy()
    d["key"] = d.title.map(key)
    return d[d.key.ne("")].drop_duplicates(["key", "year"])


def names(s):
    try:
        return " ".join(x["name"] for x in ast.literal_eval(s))
    except (ValueError, SyntaxError, TypeError, KeyError):
        return ""


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(RAW / "netflix-shows.zip") as z:
        raw = pd.read_csv(z.open("netflix_titles.csv"), dtype=str)
    d = clean(raw)
    with zipfile.ZipFile(RAW / "movielens-20m-dataset.zip") as z:
        m = pd.read_csv(z.open("movie.csv"))
        m["year"] = pd.to_numeric(
            m.title.str.extract(r"\((\d{4})\)\s*$")[0], errors="coerce"
        )
        m["key"] = (
            m.title.str.replace(r"\s*\(\d{4}\)\s*$", "", regex=True)
            .str.replace(r"^(.*), (The|A|An)$", r"\2 \1", regex=True)
            .map(key)
        )
        m = m.drop_duplicates(["key", "year"], keep=False)
        d = d.merge(m[["key", "year", "movieId"]], how="left", validate="1:1")
        links = (
            pd.read_csv(z.open("link.csv"), usecols=["movieId", "tmdbId"])
            .dropna()
            .drop_duplicates("movieId", keep=False)
        )
        d = d.merge(links, how="left", on="movieId", validate="m:1")
        ids = dict(zip(d.movieId.dropna().astype(int), d.index[d.movieId.notna()]))
        chunks = []
        scanned = 0
        for part in pd.read_csv(z.open("rating.csv"), chunksize=300000):
            scanned += len(part)
            part = part[part.movieId.isin(ids)].copy()
            part["item"] = part.movieId.map(ids)
            part["timestamp"] = pd.to_datetime(
                part.timestamp, errors="coerce", utc=True
            )
            part["rating"] = pd.to_numeric(part.rating, errors="coerce")
            chunks.append(part[part.rating.between(0.5, 5)].dropna())
        r = pd.concat(chunks, ignore_index=True).sort_values("timestamp", kind="stable")
        r = r.drop_duplicates(["userId", "item"], keep="last")
    with zipfile.ZipFile(
        RAW / "the-movies-dataset.zip"
        if zipfile.is_zipfile(RAW / "the-movies-dataset.zip")
        else RAW / "the-movies-dataset.api.zip"
    ) as z:
        kw = pd.read_csv(z.open("keywords.csv")).rename(columns={"id": "tmdbId"})
        meta = pd.read_csv(
            z.open("movies_metadata.csv"),
            usecols=["id", "poster_path"],
            low_memory=False,
        ).rename(columns={"id": "tmdbId"})
        for table in (kw, meta):
            table["tmdbId"] = pd.to_numeric(table.tmdbId, errors="coerce")
            d = d.merge(
                table.dropna().drop_duplicates("tmdbId", keep=False),
                how="left",
                on="tmdbId",
                validate="m:1",
                sort=False,
            )
    assert d.movieId.dropna().map(ids).eq(d.index[d.movieId.notna()]).all()
    d["keywords"] = d.keywords.map(names)
    d["genres"] = d.listed_in.map(
        lambda s: [t.strip() for t in s.split(",") if t.strip()]
    )
    d["added"] = (
        pd.to_datetime(d.date_added, errors="coerce", format="%B %d, %Y")
        .dt.strftime("%Y-%m-%d")
        .fillna("")
    )
    d["maturity"] = d.rating.where(~d.rating.str.contains(" min"), "")
    d["duration"] = d.duration.where(
        d.duration.ne(""), d.rating.where(d.rating.str.contains(" min"), "")
    )
    cols = "id title year description genres cast director maturity duration added keywords poster_path movieId".split()
    d[cols].to_json(OUT / "movies.json", orient="records", force_ascii=False)
    r[["userId", "item", "rating", "timestamp"]].to_csv(
        OUT / "ratings.csv", index=False
    )
    stats = dict(
        source_titles=len(raw),
        movies=len(d),
        missing_director=int(d.director.eq("").sum()),
        missing_cast=int(d.cast.eq("").sum()),
        matched=int(d.movieId.count()),
        keywords=int(d.keywords.ne("").sum()),
        scanned=scanned,
        ratings=len(r),
        users=r.userId.nunique(),
        rated_movies=r.item.nunique(),
        density=len(r) / (len(d) * r.userId.nunique()),
        mean_rating=r.rating.mean(),
    )
    (DOC / "eda.json").write_text(json.dumps(stats, indent=2))
    print(stats)


if __name__ == "__main__":
    run()
