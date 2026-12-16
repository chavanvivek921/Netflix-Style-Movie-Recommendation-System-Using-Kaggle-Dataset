from dotenv import load_dotenv
from .models.engine import dataset, content, Engine
from .evaluation.benchmark import explore, benchmark
from .preprocessing.catalog import run, OUT
import argparse

if __name__ == "__main__":
    load_dotenv()
    args = argparse.ArgumentParser()
    args.add_argument("--reuse", action="store_true", help="Reuse cleaned CSV and JSON")
    if not args.parse_args().reuse:
        run()
    films, r = dataset()
    explore(films, r)
    vectors, sim = content(films)
    benchmark(films, sim, r)
    Engine(films, sim).fit(r).save(vectors)
