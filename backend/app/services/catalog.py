import os, re
import numpy as np
from sqlalchemy import select, insert
from ..models.db import (
    Movie,
    Genre,
    MovieGenre,
    Session,
    History,
    Watchlist,
    Feedback,
    Rating,
    Preference,
)


def seed(model):
    with Session.begin() as db:
        old = dict(db.execute(select(Movie.id, Movie.title)).all())
        batch = []
        pairs = []
        genres = set(db.scalars(select(Genre.name)))
        for m in model.films:
            if m["id"] in old:
                if old[m["id"]] != m["title"]:
                    raise RuntimeError("Incompatible catalog IDs")
                continue
            batch.append({k: m[k] for k in ("id", "title", "description", "year")})
            pairs.extend(dict(movie_id=m["id"], genre_name=g) for g in set(m["genres"]))
        if batch:
            new = {p["genre_name"] for p in pairs} - genres
            if new:
                db.execute(insert(Genre), [{"name": g} for g in new])
            db.execute(insert(Movie), batch)
            db.execute(insert(MovieGenre), pairs)


def display(model, i):
    m = model.films[i]
    n = int(model.count[i])
    base = os.getenv("POSTER_BASE", "")
    path = m["poster_path"] or ""
    image = (
        base.rstrip("/") + path
        if base.startswith("https://") and re.fullmatch(r"/[\w-]+\.jpg", path)
        else None
    )
    return {
        **{
            k: m[k]
            for k in "id title year genres description director cast duration maturity added".split()
        },
        "poster": image,
        "votes": n,
        "rating": round(float((model.avg[i] * (n + 30) - model.mean * 30) / n), 2)
        if n
        else None,
    }


def records(db, cls, uid):
    return db.scalars(
        select(cls).where(cls.user_id == uid).order_by(cls.updated_at.desc())
    ).all()


def personalized(db, model, uid, mode):
    signals = {}
    blocked = set()
    for cls, weight in [
        (Watchlist, lambda x: 0.7),
        (History, lambda x: 0.3 + x.progress / 100),
        (Rating, lambda x: x.score - 3),
        (Feedback, lambda x: 2 if x.liked else -2),
    ]:
        for row in records(db, cls, uid):
            idx = model.index.get(row.movie_id)
            if idx is None:
                continue
            signals[idx] = weight(row)
            blocked.add(idx)
    genres = [x.genre_name for x in records(db, Preference, uid)]
    values = model.scores(signals, genres)[mode]
    return [int(i) for i in np.lexsort((-model.pop, -values)) if i not in blocked]
