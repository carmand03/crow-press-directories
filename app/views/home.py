import pandas as pd
import streamlit as st

from lib import load_csv, load_entries, load_periodicals

st.title("The Chinese Newscape, 1931-1937")
st.markdown(
    "An interactive edition of the four **Newspaper Directories of China (including Hongkong)** "
    "published in Shanghai by the advertising agency **Carl Crow, Inc.** in 1931, 1933, 1935 and 1937. "
    "Compiled for advertisers, the directories list, city by city, the periodicals published in China "
    "with their address, founding year, size, number of pages and columns, circulation and, for some, "
    "a self-description supplied by the publisher. Read together, they offer a rare serial snapshot of "
    "the Chinese press landscape in the decade before the war.")

e, p = load_entries(), load_periodicals()
c = st.columns(4)
c[0].metric("Directory entries", f"{len(e):,}")
c[1].metric("Distinct periodicals", f"{len(p):,}")
c[2].metric("Cities", f"{e.city_py.nunique():,}")
c[3].metric("Found in all four editions", f"{(p.n_editions == 4).sum():,}")

st.subheader("The four editions")
ed = load_csv("editions.csv")
counts = e.groupby("year").agg(entries=("entry_id", "size"), cities=("city_py", "nunique")).reset_index()
ed = ed.merge(counts, on="year", how="left")
st.dataframe(ed[["year", "edition", "entries", "cities", "pages_pdf", "status", "table_source", "notes"]],
             hide_index=True, width="stretch",
             column_config={"pages_pdf": "PDF pages", "table_source": "Data source", "notes": "Notes"})
st.caption("Status: *curated* = table cleaned by hand; *semi-curated* = partially cleaned table aligned with "
           "the OCR; *provisional* = extracted automatically by this project's pipeline, not yet reviewed.")

st.subheader("What you can do here")
st.markdown("""
- **Dashboard & map** – distribution by edition, language, periodicity, format, founding year,
  circulation and page size; proportional-circle map of press concentration by city.
- **Titles** – the full list with metadata, keyword search and faceted filters (the sidebar shows how many
  entries each option would return), CSV export.
- **Periodical in context** – follow one periodical across the four editions, read its publisher's notice
  and see the original page image.
- **Title network** – connections between the words used in Chinese titles.
- **Essays** – the *Crow's Newspaper Directory* series on the *Advertising History* research blog.
- **Data & method** – how the data were extracted, linked and checked; downloads.

All charts and the map follow the sidebar filters.
""")

st.subheader("About Carl Crow")
st.markdown(
    "Carl Crow (1883–1945), an American journalist trained at the University of Missouri, settled in "
    "Shanghai in 1911 and after the First World War founded Carl Crow, Inc., one of the leading foreign "
    "advertising agencies in China. He is best known for his book *400 Million Customers* (1937). His agency placed and checked advertisements in hundreds of "
    "publications; the directory was both a reference tool for advertisers and a showcase for the agency.")

st.subheader("Acknowledgements")
st.markdown("""
This project was developed within **ENP-China (Elites, Networks and Power in modern China)**, a research
programme funded by the European Research Council (ERC) under the European Union's Horizon 2020 research
and innovation programme (Grant Agreement No. 788476), led by Christian Henriot and hosted at Aix-Marseille University from 2018 to 2024. The 1937 scan comes from the Charles W. Wason
Collection on China and the Chinese (Cornell University Library). PDF copies of the four directories are available on [MADSpace](https://madspace.org/). IIIF images will be made available on the Huma-Num server. 
The previous version of this interface, [The Chinese PressScape](https://analytics.huma-num.fr/enpchina/ChinesePressScape2/) (R Shiny), developed by Nora Van Den Bosch, is hosted on Huma-Num.
""")
st.markdown("**How to cite** – *The Chinese Newscape: An interactive edition of Crow's Newspaper Directories of China, 1931-1937*, "
            "version 1.0, 2026. Code and data: see the [GitHub repository](https://github.com/carmand03/crow-press-directories).")
