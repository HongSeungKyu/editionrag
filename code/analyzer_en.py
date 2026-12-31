"""English query analyzer: dates -> validity intervals, change-question flag (regular expressions only).

analyze_en(text, now) returns the same fields as analyzer_ko.analyze_ko.
"""
import datetime as dt
import re

from analyzer_ko import HI_OPEN, LO_OPEN, add_days, own_period

MONTHS = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                          "september", "october", "november", "december"])}
MONTHS.update({m[:3]: i for m, i in list(MONTHS.items())})
MONTHS["sept"] = 9

_MO_EN = "|".join(sorted(MONTHS, key=len, reverse=True))

EN = {
    "edition": re.compile(r"\b(\d{4})\s+(?:edition|version)\b", re.I),
    "full": [(re.compile(rf"\b({_MO_EN})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b", re.I), "mdy_word"),
             (re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MO_EN})\.?,?\s+(\d{{4}})\b", re.I),
              "dmy_word"),
             (re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b"), "ymd"),
             (re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b"), "mdy")],
    "month": re.compile(rf"\b({_MO_EN})\.?,?\s+(\d{{4}})\b", re.I),
    "year": re.compile(r"\b(?:in|year|since|as of|for|during|until|before|after|fiscal year|FY)\s*(\d{4})\b",
                       re.I),
}

CHANGE_EN = [
    r"\bwhat\s+(has\s+|have\s+)?changed\b",
    r"\b(has|have|was|were|had)\s+(been\s+)?(changed|amended|modified|revised|replaced)\b",
    r"\b(has|have|was|were|had)\s+the\s+\w+(\s+\w+)?\s+(been\s+)?(changed|amended|modified|revised)\b",
    r"\bchanges?\s+(made|introduced|to|in|between)\b",
    r"\bdiffer(ence|ences|s|ed)?\b",
    r"\bbefore\s+and\s+after\b",
    r"\bcompar(e|ed|ing|ison)\b",
    r"\b(old|new|previous|prior|earlier)\s+(version|edition|rule|policy|wording)\b",
    r"\bhow\s+(has|have|did)\s+.{0,40}(change|evolve)",
    r"\b(amendments?|modifications?|revisions?)\b(?!\s+history)",
    r"\b(latest|last|recent|most\s+recent)\s+changes?\b",
    r"\b(previously|formerly)\b",
]
LIST_EN = [r"\b(revision|version|amendment)\s+history\b", r"\bhow\s+many\s+(times|versions|revisions)\b",
           r"\bwhich\s+versions\b"]


def valid_ymd(y, m, d):
    import datetime as dt
    try:
        dt.date(y, m, d)
        return 1900 <= y <= 2099
    except ValueError:
        return False


def _dates(rules, text, months):
    for rx, form in rules["full"]:
        for m in rx.finditer(text):
            g = m.groups()
            if form == "dmy_word":
                d, mo, y = (1 if g[0].lower() == "1er" else int(g[0])), months[g[1].lower()], int(g[2])
            elif form == "mdy_word":
                mo, d, y = months[g[0].lower()], int(g[1]), int(g[2])
            elif form == "dmy":
                d, mo, y = int(g[0]), int(g[1]), int(g[2])
            elif form == "mdy":
                mo, d, y = int(g[0]), int(g[1]), int(g[2])
            else:
                y, mo, d = int(g[0]), int(g[1]), int(g[2])
            if valid_ymd(y, mo, d):
                return y * 10000 + mo * 100 + d, "day", m.group(0)
    for m in rules["month"].finditer(text):
        mo, y = months[m.group(1).lower()], int(m.group(2))
        if valid_ymd(y, mo, 15):
            return y * 10000 + mo * 100 + 15, "month", m.group(0)
    for m in rules["year"].finditer(text):
        y = int(m.group(1))
        if valid_ymd(y, 7, 1):
            return y * 10000 + 701, "year", m.group(0)
    return None, None, None


def _analyze(text, rules, months, change, lst, fallback_t, fallback_src):
    out = {"edition_mentions": [int(y) for y in rules["edition"].findall(text)]}
    rest = rules["edition"].sub(" ", text)
    t, gran, span = _dates(rules, rest, months)
    out.update({"t": t if t else fallback_t, "t_source": "explicit" if t else fallback_src, "explicit": bool(t),
                "granularity": gran, "date_text": span, "event_cue": []})
    cues = [m.group(0) for p in change for m in [re.search(p, text, re.I)] if m]
    ls = [p for p in lst if re.search(p, text, re.I)]
    out["change"] = bool(cues)
    out["change_cues"] = cues
    out["intent"] = "change" if cues else ("version_list" if ls else "content")
    return out


def _base(text, now):
    out = _analyze(text, EN, MONTHS, CHANGE_EN, LIST_EN, now, "benchmark_date")
    out["doc_codes"] = []
    return out


Y = r"(19\d\d|20\d\d)"
NB_L, NB_R = r"(?<![\d/\-–.])", r"(?!\d|[-–/]\d)"
_MO = "|".join(sorted(MONTHS, key=len, reverse=True))

PART = {"early": (101, 501, 301), "mid": (501, 901, 701), "late": (901, None, 1101),
        "first half of": (101, 701, 401), "second half of": (701, None, 1001), "latter half of": (701, None, 1001),
        "start of": (101, 401, 201), "beginning of": (101, 401, 201), "end of": (1001, None, 1201)}
RE_PART = re.compile(rf"\b(?:the\s+)?(early|mid|late|first half of|second half of|latter half of|start of|"
                     rf"beginning of|end of)[-\s]+(?:of\s+)?{NB_L}{Y}{NB_R}", re.I)
RE_FISCAL = re.compile(rf"\b(?:FY|fiscal\s+year|financial\s+year|budget\s+year)\s*{Y}\s*[-–/]\s*(\d{{4}}|\d{{2}})\b"
                       rf"|\b{Y}\s*[-–/]\s*(\d{{4}}|\d{{2}})\s+(?:fiscal|financial|budget)\b", re.I)
REG_NOUN = (r"(?i:rules?|regulations?|regulatory|directives?|guidelines?|circulars?|notifications?|orders?|SROs?|"
            r"amendments?|updates?|updated|revisions?|reforms?|frameworks?|standards?|procedures?|mandates?|"
            r"provisions?|requirements?|polic(?:y|ies)|budgets?|schedules?|instruments?|legislation|laws?|"
            r"compliance|legal|tax|customs|audit|enforcement|definitions?|introduction|consolidation|regime)\b")
# a year (list) followed by 0-4 capitalised words or 0-2 lower-case words, then a regulatory noun
RE_NOUN_AFTER = re.compile(rf"^\s+(?:(?:[A-Z][\w'’()\-]*|\([^)]{{0,30}}\))\s+){{0,4}}{REG_NOUN}"
                           rf"|^\s+(?:[a-z][\w\-]*\s+){{0,2}}?{REG_NOUN}")
RE_SPAN = re.compile(rf"{NB_L}{Y}\s*[-–/]\s*(\d{{4}}|\d{{2}}){NB_R}")
RE_STATUTE_L = re.compile(r"\b(?:Act|Ordinance|Code|Constitution)\s*,?\s*(?:of\s+)?$")
RE_RULES_L = re.compile(r"\b(?:Rules|Regulations|Order|Directive|Guidelines|Notification|Circular|Policy|"
                        r"Procedures?|Standards?)\s*,?\s*(?:of\s+)?$")
YEAR_CUE_V2 = r"in|year|since|as of|for|during|until|before|after|fiscal year|FY"
YEAR_CUE_ADD = r"following|till|up to|prior to|as it stands in|as at"
YEAR_CUE_WIDE = r"by|from|between|through|throughout"
WIDE_CUES = False
VERSION_POINT = "end"   # a year naming an instrument (the 2023 directive, Baggage Rules 2010): "end" 12-31 / "mid" 07-01


def year_cue_re():
    cues = "|".join([YEAR_CUE_V2, YEAR_CUE_ADD] + ([YEAR_CUE_WIDE] if WIDE_CUES else []))
    return re.compile(rf"\b(?:{cues})\s*$", re.I)
RE_RANGE_TAIL = re.compile(r"\b(?:from|between)\s+(?:the\s+)?(?:19|20)\d\d\s+(?:to|and|until|till|through)\s+"
                           r"(?:the\s+)?(?:in\s+)?$", re.I)
RE_NAME_TAIL = re.compile(r"(?:[A-Z][\w'’()\-]*\s+){0,5}(?:Rules|Regulations|Order|Directive|Guidelines|Notification|"
                          r"Circular|Policy|Procedures?|Standards?)\s*,?\s*(?:of\s+)?$")
RE_RANGE_OPEN_L = re.compile(r"\b(?:from|between)\s+(?:the\s+)?$", re.I)
RE_RANGE_NEXT = re.compile(r"^\s*,?\s*(?:to|and|until|till|through)\s+(?:the\s+)?(?:(?:early|mid|late)[-\s]+)?"
                           r"(?:[A-Z][a-z]+\s+)?(?:19|20)\d\d\b", re.I)
RANGE_PAIRS = True      # from / between Y1 to / and Y2: both years are mentions (a dated range), not just Y2
RE_GROUP = re.compile(rf"{NB_L}{Y}{NB_R}(?:(?:\s*,\s*(?:and\s+)?|\s+(?:and|or)\s+)(?:again\s+)?(?:in\s+)?"
                      rf"{NB_L}(?:19|20)\d\d{NB_R})*")
ADJ = r"(?:(?:new|newly|updated|latest|revised|amended|current|initial|original|subsequent|previous|earlier|later|" \
      r"prior|first|old|consolidated)\s+)*"
CUES = [("ASOF", r"as of|as at|as it stands (?:in|on|at)|as things stand (?:in|on)|at the time of|effective as of"),
        ("FROM", r"since|from|after|following|starting(?: from| in| on)?|beginning(?: in| on| from)?|"
                 r"effective(?: from| on)?|commencing(?: in| on| from)?"),
        ("BEFORE", r"before|prior to|earlier than|preceding"),
        ("UNTIL", r"until|till|up to|through|by|no later than")]
RE_CUE_L = [(k, re.compile(rf"\b(?:{p})\s+(?:the\s+)?(?:(?:early|mid|late)\s+)?{ADJ}$", re.I)) for k, p in CUES]
RE_RANGE_MID = re.compile(r"^\s*,?\s*(?:to|until|till|through|and)\s+(?:the\s+)?(?:in\s+)?$", re.I)
RE_RANGE_HEAD = re.compile(r"\b(?:from|between)\s+(?:the\s+)?$", re.I)

NUMW = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
        "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
        "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20}
NUM = rf"(\d{{1,2}}|{'|'.join(sorted(NUMW, key=len, reverse=True))})"
HEDGE = (r"(?:(?:nearly|almost|about|around|approximately|roughly|some|over|more than|less than|just over|"
         r"just under|exactly|precisely|only|barely|merely)\s+)?")
UNIT = r"(year|month|week|day|decade)s?"
RE_OFFSET = re.compile(rf"\b{HEDGE}{NUM}[-\s]+{UNIT}(?:\s+and\s+(?:a\s+half|{NUM}\s+{UNIT}))?\s+"
                       rf"(later|after|afterwards?|thereafter|subsequently|on|earlier|before|prior|previously|ago)\b",
                       re.I)
RE_FOLLOW = re.compile(r"\b(?:in\s+)?the\s+(?:(following|next|subsequent|succeeding|previous|preceding|prior)\s+"
                       r"(year|month)|(year|month)\s+(following|after|before|prior to))\b", re.I)
RE_DECADE = re.compile(rf"\b{HEDGE}a\s+decade\s+(later|after|earlier|before|ago)\b", re.I)
RE_SRO = re.compile(r"\bS\s?\.?\s?R\s?\.?\s?O\s?\.?\s*(?:No\.?\s*)?(\d+)\s*[-–]?\s*(?:AIN|Ain|L)?\s*/\s*(\d{4}|\d{2})\b",
                    re.I)
RE_CHANGE_WORD = re.compile(r"\b(?:chang|differ|evol|shift|transition|compar|contrast)\w*", re.I)
_T = r"(?:\b(?:19|20)\d\d\b)"
CHANGE_V3 = [   # used in addition to CHANGE_EN
    r"\bhow\s+(?:has|have|did|does|do|is|was|were|are)\b[^.?!]{0,150}?\b(?:chang|evol|differ|shift|transition)\w*",
    r"\bcontrast(?:s|ed|ing)?\s+(?:with|to)\b",
]
RE_TWO_TIMES = re.compile(rf"\b(?:between|from)\b[^.?!]{{0,60}}?{_T}[^.?!]{{0,80}}?\b(?:and|to|with)\b[^.?!]{{0,40}}?{_T}",
                          re.I)


def ymd(d):
    return d.year * 10000 + d.month * 100 + d.day


def to_date(i):
    return dt.date(i // 10000, i // 100 % 100, i % 100)


def valid(y, mo=7, d=1):
    try:
        dt.date(y, mo, d)
    except ValueError:
        return False
    return 1900 <= y <= 2099


def cue_before(text, start):
    left = text[max(0, start - 90):start]
    left = RE_NAME_TAIL.sub("", left) if RE_RULES_L.search(left) else left
    for k, rx in RE_CUE_L:
        if rx.search(left):
            return k
    return "NONE"


def _mention(kind, gran, start, end, text, point, lo, hi, cue):
    if cue == "ASOF":
        lo, hi = point, add_days(point, 1)
    elif cue == "FROM":
        hi = HI_OPEN
    elif cue == "UNTIL":
        lo = LO_OPEN
    elif cue == "BEFORE":
        lo, hi = LO_OPEN, lo
    return {"start": start, "end": end, "text": text.strip(), "kind": kind, "gran": gran, "point": point, "cue": cue,
            "lo": lo, "hi": hi}


def mentions(rest):
    """Date mentions of the edition-stripped text in text order, plus statute-name years (never t)."""
    out, used, names = [], [], []

    def free(a, b):
        return not any(x < b and a < y for x, y in used)

    def take(m, a=None, b=None):
        a, b = (m.start(), m.end()) if a is None else (a, b)
        used.append((a, b))

    for rx, form in EN["full"]:
        for m in rx.finditer(rest):
            g = m.groups()
            if form == "dmy_word":
                d, mo, y = int(g[0]), MONTHS[g[1].lower()], int(g[2])
            elif form == "mdy_word":
                mo, d, y = MONTHS[g[0].lower()], int(g[1]), int(g[2])
            elif form == "mdy":
                mo, d, y = int(g[0]), int(g[1]), int(g[2])
            else:
                y, mo, d = int(g[0]), int(g[1]), int(g[2])
            if free(m.start(), m.end()) and valid(y, mo, d):
                take(m)
                lo, hi = own_period("day", y, mo, d)
                out.append(_mention("day", "day", m.start(), m.end(), m.group(0), y * 10000 + mo * 100 + d, lo, hi,
                                    cue_before(rest, m.start())))
    for m in EN["month"].finditer(rest):
        mo, y = MONTHS[m.group(1).lower()], int(m.group(2))
        if free(m.start(), m.end()) and valid(y, mo, 15):
            take(m)
            lo, hi = own_period("month", y, mo, 15)
            out.append(_mention("month", "month", m.start(), m.end(), m.group(0), y * 10000 + mo * 100 + 15, lo, hi,
                                cue_before(rest, m.start())))
    for m in RE_PART.finditer(rest):
        y = int(m.group(2))
        if free(m.start(), m.end()) and valid(y):
            take(m)
            a, b, p = PART[re.sub(r"\s+", " ", m.group(1).lower())]
            lo, hi = y * 10000 + a, (y + 1) * 10000 + 101 if b is None else y * 10000 + b
            out.append(_mention("part", "year", m.start(), m.end(), m.group(0), y * 10000 + p, lo, hi,
                                cue_before(rest, m.start())))
    for m in RE_FISCAL.finditer(rest):
        y1 = int(m.group(1) or m.group(3))
        y2s = m.group(2) or m.group(4)
        y2 = int(y2s) if len(y2s) == 4 else y1 // 100 * 100 + int(y2s)
        if free(m.start(), m.end()) and y2 == y1 + 1 and valid(y1) and valid(y2):
            take(m)
            out.append(_mention("fiscal", "year", m.start(), m.end(), m.group(0), y2 * 10000 + 101,
                                y1 * 10000 + 701, y2 * 10000 + 701, cue_before(rest, m.start())))
    for m in RE_SPAN.finditer(rest):
        y1, y2s = int(m.group(1)), m.group(2)
        y2 = int(y2s) if len(y2s) == 4 else y1 // 100 * 100 + int(y2s)
        if free(m.start(), m.end()) and y1 < y2 <= y1 + 10 and valid(y1) and valid(y2) \
                and RE_NOUN_AFTER.match(rest[m.end():]):
            take(m)
            out.append(_mention("span", "year", m.start(), m.end(), m.group(0), y2 * 10000 + 701, y1 * 10000 + 101,
                                (y2 + 1) * 10000 + 101, cue_before(rest, m.start())))
    for g in RE_GROUP.finditer(rest):                   # years and year lists
        left = rest[max(0, g.start() - 60):g.start()]
        ys = [(m.start() + g.start(), m.end() + g.start()) for m in re.finditer(r"(?:19|20)\d\d", g.group(0))]
        if RE_STATUTE_L.search(left):
            a, b = ys[0]
            if free(a, b):
                names.append(int(rest[a:b]))
                take(None, a, b)
            ys = ys[1:]
            if not ys:
                continue
            left = ""
        cued = bool(year_cue_re().search(left)) or bool(RE_RANGE_TAIL.search(rest[max(0, g.start() - 40):g.start()]))
        if RANGE_PAIRS and not cued and RE_RANGE_OPEN_L.search(left) \
                and (len(ys) > 1 or RE_RANGE_NEXT.match(rest[g.end():])):
            cued = True
        version = bool(RE_NOUN_AFTER.match(rest[g.end():])) or bool(RE_RULES_L.search(left))
        for i, (a, b) in enumerate(ys):
            y = int(rest[a:b])
            if not free(a, b) or not valid(y):
                continue
            if not (cued or version):
                continue
            take(None, a, b)
            lo, hi = own_period("year", y, 7, 1)
            point = y * 10000 + (1231 if version and VERSION_POINT == "end" else 701)
            out.append(_mention("version_year" if version else "year", "year", a, b, rest[a:b], point,
                                lo, hi, cue_before(rest, a if i else g.start())))
    return sorted(out, key=lambda x: x["start"]), names


def num(s):
    s = s.lower()
    return int(s) if s.isdigit() else NUMW[s]


OFFSET_POINT = "unit"   # "unit": the target in the offset's unit (year -> 07-01, month -> 15th); "exact": seed + offset


def shift(point, months=0, days=0):
    """point + months / days -> (point, gran, lo, hi): a whole-year offset -> year, months -> month, days -> day."""
    if days:
        p = ymd(to_date(point) + dt.timedelta(days=days))
        lo, hi = own_period("day", p // 10000, p // 100 % 100, p % 100)
        return p, "day", lo, hi
    d = to_date(point)
    k = d.year * 12 + d.month - 1 + months
    y, mo = divmod(k, 12)
    mo += 1
    if not valid(y, mo, 15):
        return None
    if OFFSET_POINT == "exact":
        dd = min(d.day, 28)
        lo, hi = own_period("day", y, mo, dd)
        return y * 10000 + mo * 100 + dd, "day", lo, hi
    if months % 12 == 0:
        lo, hi = own_period("year", y, 7, 1)
        return y * 10000 + 701, "year", lo, hi
    lo, hi = own_period("month", y, mo, 15)
    return y * 10000 + mo * 100 + 15, "month", lo, hi


UNIT_MONTHS = {"year": 12, "decade": 120, "month": 1}
UNIT_DAYS = {"week": 7, "day": 1}
BACK = ("earlier", "before", "prior", "previously", "ago", "previous", "preceding", "prior to")


def offsets(rest, ms, now):
    """Relative offsets -> target anchors (cue OFFSET); a seed is a date mention (or now for "ago")."""
    found = []   # (match, months, days, sign, seed after the phrase, ago)
    for m in RE_OFFSET.finditer(rest):
        n, unit, n2, unit2, word = num(m.group(1)), m.group(2).lower(), m.group(3), m.group(4), m.group(5).lower()
        months, days = UNIT_MONTHS.get(unit, 0) * n, UNIT_DAYS.get(unit, 0) * n
        if n2:
            months += UNIT_MONTHS.get(unit2.lower(), 0) * num(n2)
            days += UNIT_DAYS.get(unit2.lower(), 0) * num(n2)
        elif re.search(r"\band\s+a\s+half\b", m.group(0), re.I):
            months += UNIT_MONTHS.get(unit, 0) // 2
        found.append((m, months, days, -1 if word in BACK else 1, word in ("after", "before", "prior"), word == "ago"))
    for m in RE_FOLLOW.finditer(rest):
        w1, u1, u2, w2 = m.groups()
        unit, w = (u1 or u2).lower(), (w1 or w2).lower()
        found.append((m, UNIT_MONTHS[unit], 0, -1 if w in BACK else 1, bool(u2), False))
    for m in RE_DECADE.finditer(rest):
        w = m.group(1).lower()
        found.append((m, 120, 0, -1 if w in BACK else 1, w in ("after", "before"), w == "ago"))
    out = []
    for m, months, days, sign, np_after, ago in sorted(found, key=lambda f: f[0].start()):
        if any(x["start"] < m.end() and m.start() < x["end"] for x in out) or not (months or days):
            continue
        if ago:
            seed = {"point": now, "text": "now"}
        else:
            after = [x for x in ms if m.end() <= x["start"] <= m.end() + 160]
            before = [x for x in ms if x["end"] <= m.start()]
            later = [x for x in ms if x["start"] >= m.end()]
            seed = after[0] if np_after and after else (before[-1] if before else (later[0] if later else None))
        if seed is None:
            continue
        res = shift(seed["point"], sign * months, sign * days)
        if res is None:
            continue
        point, gran, lo, hi = res
        out.append({"start": m.start(), "end": m.end(), "text": m.group(0).strip(), "kind": "offset", "gran": gran,
                    "point": point, "cue": "OFFSET", "lo": lo, "hi": hi, "seed": seed["text"],
                    "seed_point": seed["point"]})
    return out


def anchors_of(rest, ms, change):
    """Mentions -> anchors; "from X to Y" / "between X and Y" -> one RANGE anchor unless the query is a change query."""
    anchors, where, i = [], {}, 0
    while i < len(ms):
        m = ms[i]
        if not change and i + 1 < len(ms) and m["kind"] != "offset" and ms[i + 1]["kind"] != "offset" \
                and RE_RANGE_HEAD.search(rest[max(0, m["start"] - 20):m["start"]]) \
                and RE_RANGE_MID.match(rest[m["end"]:ms[i + 1]["start"]]) and m["lo"] < ms[i + 1]["hi"]:
            n = ms[i + 1]
            lo, hi = m["lo"], n["hi"]
            anchors.append({"text": rest[m["start"]:n["end"]].strip(), "gran": m["gran"], "point": m["point"],
                            "cue": "RANGE", "lo": lo, "hi": hi, "kind": "range"})
            where[i] = where[i + 1] = len(anchors) - 1
            i += 2
            continue
        anchors.append({k: m[k] for k in ("text", "gran", "point", "cue", "lo", "hi", "kind")})
        where[i] = len(anchors) - 1
        i += 1
    return anchors, where


def sro_codes(text, known=None):
    out = set()
    for m in RE_SRO.finditer(text):
        n, y = int(m.group(1)), int(m.group(2))
        y = y + (1900 if y >= 50 else 2000) if y < 100 else y
        c = f"SRO {n}-AIN/{y}"
        if known is None or c in known:
            out.add(c)
    return sorted(out)


GRAN_ORDER = {"day": 0, "month": 1, "year": 2}


def analyze_en(text, now, known=None, choice="latest"):
    """choice: which date gives t when no other rule applies; the paper uses "latest"."""
    out = _base(text, now)
    rest = EN["edition"].sub(" ", text)
    ms, names = mentions(rest)
    offs = offsets(rest, ms, now)
    allm = sorted(ms + offs, key=lambda x: x["start"])
    cues = list(out["change_cues"])
    for p in CHANGE_V3:
        m = re.search(p, text, re.I)
        if m and m.group(0) not in cues:
            cues.append(m.group(0))
    for m in RE_TWO_TIMES.finditer(text):
        ys = re.findall(r"(?:19|20)\d\d", m.group(0))
        if ys[0] != ys[-1] and RE_CHANGE_WORD.search(text):
            cues.append(m.group(0))
            break
    change = bool(cues)
    out["change"], out["change_cues"] = change, cues
    if change:
        out["intent"] = "change"
    out["name_years"] = names
    out["offsets"] = [{k: o[k] for k in ("text", "seed", "seed_point", "point", "gran")} for o in offs]
    if known is not None or RE_SRO.search(text):
        out["doc_codes"] = sro_codes(text, known)
    if not allm:
        out.update({"t": now, "t_source": "benchmark_date", "explicit": False, "granularity": None,
                    "granularity_fine": None, "date_text": None, "anchors": [], "anchor_rule": "none",
                    "t_lo": now, "t_hi": add_days(now, 1)})
        return out
    asof = [i for i, x in enumerate(allm) if x["cue"] == "ASOF"]
    offi = [i for i, x in enumerate(allm) if x["kind"] == "offset"]
    if asof:
        k, rule = asof[-1], "asof_last"
    elif offi:
        k, rule = offi[-1], "offset"
    elif change and len({x["point"] for x in allm}) >= 2:
        k, rule = max(range(len(allm)), key=lambda i: (allm[i]["point"], i)), "change_latest"
    elif choice == "v1":
        g = min(GRAN_ORDER[x["gran"]] for x in allm)
        k, rule = next(i for i, x in enumerate(allm) if GRAN_ORDER[x["gran"]] == g), "v1"
    elif choice == "last":
        k, rule = len(allm) - 1, "last"
    elif choice == "latest":
        k, rule = max(range(len(allm)), key=lambda i: (allm[i]["point"], i)), "latest"
    else:
        k, rule = 0, "first"
    anchors, where = anchors_of(rest, allm, change)
    a, c = anchors[where[k]], allm[k]
    out.update({"t": c["point"], "t_source": "explicit", "explicit": True, "granularity": c["gran"],
                "granularity_fine": c["kind"], "date_text": c["text"], "anchors": anchors, "anchor_rule": rule,
                "anchor_index": where[k], "t_lo": a["lo"], "t_hi": a["hi"]})
    return out
