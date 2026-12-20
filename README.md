# Reelwise

FastAPI serves the discovery interface in frontend/public and the JSON API on one origin. No Node build is required. Search the historical catalogue, explore genres, manage a private watchlist, record progress, review films, and compare hybrid, content, collaborative and popularity rankings. Trending uses the last 180 days of the dataset. This is a discovery tool without video streaming.

## Render

Commit these files at the repository root. In Render choose New → Blueprint, select the repository and review render.yaml before deploying. It requests a free web service and free PostgreSQL in Oregon. Verify free database availability and expiration before using it for long-term storage. Never commit credentials. The database connection and secure cookies are configured in the blueprint. Test /healthz for a positive movie count, then register and save a film.

The build uses bash scripts/build.sh to fetch three public Kaggle archives, preprocess data and fit sparse models. It requires network access, substantial memory and disk. If anonymous downloads fail, verify dataset access and archive names in scripts/download.py. An HTML challenge page cannot substitute for a ZIP. The full data build has not been validated on Render. Optional poster images require POSTER_BASE and permission to use the provider's images. Missing images use typography.

## Local Windows PowerShell

Use Python 3.12 from the repository root.

```powershell
python -m pip install -r backend/requirements.txt
python -m pytest -q tests
python scripts/download.py
python -m backend.ml.train
$env:DATABASE_URL="sqlite:///./reelwise.db"
python -m uvicorn backend.app.main:app --port 8000
```

Visit http://localhost:8000. Training also refreshes the analysis in docs. The included charts and metrics are from the original project. The automated test uses temporary data and SQLite. Do not commit local databases, personal information or generated training archives.
