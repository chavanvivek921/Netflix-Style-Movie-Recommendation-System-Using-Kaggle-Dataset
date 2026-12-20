set -eu
pip install -r backend/requirements.txt
python scripts/download.py
python -m backend.ml.preprocessing.catalog
python - <<'PY'
from backend.ml.models.engine import Engine, dataset, content
films, ratings = dataset()
vectors, similar = content(films)
Engine(films, similar).fit(ratings).save(vectors)
assert len(Engine.load().films) == len(films) > 0
PY
