"""python test_benchmark.py : file hashes, a hand-made scoring example, and the paper's numbers from runs/."""
import hashlib
import json
from pathlib import Path

from evaluate import evaluate, score

ROOT = Path(__file__).resolve().parent

for line in (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
    digest, name = line.split("  ", 1)
    assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest, name

q = {"answer_type": "valid_edition", "gold": ["new"], "acceptable": [], "stale": ["old"]}
assert score(q, ["new", "a", "b", "c", "d", "old"]) == {"VAcc@1": 1, "Stale@5": 0, "Recall@10": 1, "nDCG@10": 1}
assert score(q, ["old", "new"])["VAcc@1"] == 0 and score(q, ["old", "new"])["Stale@5"] == 1
pair = {"answer_type": "change_pair", "gold": ["old", "new"], "acceptable": [], "stale": []}
assert score(pair, ["new", "a", "b", "c", "d", "old"])["Pair@5"] == 0 and score(pair, ["new", "old"])["Pair@5"] == 1
assert score({"answer_type": "no_provision", "gold": [], "acceptable": [], "stale": ["x"]}, []) == {"Stale@5": 0}

for name, systems in json.loads((ROOT / "runs" / "expected_metrics.json").read_text()).items():
    for system, want in systems.items():
        runs = [json.loads((ROOT / "runs" / name / f).read_text(encoding="utf-8")) for f in want.pop("files")]
        got = {m: v["value"] for m, v in evaluate(name, runs).items()}
        assert got == want, (name, system, got, want)
        print("ok", name, system, got)
