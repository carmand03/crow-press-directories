"""Step 3 - Build one harmonised table of directory entries (all editions).

Inputs
  data/raw/Crow_dash_clean_vf.xls      curated 1931 + 1935 (sheet Crow_dash_bind)
  data/raw/crow_1937.csv               partially cleaned 1937 extraction
  data/interim/ocr_entries_<y>.csv     parsed OCR blocks (step 2)
  config/cities.csv, config/provinces.csv

Output
  data/interim/entries_harmonized.csv

Strategy per edition
  1931, 1935  curated table is the reference. Each row is linked to its OCR
              block (same PDF page +-1, fuzzy title match) to recover the
              free-text notice and the raw block.
  1937        the cleaned CSV has no city/section/page: it is aligned to the
              OCR blocks (both are in document order) with a global sequence
              alignment; the CSV values win, the OCR adds city, language,
              periodicity, page and notice. OCR blocks missing from the CSV
              are kept and flagged.
  1933        no table exists yet: OCR parse only, flagged "provisional".
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd
from rapidfuzz import fuzz

ROOT = Path(__file__).resolve().parents[1]
RAW, INTERIM, CONFIG = ROOT / "data" / "raw", ROOT / "data" / "interim", ROOT / "config"

CITIES = pd.read_csv(CONFIG / "cities.csv")
PROV = dict(pd.read_csv(CONFIG / "provinces.csv").values)


def norm_title(s) -> str:
    if not isinstance(s, str):
        return ""
    s = s.upper()
    s = re.sub(r"\bTHE\b", " ", s)
    s = re.sub(r"[^A-Z ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def sim(a, b) -> float:
    a, b = norm_title(a), norm_title(b)
    if not a or not b:
        return 0.0
    return max(fuzz.ratio(a, b), fuzz.token_sort_ratio(a, b))


# ----------------------------------------------------------------------------
def city_lookup(city_source, province_raw=None):
    """Resolve an OCR city header (+ '(Province of X)') to the gazetteer row."""
    if not isinstance(city_source, str):
        return None
    cand = CITIES[CITIES.City_source.str.upper() == city_source.upper()]
    if len(cand) > 1 and isinstance(province_raw, str):
        p = PROV.get(re.sub(r"[^A-Za-z]", "", province_raw.split()[0]).title())
        if p is not None:
            c2 = cand[cand.Province == p]
            if len(c2):
                cand = c2
    return cand.iloc[0] if len(cand) else None


def add_geo_from_source(df):
    out = []
    for _, r in df.iterrows():
        g = city_lookup(r.city_source, r.get("province_source"))
        out.append({"city_py": g.City_Py if g is not None else None,
                    "city_zh": g.City_zh if g is not None else None,
                    "province": g.Province if g is not None else None})
    return pd.concat([df.reset_index(drop=True), pd.DataFrame(out)], axis=1)


# ----------------------------------------------------------------------------
def link_ocr(base: pd.DataFrame, ocr: pd.DataFrame, page_col="pdf_page", titles=("title",)):
    """Greedy page-constrained fuzzy matching of curated rows to OCR blocks."""
    pairs = []
    for i, r in base.iterrows():
        cand = ocr[(ocr.pdf_page - r[page_col]).abs() <= 1]
        for j, o in cand.iterrows():
            s = max(sim(r[t], o.title_raw) for t in titles if isinstance(r[t], str)) if any(
                isinstance(r[t], str) for t in titles) else 0
            s2 = max([sim(r[t], o.title_rom) for t in titles if isinstance(r[t], str)] or [0])
            score = max(s, s2) - 3 * abs(o.pdf_page - r[page_col])
            if score >= 70:
                pairs.append((score, i, j))
    pairs.sort(reverse=True)
    used_i, used_j, m = set(), set(), {}
    for s, i, j in pairs:
        if i in used_i or j in used_j:
            continue
        used_i.add(i); used_j.add(j); m[i] = (j, s)
    return m


def curated(year: int) -> pd.DataFrame:
    d = pd.read_excel(RAW / "Crow_dash_clean_vf.xls", sheet_name="Crow_dash_bind")
    d = d[d.Year == year].reset_index(drop=True)
    d["pdf_page"] = d.Anno_id.str.extract(r"/canvas/p(\d+)/")[0].astype(float)
    # In the 1931 sheet the declared figure sits in Circulation_std (column shift);
    # in 1935 Circulation_avrg holds the mean of ranges. Fall back on _std and
    # correct obvious typos (avrg >= 20 x declared value, e.g. 10,000,000 for 100,000).
    std = pd.to_numeric(d.Circulation_std, errors="coerce")
    circ = d.Circulation_avrg.where(d.Circulation_avrg.notna(), std)
    typo = (d.Circulation_avrg.notna() & std.notna() & (d.Circulation_avrg >= 20 * std))
    circ = circ.where(~typo, std)
    if typo.any():
        print(f"  {year}: corrected {typo.sum()} circulation typo(s): {d.loc[typo, 'Title_all'].tolist()}")
    out = pd.DataFrame({
        "year": year, "source": "curated table",
        "city_source": d.City_source.str.replace(r"\d+$", "", regex=True), "city_py": d.City_Py,
        "city_zh": d.City_zh, "province": d.Province,
        "title": d.Title_all, "title_wg": d.Title_wg, "title_en": d.Title_eng, "title_zh": d.Title_zh,
        "title_py": d.Title_py, "year_est": d.Year_est, "language": d.Language,
        "periodicity": d.Periodicity, "format": d.Format,
        "page_nbr_min": d.Page_nbr_min, "page_nbr_max": d.Page_nbr_max, "page_nbr_avg": d.Page_nbr_avrg,
        "page_x": pd.to_numeric(d.Page_x, errors="coerce"), "page_y": d.Page_y,
        "col_nbr": d.Col_nbr_avrg, "circulation": circ,
        "audited": d.Audited, "publisher_name": d.Publisher_name, "publisher_type": d.Publisher_type,
        "nationality": d.Nationality, "editor": d.Editor, "address": d.Address,
        "pdf_page": d.pdf_page, "source_url": d.Anno_id,
    })
    ocr = pd.read_csv(INTERIM / f"ocr_entries_{year}.csv")
    m = link_ocr(out, ocr, titles=("title", "title_wg", "title_en"))
    for col in ("notice", "notice_type", "ocr_id", "raw_block", "ocr_score"):
        out[col] = None
    out["inferred"] = ""
    for i, (j, s) in m.items():
        o = ocr.loc[j]
        out.loc[i, ["notice", "notice_type", "ocr_id", "raw_block", "ocr_score"]] = [
            o.notice, o.notice_type, o.ocr_id, o.raw_block, s]
        # complete fields left empty in the curated table from the OCR block
        if pd.isna(out.at[i, "address"]) and isinstance(o.address, str):
            out.at[i, "address"] = o.address
            out.at[i, "inferred"] += "address from OCR;"
        if pd.isna(out.at[i, "year_est"]) and pd.notna(o.year_est):
            out.at[i, "year_est"] = o.year_est
            out.at[i, "inferred"] += "est. year from OCR;"
    print(f"  {year}: {len(out)} curated rows, {len(m)} linked to OCR blocks "
          f"({out.notice.notna().sum()} notices recovered)")
    return out


# ----------------------------------------------------------------------------
def align(a: list[str], b: list[str], gap=-0.4):
    """Needleman-Wunsch on title similarity (0..1). Returns list of (i|None, j|None)."""
    n, m = len(a), len(b)
    S = np.zeros((n + 1, m + 1)); T = np.zeros((n + 1, m + 1), dtype=np.int8)
    S[:, 0] = gap * np.arange(n + 1); S[0, :] = gap * np.arange(m + 1)
    T[1:, 0] = 1; T[0, 1:] = 2
    for i in range(1, n + 1):
        ai = a[i - 1]
        for j in range(1, m + 1):
            s = sim(ai, b[j - 1]) / 100.0
            s = s if s >= 0.6 else -1.0
            c = (S[i - 1, j - 1] + s, S[i - 1, j] + gap, S[i, j - 1] + gap)
            k = int(np.argmax(c)); S[i, j] = c[k]; T[i, j] = k
    i, j, path = n, m, []
    while i > 0 or j > 0:
        k = T[i, j]
        if i > 0 and j > 0 and k == 0:
            path.append((i - 1, j - 1)); i -= 1; j -= 1
        elif i > 0 and (j == 0 or k == 1):
            path.append((i - 1, None)); i -= 1
        else:
            path.append((None, j - 1)); j -= 1
    return path[::-1]


def edition_1937() -> pd.DataFrame:
    csv = pd.read_csv(RAW / "crow_1937.csv")
    ocr = pd.read_csv(INTERIM / "ocr_entries_1937.csv")
    path = align(csv.name.tolist(), ocr.title_rom.fillna("").tolist())
    rows = []
    for i, j in path:
        c = csv.loc[i] if i is not None else None
        o = ocr.loc[j] if j is not None else None
        if o is not None and c is None and not (isinstance(o.published, str) or isinstance(o.pages, str)):
            continue   # OCR noise (advertisement pages etc.)
        if c is not None and o is not None and sim(c["name"], o.title_rom) < 60:
            rows.append((c, None)); rows.append((None, o)); continue
        rows.append((c, o))
    out = []
    for c, o in rows:
        pub = c.publisher if c is not None else (o.published if o is not None else None)
        r = {
            "year": 1937,
            "source": ("csv + OCR" if c is not None and o is not None else
                       "csv only (no OCR match)" if c is not None else "OCR only (missing from csv)"),
            "city_source": o.city_source if o is not None else None,
            "province_source": o.province_source if o is not None else None,
            "title": (c["name"] if c is not None else o.title_rom),
            "title_en": (c.name_en if c is not None and isinstance(c.name_en, str) else
                         o.title_en if o is not None else None),
            "title_zh": (c.name_zh if c is not None and isinstance(c.name_zh, str) else
                         o.title_zh if o is not None else None),
            "language": o.language if o is not None else None,
            "periodicity": o.periodicity if o is not None else None,
            "pages_txt": (c.pages if c is not None and isinstance(c.pages, str) else
                          o.pages if o is not None else None),
            "columns_txt": (c.columns if c is not None and isinstance(c.columns, str) else
                            o.columns if o is not None else None),
            "circulation_txt": (c.circulation if c is not None and isinstance(c.circulation, str)
                                else o.circulation_txt if o is not None else None),
            "subscription": c.subscription if c is not None else (o.subscription if o is not None else None),
            "published": pub,
            "pdf_page": o.pdf_page if o is not None else None,
            "notice": o.notice if o is not None else None,
            "notice_type": o.notice_type if o is not None else None,
            "ocr_id": o.ocr_id if o is not None else None,
            "raw_block": o.raw_block if o is not None else None,
        }
        out.append(r)
    df = pd.DataFrame(out)
    # carry city / section forward for csv rows without OCR match (document order)
    for col in ("city_source", "province_source", "language", "periodicity", "pdf_page"):
        df[col] = df[col].ffill()
    df = finish_from_text(df)
    print(f"  1937: {len(df)} rows ({df.source.value_counts().to_dict()})")
    return df


def edition_1933() -> pd.DataFrame:
    ocr = pd.read_csv(INTERIM / "ocr_entries_1933.csv")
    df = ocr.rename(columns={"title_rom": "title", "pages": "pages_txt", "columns": "columns_txt"})
    df["source"] = "OCR only (provisional)"
    df = finish_from_text(df)
    print(f"  1933: {len(df)} rows (provisional)")
    return df


def finish_from_text(df: pd.DataFrame) -> pd.DataFrame:
    """Derive numeric fields for OCR-based editions with the step-2 parsers."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("p2", ROOT / "pipeline" / "02_parse_entries.py")
    p2 = importlib.util.module_from_spec(spec); spec.loader.exec_module(p2)
    pg = df.pages_txt.apply(lambda t: p2.parse_pages(t if isinstance(t, str) else None))
    df["page_nbr_min"] = [x[0] for x in pg]; df["page_nbr_max"] = [x[1] for x in pg]
    df["page_x"] = [x[2] for x in pg]; df["page_y"] = [x[3] for x in pg]
    df["page_nbr_avg"] = df[["page_nbr_min", "page_nbr_max"]].mean(axis=1)
    df["circulation"] = df.circulation_txt.apply(lambda t: p2.parse_circulation(t) if isinstance(t, str) else None)
    df["audited"] = df.circulation_txt.apply(
        lambda t: None if not isinstance(t, str) else "Audited" if re.search(r"audit|certif|net paid", t, re.I)
        else "Publisher's statement" if re.search(r"publisher", t, re.I) else None)
    df["year_est"] = df.published.apply(lambda t: p2.parse_est(t) if isinstance(t, str) else None)
    def addr(t):
        if not isinstance(t, str):
            return None
        a = p2.parse_address(t)
        if a is None and not re.match(r"\s*(Pub|by\b|the\b)", t, re.I):   # 1937 csv: "Sze Min Road; Est. 1928."
            a = re.split(r";|\bEst\b|,\s*every\b", t)[0].strip(" .,;") or None
        return a
    df["address"] = df.published.apply(addr)
    df["col_nbr"] = df.columns_txt.apply(
        lambda t: next((p2.WORDNUM[w] for w in re.findall(r"[a-z]+", str(t).lower()) if w in p2.WORDNUM), None)
        if isinstance(t, str) else None)
    df = add_geo_from_source(df)
    # infer missing language/periodicity from the title (flagged)
    df["inferred"] = ""
    rom = df.title.fillna("").str.upper()
    miss_l = df.language.isna()
    df.loc[miss_l & (df.title_zh.notna() | rom.str.contains(r"\bPAO\b|\bPO\b|JIH|KAN\b")), "language"] = "Chinese"
    df.loc[miss_l & df.language.notna(), "inferred"] += "language;"
    miss_p = df.periodicity.isna()
    rules = [(r"JIH PAO|DAILY|YAT PO|VAN PAO|WU PAO", "Daily"), (r"CHOW KAN|CHOW PAO|WEEKLY", "Weekly"),
             (r"YUEH KAN|YUH KAN|MONTHLY|YUEH PAO", "Monthly")]
    for pat, per in rules:
        sel = df.periodicity.isna() & rom.str.contains(pat)
        df.loc[sel, "periodicity"] = per
    df.loc[miss_p & df.periodicity.notna(), "inferred"] += "periodicity;"
    return df


# ----------------------------------------------------------------------------
def infer_format(df: pd.DataFrame) -> pd.DataFrame:
    """Format (Broadsheet / Compact / Octavo) is a curated category in 1931-35.
    For 1933/1937 it is predicted from page size + periodicity with a small
    decision tree trained on the curated editions (accuracy printed)."""
    from sklearn.model_selection import cross_val_score
    from sklearn.tree import DecisionTreeClassifier
    X = lambda d: np.c_[d.page_x.fillna(-1), d.page_y.fillna(-1),
                        d.periodicity.isin(["Daily", "Tabloid", "Semi-weekly", "Biweekly"]).astype(int)]
    train = df[df.format.notna() & df.page_x.notna()]
    clf = DecisionTreeClassifier(max_depth=4, random_state=0)
    acc = cross_val_score(clf, X(train), train.format, cv=5).mean()
    clf.fit(X(train), train.format)
    sel = df.format.isna() & df.page_x.notna() & df.page_y.notna()
    df.loc[sel, "format"] = clf.predict(X(df[sel]))
    df.loc[sel, "inferred"] = df.loc[sel, "inferred"].fillna("") + "format;"
    print(f"  format model: 5-fold accuracy {acc:.2f}; {sel.sum()} formats inferred")
    return df


def main():
    print("Harmonising editions")
    parts = [curated(1931), edition_1933(), curated(1935), edition_1937()]
    df = pd.concat(parts, ignore_index=True)
    df["inferred"] = df["inferred"].fillna("")
    df = infer_format(df)
    # geo
    geo = CITIES.drop_duplicates(["City_Py", "Province"])[["City_Py", "Province", "lat", "lon"]]
    df = df.merge(geo, left_on=["city_py", "province"], right_on=["City_Py", "Province"], how="left"
                  ).drop(columns=["City_Py", "Province"])
    df["page_surface"] = df.page_x * df.page_y
    df["age"] = df.year - df.year_est
    df.loc[(df.age < 0) | (df.age > 120), ["year_est", "age"]] = np.nan
    df.insert(0, "entry_id", [f"{y}-{i:04d}" for y, i in zip(df.year, df.groupby("year").cumcount())])
    keep = ["entry_id", "year", "source", "city_source", "city_py", "city_zh", "province", "lat", "lon",
            "title", "title_wg", "title_en", "title_zh", "title_py", "year_est", "age", "language",
            "periodicity", "format", "page_nbr_min", "page_nbr_max", "page_nbr_avg", "page_x", "page_y",
            "page_surface", "col_nbr", "circulation", "audited", "publisher_name", "publisher_type",
            "nationality", "editor", "address", "subscription", "notice", "notice_type", "pdf_page",
            "source_url", "ocr_id", "raw_block", "inferred"]
    df = df[[c for c in keep if c in df.columns]]
    df.to_csv(INTERIM / "entries_harmonized.csv", index=False)
    print(df.groupby("year").agg(n=("entry_id", "size"), cities=("city_py", "nunique"),
                                 no_city=("city_py", lambda s: s.isna().sum()),
                                 notices=("notice", lambda s: s.notna().sum())))


if __name__ == "__main__":
    main()
