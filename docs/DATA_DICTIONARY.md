# Data dictionary

## `data/processed/entries.csv` – one row per directory entry

| field | description |
|---|---|
| entry_id | `<edition>-<n>` stable within a pipeline run |
| year | edition (1931, 1933, 1935, 1937) |
| source | `curated table`, `csv + OCR`, `csv only (no OCR match)`, `OCR only (missing from csv)`, `OCR only (provisional)` |
| city_source | city as spelled in the directory (postal / Wade-Giles) |
| city_py, city_zh, province | modern pinyin, Chinese, province (from `config/cities.csv`) |
| lat, lon | approximate city coordinates |
| title | title as printed (romanised or English); for 1931/35 the curated `Title_all` |
| title_wg, title_en, title_zh, title_py | romanisation, English translation, Chinese title, pinyin (where available) |
| year_est, age | year of establishment; edition year minus year_est |
| language, periodicity | from the section header (or curated); `inferred` says when guessed |
| format | Broadsheet / Compact / Octavo (curated or predicted) |
| page_nbr_min, page_nbr_max, page_nbr_avg | number of pages per issue |
| page_x, page_y, page_surface | page width, height (inches) and surface (sq. inches) |
| col_nbr | number of columns |
| circulation | declared circulation (average if a range) |
| audited | basis: `Publisher's statement`, `Audited` |
| publisher_name, publisher_type, nationality, editor | curated editions only |
| address | address from "Published at …" |
| subscription | subscription text (when printed) |
| notice, notice_type | publisher's notice / self-description (OCR); `labelled` or `unlabelled` |
| pdf_page | page in the PDF (1931/35: taken from the canvas number of the original IIIF annotation) |
| ocr_id, raw_block | linked OCR block id and text |
| inferred | fields filled by rule or model (language, periodicity, format, address from OCR, est. year from OCR) |
| periodical_name, name_rom, name_zh | canonical name of the linked periodical (e.g. *Shun Pao 申報*) |
| periodical_id | cluster id of the same periodical across editions (`P0001`…) |
| qa_flags | warnings: OCR-only, possible OCR noise, implausible circulation, inferred … |

## `periodicals.csv` – one row per periodical
`periodical_id, title, title_zh, title_en, city_py, province, language, periodicity, year_est (min), editions, n_editions, max_circulation` (descriptive fields from the latest edition).

## `link_candidates.csv`
Every pair considered by the linker: `score, rule (A_zh_identical / B_rom / C_rom+en), decision (merged / same cluster / rejected: edition conflict), entry_a, entry_b, city, titles, Chinese titles, founding years`.

## `ad_pages.csv`
`year, pdf_page, text, entry_ids, periodical_ids` – advertisement / prose pages and the listed titles they mention.

## `title_tokens.csv`
`entry_id, token, category` – segmented Chinese titles.
