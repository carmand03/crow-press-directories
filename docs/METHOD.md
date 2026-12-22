# Method

## 1. Sources

| edition | scan | text used | existing table | status in this edition |
|---|---|---|---|---|
| 1931 | 68 p., two columns | Tesseract 5 OCR of the scan (the Acrobat text layer is too noisy) | curated (`Crow_dash_clean_vf.xls`) | curated |
| 1933 | 62 p., two columns | ABBYY FineReader layer, split at the column gutter | none | **provisional** (parsed here) |
| 1935 | 216 p., one column, image-only | Tesseract 5 OCR | curated | curated |
| 1937 | 250 p., one column | ABBYY FineReader layer | `crow_1937.csv` (partly cleaned, no city/section) | semi-curated |

## 2. Pipeline

1. **Text extraction** (`01_extract_text.py`). One text file per PDF page. For two-column pages the
   gutter is found as the minimum of word-box coverage around the middle of the page; ABBYY's split of
   small capitals (`C : … / olumns`) is repaired.
2. **Entry segmentation** (`02_parse_entries.py`). A line-based state machine recognises the
   directory grammar: city header (`AMOY (Province of Fukien)` + description), section header
   (`CHINESE LANGUAGE DAILIES` → language + periodicity), title in capitals with its English
   translation and Chinese title in brackets, then labelled fields (`Published at …; Est. 1928`,
   `Columns`, `Pages`, `Circulation`, `Subscription`) and the **publisher's notice**. Field labels are
   matched with OCR-tolerant patterns (`Paces`, `CircuLaTION`…). City headers are matched against the
   gazetteer (`config/cities.csv`, with aliases and fuzzy matching); running page headers
   (`PEIPING, PINGHU`) are ignored. Every entry keeps its raw OCR block.
3. **Harmonisation** (`03_harmonize.py`).
   * 1931/1935: each curated row is linked to its OCR block (same PDF page ±1 – the canvas number in the
     original annotation ids equals the PDF page – and fuzzy title match ≥ 70). Linked: 294/305 (1931), 572/605 (1935). The
     block supplies the notice and fills empty addresses / founding years (flagged *inferred*).
   * 1937: the csv rows and the OCR blocks are both in document order, so they are aligned with a
     global sequence alignment (Needleman–Wunsch on title similarity). csv values are kept; the OCR
     adds city, province, language, periodicity, page and notice. 700 csv rows aligned, 19 csv rows
     without OCR match (city carried forward), **100 entries found in the OCR but missing from the csv**
     (flagged *OCR-only*; a handful are advertisement fragments, flagged *possible OCR noise*).
   * 1933: OCR parse only (526 entries).
   * Numeric fields (pages, page size, columns, circulation, founding year) are parsed from text for
     1933/1937 with the same functions. Circulation: when the text gives a total or an "average" the
     corresponding figure is used; years such as "first quarter 1932" are ignored.
   * **Format** (Broadsheet / Compact / Octavo) is a curated category in 1931–35. For other rows it is
     predicted from page width, height and periodicity with a depth-4 decision tree trained on the
     curated rows (5-fold accuracy ≈ 0.92). Note that the curated 1935 table does not use *Octavo*.
   * Missing language / periodicity (section header unreadable) is guessed from the title
     (`JIH PAO` → daily, `CHOW KAN` → weekly…) and flagged.
   * Corrections of the source table: in the 1931 sheet the declared circulation sits in
     `Circulation_std` (column shift) and is used as such; one 1935 typo (Shih Sze Sin Pao,
     10,000,000 for 100,000) is corrected automatically.
4. **Linking periodicals across editions** (`04_link_periodicals.py`). Two entries are candidates if
   they are in the same city (pinyin + province) and in different editions. Rules: (A) identical
   Chinese title after folding variant characters (靑/青, 敎/教…); (B) romanised titles with
   token-sort similarity ≥ 90 after normalising spelling variants (PO/PAO, WAN/VAN…); (C) romanised ≥ 80
   and English translation ≥ 80. Founding years agreeing (±1) add 5 points, differing by > 2 remove 25.
   Pairs are merged by decreasing score with union-find, and **two entries of the same edition can
   never be merged** – this keeps apart, e.g., the *North-China Daily News* and the *North-China
   Herald* (both 字林報) or the Chinese and English *Tsingtao Times*. Result: 1,137 periodicals; 634
   appear in at least two editions, 163 in all four. All decisions are in
   `data/processed/link_candidates.csv`; corrections go to `config/manual_links.csv`.
4b. **Corrections and canonical names** (`04b_corrections_names.py`). Language is harmonised from the
   curated editions within each linked periodical; manual corrections (`config/corrections.csv`) are
   then applied and win over everything. Each periodical receives a canonical name (romanisation of
   the curated 1931 transcription, else the 1935 title, else the latest OCR title, cleaned of OCR
   debris and put in title case; plus the most frequent Chinese title), overridable in
   `config/periodical_names.csv`.
5. **Page images** (`05_render_pages.py`): grey JPEG, 1000 px high, for the in-app viewer.
6. **Title words** (`06_title_tokens.py`): forward maximum matching on the Chinese titles with
   `config/title_lexicon.csv` (seeded from the word categories of the *Chinese PressScape* app:
   suffix, place, politics, economy, society, news/time, figure…). Unknown characters are kept as
   single-character tokens (category OTHER, ~14 % of tokens) – extend the lexicon to refine.
7. **Advertisement pages** (`07_ad_pages.py`): prose pages without directory fields are kept and linked
   to the entries whose romanised (≥ 2 words) or Chinese title (≥ 3 characters, generic titles excluded)
   they mention.

## 3. The free-text comments (publishers' notices)

*Can they be recovered?* Yes – and they now are, in the `notice` column (with `notice_type` =
*labelled* for "Publisher's Notice: …", *unlabelled* for free prose following the fields).

| edition | notices in entries | advertisement pages (linked to a title) |
|---|---|---|
| 1931 | 27 | 4 (0) |
| 1933 | 34 | 3 (0) |
| 1935 | 11 | 31 (14) |
| 1937 | 8 | 33 (25) |

The low numbers for 1935–37 are not an extraction failure: from 1935 the directory stops printing
"Publisher's Notice" paragraphs; publishers instead bought full-page advertisements, which are captured
separately (`ad_pages.csv`) and shown on the periodical page.

## 4. Should the OCR / extraction be redone?

Recommendation, by edition:

* **Keep the curated tables (1931, 1935) as the reference** and use OCR only as a linked, secondary
  layer (notices, raw text, gaps) – this is what the pipeline does. Re-extracting these editions from
  scratch would lose the manual work for little gain.
* **1937** – the ABBYY text is good. Rather than re-OCR, review the 100 *OCR-only* entries (filter
  `qa_flags` = OCR-only in the Titles page) and the 19 *csv only* rows, then promote them to the csv.
* **1933** – the only edition without a table. The provisional parse is usable for counts and maps
  (about two thirds of rows have title, address, pages, circulation and founding year all parsed), but
  Chinese titles and some city assignments need review. Here a new extraction **from the
  high-resolution TIFFs** is worthwhile: either ABBYY/Transkribus with a two-column layout model, or a
  vision-language model asked to return one JSON record per entry. Whatever the tool, measure it first
  on 1931/1935 pages against the curated tables (title, circulation, founding year accuracy), then
  apply it to 1933 and review with the same app.
* **Chinese characters** are the weakest point everywhere (Tesseract was run with the English model;
  the curated tables already hold the Chinese titles for 1931/1935). If you re-OCR, use a traditional
  Chinese model (`chi_tra`) on the bracketed title only.
* A useful next step is to store **word coordinates** (ABBYY/Tesseract hOCR) so that the app can
  highlight the entry on the page image.

## 5. Known limits

* City coordinates are approximate (city centre) and several rows of the original index are
  doubtful (flagged in `config/cities.csv`, column `note`: e.g. Pengpu = Bengbu, Sunkiang = Songjiang).
* Circulation figures are what publishers declared; few are audited.
* The 1933 edition and the *OCR-only* rows of 1937 are machine-extracted; check them against the page
  image (Periodical in context) before quoting.
