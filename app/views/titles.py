import streamlit as st

from lib import load_entries, sidebar_filters

st.title("Titles")
df = sidebar_filters(load_entries())
st.caption(f"{len(df):,} entries · {df.periodical_id.nunique():,} periodicals. Click a column header to sort. "
           "Select a row and open **Periodical in context** to see the page.")

cols_default = ["year", "periodical_name", "title", "title_zh", "title_en", "city_py", "province", "language", "periodicity",
                "format", "year_est", "circulation", "page_nbr_avg", "page_x", "page_y", "pdf_page",
                "periodical_id", "notice"]
all_cols = [c for c in df.columns if c not in ("search_blob", "notice_blob", "raw_block", "n_editions_periodical", "source_url")]
cols = st.multiselect("Columns", all_cols, default=[c for c in cols_default if c in all_cols])

view = df[cols].sort_values(["year", "city_py", "title"] if {"year", "city_py", "title"} <= set(cols) else cols[:1])
ev = st.dataframe(
    view, hide_index=True, width="stretch", height=620, on_select="rerun", selection_mode="single-row",
    column_config={
        "year": st.column_config.NumberColumn("Edition", format="%d"),
        "year_est": st.column_config.NumberColumn("Est.", format="%d"),
        "circulation": st.column_config.NumberColumn("Circulation", format="%d"),
        "page_nbr_avg": st.column_config.NumberColumn("Pages", format="%.0f"),
        "pdf_page": st.column_config.NumberColumn("PDF p.", format="%d"),
        "notice": st.column_config.TextColumn("Publisher's notice", width="large"),
        "periodical_name": "Periodical (canonical name)",
        "title_zh": "中文 (as printed)", "title": "Title (as printed)", "title_en": "English", "city_py": "City",
        "province": "Province", "language": "Language", "periodicity": "Periodicity", "format": "Format",
        "page_x": st.column_config.NumberColumn("Width (in)", format="%.1f"),
        "page_y": st.column_config.NumberColumn("Height (in)", format="%.1f"),
        "periodical_id": "Periodical", "qa_flags": "QA flags", "source": "Data source",
    })
rows = ev.selection.rows if ev and ev.selection else []
if rows:
    r = view.iloc[rows[0]]
    pid = df.loc[view.index[rows[0]], "periodical_id"]
    st.session_state["sel_periodical"] = pid
    st.info(f"Selected **{df.loc[view.index[rows[0]], 'periodical_name']}** ({pid}).")
    st.page_link("views/periodical.py", label="Open in *Periodical in context* →", icon="🔎")

st.download_button("Download filtered entries (CSV)",
                   df.drop(columns=["search_blob", "notice_blob", "source_url"], errors="ignore").to_csv(index=False).encode("utf-8"),
                   "crow_entries_filtered.csv", "text/csv")
