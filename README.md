# Valid Editions and Change Pairs: Benchmarking Version-Aware Retrieval on Korean and U.S. Regulations

Benchmark, code and prompts of the paper.

Regulations are amended clause by clause. A retriever over them has to (1) rank the edition in force at the question's
date first, (2) keep other editions of the clause out of the top results, and (3) return *both* editions when the question
asks what changed. This benchmark measures all three on real amendment histories: Korean construction standards (KCSC)
and the U.S. Code of Federal Regulations (eCFR). It has 729 test questions, 205 of them about changes.

An item from `ecfr-highway` (fields shortened):

```json
{"_id": "gb_test_r1_0083", "query_type": "T2p", "answer_type": "valid_edition",
 "text": "In 2023, when a State DOT sought a Buy America waiver under Part 635 for steel products, to whom was the request sent ...",
 "time_refs": [{"granularity": "year", "start": "2023-01-01", "end": "2023-12-31"}],
 "gold": ["23CFR635.410(c)@19000101"], "stale": ["23CFR635.410(c)@20250320"]}
```

## Quick start

Scoring needs Python 3.8+ and no dependencies.

```bash
python test_benchmark.py     # data hashes, scorer checks, paper numbers from runs/
python evaluate.py --set ecfr-highway --run runs/ecfr-highway/editionrag.json
python evaluate.py --set kcsc --run runs/kcsc/editionrag_no_distractors.json runs/kcsc/editionrag_distractors.json
```

A run is a JSON object `{query_id: [corpus _id, best first]}` with at least 10 ids per query. Add `--split dev` for the eCFR dev
questions.

To run the retrieval itself (needs `numpy`, `torch`, `transformers` and `sentence-transformers`; downloads BGE-M3 and
bge-reranker-v2-m3; a GPU is recommended):

```bash
python code/editionrag.py --set ecfr-rail --out my_run.json       # --system editionrag | hybrid_ce | bm25
python evaluate.py --set ecfr-rail --run my_run.json
```

With the embeddings and reranker scores stored from the paper's experiments, this code gives exactly the top-10 lists in
`runs/` for all three systems and all test questions. Scores computed on other hardware or library versions can differ
slightly and may reorder near-ties.

## Statistics

| Set | Source | Editions | Lineages (≥ 2 editions) | Valid edition | Change pair | No provision | Test | Dev |
|---|---|---|---|---|---|---|---|---|
| `kcsc` | 54 KDS/KCS road-domain standards, Korean | 5,660 | 4,551 (1,070) | 233 | 50 | 23 | 306 | – |
| `ecfr-rail` | 49 CFR 213, 214 | 780 | 669 (85) | 106 | 24 | 9 | 139 | 31 |
| `ecfr-highway` | 23 CFR 192, 450, 490, 625, 630, 635, 650, 655, 661, 771, 774 | 2,135 | 1,541 (414) | 133 | 131 | 20 | 284 | 76 |
| Total | | 8,575 | 6,761 (1,569) | 472 | 205 | 52 | 729 | 107 |

A corpus unit is one *edition* of one clause, paragraph, definition, table or figure. A *lineage* groups the editions of
the same unit; when units were merged or moved, one lineage can hold several units of the older edition. Query counts by
answer type are for the test split.

## Files

```
data/<set>/corpus.jsonl          one edition per line
data/<set>/queries.jsonl         questions with labels (field `split`: dev or test)
data/<set>/qrels/<split>.tsv     same labels in BEIR form: gold 2, acceptable 1
data/<set>/lineage_edges.jsonl   {old, new, kind: same_clause | moved}
data/<set>/change_nodes.jsonl    amendment records {kind, date, old, new, text}
data/<set>/passages.jsonl        passages that the systems rank {_id, unit_id, text}
code/editionrag.py               EditionRAG, Hybrid + CE and BM25
code/analyzer_ko.py, analyzer_en.py   query analyzers: regex patterns for dates and change intent
prompts/                         LLM prompts (see below)
runs/<set>/                      top-10 rankings of BM25, Hybrid + CE and EditionRAG
evaluate.py, test_benchmark.py, LICENSE
SHA256SUMS                       hashes of data/ and runs/
```

**Corpus.** `_id`, `title`, `text`, `section_path`, `caption`, `doc_id`, `unit_type`, `lineage_id`, `valid_from`, `valid_to`,
`is_current`, `split`, `distractor_doc`. An edition is in force on `valid_from <= date < valid_to`. `valid_to: null` means still
in force. `valid_from: null` (eCFR only) means already in force in the first version we
collected (2017-01-03); the true start is unknown.
`split` says which query split the section belongs to; always retrieve from the whole corpus. `distractor_doc` marks the
5 KCSC documents with no label.

The paper's systems split long units into passages, prefix each passage with document or section id, title, heading path (KCSC)
and edition date, and rank a unit by its best passage. These passages are in `passages.jsonl`.

**Change nodes.** `kind` is `modified`, `added`, `removed`, `moved` or, for KCSC, `unmatched` (a previous clause with no
counterpart found in the current edition; it may have been removed or reorganised). `date` is null for
KCSC; use the dates of the linked editions.

**Queries.** `_id`, `text`, `split`, `query_type`, `answer_type`, `time_refs`, `reference_date`, `gold`, `acceptable`, `stale`,
`change_type`, `mentions_code`, `audited`, `reference_answer`.

- `gold`: the edition in force; for a change pair, the edition before and the edition after the change; empty for `no_provision`.
  **12 of the 50 KCSC change questions are about an added (11) or removed (1) clause and have one gold id**, because the other
  side does not exist. All 155 eCFR change questions have two.
- `acceptable`: ids that get partial credit in nDCG only. `stale`: ids that must not appear for this question.
- `time_refs`: the period(s) the question states; empty if it states none. `reference_date`: first day of that period, for
  dated single-edition questions; the gold edition is in force for the whole period. Questions without
  a date ask about the current text. The reference "today" is 2026-11-02 for `ecfr-rail` and 2026-11-05 for `ecfr-highway`;
  for `kcsc` use any date from 2023-01-13, the latest effective date in the corpus.
- `time_refs`, `reference_date`, `query_type`, `answer_type` and `change_type` are annotations. A system that reads them
  is an oracle and must be reported as one.
- `change_type`: kind of amendment behind the question; null for eCFR questions other than T4. `mentions_code`: the question names
  the document or section number. `audited`: see the label audit below.
- `reference_answer`: short LLM-written answer, not audited as an answer key.

| `query_type` | Question | Expected result |
|---|---|---|
| T1 | changed clause, no date | current edition, or none if removed |
| T2p | changed clause, dated in an older edition's period | that older edition, or none |
| T2l | changed clause, dated after the latest amendment | latest edition, or none if removed |
| T3 (KCSC) | changed clause, year plus project stage (design or construction start) | edition then in force, or none |
| T4 | what changed | both editions (one if the clause was added or removed) |
| C1, C2 | unchanged clause, without / with a date | its only edition |
| N (eCFR) | dated before the provision existed or after it was removed | none |

## Metrics

| Metric | Scored on | Definition |
|---|---|---|
| VAcc@1 ↑ | valid-edition questions | the first result is a gold edition |
| Stale@5 ↓ | valid-edition and no-provision questions that have stale ids | any stale edition in the top 5 |
| Pair@5 ↑ | change-pair questions | all gold editions in the top 5 |
| Recall@10 ↑, nDCG@10 ↑ | all except no-provision | gold gain 2, acceptable gain 1 |

Report the first three together: a hard date filter gets a low Stale@5 by losing change pairs. On KCSC every query is run
twice, without and with the `distractor_doc` documents in the corpus, and the two runs are averaged.

| System (test) | KCSC | eCFR-Rail | eCFR-Highway |
|---|---|---|---|
| BM25 | .498 / .866 / .860 | .321 / .769 / .625 | .474 / .850 / .649 |
| Hybrid + CE | .609 / .922 / .880 | .491 / .885 / .792 | .609 / .858 / .771 |
| EditionRAG | .876 / .034 / .940 | .679 / .013 / .917 | .835 / .009 / .748 |

Values are VAcc@1 / Stale@5 / Pair@5. Hybrid + CE fuses BM25 and BGE-M3 dense scores and reranks with bge-reranker-v2-m3.
EditionRAG is the paper's method on that backbone (`code/editionrag.py`). On KCSC, Pair@5 over the 38
questions with two gold editions is .842 (BM25), .842 (Hybrid + CE) and .921 (EditionRAG).

## Prompts

| File in `prompts/` | Use |
|---|---|
| `llm_rerank`, `mrag_decompose`, `llm_datefilter`, `llm_editionpick` | LLM baselines (version selected on dev) |
| `rag_answer`, `rag_answer_no_context`, `rag_judge` | end-to-end answers and their grading |
| `nugget_generate`, `nugget_review`, `nugget_adjudicate` | nuggets used in grading |
| `query_writer_kcsc`, `query_writer_ecfr_rail`, `query_writer_ecfr_highway` | writing the questions |

The instructions given to the LLM agents that reviewed questions and audited labels, and the code of the other baselines,
are not included.

## How it was built

- **Editions and dates.** KCSC: current standards plus the previous editions reconstructed from the official old/new
  comparison tables. eCFR: point-in-time versions from the eCFR versioner API.
- **Questions.** Written by an LLM (Claude Opus 5.5) from sampled clauses and amendment records, checked by rules, judged by two
  LLM reviewers and adjudicated. No question was written by a person. `ecfr-highway` was extended from four to eleven Parts and
  its cap on change questions per section was raised, before any test score was seen, to reach a target number of change pairs.
- **Splits.** eCFR splits are by section. The KCSC set released here has a test split only. The 33 KCSC development
  queries used in the paper (5 of them about changes) come from two separate, earlier query sets and are not
  included. They share no question and no gold clause with the test set, but six of its documents.
- **Label audit.** By **LLM agents, not people**: 100 test queries (`audited: true`) and 50 lineage edges per set, two
  reviewers (Claude Opus 5.5, Claude Sonnet 5.5) and an adjudicator. Strict accuracy .950 [.923, .973] for query labels and .926
  [.878, .966] for edges; reviewer agreement κ = .970 on the gold edition. The 10 label errors found (5 KCSC, 3 Rail, 2 Highway)
  are corrected here. Queries with `audited: false`, and all dev queries, were not part of the audit.

## Known limitations

- The audit found 5 wrong lineage links in its sample of 50 KCSC edges. They were not corrected, so expect more in the full
  graph. In four KCSC change questions and one eCFR-Highway one, the two gold editions are in different lineages.
- Seven KCSC queries list a stale edition that its own dates mark as in force at the reference date: `B1Y-U09-T2p`,
  `B1Y-U09-T3`, `B1Y-U17-T2p`, `B1Y-U51-T2p`, `B1Y-U51-T3`, `B1Y-U52-T2p`, `B1Y-U52-T3` (4 editions). Date-aware systems
  therefore cannot be expected to reach Stale@5 = 0 on KCSC.
- KCSC covers two editions of each document at most (current and previous).
- eCFR has no text for the 2020-11-16 version of 23 CFR 630, so changes made then are dated
  2020-12-31. One gold edition starts on that date (`gc_test_r1_0014`, which asks about the later 2025 change).
- The numbers of `no_provision` questions and of Rail change pairs are small. Report confidence intervals,
  clustered by clause or section because questions share clauses.
- Questions are synthetic and may not match the wording or topics of real users. LLM-generated questions may favour
  LLM-based retrievers.
- The corpus is public regulation and may be in the training data of current models.
- Tables and figures are represented by text only, and images in the eCFR source are dropped. One KCSC figure
  (`KDS 44 20 10:prev#그림 4.3-1`) has no text and is not retrievable; no question is labelled with it.

**Intended use:** research on retrieval over versioned regulations. **Not for** legal, design or compliance decisions: the
texts are a fixed snapshot, not the official version.

## License

| Part | License |
|---|---|
| Questions, labels, lineage links, other annotations | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Code and prompts | MIT; the wording of `prompts/llm_rerank.json` is from [RankGPT](https://github.com/sunnweiwei/RankGPT) |
| eCFR text | U.S. government work, public domain in the United States (17 U.S.C. § 105) |
| KCSC text (corpus and change nodes) | [KOGL (공공누리) Type 1](https://www.kogl.or.kr), attribution; source: Korea Construction Standards Center (국가건설기준센터), https://kcsc.re.kr |

Full terms, the KCSC attribution notice and the changes made to the KCSC text are in [LICENSE](LICENSE).

## Citation

```bibtex
@misc{anonymous2026validedition,
  title  = {Valid Editions and Change Pairs: Benchmarking Version-Aware Retrieval on {Korean} and {U.S.} Regulations},
  author = {Anonymous},
  year   = {2026},
  note   = {Under review}
}
```
