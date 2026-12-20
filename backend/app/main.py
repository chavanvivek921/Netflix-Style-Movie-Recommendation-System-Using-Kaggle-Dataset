from contextlib import asynccontextmanager
import logging, time
from typing import Literal
from fastapi import FastAPI, HTTPException, Depends, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from .api.auth import router, database, current
from .models.db import Base, engine, Genre, Watchlist, History, Feedback, Rating
from .schemas.inputs import Vote, Reaction, Progress, Bookmark
from .services.catalog import seed, display, records, personalized
from ..ml.models.engine import Engine
import numpy as np


@asynccontextmanager
async def lifespan(app):
    global model, cards, orders
    model = Engine.load()
    model.mean = np.average(model.avg, weights=model.count + 30)
    Base.metadata.create_all(engine)
    seed(model)
    cards = [display(model, i) for i in range(len(model.films))]
    orders = {
        "popular": np.argsort(-model.pop).tolist(),
        "trending": [int(i) for i in np.argsort(-model.trend) if model.trend[i]],
        "recent": sorted(
            range(len(cards)), key=lambda i: cards[i]["added"], reverse=True
        ),
        "top": [int(i) for i in np.argsort(-model.avg) if model.count[i] >= 50],
    }
    yield


app = FastAPI(title="Reelwise", lifespan=lifespan)
app.include_router(router)


@app.middleware("http")
async def log(request: Request, call_next):
    start = time.monotonic()
    if (
        request.method not in ("GET", "HEAD")
        and request.headers.get("sec-fetch-site") == "cross-site"
    ):
        return JSONResponse({"detail": "Cross-site request denied"}, 403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    logging.getLogger("uvicorn.error").info(
        "%s %s %s %.3fs",
        request.method,
        request.url.path,
        response.status_code,
        time.monotonic() - start,
    )
    return response


def index(mid):
    if mid not in model.index:
        raise HTTPException(404, "Unknown movie")
    return model.index[mid]


def page(offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
    return slice(offset, offset + limit)


def batch(ids, s):
    return [cards[i] for i in ids[s]]


@app.get("/api/genres")
def genres(db=Depends(database)):
    return sorted(db.scalars(select(Genre.name)))


@app.get("/api/movies/search")
@app.get("/api/movies")
def browse(
    q: str = Query("", max_length=120),
    genre: str = "",
    sort: Literal["popular", "recent", "top", "trending"] = "popular",
    s=Depends(page),
):
    return batch(
        [
            i
            for i in orders[sort]
            if (not genre or genre in cards[i]["genres"])
            and q.strip().casefold() in cards[i]["title"].casefold()
        ],
        s,
    )


@app.get("/api/movies/trending")
def trending(s=Depends(page)):
    return batch(orders["trending"], s)


@app.get("/api/movies/popular")
def popular(s=Depends(page)):
    return batch(orders["popular"], s)


@app.get("/api/movies/{movie_id}")
def detail(movie_id: int):
    return cards[index(movie_id)]


@app.get("/api/recommendations/content/{movie_id}")
@app.get("/api/recommendations/similar/{movie_id}")
def similar(movie_id: int, s=Depends(page)):
    row = model.similar.getrow(index(movie_id))
    return batch(row.indices[np.argsort(-row.data)], s)


@app.get("/api/recommendations/hybrid/{user_id}")
@app.get("/api/recommendations/{user_id}")
def recommend(
    user_id: int,
    mode: Literal["Popularity", "Content", "Collaborative", "Hybrid"] = "Hybrid",
    s=Depends(page),
    u=Depends(current),
    db=Depends(database),
):
    if u.id != user_id:
        raise HTTPException(403, "Private profile")
    return batch(personalized(db, model, u.id, mode), s)


def put(cls, body, u, db):
    index(body.movie_id)
    db.merge(cls(user_id=u.id, **body.model_dump()))
    db.commit()
    return {"ok": True}


@app.post("/api/ratings")
def rate(body: Vote, u=Depends(current), db=Depends(database)):
    return put(Rating, body, u, db)


@app.post("/api/recommendation-feedback")
def feedback(body: Reaction, u=Depends(current), db=Depends(database)):
    return put(Feedback, body, u, db)


@app.post("/api/watch-history")
def watch(body: Progress, u=Depends(current), db=Depends(database)):
    return put(History, body, u, db)


@app.post("/api/watchlist")
def bookmark(body: Bookmark, u=Depends(current), db=Depends(database)):
    index(body.movie_id)
    row = db.get(Watchlist, (u.id, body.movie_id))
    if body.saved and not row:
        db.add(Watchlist(user_id=u.id, movie_id=body.movie_id))
    if not body.saved and row:
        db.delete(row)
    db.commit()
    return {"ok": True}


@app.get("/api/watchlist")
def saved(s=Depends(page), u=Depends(current), db=Depends(database)):
    return [cards[index(x.movie_id)] for x in records(db, Watchlist, u.id)[s]]


@app.get("/api/watch-history")
def history(
    unfinished: bool = False, s=Depends(page), u=Depends(current), db=Depends(database)
):
    return [
        {**cards[index(x.movie_id)], "progress": x.progress}
        for x in records(db, History, u.id)
        if not unfinished or x.progress < 100
    ][s]


@app.get("/api/activity/{mid}")
def activity(mid: int, u=Depends(current), db=Depends(database)):
    index(mid)

    def get(cls):
        return db.get(cls, (u.id, mid))

    return dict(
        saved=bool(get(Watchlist)),
        progress=getattr(get(History), "progress", 0),
        liked=getattr(get(Feedback), "liked", None),
        score=getattr(get(Rating), "score", 0),
        review=getattr(get(Rating), "review", ""),
    )


from pathlib import Path
from fastapi.staticfiles import StaticFiles

@app.get("/healthz")
def health():
    return {"movies": len(cards), "ready": bool(cards)}

app.mount("/", StaticFiles(directory=Path(__file__).resolve().parents[2] / "frontend/public", html=True), name="web")
