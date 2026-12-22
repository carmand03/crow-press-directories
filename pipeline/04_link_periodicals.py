"""Step 4 - Connect the same periodical across editions (1931-1937).

Input : data/interim/entries_harmonized.csv
        config/manual_links.csv   (optional overrides, see below)
Output: data/processed/entries.csv        one row per directory entry, with periodical_id
        data/processed/periodicals.csv    one row per periodical (cluster)
        data/processed/link_candidates.csv  pairs considered, for manual review

Name disambiguation rules (all candidate pairs must be in the SAME city and
in DIFFERENT editions):
  A  identical normalised Chinese title (variant characters folded)     -> score 100
  B  romanised title similarity >= 90 (token-sort, OCR-tolerant)       -> score = sim
  C  romanised >= 80 and English translation >= 80                     -> score = mean
  + bonus 5 if founding years agree (+-1), malus 25 if they differ by >2.
Pairs are merged greedily by decreasing score with union-find; two entries of
the same edition can never end up in the same cluster (prevents merging the
many homonymous "Min Kuo Jih Pao" of a city).

Manual overrides: config/manual_links.csv with columns entry_id,periodical_id.
Any entry listed there is forced into that cluster (use an existing P-id to
attach, or a new label such as "P_manual_001" to split).
"""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz

ROOT = Path(__file__).resolve().parents[1]
INTERIM, PROCESSED, CONFIG = ROOT / "data" / "interim", ROOT / "data" / "processed", ROOT / "config"

VARIANTS = str.maketrans({
    "靑": "青", "淸": "清", "衞": "衛", "敎": "教", "鄕": "鄉", "鎭": "鎮", "强": "強", "羣": "群",
    "眞": "真", "晋": "晉", "毎": "每", "徳": "德", "甯": "寧", "爲": "為", "衆": "眾", "竝": "並",
    "温": "溫", "滙": "匯", "峯": "峰", "綫": "線", "鷄": "雞", "台": "臺", "杲": "罘",
})
STOP = {"THE", "AND", "OF"}


def norm_zh(s):
    if not isinstance(s, str):
        return ""
    s = "".join(re.findall(r"[\u3400-\u9fff]", s)).translate(VARIANTS)
    return s if len(s) >= 2 else ""


def norm_rom(s):
    if not isinstance(s, str):
        return ""
    s = s.upper().replace("’", "'")
    s = re.sub(r"[^A-Z ]", " ", s)
    toks = [t for t in s.split() if t not in STOP]
    # frequent spelling/OCR variants of the romanisations
    rep = {"PO": "PAO", "JIH": "JIH", "WAN": "VAN", "YAT": "JIH", "SIN": "HSIN", "SHIN": "HSIN",
           "TSE": "TZE", "CHUNG": "CHUNG", "KWO": "KUO", "JAO": "PAO", "PAX": "PAO"}
    return " ".join(rep.get(t, t) for t in toks)


def main():
    df = pd.read_csv(INTERIM / "entries_harmonized.csv")
    df["k_zh"] = df.title_zh.apply(norm_zh)
    df["k_rom"] = df.title.apply(norm_rom)
    df["k_rom2"] = df.title_wg.apply(norm_rom)
    df["k_en"] = df.title_en.fillna("").str.upper().str.replace(r"[^A-Z ]", " ", regex=True)
    df["k_city"] = df.city_py.fillna(df.city_source) + "|" + df.province.fillna("")

    pairs = []
    for city, g in df.groupby("k_city"):
        rows = list(g.itertuples())
        for a in range(len(rows)):
            for b in range(a + 1, len(rows)):
                x, y = rows[a], rows[b]
                if x.year == y.year:
                    continue
                rule, score = None, 0.0
                if x.k_zh and x.k_zh == y.k_zh:
                    rule, score = "A_zh_identical", 100.0
                rs = max(fuzz.token_sort_ratio(u, v) for u in (x.k_rom, x.k_rom2) for v in (y.k_rom, y.k_rom2)
                         if u and v) if (x.k_rom or x.k_rom2) and (y.k_rom or y.k_rom2) else 0
                if rule is None and rs >= 90:
                    rule, score = "B_rom", rs
                es = fuzz.token_sort_ratio(x.k_en, y.k_en) if x.k_en.strip() and y.k_en.strip() else 0
                if rule is None and rs >= 80 and es >= 80:
                    rule, score = "C_rom+en", (rs + es) / 2
                if rule is None:
                    continue
                # Chinese titles both present but different -> strong evidence against
                if x.k_zh and y.k_zh and x.k_zh != y.k_zh and rule != "A_zh_identical":
                    if fuzz.ratio(x.k_zh, y.k_zh) < 60:
                        continue
                    score -= 10
                # same Chinese name but different language and dissimilar romanisation:
                # Chinese and foreign-language editions of one house (大美晚報 = Ta Mei Wan Pao /
                # Shanghai Evening Post) are distinct periodicals
                if rule == "A_zh_identical" and rs < 70 and x.language != y.language \
                        and "Unknown" not in (x.language, y.language):
                    continue
                if pd.notna(x.year_est) and pd.notna(y.year_est):
                    d = abs(x.year_est - y.year_est)
                    # OCR often misreads one digit (1893 -> 1833): milder malus when the
                    # Chinese title is identical
                    score += 5 if d <= 1 else (0 if d <= 2 else (-10 if rule == "A_zh_identical" else -25))
                if isinstance(x.address, str) and isinstance(y.address, str) and \
                        fuzz.token_set_ratio(x.address, y.address) >= 85:
                    score += 10
                if score >= 85:
                    pairs.append((score, rule, x.Index, y.Index))
    pairs.sort(key=lambda t: -t[0])

    parent = {i: i for i in df.index}
    years = {i: {df.at[i, "year"]} for i in df.index}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    accepted = []
    for score, rule, i, j in pairs:
        ri, rj = find(i), find(j)
        if ri == rj:
            accepted.append((score, rule, i, j, "same cluster"))
            continue
        if years[ri] & years[rj]:
            accepted.append((score, rule, i, j, "rejected: edition conflict"))
            continue
        parent[rj] = ri
        years[ri] |= years.pop(rj)
        accepted.append((score, rule, i, j, "merged"))

    roots = {i: find(i) for i in df.index}
    # stable ids ordered by first appearance
    order = {}
    for i in df.sort_values(["year", "entry_id"]).index:
        r = roots[i]
        if r not in order:
            order[r] = f"P{len(order) + 1:04d}"
    df["periodical_id"] = [order[roots[i]] for i in df.index]

    man = CONFIG / "manual_links.csv"
    if man.exists():
        m = pd.read_csv(man).dropna()
        if m.empty:
            m = None
    if man.exists() and m is not None:
        df.loc[df.entry_id.isin(m.entry_id), "periodical_id"] = df.entry_id.map(dict(m.values))
        print(f"  applied {len(m)} manual overrides")

    cand = pd.DataFrame([{
        "score": round(s, 1), "rule": r, "decision": dec,
        "entry_a": df.at[i, "entry_id"], "entry_b": df.at[j, "entry_id"], "city": df.at[i, "k_city"],
        "title_a": df.at[i, "title"], "title_b": df.at[j, "title"],
        "zh_a": df.at[i, "title_zh"], "zh_b": df.at[j, "title_zh"],
        "est_a": df.at[i, "year_est"], "est_b": df.at[j, "year_est"]} for s, r, i, j, dec in accepted])

    # QA flags
    q = []
    for _, r in df.iterrows():
        f = []
        if str(r.source).startswith("OCR only"):
            f.append("OCR-only")
            if pd.isna(r.address) and pd.isna(r.page_nbr_min):
                f.append("possible OCR noise")
        if pd.notna(r.circulation) and r.circulation > 300_000:
            f.append("implausible circulation (check source)")
        if isinstance(r.inferred, str) and r.inferred:
            f.append("inferred: " + r.inferred.strip(";").replace(";", ", "))
        q.append("; ".join(f))
    df["qa_flags"] = q

    PROCESSED.mkdir(parents=True, exist_ok=True)
    out = df.drop(columns=[c for c in df.columns if c.startswith("k_")] + ["source_url"], errors="ignore")
    out.to_csv(PROCESSED / "entries.csv", index=False)
    cand.to_csv(PROCESSED / "link_candidates.csv", index=False)

    # one row per periodical
    def first(s):
        s = s.dropna()
        return s.iloc[0] if len(s) else None
    per = (out.sort_values("year", ascending=False).groupby("periodical_id").agg(
        title=("title", first), title_zh=("title_zh", first), title_en=("title_en", first),
        city_py=("city_py", first), province=("province", first), language=("language", first),
        periodicity=("periodicity", first), year_est=("year_est", "min"),
        editions=("year", lambda s: ",".join(str(int(y)) for y in sorted(set(s)))),
        n_editions=("year", "nunique"), max_circulation=("circulation", "max")).reset_index())
    per.to_csv(PROCESSED / "periodicals.csv", index=False)
    print(f"  {len(out)} entries -> {len(per)} periodicals; "
          f"{(per.n_editions > 1).sum()} appear in 2+ editions, {(per.n_editions == 4).sum()} in all four")
    print(per.n_editions.value_counts().sort_index().to_string())


if __name__ == "__main__":
    main()
