import json
import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from ..models.engine import Engine
from ..preprocessing.catalog import DOC


def metrics(top, relevant, k):
    hits = np.array([int(x in relevant) for x in top])
    p = hits.sum() / k
    r = hits.sum() / len(relevant)
    discounts = 1 / np.log2(np.arange(k) + 2)
    ap = (hits * hits.cumsum() / np.arange(1, k + 1)).sum() / min(k, len(relevant))
    return [
        p,
        r,
        2 * p * r / (p + r) if p + r else 0,
        ap,
        hits @ discounts / discounts[: min(k, len(relevant))].sum(),
    ]


def split(r):
    cutoff = r.timestamp.quantile(0.85)
    return r[r.timestamp < cutoff], r[r.timestamp >= cutoff], cutoff


def benchmark(films, sim, r, k=10):
    train, test, cut = split(r)
    model = Engine(films, sim).fit(train)
    eligible = np.intersect1d(
        train.userId.value_counts().loc[lambda s: s >= 5].index, test.userId.unique()
    )
    users = np.random.default_rng(42).permutation(eligible)[:500]
    past = train[train.userId.isin(users)].groupby("userId")
    errors = []
    scores = {}
    count = 0
    for uid, group in test[test.userId.isin(users)].groupby("userId"):
        h = past.get_group(uid)
        profile = dict(zip(h.item, h.rating))
        errors.extend(
            model.predict(profile, group.item.to_numpy()) - group.rating.to_numpy()
        )
        relevant = (
            set(group.loc[(group.rating >= 4) & (model.count[group.item] > 0), "item"])
            - profile.keys()
        )
        if not relevant:
            continue
        count += 1
        candidates = model.count > 0
        candidates[h.item] = False
        for name, values in model.scores(
            {i: v - 3 for i, v in profile.items()}
        ).items():
            values[~candidates] = -np.inf
            top = np.lexsort((-model.pop, -values))[:k]
            scores.setdefault(name, []).append(metrics(top, relevant, k))
    df = pd.DataFrame(
        {n: np.mean(v, axis=0) for n, v in scores.items()},
        index=["Precision", "Recall", "F1", "MAP", "NDCG"],
    ).T
    report = dict(
        cutoff=str(cut),
        train=len(train),
        test=len(test),
        candidates=int((model.count > 0).sum()),
        sample=len(users),
        ranking_users=count,
        k=k,
        weights=model.weights.tolist(),
        predictions=len(errors),
        rmse=float(np.sqrt(np.mean(np.square(errors)))),
        mae=float(np.mean(np.abs(errors))),
        metrics=df.round(6).to_dict("index"),
    )
    (DOC / "evaluation.json").write_text(json.dumps(report, indent=2))
    df.to_csv(DOC / "metrics.csv")
    fig, ax = plt.subplots(figsize=(10, 4))
    df.T.plot.bar(ax=ax, rot=0, color=["#43516b", "#5da4ac", "#e44d57", "#78234a"])
    ax.set_title(f"Top {k} on later MovieLens ratings | {count} users")
    fig.tight_layout()
    fig.savefig(DOC / "comparison.png", dpi=150)
    plt.close(fig)
    print(report, flush=True)


def explore(films, r):
    fig, axes = plt.subplots(1, 3, figsize=(12, 4))
    pd.Series([m["year"] for m in films]).plot.hist(
        bins=25, ax=axes[0], title="Catalog by release year"
    )
    r.rating.value_counts().sort_index().plot.bar(ax=axes[1], title="Observed ratings")
    r.item.value_counts().reset_index(drop=True).plot(
        ax=axes[2], logy=True, title="Ratings by film rank (log scale)"
    )
    fig.tight_layout()
    fig.savefig(DOC / "exploration.png", dpi=140)
    plt.close(fig)
