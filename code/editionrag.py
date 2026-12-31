#!/usr/bin/env python3
"""EditionRAG retrieval on the released benchmark.

    pip install numpy sentence-transformers
    python code/editionrag.py --set ecfr-rail --out my_run.json
    python code/editionrag.py --set kcsc --distractors off --out my_run_off.json
    python evaluate.py --set ecfr-rail --run my_run.json

--system bm25 and --system hybrid_ce run the two baselines on the same backbone.
The dense encoder and the cross-encoder are downloaded from the Hugging Face Hub on first use; a GPU is advised.
"""
import argparse
import collections
import datetime as dt
import json
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyzer_en import analyze_en  # noqa: E402
from analyzer_ko import FAR, analyze_ko  # noqa: E402

NOW = {"kcsc": 20260827, "ecfr-rail": 20261102, "ecfr-highway": 20261105}   # corpus snapshot = "today" of undated queries
DENSE = "BAAI/bge-m3"
RERANKER, RERANKER_REV = "BAAI/bge-reranker-v2-m3", "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
N_CAND = 100                            # first-stage candidates
W_DENSE = 0.6                           # dense weight of the convex fusion with BM25
RERANK_K, W_CE = 10, 0.75               # cross-encoder: reranked depth and weight
ALPHA, BETA, GAMMA = 0.8, 1.0, 2.0      # validity weight, lineage score propagation, decay per year


# ---- tokenizers ----------------------------------------------------------------------------------------
KO_TOK = re.compile(r"[가-힣]+|[0-9]+(?:\.[0-9]+)*|[a-z]+")


def ko_tokens(text):
    """Hangul character bigrams, numbers, Latin words."""
    out = []
    for m in KO_TOK.findall(text.lower()):
        if "가" <= m[0] <= "힣":
            out.extend([m] if len(m) == 1 else [m[i:i + 2] for i in range(len(m) - 1)])
        else:
            out.append(m)
    return out


def en_stem(w):
    """Lucene EnglishMinimalStemmer (plural -s only)."""
    n = len(w)
    if n < 3 or w[-1] != "s" or w[-2] in "us":
        return w
    if w[-2] == "e":
        if n > 3 and w[-3] == "i" and w[-4] not in "ae":
            return w[:-3] + "y"
        if w[-3] in "iaoe":
            return w
    return w[:-1]


def en_tokens(text):
    """Runs of letters, marks and decimal digits, plural -s removed."""
    text = unicodedata.normalize("NFC", text).lower()
    kept = "".join(c if unicodedata.category(c)[0] in "LM" or unicodedata.category(c) == "Nd" else " " for c in text)
    return [en_stem(w) for w in kept.split()]


# ---- scoring -------------------------------------------------------------------------------------------
class BM25:
    def __init__(self, texts, tokens, k1=1.2, b=0.75):
        self.tokens, self.n = tokens, len(texts)
        tfs = [collections.Counter(tokens(t)) for t in texts]
        dl = np.array([sum(tf.values()) for tf in tfs], dtype=float)
        norm = k1 * (1 - b + b * dl / dl.mean())
        post = collections.defaultdict(list)
        for i, tf in enumerate(tfs):
            for w, f in tf.items():
                post[w].append((i, f))
        self.post = {}
        for w, rows in post.items():
            i, f = np.array([r[0] for r in rows]), np.array([r[1] for r in rows], dtype=float)
            idf = np.log(1 + (self.n - len(i) + 0.5) / (len(i) + 0.5))
            self.post[w] = i, idf * f * (k1 + 1) / (f + norm[i])

    def score(self, text):
        s = np.zeros(self.n)
        for w in sorted(set(self.tokens(text))):
            if w in self.post:
                i, v = self.post[w]
                s[i] += v
        return s


def order(score, idx):
    """idx by score descending, ties by position."""
    idx = np.asarray(idx, dtype=int)
    return idx[np.lexsort((idx, -score[idx]))]


def minmax(x, over):
    lo, hi = x[over].min(), x[over].max()
    return (x - lo) / (hi - lo) if hi > lo else np.zeros_like(x)


def fuse(dense, sparse):
    """-> (fused score of every item, candidate positions)."""
    allowed = np.isfinite(dense)
    pool = np.union1d(order(dense, np.flatnonzero(allowed))[:N_CAND],
                      order(sparse, np.flatnonzero(allowed & (sparse > 0)))[:N_CAND]).astype(int)
    s = W_DENSE * minmax(np.where(allowed, dense, 0.0), pool) + (1 - W_DENSE) * minmax(sparse, pool)
    s = np.where(allowed, s, -np.inf)
    return s, order(s, pool)[:N_CAND]


# ---- benchmark -----------------------------------------------------------------------------------------
def jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def ordinal(day):
    return dt.date(day // 10000, day // 100 % 100, day % 100).toordinal()


def day_int(iso, default):
    return int(iso.replace("-", "")) if iso else default


class Models:
    """BGE-M3 embeddings and bge-reranker-v2-m3 scores, loaded on first use."""
    _dense = _ce = None

    def encode(self, texts):
        if self._dense is None:
            from sentence_transformers import SentenceTransformer
            self._dense = SentenceTransformer(DENSE)
        return self._dense.encode(texts, normalize_embeddings=True, batch_size=32, show_progress_bar=len(texts) > 100)

    def rerank(self, query, passages):
        if self._ce is None:
            import torch
            from sentence_transformers import CrossEncoder
            gpu = torch.cuda.is_available()
            self._ce = CrossEncoder(RERANKER, revision=RERANKER_REV, max_length=512, device="cuda" if gpu else "cpu")
            if gpu:
                self._ce.model.half()
        return self._ce.predict([(query, p["text"]) for p in passages], batch_size=32, show_progress_bar=False)


class Index:
    def __init__(self, name, models, distractors=True):
        d = ROOT / "data" / name
        self.models, self.now, self.korean = models, NOW[name], name == "kcsc"
        units = [u for u in jsonl(d / "corpus.jsonl") if distractors or not u["distractor_doc"]]
        units.sort(key=lambda u: u["_id"])
        self.uids = [u["_id"] for u in units]
        self.pos = {u: i for i, u in enumerate(self.uids)}
        self.vf = np.array([day_int(u["valid_from"], 19000101) for u in units])
        self.vt = np.array([day_int(u["valid_to"], FAR) for u in units])
        self.vf_ord = np.array([ordinal(x) for x in self.vf])
        self.vt_ord = np.array([ordinal(x) for x in self.vt])
        self.lineage = collections.defaultdict(list)
        for i, u in enumerate(units):
            self.lineage[u["lineage_id"]].append(i)
        self.lin = [u["lineage_id"] for u in units]
        self.passages = [p for p in jsonl(d / "passages.jsonl") if p["unit_id"] in self.pos]
        self.unit_of = np.array([self.pos[p["unit_id"]] for p in self.passages])
        self.of_unit = collections.defaultdict(list)
        for p, i in zip(self.passages, self.unit_of):
            self.of_unit[i].append(p)
        tokens = ko_tokens if self.korean else en_tokens
        self.bm25 = BM25([p["text"] for p in self.passages], tokens)
        # change nodes: only of documents that have more than one edition in this index
        nodes = all_nodes = jsonl(d / "change_nodes.jsonl")
        if self.korean:
            older = {u["doc_id"] for u in units if not u["is_current"]}
            nodes = [n for n in nodes if n["doc_id"] in older]
        self.nodes = nodes
        self.node_bm25 = BM25([n["text"] for n in all_nodes], tokens)
        self.node_row = {n["_id"]: i for i, n in enumerate(all_nodes)}
        self.emb = self.node_emb = None

    def to_unit(self, passage_scores, fill):
        s = np.full(len(self.uids), fill, dtype=float)
        np.maximum.at(s, self.unit_of, passage_scores)
        return s

    def first_stage(self, query, vec, rerank=True):
        """Dense + BM25 fusion, then the cross-encoder on the top RERANK_K units."""
        if self.emb is None:
            self.emb = np.asarray(self.models.encode([p["text"] for p in self.passages]))
        s, cand = fuse(self.to_unit(self.emb @ vec, -np.inf), self.to_unit(self.bm25.score(query), 0.0))
        if not rerank or len(cand) < 2:
            return s, cand
        top = cand[:RERANK_K]
        ce = np.array([max(self.models.rerank(query, self.of_unit[i])) for i in top], dtype=float)
        every = np.arange(len(top))
        c = W_CE * minmax(ce, every) + (1 - W_CE) * minmax(s[top], every)
        new = top[np.lexsort((top, -s[top], -c))]
        out = s.copy()
        out[new] = np.sort(s[top])[::-1]
        return out, np.concatenate([new, cand[RERANK_K:]])

    # ---- EditionRAG ----
    def validity(self, e, analysis):
        """1 inside a named period, else exponential decay with the distance to the nearest one."""
        periods = [(a["lo"], a["hi"]) for a in analysis["anchors"]] or [(analysis["t_lo"], analysis["t_hi"])]
        gaps = []
        for lo, hi in periods:
            lo, hi = ordinal(lo), ordinal(hi)
            vf, vt = self.vf_ord[e], self.vt_ord[e]
            gaps.append(np.where(vf >= hi, vf - hi + 1, np.where(vt <= lo, lo - vt + 1, 0)))
        gap = np.min(gaps, axis=0)
        return np.where(gap == 0, 1.0, np.exp(-GAMMA * gap / 365))

    def rank_editions(self, s, cand, analysis, change):
        """Candidates and all their lineage members, scored by relevance and validity."""
        e = np.array(sorted({j for i in cand for j in self.lineage[self.lin[i]]}))
        rel = np.array([max([s[i]] + [BETA * s[j] for j in self.lineage[self.lin[i]] if j != i]) for i in e])
        valid = np.ones(len(e)) if change else self.validity(e, analysis)
        score = (1 - ALPHA) * minmax(rel, np.arange(len(e))) + ALPHA * valid
        return e[np.lexsort((e, -s[e], -score))].tolist()

    def place_pair(self, ranked, t):
        """Put the edition in force and the one it replaced, of the top-ranked lineage, first."""
        group = [i for i in ranked if self.lin[i] == self.lin[ranked[0]]]
        if self.korean:
            new = [i for i in group if self.vt[i] == FAR]
            old = [i for i in group if self.vt[i] != FAR]
        else:
            new = [i for i in group if self.vf[i] <= t < self.vt[i]]
            old = [i for i in group if self.vt[i] <= t]
        head = new[:1] + old[:1]
        return head + [i for i in ranked if i not in head]

    def change_pair(self, query, vec):
        """The two sides of the best change node: new, then old."""
        if self.node_emb is None:
            self.node_emb = np.asarray(self.models.encode([n["text"] for n in self.nodes]))
        rows = [self.node_row[n["_id"]] for n in self.nodes]
        _, cand = fuse((self.node_emb @ vec).astype(float), self.node_bm25.score(query)[rows])
        node = self.nodes[cand[0]]
        return [self.pos[u] for u in node["new"] + node["old"] if u in self.pos]

    def search(self, query, system="editionrag", k=10):
        if system == "bm25":
            s = self.to_unit(self.bm25.score(query), 0.0)
            return [self.uids[i] for i in order(s, np.flatnonzero(s > 0))[:k]]
        vec = np.asarray(self.models.encode([query]))[0]
        s, cand = self.first_stage(query, vec)
        if system == "hybrid_ce":
            return [self.uids[i] for i in cand[:k]]
        a = (analyze_ko if self.korean else analyze_en)(query, self.now)
        ranked = self.rank_editions(s, cand, a, a["change"])
        if a["change"]:
            head = self.change_pair(query, vec)
            ranked = self.place_pair(ranked, a["t"])
            ranked = head + [i for i in ranked if i not in head]
        return [self.uids[i] for i in ranked[:k]]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", required=True, choices=sorted(NOW))
    ap.add_argument("--split", default="test", choices=("test", "dev"))
    ap.add_argument("--system", default="editionrag", choices=("editionrag", "hybrid_ce", "bm25"))
    ap.add_argument("--distractors", default="on", choices=("on", "off"), help="kcsc only")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    queries = [q for q in jsonl(ROOT / "data" / args.set / "queries.jsonl") if q["split"] == args.split]
    if not queries:
        ap.error(f"{args.set} has no {args.split} queries")
    index = Index(args.set, Models(), args.distractors == "on")
    run = {q["_id"]: index.search(q["text"], args.system) for q in queries}
    Path(args.out).write_text(json.dumps(run, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
