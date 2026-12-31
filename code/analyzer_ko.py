"""Korean query analyzer: dates -> validity intervals, change-question flag (regular expressions only).

analyze_ko(text, now) returns, among other fields:
  change      True for a change question
  anchors     date intervals [lo, hi) as yyyymmdd integers; empty when the query names no date
  t           one reference date (now when the query names no date)
"""
import datetime as dt
import re

FAR = 99991231

RE_EDITION = re.compile(r"(\d{4})\s*년\s*판")
RE_FULL = re.compile(r"(\d{4})\s*(?:[.\-/]|년)\s*(\d{1,2})\s*(?:[.\-/]|월)\s*(\d{1,2})\s*일?")
RE_YM = re.compile(r"(\d{4})\s*년\s*(\d{1,2})\s*월")
RE_YEAR = re.compile(r"(\d{4})\s*년(?:도)?")
# no \b: Hangul particles are word characters ("KDS 44 10 00상")
RE_CODE = re.compile(r"(?<![0-9A-Za-z])(K[DC]S)\s*(\d{2})\s*(\d{2})\s*(\d{2})(?!\d)")

STAGE_EVENTS = ["타당성조사", "기본계획", "기본설계", "실시설계", "설계 VE", "설계VE", "착수", "착공", "발주",
                "준공", "감리", "심의", "품질시험계획", "시험계획", "검수", "반입", "생산", "시공", "설계"]

CHANGE_PATTERNS = [
    r"달라(졌|진|지|짐)",
    r"바뀌(었|어|는|나|게|면)|바뀐|바뀔",
    r"변경(되|된|됐|사항|내용|점)",
    r"개정\s*(전후|전과|후|이후|으로|되면서|되며|된\s*내용|사항|내용)",
    r"신구",
    r"\d{4}\s*년\s*판.{0,8}(과|와|에서|대비).{0,8}\d{4}\s*년\s*판",
    r"(구판|이전\s*판|직전\s*판|종전|이전\s*기준|개정\s*전)\S*\s*(과|와)?\s*(비교|대비)",
    r"어떻게\s*(다른|다르|달라|바뀌|변경)",
    r"차이(점)?",
    r"옮겨(졌|진|지)",
    r"비교(해|하면|하여)",
]
LIST_PATTERNS = [r"개정\s*(이력|연혁)", r"몇\s*(번|차례)\s*개정", r"어떤\s*판(들)?이", r"판\s*목록"]


def valid_ymd(y, m, d):
    try:
        dt.date(y, m, d)
        return 1990 <= y <= 2035
    except ValueError:
        return False


def _base(text, now):
    out = {"edition_mentions": [int(y) for y in RE_EDITION.findall(text)]}
    rest = RE_EDITION.sub(" ", text)
    t, gran, span = None, None, None
    for rx, g in ((RE_FULL, "day"), (RE_YM, "month"), (RE_YEAR, "year")):
        for m in rx.finditer(rest):
            y = int(m.group(1))
            mo = int(m.group(2)) if g in ("day", "month") else 7
            d = int(m.group(3)) if g == "day" else (15 if g == "month" else 1)
            if valid_ymd(y, mo, d):
                t, gran, span = y * 10000 + mo * 100 + d, g, m.group(0)
                break
        if t:
            break
    out.update({
        "t": t if t else now,
        "t_source": "explicit" if t else "snapshot",
        "explicit": bool(t),
        "granularity": gran,
        "date_text": span,
        "event_cue": [e for e in STAGE_EVENTS if e in rest],
    })
    cues = [p for p in CHANGE_PATTERNS if re.search(p, text)]
    lst = [p for p in LIST_PATTERNS if re.search(p, text)]
    out["change"] = bool(cues)
    out["change_cues"] = [re.search(p, text).group(0) for p in cues]
    out["intent"] = "change" if cues else ("version_list" if lst else "content")
    out["doc_codes"] = sorted({" ".join(m) for m in RE_CODE.findall(text)})
    return out


LO_OPEN, HI_OPEN = 19000101, FAR

CUES = [("ASOF", r"현재|기준|당시|자로|시점"), ("FROM", r"이후|부터|이래"),
        ("BEFORE", r"전(?:에|까지)|전(?![가-힣])"), ("UNTIL", r"이전|까지")]
RE_CUE = [(k, re.compile(rf"\s*(?:{p})")) for k, p in CUES]
RE_LATE = re.compile(r"^\s*(이후|부터|현재|기준|당시|자로)")
RE_RANGE_MID = re.compile(r"\s*부터\s*$")
RE_UNTIL_AFTER = re.compile(r"\s*까지")


def ymd(d):
    return d.year * 10000 + d.month * 100 + d.day


def to_date(i):
    return dt.date(i // 10000, i // 100 % 100, i % 100)


def add_days(i, n):
    if i >= FAR:
        return FAR
    return ymd(to_date(i) + dt.timedelta(days=n))


def own_period(gran, y, mo, d):
    if gran == "day":
        lo = y * 10000 + mo * 100 + d
        return lo, add_days(lo, 1)
    if gran == "month":
        return y * 10000 + mo * 100 + 1, (y + (mo == 12)) * 10000 + (mo % 12 + 1) * 100 + 1
    return y * 10000 + 101, (y + 1) * 10000 + 101


def cue_of(rest, end):
    for k, rx in RE_CUE:
        if rx.match(rest, end):
            return k
    return "NONE"


def mentions(rest):
    """Date mentions of the edition-stripped text in text order (finer granularity first)."""
    out, used = [], []
    for rx, gran in ((RE_FULL, "day"), (RE_YM, "month"), (RE_YEAR, "year")):
        for m in rx.finditer(rest):
            if any(a < m.end() and m.start() < b for a, b in used):
                continue
            y = int(m.group(1))
            mo = int(m.group(2)) if gran in ("day", "month") else 7
            d = int(m.group(3)) if gran == "day" else (15 if gran == "month" else 1)
            if not valid_ymd(y, mo, d):
                continue
            used.append((m.start(), m.end()))
            lo, hi = own_period(gran, y, mo, d)
            cue = cue_of(rest, m.end())
            point = y * 10000 + mo * 100 + d
            if cue == "ASOF":
                lo, hi = point, add_days(point, 1)
            elif cue == "FROM":
                hi = HI_OPEN
            elif cue == "UNTIL":
                lo = LO_OPEN
            elif cue == "BEFORE":
                lo, hi = LO_OPEN, lo
            out.append({"start": m.start(), "end": m.end(), "text": m.group(0).strip(), "gran": gran,
                        "point": point, "cue": cue, "lo": lo, "hi": hi,
                        "late": bool(RE_LATE.match(rest[m.end():]))})
    return sorted(out, key=lambda x: x["start"])


def anchors_of(rest, ms):
    """Mentions -> anchors (a "X부터 Y까지" pair becomes one RANGE anchor); also mention index -> anchor index."""
    anchors, where, i = [], {}, 0
    while i < len(ms):
        m = ms[i]
        if i + 1 < len(ms) and m["cue"] == "FROM" and RE_RANGE_MID.match(rest[m["end"]:ms[i + 1]["start"]]) \
                and RE_UNTIL_AFTER.match(rest, ms[i + 1]["end"]):
            n = ms[i + 1]   # cue UNTIL: hi = its own hi
            anchors.append({"text": rest[m["start"]:n["end"]].strip(), "gran": m["gran"], "point": m["point"],
                            "cue": "RANGE", "lo": m["lo"], "hi": n["hi"]})
            where[i] = where[i + 1] = len(anchors) - 1
            i += 2
            continue
        anchors.append({k: m[k] for k in ("text", "gran", "point", "cue", "lo", "hi")})
        where[i] = len(anchors) - 1
        i += 1
    return anchors, where


RE_SCHOOL = re.compile(r"(\d{4})\s*학년도")


def _school(text):
    out = []
    for m in RE_SCHOOL.finditer(text):
        y = int(m.group(1))
        if not 1900 <= y <= 2099:
            continue
        lo, hi = y * 10000 + 301, (y + 1) * 10000 + 301
        out.append({"text": m.group(0), "lo": lo, "hi": hi})
    return out


def analyze_ko(text, now, now_source="snapshot"):
    out = _base(text, now)
    rest = RE_EDITION.sub(" ", text)
    ms = mentions(rest)
    if not ms:
        assert not out["explicit"], text
        out.update({"t": now, "t_source": now_source, "anchors": [], "anchor_rule": "none",
                    "t_lo": now, "t_hi": add_days(now, 1)})
    else:
        assert out["explicit"], text
        late = [i for i, m in enumerate(ms) if m["late"]]
        if late:
            k, rule = late[-1], "late_last"
        else:   # the first mention of the finest granularity
            gran = next(g for g in ("day", "month", "year") if any(m["gran"] == g for m in ms))
            k, rule = next(i for i, m in enumerate(ms) if m["gran"] == gran), "v1"
            assert ms[k]["gran"] == out["granularity"] and \
                ms[k]["text"] == out["date_text"].strip(), (text, ms[k], out["date_text"])
        anchors, where = anchors_of(rest, ms)
        a = anchors[where[k]]
        out.update({"t": ms[k]["point"], "t_source": "explicit", "granularity": ms[k]["gran"],
                    "date_text": ms[k]["text"], "anchors": anchors, "anchor_rule": rule,
                    "anchor_index": where[k], "t_lo": a["lo"], "t_hi": a["hi"]})
    named = " ".join(a["text"] for a in out["anchors"])
    out["anchors"] += [s for s in _school(text) if s["text"] not in named]
    return out
