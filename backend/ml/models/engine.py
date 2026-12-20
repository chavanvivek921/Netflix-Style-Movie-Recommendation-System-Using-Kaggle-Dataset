import os, json
import numpy as np
import pandas as pd
from scipy import sparse as sp
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize
from ..preprocessing.catalog import ART, OUT


def scale(x):
    return x / max(abs(x).max(), 1e-9)


def neighbors(matrix, k=60):
    """Bound peak memory by computing top cosine neighbors in blocks."""
    norm = normalize(matrix)
    blocks = []
    for start in range(0, norm.shape[0], 128):
        scores = (norm[start : start + 128] @ norm.T).toarray()
        rows = np.arange(len(scores))
        scores[rows, rows + start] = 0
        idx = np.argpartition(-scores, min(k, scores.shape[1] - 1), axis=1)[:, :k]
        vals = np.take_along_axis(scores, idx, axis=1)
        block = sp.csr_matrix(
            (vals.ravel(), (np.repeat(rows, idx.shape[1]), idx.ravel())),
            shape=scores.shape,
        )
        block.eliminate_zeros()
        blocks.append(block)
    return sp.vstack(blocks).tocsr()


def content(movies):
    fields = []
    for m in movies:
        tags = " ".join("genre" + g.replace(" ", "") for g in m["genres"])
        fields.append(
            " ".join(
                [tags] * 3 + [m["description"], m["keywords"], m["cast"], m["director"]]
            )
        )
    vectors = TfidfVectorizer(
        stop_words="english", sublinear_tf=True, dtype=np.float32
    ).fit_transform(fields)
    return vectors, neighbors(vectors)


class Engine:
    def __init__(self, films, similar):
        self.films = films
        self.similar = similar
        self.index = {m["id"]: i for i, m in enumerate(films)}
        self.weights = np.array(
            [
                float(os.getenv(k, v))
                for k, v in [
                    ("CONTENT_WEIGHT", 0.45),
                    ("CF_WEIGHT", 0.4),
                    ("POPULARITY_WEIGHT", 0.15),
                ]
            ]
        )
        if (
            not np.isfinite(self.weights).all()
            or min(self.weights) < 0
            or not self.weights.sum()
        ):
            raise ValueError("Invalid weights")
        self.weights /= self.weights.sum()

    def fit(self, r):
        n = len(self.films)
        self.count = np.bincount(r["item"], minlength=n)
        sums = np.bincount(r["item"], weights=r.rating, minlength=n)
        self.avg = (sums + 30 * r.rating.mean()) / (self.count + 30)
        self.pop = 0.55 * scale(np.log1p(self.count)) + 0.45 * self.avg / 5
        self.trend = np.bincount(
            r.loc[r.timestamp >= r.timestamp.max() - pd.Timedelta(days=180), "item"],
            minlength=n,
        )
        # Deterministic user subsample for the neighborhood index only.
        sample = r.loc[r.userId % 10 == 0]
        users = pd.factorize(sample.userId)[0]
        self.matrix = sp.csr_matrix(
            (sample.rating.to_numpy(dtype="float32"), (users, sample["item"])),
            shape=(len(np.unique(users)), n),
        )
        self.user_norm = normalize(self.matrix)
        self.item_sim = neighbors(self.matrix.T)
        return self

    def collaborative(self, signal):
        query = sp.csr_matrix(signal.reshape(1, -1))
        similarity = (self.user_norm @ normalize(query).T).toarray().ravel()
        top = np.argsort(-similarity)[:50]
        user = np.asarray(np.maximum(similarity[top], 0) @ self.matrix[top]).ravel()
        item = signal @ self.item_sim
        return 0.5 * scale(user) + 0.5 * scale(item)

    def scores(self, history, genres=()):
        x = np.zeros(len(self.films), dtype=np.float32)
        for j, val in history.items():
            x[j] = val
        affinity = scale(x @ self.similar)
        if genres:
            affinity += np.array(
                [0.6 * bool(set(genres).intersection(m["genres"])) for m in self.films],
                dtype=np.float32,
            )
        cf = self.collaborative(x) if x.any() else np.zeros(len(x))
        hybrid = (
            self.weights @ np.stack([affinity, cf, self.pop])
            if x.any() or genres
            else self.pop.copy()
        )
        return {
            "Popularity": self.pop.copy(),
            "Content": affinity,
            "Collaborative": cf,
            "Hybrid": hybrid,
        }

    def predict(self, profile, items):
        """Item-neighbor residuals with a regularized item mean fallback."""
        known = list(profile)
        weights = self.item_sim[items][:, known].toarray()
        residual = np.array(list(profile.values())) - self.avg[known]
        return np.clip(
            self.avg[items] + weights @ residual / (weights.sum(axis=1) + 2), 0.5, 5
        )

    def save(self, vectors):
        ART.mkdir(parents=True, exist_ok=True)
        for name in ["matrix", "similar", "item_sim"]:
            sp.save_npz(ART / (name + ".npz"), getattr(self, name))
        sp.save_npz(ART / "tfidf.npz", vectors)
        np.savez(
            ART / "summary.npz",
            count=self.count,
            avg=self.avg,
            pop=self.pop,
            trend=self.trend,
        )
        (ART / "catalog.json").write_text(json.dumps(self.films), encoding="utf8")

    @classmethod
    def load(cls):
        obj = cls(
            json.loads((ART / "catalog.json").read_text(encoding="utf8")),
            sp.load_npz(ART / "similar.npz"),
        )
        obj.matrix = sp.load_npz(ART / "matrix.npz")
        obj.user_norm = normalize(obj.matrix)
        obj.item_sim = sp.load_npz(ART / "item_sim.npz")
        with np.load(ART / "summary.npz") as data:
            for key in ["count", "avg", "pop", "trend"]:
                setattr(obj, key, data[key])
        return obj


def dataset():
    return json.loads((OUT / "movies.json").read_text(encoding="utf8")), pd.read_csv(
        OUT / "ratings.csv", parse_dates=["timestamp"]
    )

