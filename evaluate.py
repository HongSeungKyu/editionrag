#!/usr/bin/env python3
"""Official scorer (Python 3.8+, standard library only).

    python evaluate.py --set ecfr-highway --run my_run.json
    python evaluate.py --set kcsc --run no_distractors.json distractors.json

A run is a JSON object {query_id: [corpus _id, best first]}.  With several run files the score of a query is the mean over
the files; the paper scores KCSC this way (one run without and one with the distractor documents).
"""
import argparse
import json
import math
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
METRICS = ("VAcc@1", "Stale@5", "Pair@5", "Recall@10", "nDCG@10")


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def ndcg(ranking, query, k=10):
    gain = {**{u: 1 for u in query["acceptable"]}, **{u: 2 for u in query["gold"]}}
    dcg = sum(gain.get(u, 0) / math.log2(i + 2) for i, u in enumerate(ranking[:k]))
    ideal = sorted(gain.values(), reverse=True)[:k]
    return dcg / sum(g / math.log2(i + 2) for i, g in enumerate(ideal))


def score(query, ranking):
    """Metrics that apply to this query; Stale@5 is lower-better."""
    gold, stale, kind = set(query["gold"]), set(query["stale"]), query["answer_type"]
    m = {}
    if kind == "valid_edition":
        m["VAcc@1"] = float(bool(ranking) and ranking[0] in gold)
    if kind != "change_pair" and stale:
        m["Stale@5"] = float(bool(stale & set(ranking[:5])))
    if kind == "change_pair":
        m["Pair@5"] = float(gold <= set(ranking[:5]))
    if kind != "no_provision":
        m["Recall@10"] = len(gold & set(ranking[:10])) / len(gold)
        m["nDCG@10"] = ndcg(ranking, query)
    return m


def evaluate(set_name, runs, split="test"):
    queries = [q for q in read_jsonl(DATA / set_name / "queries.jsonl") if q["split"] == split]
    if not queries:
        raise SystemExit(f"{set_name} has no {split} split")
    corpus = {d["_id"] for d in read_jsonl(DATA / set_name / "corpus.jsonl")}
    values = {m: [] for m in METRICS}
    for run in runs:
        missing = [q["_id"] for q in queries if q["_id"] not in run]
        if missing:
            raise SystemExit(f"run lacks {len(missing)} queries, e.g. {missing[0]}")
        for q in queries:
            ranking = run[q["_id"]]
            if len(set(ranking)) != len(ranking) or not set(ranking) <= corpus:
                raise SystemExit(f"{q['_id']}: duplicate or unknown corpus ids")
            for m, v in score(q, ranking).items():
                values[m].append(v)
    return {m: {"value": round(sum(v) / len(v), 6), "n_queries": len(v) // len(runs)} for m, v in values.items() if v}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", required=True, choices=["kcsc", "ecfr-rail", "ecfr-highway"])
    ap.add_argument("--run", required=True, nargs="+")
    ap.add_argument("--split", default="test", choices=["dev", "test"])
    a = ap.parse_args()
    loaded = [json.loads(Path(p).read_text(encoding="utf-8")) for p in a.run]
    print(json.dumps(evaluate(a.set, loaded, a.split), indent=1))
