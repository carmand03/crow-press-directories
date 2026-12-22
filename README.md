# Crow's Newspaper Directories of China, 1931–1937

An interactive, reproducible edition of the four *Newspaper Directory of China (including Hongkong)*
published by **Carl Crow, Inc.** (Shanghai) in 1931, 1933, 1935 and 1937.

It is a **Streamlit** app (free hosting on Streamlit Community Cloud) backed by a small, documented
**Python pipeline** that turns the scanned directories and the existing tables into one harmonised dataset.

| | |
|---|---|
| Entries (all editions) | 2,255 |
| Distinct periodicals after linking | 1,137 (163 listed in all four editions) |
| Cities | 132 |
| Publishers' notices / self-descriptions recovered | 80 in entries + 71 advertisement pages |

## Features

- **Dashboard & map**: distributions by edition, language, periodicity, format, province and city;
  founding years, page sizes and number of pages, circulation; a **proportional-circle map**
  (entries or declared circulation per city, combined or animated by edition).
- **Titles**: the full table with keyword search and **faceted filters** (each sidebar option shows
  how many entries it would return given the other filters), column picker, CSV export.
- **Periodical in context**: one periodical across the four editions, with the **original page
  image**, the IIIF/Mirador annotation (1931, 1935), the OCR block, the publisher's notice and
  the advertisement pages that promote it.
- **Title network**: words in Chinese titles linked by co-occurrence, coloured by lexical category
  or Louvain community (an update of the *Chinese PressScape* Shiny app).
- **Essays**: the *Crow's Newspaper Directory* series on the *Advertising History* blog.
- **Data & method**: quality indicators per edition, review of the cross-edition links, downloads.

All charts, the map and the network follow the sidebar filters.

## Repository layout

```
app/                    Streamlit app
  streamlit_app.py      entry point (multipage navigation)
  lib.py                data loading + faceted filters
  views/                one file per page
  static/pages/<year>/  page images (step 5)
pipeline/               reproducible data pipeline (run in order, or run_all.py)
  01_extract_text.py    PDF -> page text (text layer or Tesseract OCR, cached)
  02_parse_entries.py   page text -> entries (city, section, fields, notice)
  03_harmonize.py       merge curated tables / csv / OCR into one schema
  04_link_periodicals.py  same periodical across editions (name disambiguation)
  05_render_pages.py    page images for the viewer
  06_title_tokens.py    segment Chinese titles for the network
  07_ad_pages.py        advertisement pages linked to the titles they promote
config/                 hand-curated inputs you can edit
  cities.csv            gazetteer: spelling in the source, pinyin, 中文, province, lat/lon, aliases
  provinces.csv         postal/Wade-Giles province names -> pinyin
  title_lexicon.csv     words + categories for title segmentation
  manual_links.csv      manual corrections of the periodical linking
  essays.csv            blog essays shown in the app
  editions.csv          description of the four editions
data/
  raw/                  your inputs (tables; PDFs - see below)
  interim/              page text, OCR cache, parsed entries
  processed/            final CSVs used by the app
docs/
  METHOD.md             method, choices, limits (also shown in the app)
  DATA_DICTIONARY.md    field definitions
```

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app/streamlit_app.py
```

## Rebuild the data

```bash
pip install -r requirements-pipeline.txt
python pipeline/run_all.py
```

Step 1 needs the PDFs in `data/raw/pdf/` only if the OCR cache (`data/interim/ocr/`, included) is
missing. Tesseract (`tesseract-ocr`, English model) and poppler (`pdftoppm`, `pdfinfo`) are needed to
re-OCR or re-render pages. Expected file names:

| edition | file | in git? |
|---|---|---|
| 1931 | `data/raw/pdf/CrowDirectory_1931.pdf` (79 MB scan) | no (`.gitignore`) |
| 1933 | `data/raw/pdf/Crow_1933_OCR.pdf` (8 MB, ABBYY text layer) | yes |
| 1935 | `data/raw/pdf/CrowDirectory_1935.pdf` (49 MB image-only) | no |
| 1937 | `data/raw/pdf/Crow_1937_OCR.pdf` (10 MB, ABBYY text layer) | yes |

To improve the data, edit the files in `config/` (or the tables in `data/raw/`) and rerun the
pipeline: every derived file is regenerated.

## Deploy for free (GitHub + Streamlit Community Cloud)

1. Create a GitHub repository and push this folder:
   ```bash
   git init && git add . && git commit -m "Crow directories app"
   git branch -M main
   git remote add origin https://github.com/<you>/crow-press-directories.git
   git push -u origin main
   ```
   (`app/static/pages` is ~40 MB; fine for GitHub. Use Git LFS if you add high-resolution TIFFs.)
2. On <https://share.streamlit.io>, sign in with GitHub, **Create app**, choose the repository, branch
   `main` and main file `app/streamlit_app.py`. Deploy.
3. Each push to `main` redeploys the app.

Alternatives: Hugging Face Spaces (Streamlit SDK), or the Huma-Num infrastructure (Docker).

## Adapting to another directory

The parser relies on the typographic grammar shared by commercial press directories (city header →
language/periodicity section → title in capitals → labelled fields). To adapt it: put the new PDF in
`data/raw/pdf/`, add it to `SOURCES` in `01_extract_text.py`, extend the vocabularies at the top of
`02_parse_entries.py` (section names, field labels) and the gazetteer in `config/cities.csv`.

## Credits 

Developed within [**ENP-China**](https://www.enpchina.eu/) (Elites, Networks and Power in modern China), an ERC-funded research
project (Grant Agreement 788476), led by Christian Henriot and hosted at Aix-Marseille University from 2018 to 2024. The previous version of this interface, [The Chinese PressScape](https://analytics.huma-num.fr/enpchina/ChinesePressScape2/) (R Shiny), developed by Nora Van Den Bosch, is hosted on Huma-Num. 

## Licence
Code: MIT licence (see`LICENSE`). Data: Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International.
