"""Step 2 - Segment page text into structured directory entries.

Input : data/interim/pages_<year>.jsonl  (from step 1)
Output: data/interim/ocr_entries_<year>.csv

The four directories share the same typographic grammar:

    CITY NAME            (Province of X)  + short description
    <LANGUAGE> LANGUAGE <PERIODICITY>     e.g. "CHINESE LANGUAGE DAILIES"
    TITLE IN CAPITALS (English translation)(中文刊名)
    Published at <address>; Est. <year>.
    Columns: ...   Pages: ...   Circulation: ...   Subscription: ...
    Publisher's Notice: <free text>       <- editorial self-description

The parser is a small line-based state machine. It is deliberately
tolerant to OCR noise (field labels such as "Paces", "CircuLaTION",
small-caps splits, etc.). Every entry keeps its raw text block, so that
nothing is lost even when a field is not recognised.

Usage:  python pipeline/02_parse_entries.py [--years ...]
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
INTERIM = ROOT / "data" / "interim"
CONFIG = ROOT / "config"

# ----------------------------------------------------------------------------
# vocabularies
# ----------------------------------------------------------------------------
LANGS = {
    "ANGLO-CHINESE": "Bilingual", "ANGLO CHINESE": "Bilingual", "BI-LINGUAL": "Bilingual",
    "BILINGUAL": "Bilingual", "BBLINGUAL": "Bilingual", "CHINESE": "Chinese", "ENGLISH": "English",
    "JAPANESE": "Japanese", "RUSSIAN": "Russian", "FRENCH": "French", "GERMAN": "German",
    "PORTUGUESE": "Portuguese", "KOREAN": "Korean", "ESPERANTO": "Esperanto",
}
PERIODS = [  # order matters
    (r"TABLOID", "Tabloid"), (r"SEMI.?WEEKL", "Semi-weekly"), (r"BI.?WEEKL", "Biweekly"),
    (r"SEMI.?MONTHL", "Semi-monthly"), (r"BI.?MONTHL", "Bimonthly"), (r"WEEKL", "Weekly"),
    (r"MONTHL", "Monthly"), (r"QUARTERL", "Quarterly"), (r"ANNUAL", "Annual"),
    (r"DAIL", "Daily"), (r"THREE.?DAY|TRI.?WEEKL|EVERY OTHER", "Other"),
]
WORDNUM = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty".split())}
WORDNUM.update({"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
                "eighty": 80, "ninety": 90, "hundred": 100})

RE_FIELD = {
    "published": re.compile(r"^\s*(Pub\w*shed|Pu[bh]lis\w*|Established|Issued)\b", re.I),
    "columns": re.compile(r"^\s*C\s*o\s*[lt1]\s*\w{0,5}\s*[:;：]", re.I),
    "pages": re.compile(r"^\s*P\s*a\s*a?\s*[gcer]\s*\w{0,3}\s*[:;：]|^\s*Page\s*[:;：]", re.I),
    "circulation": re.compile(r"^\s*C\s*[iI1l]\s*r\s*c\s*\w{0,9}\s*[:;：]?", re.I),
    "subscription": re.compile(r"^\s*Subscri\w*", re.I),
}
RE_NOTICE = re.compile(r"P\s*u\w{0,3}l\s*i\s*s\s*h\s*e\s*r?\W{0,3}\s*s?\s*N\s*o\s*t\s*\w{0,4}\s*[:;：]?\s*[-—–_.:]*\s*",
                       re.I)
RE_PROVINCE = re.compile(r"[\(\{]\s*P\s*r\s*\w{0,3}[vw]\w{0,4}\.?\s+(?:of|cf|o f|0f)\s+([^\)\}]+?)\s*[\)\}]")
RE_PAGENO = re.compile(r"^\W*\(?\s*\d{1,3}\s*\)?\W*$|^\[\s*\d+\s*\]?$")
RE_CJK = re.compile(r"[\u3400-\u9fff]")
HEADER_JUNK = re.compile(r"NEWSPAPER|D\s*I\s*R\s*E|C\s*T\s*O\s*R\s*Y|O\s*F\s+C\s*H\s*I\s*N\s*A|DERECTOR", re.I)


def load_known_cities() -> dict[str, str]:
    """alias key (A-Z only) -> canonical City_source spelling"""
    names = {}
    c = pd.read_csv(CONFIG / "cities.csv")
    for _, r in c.iterrows():
        for n in [r.City_source] + (str(r.aliases).split("|") if pd.notna(r.aliases) else []):
            k = re.sub(r"[^A-Z]", "", n.upper())
            if k:
                names.setdefault(k, r.City_source)
    return names


KNOWN = load_known_cities()


def canonical_city(name: str | None) -> tuple[str | None, bool]:
    """Map an OCR'd city header to the gazetteer. Returns (name, matched)."""
    if not name:
        return None, False
    k = re.sub(r"[^A-Z]", "", name.upper())
    if k in KNOWN:
        return KNOWN[k], True
    from rapidfuzz import process, fuzz
    hit = process.extractOne(k, list(KNOWN), scorer=fuzz.ratio)
    if hit and hit[1] >= 85:
        return KNOWN[hit[0]], True
    return re.sub(r"[^A-Za-z \-]", "", name).strip().title(), False


# ----------------------------------------------------------------------------
# line classifiers
# ----------------------------------------------------------------------------
def upper_ratio(s: str) -> float:
    letters = [c for c in s if c.isalpha() and c.isascii()]
    if len(letters) < 3:
        return 0.0
    return sum(c.isupper() for c in letters) / len(letters)


def section_of(line: str):
    # a real section header never carries a bracketed name or Chinese characters;
    # this keeps out titles such as "ENGLISH WEEKLY (英語週報)", a Chinese weekly
    if re.search(r"[\(\)（）]", line) or RE_CJK.search(line):
        return None
    s = re.sub(r"[^A-Z\- ]", "", line.upper()).strip()
    if not s or len(s) > 60:
        return None
    lang = None
    for k, v in LANGS.items():
        if s.startswith(k) or re.match(rf"^{k}\b", s):
            lang = v
            break
    if lang is None:
        return None
    for pat, per in PERIODS:
        if re.search(pat, s):
            return lang, per, line.strip()
    return None


def is_title(line: str) -> bool:
    s = line.strip()
    if len(s) < 3 or s.startswith(("(", "（", "*", "“", '"')):
        return False
    if any(r.search(s) for r in RE_FIELD.values()) or RE_NOTICE.search(s):
        return False
    head = re.split(r"[\(（]", s)[0]
    if len(re.sub(r"[^A-Za-z]", "", head)) < 3:
        return False
    return upper_ratio(head) >= 0.85 and not HEADER_JUNK.search(head)


def city_key(s: str) -> str:
    return re.sub(r"[^A-Z]", "", re.split(r"[\(\{（]", s)[0].upper())


# ----------------------------------------------------------------------------
# field parsers
# ----------------------------------------------------------------------------
OCR_DIGIT = str.maketrans({"o": "0", "O": "0", "。": "0", "i": "1", "l": "1", "I": "1", "工": "1",
                           "X": "1", "s": "5", "S": "5", "z": "2", "Z": "2", "B": "8", "]": "1",
                           "j": "1", "^": ",", "y": "", "，": ","})


def parse_est(text: str):
    m = re.search(r"(?:Est(?:ablished)?|Est)\W{0,3}\s*([0-9oOiIlXsSz工。\]]{4})", text)
    if not m:
        m = re.search(r"\b(1[789]\d\d)\b", text)
        if not m:
            return None
    raw = m.group(1).translate(OCR_DIGIT)
    if raw.isdigit() and 1800 <= int(raw) <= 1937:
        return int(raw)
    return None


def parse_address(text: str):
    m = re.search(r"\bat\s+(.+?)(?:;|\bEst\b|\bevery\b|$)", text.replace("\n", " "))
    return m.group(1).strip(" ,.;") if m else None


def parse_circulation(text: str):
    if not text:
        return None
    t = text.replace("\n", " ")
    nums = []
    for tok in re.findall(r"[0-9oOijlI][0-9oOijlI,\.\^]*[0-9oO]", t):
        if not re.search(r"\d", tok):
            continue
        clean = tok.translate(OCR_DIGIT).replace(",", "").replace(".", "")
        if clean.isdigit() and 50 <= int(clean) <= 2_000_000:
            nums.append(int(clean))
    if not nums:
        return None
    years = [n for n in nums if 1850 <= n <= 1937 and str(n) in t.replace(",", "")
             and not re.search(rf"\d,{str(n)[1:]}", t)]
    if len(nums) > len(years):
        nums = [n for n in nums if n not in years]   # drop "first quarter 1932"
    m = re.search(r"average\D{0,20}([\d,]+)", t, re.I)
    if m:
        v = m.group(1).replace(",", "")
        if v.isdigit() and int(v) in nums:
            return int(v)
    return max(nums) if re.search(r"total", t, re.I) else nums[0]


FRAC = r"(?:\s*(?:%|½|及|玄|汝|奴|迎|J4|J2|y2|V2|/2|1/2|})\s*)"


def parse_pages(text: str):
    """Return (n_min, n_max, width, height) in inches from a 'Pages:' field."""
    if not text:
        return None, None, None, None
    t = text.replace("\n", " ")
    t = re.sub(r"^\s*\w+\s*[:;：]", "", t)
    head = re.split(r"[;,]", t)[0].lower()
    nums = [WORDNUM[w] for w in re.findall(r"[a-z]+", head) if w in WORDNUM]
    nums += [int(n) for n in re.findall(r"\b(\d{1,4})\b", head) if not re.search(r"x", head)]
    if "hundred" in head and len(nums) >= 2:
        nums = [sum(nums)]
    nmin = min(nums) if nums else None
    nmax = max(nums) if nums else None
    w = h = None
    m = re.search(rf"(\d{{1,2}})({FRAC})?\s*[xX×xX]\s*(\d{{1,2}})({FRAC})?", t)
    if m:
        w = int(m.group(1)) + (0.5 if m.group(2) else 0)
        h = int(m.group(3)) + (0.5 if m.group(4) else 0)
        if w > 30 or h > 30:
            w = h = None
    return nmin, nmax, w, h


def split_title(lines: list[str]):
    raw = " ".join(l.strip() for l in lines)
    name = re.split(r"[\(（]", raw)[0]
    name = re.sub(r"[\u3400-\u9fff\)）\]\[」「]+", " ", name)      # stray CJK / brackets from OCR
    name = re.sub(r"\s+", " ", name).strip(" ,.-")
    paren = re.findall(r"[\(（]([^\)）]*)[\)）]?", raw)
    zh = next((p.strip() for p in paren if len(RE_CJK.findall(p)) >= 1), None)
    en = next((p.strip() for p in paren if re.search(r"[A-Za-z]{3}", p) and not RE_CJK.search(p)), None)
    if zh:
        zh = "".join(RE_CJK.findall(zh)) or None
    return raw, name, en, zh


# ----------------------------------------------------------------------------
# main state machine
# ----------------------------------------------------------------------------
def parse_year(year: int) -> pd.DataFrame:
    pages = [json.loads(l) for l in (INTERIM / f"pages_{year}.jsonl").open(encoding="utf-8")]
    lines = []
    for p in pages:
        for k, ln in enumerate(p["text"].split("\n")):
            if ln.strip():
                lines.append((p["pdf_page"], k, ln.rstrip()))

    city = province = None
    lang = per = section_raw = None
    started = False
    entries, cur = [], None

    def close():
        nonlocal cur
        if cur:
            entries.append(cur)
        cur = None

    for idx, (pg, k, ln) in enumerate(lines):
        s = ln.strip()
        nxt = lines[idx + 1][2].strip() if idx + 1 < len(lines) else ""
        nxt2 = lines[idx + 2][2].strip() if idx + 2 < len(lines) else ""
        if RE_PAGENO.match(s):
            continue
        # ---------- city header
        ck = city_key(s)
        prov_here = RE_PROVINCE.search(s)
        prov_next = RE_PROVINCE.search(nxt) if nxt.startswith(("(", "{")) else None
        looks_city = (ck in KNOWN and upper_ratio(s) > 0.8) or (
            (prov_here or (prov_next and upper_ratio(re.split(r"[\(\{]", s)[0]) > 0.9))
            and 3 <= len(ck) <= 16 and section_of(s) is None)
        if looks_city and (prov_here or prov_next or (ck in KNOWN and not RE_FIELD["published"].search(nxt)
                                                       and not nxt.startswith(("(", "（"))
                                                       and k > 1 and upper_ratio(nxt) < 0.6)):
            close()
            city, _ok = canonical_city(re.split(r"[\(\{]", s)[0])
            pm = prov_here or prov_next or RE_PROVINCE.search(nxt2)
            province = pm.group(1).strip().title() if pm else None
            lang = per = section_raw = None
            started = True
            continue
        if k <= 1 and upper_ratio(s) > 0.8 and "," in s or (k <= 1 and ck in KNOWN):
            parts = [x for x in s.split(",") if x.strip()]
            if all(canonical_city(x)[1] for x in parts):
                continue   # running header, e.g. "PEIPING, PINGHU"
        if False:
            continue   # running header, e.g. "PEIPING, PINGHU"
        if HEADER_JUNK.search(s) and upper_ratio(s) > 0.6 and len(s) < 40:
            continue
        if not started:
            continue
        # ---------- section header
        sec = section_of(s)
        if sec:
            close()
            lang, per, section_raw = sec
            continue
        # ---------- new entry
        if is_title(s) and (cur is None or cur["_body"] or not cur["_title_done"]):
            if cur is not None and not cur["_title_done"] and not cur["_body"]:
                prev = " ".join(cur["_title"])
                if len(prev) > 45 or re.search(r"[.!]\s*$", prev):
                    cur["_title"] = [s]            # previous caps lines were advertising copy
                    cur["pdf_page"] = pg
                else:
                    cur["_title"].append(s)        # wrapped title line
                cur["_raw"].append(s)
                continue
            close()
            cur = {"year": year, "pdf_page": pg, "city_source": city, "province_source": province,
                   "language": lang, "periodicity": per, "section": section_raw,
                   "_title": [s], "_title_done": False, "_body": [], "_raw": [s]}
            continue
        if cur is None:
            continue
        cur["_raw"].append(s)
        if not cur["_title_done"] and (s.startswith(("(", "（")) or (RE_CJK.search(s) and len(s) < 25)):
            cur["_title"].append(s)
            continue
        cur["_title_done"] = True
        cur["_body"].append(s)
    close()

    rows = []
    for e in entries:
        raw_title, name, en, zh = split_title(e["_title"])
        body = e["_body"]
        fields = {"published": [], "columns": [], "pages": [], "circulation": [], "subscription": [],
                  "notice": [], "description": [], "other": []}
        cur_f, closed, labelled = "other", False, False
        for ln in body:
            nm = RE_NOTICE.search(ln)
            if nm:
                cur_f, labelled = "notice", True
                rest = ln[nm.end():].strip()
                if rest:
                    fields["notice"].append(rest)
                continue
            hit = None
            if cur_f != "notice":
                hit = next((f for f, rx in RE_FIELD.items() if rx.search(ln)), None)
            if hit:
                cur_f = hit
            elif cur_f in ("published", "columns", "pages", "circulation", "subscription") and closed \
                    and fields["circulation"] and re.match(r"^[A-Z\"“'‘]", ln) and len(ln) > 25:
                # free prose after a completed field = unlabelled self-description
                cur_f = "description"
            fields[cur_f].append(ln)
            closed = ln.rstrip().endswith((".", "。", ")")) and not ln.rstrip().endswith(("Est.", "No.", "St.", "Rd."))
        J = {f: " ".join(v).strip() or None for f, v in fields.items()}
        if J["description"]:
            J["notice"] = " ".join(x for x in [J["notice"], J["description"]] if x)
        # de-hyphenate notices
        if J["notice"]:
            J["notice"] = re.sub(r"(\w)- (\w)", r"\1\2", J["notice"])
        pub = J["published"] or ""
        nmin, nmax, w, h = parse_pages(J["pages"])
        rows.append({
            "year": e["year"], "pdf_page": e["pdf_page"], "city_source": e["city_source"],
            "province_source": e["province_source"], "language": e["language"],
            "periodicity": e["periodicity"], "section": e["section"],
            "title_raw": raw_title, "title_rom": name, "title_en": en, "title_zh": zh,
            "published": J["published"], "address": parse_address(pub),
            "year_est": parse_est(pub + " " + (J["other"] or "")),
            "columns": J["columns"], "pages": J["pages"], "page_nbr_min": nmin, "page_nbr_max": nmax,
            "page_x": w, "page_y": h,
            "circulation_txt": J["circulation"], "circulation": parse_circulation(J["circulation"]),
            "audited": ("Audited" if J["circulation"] and re.search(r"audit|certif", J["circulation"], re.I)
                        else "Publisher's statement" if J["circulation"] and re.search(r"publisher", J["circulation"], re.I)
                        else None),
            "subscription": J["subscription"], "notice": J["notice"],
            "notice_type": ("labelled" if labelled else "unlabelled" if J["notice"] else None),
            "other_text": J["other"],
            "raw_block": "\n".join(e["_raw"]),
        })
    df = pd.DataFrame(rows)
    # drop obvious false positives: blocks with no field at all and no notice
    has_field = df[["published", "pages", "circulation_txt", "columns", "notice"]].notna().any(axis=1)
    df = df[has_field].reset_index(drop=True)
    df.insert(0, "ocr_id", [f"{year}-{i:04d}" for i in range(len(df))])
    return df


def main(years):
    for y in years:
        df = parse_year(y)
        out = INTERIM / f"ocr_entries_{y}.csv"
        df.to_csv(out, index=False)
        print(f"{y}: {len(df)} entries, {df.city_source.nunique()} cities, "
              f"{df.notice.notna().sum()} notices -> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", nargs="*", type=int, default=[1931, 1933, 1935, 1937])
    main(ap.parse_args().years)
