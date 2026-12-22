"""Shared helpers: data loading, faceted sidebar filters, small UI utilities."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed"
CONFIG = ROOT / "config"
PAGES = ROOT / "app" / "static" / "pages"

PALETTE = ["#2a6f97", "#c8553d", "#588157", "#e09f3e", "#6d597a", "#3d5a80", "#9e2a2b", "#7f7f7f",
           "#a3b18a", "#b56576"]
YEAR_COLORS = {1931: "#2a6f97", 1933: "#e09f3e", 1935: "#588157", 1937: "#c8553d"}


@st.cache_data
def load_entries() -> pd.DataFrame:
    df = pd.read_csv(DATA / "entries.csv")
    df["year"] = df.year.astype(int)
    for c in ("language", "periodicity", "format", "province", "city_py"):
        df[c] = df[c].fillna("Unknown")
    if "periodical_name" not in df:      # data built before step 04b existed
        df["periodical_name"] = df.title
    df["periodical_name"] = df.periodical_name.fillna(df.title)
    df["search_blob"] = (df[["periodical_name", "title", "title_wg", "title_en", "title_zh", "title_py", "publisher_name",
                             "address"]].fillna("").astype(str).agg(" ".join, axis=1).str.lower())
    df["notice_blob"] = df.notice.fillna("").str.lower()
    return df


@st.cache_data
def load_periodicals() -> pd.DataFrame:
    return pd.read_csv(DATA / "periodicals.csv")


@st.cache_data
def load_tokens() -> pd.DataFrame:
    return pd.read_csv(DATA / "title_tokens.csv")


@st.cache_data
def load_ads() -> pd.DataFrame:
    f = DATA / "ad_pages.csv"
    return pd.read_csv(f) if f.exists() else pd.DataFrame(columns=["year", "pdf_page", "text", "periodical_ids"])


@st.cache_data
def load_csv(name: str) -> pd.DataFrame:
    p = CONFIG / name if (CONFIG / name).exists() else DATA / name
    return pd.read_csv(p)


# ----------------------------------------------------------------------------
# faceted filters
# ----------------------------------------------------------------------------
FACETS = [  # (column, label)
    ("year", "Directory (edition)"),
    ("language", "Language"),
    ("periodicity", "Periodicity"),
    ("format", "Format"),
    ("province", "Province"),
    ("city_py", "City"),
]


def _apply(df, sel: dict, skip: str | None = None) -> pd.DataFrame:
    m = pd.Series(True, index=df.index)
    for col, vals in sel.items():
        if col == skip or col.startswith("_"):
            continue
        if vals:
            m &= df[col].isin(vals)
    q = sel.get("_query", "")
    if q and skip != "_query":
        terms = [t for t in q.lower().split() if t]
        blob = df.search_blob + (" " + df.notice_blob if sel.get("_in_notice") else "")
        for t in terms:
            m &= blob.str.contains(t, regex=False)
    lo, hi = sel.get("_est", (None, None))
    if lo is not None and skip != "_est":
        est = df.year_est
        keep_na = sel.get("_est_keep_na", True)
        m &= ((est >= lo) & (est <= hi)) | (est.isna() & keep_na)
    if sel.get("_linked_only") and skip != "_linked_only":
        m &= df.n_editions_periodical > 1
    if sel.get("_curated_only"):
        m &= ~df.source.str.contains("provisional|OCR only", na=False)
    return df[m]


def sidebar_filters(df: pd.DataFrame) -> pd.DataFrame:
    """Draw the sidebar and return the filtered frame. Every option shows the
    number of entries it would yield given the *other* active filters."""
    if "n_editions_periodical" not in df:
        df["n_editions_periodical"] = df.groupby("periodical_id").year.transform("nunique")
    st.sidebar.markdown("### Search & filter")
    sel: dict = {}
    sel["_query"] = st.sidebar.text_input("Keyword (title, translation, 中文, publisher, address)",
                                          key="f_query", placeholder="e.g. shun pao, 日報, evening")
    sel["_in_notice"] = st.sidebar.checkbox("Also search publishers' notices", key="f_notice")
    # current selections from session state (needed to compute counts for the others)
    for col, _ in FACETS:
        sel[col] = st.session_state.get(f"f_{col}", [])
    yr = (int(df.year_est.min()), int(df.year_est.max()))
    sel["_est"] = st.session_state.get("f_est", yr)
    sel["_est_keep_na"] = st.session_state.get("f_est_na", True)
    sel["_curated_only"] = st.session_state.get("f_cur", False)

    for col, label in FACETS:
        sub = _apply(df, sel, skip=col)
        counts = sub[col].value_counts()
        opts = sorted(set(df[col].unique()), key=lambda v: (-counts.get(v, 0), str(v)))
        if col == "year":
            opts = sorted(opts)
        current = [v for v in st.session_state.get(f"f_{col}", []) if v in opts]
        st.session_state[f"f_{col}"] = current
        st.sidebar.multiselect(f"{label}", opts, key=f"f_{col}",
                               format_func=lambda v, c=counts: f"{v} ({c.get(v, 0)})",
                               placeholder=f"All ({len(sub)})")
    st.session_state.setdefault("f_est", yr)
    st.session_state.setdefault("f_est_na", True)
    st.sidebar.slider("Year of establishment", yr[0], yr[1], key="f_est")
    st.sidebar.checkbox("Keep entries with unknown founding year", key="f_est_na")
    st.sidebar.checkbox("Exclude provisional / OCR-only rows", key="f_cur")
    for col, _ in FACETS:
        sel[col] = st.session_state.get(f"f_{col}", [])
    sel["_est"] = st.session_state["f_est"]
    sel["_est_keep_na"] = st.session_state["f_est_na"]
    sel["_curated_only"] = st.session_state["f_cur"]
    out = _apply(df, sel)
    st.sidebar.markdown(f"**{len(out):,}** entries · **{out.periodical_id.nunique():,}** periodicals")
    if st.sidebar.button("Reset filters"):
        for k in list(st.session_state):
            if k.startswith("f_"):
                del st.session_state[k]
        st.rerun()
    st.sidebar.caption("Counts in brackets = entries matching all *other* filters.")
    return out


def page_image(year: int, pdf_page) -> Path | None:
    if pd.isna(pdf_page):
        return None
    p = PAGES / str(year) / f"p{int(pdf_page):03d}.jpg"
    return p if p.exists() else None

