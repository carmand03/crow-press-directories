import pandas as pd
import streamlit as st

from lib import YEAR_COLORS, load_ads, load_entries, page_image, sidebar_filters

st.title("Periodical in context")
all_e = load_entries()
df = sidebar_filters(all_e)

# choose among periodicals of the filtered set
per = (df.sort_values("year", ascending=False).drop_duplicates("periodical_id")
       .assign(label=lambda d: d.title.fillna("?") + "  " + d.title_zh.fillna("") + "  — " + d.city_py
               + "  [" + d.periodical_id + "]")
       .sort_values("label"))
if per.empty:
    st.warning("No periodical matches the filters.")
    st.stop()
ids = per.periodical_id.tolist()
default = st.session_state.get("sel_periodical")
if default not in ids:   # showcase: most-listed, largest periodical of the current selection
    best = (df.groupby("periodical_id").agg(n=("year", "nunique"), c=("circulation", "max"))
            .sort_values(["n", "c"], ascending=False))
    default = best.index[0]
idx = ids.index(default) if default in ids else 0
pid = st.selectbox(f"Periodical ({len(ids):,} matching the filters — type to search)", ids, index=idx,
                   format_func=dict(zip(per.periodical_id, per.label)).get)
st.session_state["sel_periodical"] = pid

rows = all_e[all_e.periodical_id == pid].sort_values("year")
head = rows.iloc[-1]
st.subheader(f"{head.title}  {head.title_zh if isinstance(head.title_zh, str) else ''}")
st.markdown(f"**{head.city_py}** ({head.province}) · {head.language} · {head.periodicity} · "
            f"listed in **{', '.join(map(str, rows.year.unique()))}**")

# timeline of editions
cols = st.columns(4)
for i, y in enumerate([1931, 1933, 1935, 1937]):
    r = rows[rows.year == y]
    with cols[i]:
        st.markdown(f"<div style='border-top:4px solid {YEAR_COLORS[y]};padding-top:4px'><b>{y}</b></div>",
                    unsafe_allow_html=True)
        if r.empty:
            st.caption("not listed")
        else:
            r = r.iloc[0]
            circ = f"{r.circulation:,.0f}" if pd.notna(r.circulation) else "–"
            pages = f"{r.page_nbr_avg:.0f}" if pd.notna(r.page_nbr_avg) else "–"
            size = f"{r.page_x:g}×{r.page_y:g} in" if pd.notna(r.page_x) and pd.notna(r.page_y) else "–"
            st.markdown(f"Circulation **{circ}**  \nPages **{pages}** · {size}  \nFormat {r.format}  \n"
                        f"Est. {r.year_est:.0f}" if pd.notna(r.year_est) else
                        f"Circulation **{circ}**  \nPages **{pages}** · {size}  \nFormat {r.format}")

st.markdown("#### Entries")
show = ["year", "entry_id", "title", "title_wg", "title_en", "title_zh", "address", "year_est", "circulation",
        "audited", "page_nbr_avg", "page_x", "page_y", "col_nbr", "format", "publisher_name", "source",
        "pdf_page", "qa_flags"]
tab = rows[[c for c in show if c in rows]].copy()
for c in ("year_est", "circulation", "page_nbr_avg", "col_nbr", "pdf_page"):
    if c in tab:
        fmt = "{:,.0f}" if c == "circulation" else "{:.0f}"
        tab[c] = tab[c].map(lambda v, f=fmt: f.format(v) if pd.notna(v) else None)
tab = tab.set_index("year").T
tab.columns = [str(c) for c in tab.columns]
st.dataframe(tab.astype(str).replace({"None": "", "nan": ""}), width="stretch")

for _, r in rows.iterrows():
    with st.expander(f"{r.year} — page {int(r.pdf_page) if pd.notna(r.pdf_page) else '?'} — {r.title}",
                     expanded=len(rows) == 1):
        c1, c2 = st.columns([3, 2])
        img = page_image(r.year, r.pdf_page)
        with c1:
            if img:
                st.image(str(img), width="stretch",
                         caption=f"Newspaper Directory of China, {r.year}, PDF page {int(r.pdf_page)}")
            else:
                st.caption("No page image available.")
        with c2:
            if isinstance(r.notice, str):
                kind = "Publisher's notice" if r.notice_type == "labelled" else "Self-description"
                st.markdown(f"**{kind}** *(OCR text)*")
                st.markdown(f"> {r.notice}")
            if isinstance(r.raw_block, str):
                st.markdown("**OCR block**")
                st.code(r.raw_block, language=None)
            if isinstance(r.qa_flags, str) and r.qa_flags:
                st.warning(r.qa_flags)
ads = load_ads()
ads = ads[ads.periodical_ids.fillna("").str.split(";").apply(lambda l: pid in l)]
if len(ads):
    st.markdown("#### Advertisement pages promoting this periodical")
    st.caption("From 1935 onward, self-descriptions were mostly printed as paid full-page advertisements.")
    for _, a in ads.iterrows():
        with st.expander(f"{a.year} — PDF page {a.pdf_page}"):
            c1, c2 = st.columns([3, 2])
            img = page_image(a.year, a.pdf_page)
            if img:
                c1.image(str(img), width="stretch")
            c2.markdown("*OCR text*")
            c2.text(a.text)
st.caption("Something wrong with this grouping? Add a line `entry_id,periodical_id` to "
           "`config/manual_links.csv` and rerun the pipeline.")
