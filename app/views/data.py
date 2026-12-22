import pandas as pd
import streamlit as st

from lib import DATA, ROOT, load_entries, load_periodicals

st.title("Data & method")
e, p = load_entries(), load_periodicals()

t1, t2, t3, t4 = st.tabs(["Quality by edition", "Cross-edition links", "Downloads", "Method"])
with t1:
    q = e.groupby("year").agg(
        entries=("entry_id", "size"),
        curated=("source", lambda s: s.eq("curated table").sum()),
        csv_ocr=("source", lambda s: s.eq("csv + OCR").sum()),
        ocr_only=("source", lambda s: s.str.startswith("OCR only").sum()),
        csv_only=("source", lambda s: s.str.startswith("csv only").sum()),
        linked_to_ocr=("ocr_id", lambda s: s.notna().sum()),
        notices=("notice", lambda s: s.notna().sum()),
        with_zh_title=("title_zh", lambda s: s.notna().sum()),
        with_est=("year_est", lambda s: s.notna().sum()),
        with_circ=("circulation", lambda s: s.notna().sum()),
        inferred_any=("inferred", lambda s: s.fillna("").ne("").sum()),
    ).reset_index()
    st.dataframe(q, hide_index=True, width="stretch")
    st.markdown("""
- **curated** – rows of the hand-cleaned table (1931, 1935); **csv_ocr** – 1937 csv rows aligned with an OCR
  block; **ocr_only** – blocks found by the parser but absent from the table (1933 entirely; for 1937 these
  are mostly genuine omissions of the csv, with a few advertisement fragments flagged *possible OCR noise*).
- **notices** – free-text self-descriptions recovered from the OCR. They are frequent in 1931–1933; from 1935
  onwards publishers moved this promotional text to paid advertisement pages, so few entries carry one.
- **inferred** – language/periodicity guessed from the title when the section header was not read, and
  format predicted from page size (decision tree trained on the curated editions).
""")
    flags = e.qa_flags.fillna("").str.split("; ").explode()
    st.dataframe(flags[flags != ""].value_counts().rename_axis("flag").reset_index(name="entries"),
                 hide_index=True)

with t2:
    st.markdown("Entries are grouped into periodicals when they are in the same city, in different editions, and "
                "share the same Chinese title (variant characters folded) or a very similar romanised title "
                "(and English translation), with founding years compatible. Review the decisions below; "
                "fix errors in `config/manual_links.csv`.")
    lc = pd.read_csv(DATA / "link_candidates.csv")
    dec = st.multiselect("Decision", sorted(lc.decision.unique()), default=["merged"])
    rule = st.multiselect("Rule", sorted(lc.rule.unique()))
    v = lc[lc.decision.isin(dec) if dec else lc.decision.notna()]
    if rule:
        v = v[v.rule.isin(rule)]
    smax = st.slider("Show pairs with score ≤", 85, 110, 110)
    st.dataframe(v[v.score <= smax].sort_values("score"), hide_index=True, width="stretch", height=420)
    st.bar_chart(p.n_editions.value_counts().sort_index(), x_label="Number of editions", y_label="Periodicals")

with t3:
    for f, lab in [("entries.csv", "All entries (one row per directory entry)"),
                   ("periodicals.csv", "Periodicals (one row per linked periodical)"),
                   ("link_candidates.csv", "Linking decisions"),
                   ("title_tokens.csv", "Segmented title words")]:
        st.download_button(lab, (DATA / f).read_bytes(), f, "text/csv", key=f)
    st.markdown("Field definitions: see `docs/DATA_DICTIONARY.md` in the repository.")

with t4:
    st.markdown((ROOT / "docs" / "METHOD.md").read_text(encoding="utf-8"))
