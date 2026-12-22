"""Step 7 - Capture advertisement pages and link them to the periodicals they promote.

From 1935 onwards most publishers' self-descriptions are no longer printed in
the entry ("Publisher's Notice") but in paid, full-page advertisements inserted
between the listings. This step keeps those pages as text and links them to
the entries of the same edition whose title they mention.

Input : data/interim/pages_<year>.jsonl, data/processed/entries.csv
Output: data/processed/ad_pages.csv   (year, pdf_page, text, entry_ids, periodical_ids)
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
INTERIM, PROCESSED = ROOT / "data" / "interim", ROOT / "data" / "processed"
FIELD = re.compile(r"^\s*(Published|Pages?\s*[:;]|Circulation\s*[:;]|P\s*a\s*[gc]es)", re.I | re.M)
GENERIC_ZH = {"日報", "晚報", "民國日報", "新聞", "商報", "時報", "公報", "新報"}


def main():
    e = pd.read_csv(PROCESSED / "entries.csv")
    rows = []
    for y in (1931, 1933, 1935, 1937):
        f = INTERIM / f"pages_{y}.jsonl"
        if not f.exists():
            continue
        pages = [json.loads(l) for l in f.open(encoding="utf-8")]
        listed = e[e.year == y].pdf_page.dropna()
        if listed.empty:
            continue
        lo, hi = listed.min() - 3, listed.max() + 3
        ey = e[e.year == y]
        for p in pages:
            t = p["text"].strip()
            if not (lo <= p["pdf_page"] <= hi) or len(t) < 250 or len(FIELD.findall(t)) >= 2:
                continue
            up = re.sub(r"\s+", " ", t.upper())
            hits = []
            for r in ey.itertuples():
                rom = re.sub(r"[^A-Z ]", " ", str(r.title).upper()).strip()
                rom = re.sub(r"^THE |, THE$| THE$", "", rom).strip()
                zh = r.title_zh if isinstance(r.title_zh, str) else ""
                if (len(rom) >= 8 and len(rom.split()) >= 2 and rom in up) or \
                        (len(zh) >= 3 and zh not in GENERIC_ZH and zh in t):
                    hits.append(r)
            rows.append({"year": y, "pdf_page": p["pdf_page"], "text": t,
                         "entry_ids": ";".join(h.entry_id for h in hits),
                         "periodical_ids": ";".join(sorted({h.periodical_id for h in hits}))})
    df = pd.DataFrame(rows)
    df.to_csv(PROCESSED / "ad_pages.csv", index=False)
    print(f"  {len(df)} advertisement/prose pages kept; {(df.entry_ids != '').sum()} linked to a listed title")
    print(df.groupby("year").agg(pages=("pdf_page", "size"), linked=("entry_ids", lambda s: (s != "").sum())))


if __name__ == "__main__":
    main()
