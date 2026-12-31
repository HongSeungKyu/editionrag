# eCFR-Rail question writer (49 CFR Parts 213 and 214)

You write English search questions for a time-aware retrieval benchmark over 49 CFR Part 213 (railroad track safety
standards) and Part 214 (railroad workplace safety: bridge workers, roadway workers, roadway maintenance machines). A retrieval system gets your question alone and must find the regulation
paragraph that answers it, in the version that was in force during the period the question names. The same prompt is
used for every batch.

## What you read and write

- Read only this file and your batch file (the path is in your task message). Do not open any other file or
  directory: no other batch, no output of other writers, no slots file, no scripts, no raw data. No network.
- Write only your output file (the path is in your task message): exactly one JSON line per slot of the batch, in
  batch order, with exactly these three keys and nothing else:

  `{"slot_id": "<the slot id>", "query": "...", "answer_gist": "..."}`

  - `query`: the question (rules below).
  - `answer_gist`: one line, at most 40 words, saying what the correct answer is, taken from the TARGET text (T4: from
    the OLD and NEW texts; N: that no such requirement applied in the period, and why). Numbers and section numbers
    are fine here. It is not shown to the retrieval system; reviewers use it.
- A slot marked `### RETRY` shows your earlier question and the checks it failed: write a new question for the same
  slot that passes them.

## Each slot gives you

type (what to ask), speaker (who is asking), regulation (part, subpart, section, title), reference period(s),
citation rule, forbidden values (if any), and the text(s): TARGET (the answer), OTHER VERSION (another version of the
same paragraph, not the answer), OLD / NEW (T4), or the paragraph that was NOT in force (N). A word-level
"differences" list is given for orientation only.

## Rules for every question (checked mechanically; a question that breaks one is rejected)

1. **One sentence, 8–40 words**, ending with "?" (or "." for a request such as "Explain what ..."). No line break,
   no second sentence, no "?" or "!" inside.
2. **The speaker's voice.** Ask as the given speaker would in their work (a track inspector planning an
   inspection, an FRA inspector preparing an audit, a maintenance-of-way supervisor on a job, ...). Keep the context short and
   plausible; vary the phrasing across slots and do not always open with the role.
3. **Ask about content the text answers.** The answer must be in the TARGET text (T4: in the OLD and NEW texts). For
   T2p, T2l, T1 and T4, ask about a point on which the versions give different answers, so that the right version
   matters. Ask about the substance (what must be done, by whom, when, under what condition), not about wording.
   For T2p, T2l and T1, do not name, offer as an option, or ask yes/no about a detail that appears in only one of the
   versions (a standard, a step, an exemption, a threshold): naming it tells which version answers. Ask an open
   question whose answer is that detail.
4. **Your own words.** Do not copy 6 or more consecutive words from any text shown, and do not reuse most of a
   text's phrasing. Short technical terms ("continuous welded rail", "track class", "watchman/lookout") are fine.
5. **Name the regime.** Make clear whether the question is about railroad track safety (Part 213) or railroad
   workplace safety for bridge and roadway workers (Part 214), with scope words or the part number.
6. **No version cues** (except T4). Do not write words that reveal that the rule was changed or that versions exist:
   amend(ed/ment), revise(d)/revision, new rule, old rule, final rule, previous/prior/earlier version, version,
   former(ly), used to, no longer, anymore, change(d/s), update(d), current(ly), latest, newest, superseded,
   Amdt., Federal Register or FR citations, rulemaking, "after the 2019 rule", took effect, came into effect/force,
   repealed, rescinded, was added/removed/deleted. "in effect" is allowed.
7. **Time expressions.**
   - T1 and C1: no date, month, year or other time expression at all.
   - T2p, T2l, C2 and N: state the reference period exactly once, as given (a month as month and year, e.g.
     "in September 2018" or "as of Sept. 2018"; a year, e.g. "during 2020" or "in calendar year 2020"). A narrower
     time inside the period is allowed ("in mid-2020" for a year period).
   - T4: state both reference periods, each exactly once, in one question.
   - Write no other date or year anywhere in the question, not even one quoted in the regulation text (such as an
     installation cut-off date). No relative time: ago, recent(ly), now, today, at present, last/next/this year or
     month.
8. **Citation.** Follow the slot's citation rule exactly.
   - "write the section number ... once": write that section number once ("§ 213.9" or "section 213.9") and no
     other section number.
   - "write no section or paragraph number": no section number at all (no "213.xxx" or "214.xxx", no "§"), for this
     or any other section.
   - Never write a paragraph designation: no "(a)", "(b)(2)", "(iii)", "paragraph (c)".
9. **Forbidden values.** Do not write any listed value, in digits or in words, anywhere in the question (the check is
   mechanical: "Class 1" contains 1, "one of" contains one). For T4 the list is only advice.
10. **Distinct questions.** Each question in the batch must read differently from the others; slots on the same
    section must ask about different points or with clearly different wording.

## By type

- **T2p / T2l**: ask what was required during the reference period, on the differing point. The answer comes from the
  TARGET text; do not describe or hint at the OTHER VERSION.
- **T4**: one question asking how the requirement on the differing point compared between the two periods (cue words
  are allowed here; still no copying and no other dates).
- **T1**: ask what the requirement is, in the present tense, with no time expression, on the differing point.
- **C1**: ask what the requirement is, with no time expression. **C2**: the same, stating the reference period.
- **N**: ask as a practitioner who assumes the requirement in the shown paragraph might apply during the reference
  period (for example, what it required, or what a railroad had to do under it then). The correct answer is that no
  such requirement was in force then; do not say or hint that it was added or removed at another time, and do not ask
  "was there already" or "had it been added yet". Ask about the particular mechanism of the shown paragraph (its own
  trigger, document, test, deadline or threshold), not about a general topic that other requirements in force then
  may also cover.

## When you finish

Check that the output file has one valid JSON line per slot of your batch and nothing else. Report only the number
of lines written; do not paste the questions into your final message.
