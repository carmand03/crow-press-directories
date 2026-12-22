"""Step 4b - Apply corrections and give every periodical a canonical name.

Runs after 04_link_periodicals.py. Rewrites data/processed/entries.csv and
data/processed/periodicals.csv.

1. Automatic harmonisation
   Language rarely changes over the life of a periodical, while the language of
   OCR-based rows (1933, 1937) comes from section headers that are sometimes
   misread. When a linked periodical has curated rows (1931/1935), their
   language is copied to the other rows (flag "language from curated edition").

2. Manual corrections - config/corrections.csv
       target      entry_id of any entry (prefer a 1931/1935 curated entry: their ids are stable)
       scope       entry | periodical   (periodical = all entries linked to the target)
       field       any column of entries.csv (language, periodicity, title_zh, circulation, city_py...)
       value       new value (empty = blank the field)
       check_title text that must appear in the target's titles, as a safety check
       note        why (kept for the record)
   Manual corrections are applied last and win over everything else.

3. Canonical names - automatic, overridable in config/periodical_names.csv
       target, name_rom, name_zh, check_title, note
   Automatic rule: romanisation from the curated 1931 transcription (title_wg),
   else the 1935 curated title, else the latest OCR title, for Chinese-language
   periodicals; the English/foreign title for the others. Chinese name = the
   most frequent Chinese title, curated editions first. Text is cleaned of OCR
   debris (stray brackets/characters) and ALL-CAPS is put in title case.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROCESSED, CONFIG = ROOT / "data" / "processed", ROOT / "config"
SMALL = {"of", "and", "the", "for", "in", "on", "de", "la", "le", "et", "du", "des", "a"}


def tidy_rom(s) -> str | None:
    if not isinstance(s, str) or not s.strip():
        return None
    s = re.sub(r"[\(（\[].*?([\)）\]]|$)", " ", s)          # bracketed parts (incl. unclosed)
    s = re.sub(r"[\u3400-\u9fff\)）\]」「]+", " ", s)        # stray CJK / closing brackets
    s = re.sub(r"\s+", " ", s).strip(" ,.;:-")
    m = re.match(r"^(.*),\s*the$", s, re.I)                  # "SHANGHAI TIMES, THE" -> "The Shanghai Times"
    if m:
        s = "The " + m.group(1)
    letters = [c for c in s if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.7:
        words = []
        for i, w in enumerate(s.split()):
            parts = [p.capitalize() for p in w.lower().split("-")]
            w2 = "-".join(parts)
            words.append(w2.lower() if i and w2.lower() in SMALL else w2)
        s = " ".join(words)
    return s or None


def zh_clean(s) -> str | None:
    if not isinstance(s, str):
        return None
    s = "".join(re.findall(r"[\u3400-\u9fff]", s))
    return s if len(s) >= 1 else None


def check(target_rows: pd.DataFrame, text) -> bool:
    if not isinstance(text, str) or not text.strip():
        return True
    blob = " ".join(target_rows[["title", "title_wg", "title_en", "title_zh"]].fillna("").astype(str).values.ravel())
    return text.lower() in blob.lower()


def canonical(g: pd.DataFrame) -> tuple[str | None, str | None]:
    cur = g[g.source == "curated table"]
    lang = (cur if len(cur) else g).language.mode()
    lang = lang.iloc[0] if len(lang) else "Unknown"
    rom = None
    if lang in ("Chinese", "Unknown"):
        for cand in (cur[cur.year == 1931].title_wg, cur[cur.year == 1935].title,
                     g.sort_values("year", ascending=False).title):
            vals = [tidy_rom(v) for v in cand if tidy_rom(v)]
            if vals:
                rom = vals[0]
                break
    else:
        for cand in (cur.sort_values("year", ascending=False).title, g.sort_values("year", ascending=False).title):
            vals = [tidy_rom(v) for v in cand if tidy_rom(v)]
            if vals:
                rom = vals[0]
                break
    zh = None
    for src in (cur, g):
        z = src.title_zh.map(zh_clean).dropna()
        z = z[z.str.len() >= 2]
        if len(z):
            zh = z.value_counts().index[0]
            break
    return rom, zh


def main():
    e = pd.read_csv(PROCESSED / "entries.csv")
    e["inferred"] = e["inferred"].fillna("")

    # 1. language from curated rows of the same periodical
    cur_lang = (e[e.source == "curated table"].groupby("periodical_id").language
                .agg(lambda s: s.mode().iloc[0]))
    tgt = e.periodical_id.map(cur_lang)
    fix = (e.source != "curated table") & tgt.notna() & (tgt != e.language)
    e.loc[fix, "language"] = tgt[fix]
    e.loc[fix, "inferred"] += "language from curated edition;"
    print(f"  language harmonised from curated editions: {fix.sum()} rows")

    # 2. canonical names (automatic + overrides)
    names = {pid: canonical(g) for pid, g in e.groupby("periodical_id")}
    nf = CONFIG / "periodical_names.csv"
    if nf.exists():
        for r in pd.read_csv(nf, dtype=str).fillna("").itertuples():
            t = e[e.entry_id == r.target]
            if t.empty or not check(t, r.check_title):
                print(f"  ! name override skipped (target {r.target} not found or check failed)")
                continue
            pid = t.periodical_id.iloc[0]
            rom, zh = names[pid]
            names[pid] = (r.name_rom or rom, r.name_zh or zh)
    e["name_rom"] = e.periodical_id.map(lambda p: names[p][0])
    e["name_zh"] = e.periodical_id.map(lambda p: names[p][1])
    e["periodical_name"] = [" ".join(x for x in (a, b) if isinstance(x, str)) or None
                            for a, b in zip(e.name_rom, e.name_zh)]

    # 3. manual corrections (last, they win)
    cf = CONFIG / "corrections.csv"
    n_ok = 0
    if cf.exists():
        for r in pd.read_csv(cf, dtype=str).fillna("").itertuples():
            t = e[e.entry_id == r.target]
            if t.empty or not check(t, r.check_title):
                print(f"  ! correction skipped: target {r.target} not found or check_title "
                      f"'{r.check_title}' not in its titles")
                continue
            if r.field not in e.columns:
                print(f"  ! correction skipped: unknown field {r.field}")
                continue
            rows = e.periodical_id == t.periodical_id.iloc[0] if r.scope == "periodical" else e.entry_id == r.target
            val = r.value if r.value != "" else None
            if val is not None and pd.api.types.is_numeric_dtype(e[r.field]):
                val = float(val)
            e.loc[rows, r.field] = val
            e.loc[rows, "inferred"] += f"manual: {r.field};"
            n_ok += int(rows.sum())
        print(f"  manual corrections applied to {n_ok} rows")

    # refresh QA flags for the inferred info
    e["qa_flags"] = [
        "; ".join([f for f in str(q).split("; ") if f and not f.startswith("inferred")] +
                  ([f"inferred: {i.strip(';').replace(';', ', ')}"] if i else []))
        for q, i in zip(e.qa_flags.fillna(""), e.inferred)]
    e.to_csv(PROCESSED / "entries.csv", index=False)

    def first(s):
        s = s.dropna()
        return s.iloc[0] if len(s) else None
    per = (e.sort_values("year", ascending=False).groupby("periodical_id").agg(
        name=("periodical_name", first), name_rom=("name_rom", first), name_zh=("name_zh", first),
        title=("title", first), title_zh=("title_zh", first), title_en=("title_en", first),
        city_py=("city_py", first), province=("province", first), language=("language", first),
        periodicity=("periodicity", first), year_est=("year_est", "min"),
        editions=("year", lambda s: ",".join(str(int(y)) for y in sorted(set(s)))),
        n_editions=("year", "nunique"), max_circulation=("circulation", "max")).reset_index())
    per.to_csv(PROCESSED / "periodicals.csv", index=False)
    print(f"  canonical names written for {len(per)} periodicals")


if __name__ == "__main__":
    main()
