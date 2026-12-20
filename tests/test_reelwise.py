import pandas as pd
from fastapi.testclient import TestClient

def fixture_model():
    from backend.ml.models.engine import Engine, content
    films = [dict(id=i,title=f"Film {i}",genres=["Drama"],year=2001,
        description="Road adventure",keywords="travel",cast="",director="",
        poster_path=None,duration="90 min",maturity="PG",added="2003-01-01") for i in range(1,6)]
    v,s=content(films)
    r=pd.DataFrame(dict(item=[0,1,2],rating=[4.,5.,3.],userId=[10,10,20],
        timestamp=pd.date_range("2020",periods=3)))
    Engine(films,s).fit(r).save(v)

def test_service(tmp_path,monkeypatch):
    monkeypatch.setenv("DATABASE_URL","sqlite:///"+str(tmp_path/"test.db"))
    monkeypatch.setenv("COOKIE_SECURE","false")
    from backend.ml.models import engine
    monkeypatch.setattr(engine,"ART",tmp_path)
    fixture_model()
    from backend.app.main import app
    with TestClient(app) as c:
        assert c.get("/healthz").json()["movies"]==5
        assert c.get("/").status_code==200
        assert len(c.get("/api/movies?q=Film%201").json())==1
        assert c.get("/api/watchlist").status_code==401
        data=dict(email="test@example.org",password="temporary123")
        assert c.post("/api/auth/register",json=dict(**data,name="Alex")).status_code==201
        assert c.post("/api/watchlist",json={"movie_id":1}).is_success
        assert len(c.get("/api/watchlist").json())==1
        assert c.post("/api/ratings",json=dict(movie_id=1,score=4)).is_success
        assert c.get("/api/recommendations/2").status_code==403
        assert len(c.get("/api/recommendations/1").json())==4
        assert c.post("/api/auth/logout").is_success
        assert c.post("/api/auth/login",json=data).is_success
