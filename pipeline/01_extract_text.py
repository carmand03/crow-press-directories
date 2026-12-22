"""Step 1 - Extract page-level text from the four directories.

Output: data/interim/pages_<year>.jsonl  (one JSON object per PDF page:
        {"year", "pdf_page", "text"})

Sources and strategies
----------------------
* 1937 : ABBYY FineReader text layer (single column)          -> pdfplumber
* 1933 : ABBYY FineReader text layer (two columns)            -> pdfplumber,
         page split at the column gutter detected from word boxes
* 1931 : scanned PDF (two columns)                            -> Tesseract
* 1935 : image-only PDF (single column)                       -> Tesseract
  Tesseract output is cached in data/interim/ocr/<year>/pNNN.txt, so the
  slow OCR step only runs once (and is skipped if the cache is present,
  e.g. when you clone the repository).

Usage:  python pipeline/01_extract_text.py [--years 1931 1933 1935 1937]
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pdfplumber

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "pdf"
INTERIM = ROOT / "data" / "interim"

SOURCES = {
    1931: {"pdf": RAW / "CrowDirectory_1931.pdf", "method": "tesseract"},
    1933: {"pdf": RAW / "Crow_1933_OCR.pdf", "method": "textlayer_2col"},
    1935: {"pdf": RAW / "CrowDirectory_1935.pdf", "method": "tesseract"},
    1937: {"pdf": RAW / "Crow_1937_OCR.pdf", "method": "textlayer_1col"},
}

# small-capitals field labels are split by ABBYY into "C : ..." + "olumns"
SMALLCAPS = {"olumns": "Columns", "ages": "Pages", "aages": "Pages",
             "irculation": "Circulation", "ubscription": "Subscription"}


def fix_smallcaps(text: str) -> str:
    lines = text.split("\n")
    out, i = [], 0
    while i < len(lines):
        ln = lines[i]
        m = re.match(r"^\s*([CPS])\s*[:：]\s*(.*)$", ln)
        if m and i + 1 < len(lines):
            nxt = lines[i + 1].strip()
            tail = nxt.split()[-1] if nxt.split() else ""
            for frag, full in SMALLCAPS.items():
                if tail == frag or nxt == frag:
                    out.append(f"{full}: {m.group(2)}")
                    rest = nxt[: len(nxt) - len(tail)].strip()
                    if rest:
                        out.append(rest)
                    i += 2
                    break
            else:
                out.append(ln)
                i += 1
            continue
        out.append(ln)
        i += 1
    return "\n".join(out)


def gutter(page) -> int | None:
    """x position of the column gutter (minimum word coverage near the middle)."""
    words = page.extract_words()
    if len(words) < 20:
        return None
    x0 = min(w["x0"] for w in words)
    x1 = max(w["x1"] for w in words)
    cov = np.zeros(int(page.width) + 2)
    for w in words:
        cov[int(w["x0"]): int(w["x1"]) + 1] += 1
    a, b = int(x0 + 0.35 * (x1 - x0)), int(x0 + 0.65 * (x1 - x0))
    seg = cov[a:b]
    idx = np.where(seg == seg.min())[0]
    runs = np.split(idx, np.where(np.diff(idx) != 1)[0] + 1)
    run = max(runs, key=len)
    return a + int(run.mean())


def textlayer(pdf_path: Path, two_cols: bool):
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            if not two_cols:
                yield i, page.extract_text() or ""
                continue
            g = gutter(page)
            if g is None:
                yield i, page.extract_text() or ""
                continue
            h = page.height
            # running header (city name) sits in the top band of the page
            top = page.crop((0, 0, page.width, h * 0.06)).extract_text() or ""
            left = page.crop((0, h * 0.06, g, h)).extract_text() or ""
            right = page.crop((g, h * 0.06, page.width, h)).extract_text() or ""
            yield i, "\n".join([top, fix_smallcaps(left), fix_smallcaps(right)])


def tesseract(pdf_path: Path, year: int):
    cache = INTERIM / "ocr" / str(year)
    cache.mkdir(parents=True, exist_ok=True)
    n = len(pdfplumber.open(pdf_path).pages) if pdf_path.exists() else len(list(cache.glob("p*.txt")))
    for i in range(1, n + 1):
        f = cache / f"p{i:03d}.txt"
        if not f.exists():
            if not pdf_path.exists() or not shutil.which("tesseract"):
                raise SystemExit(f"Missing OCR cache {f} and cannot run tesseract on {pdf_path}")
            with tempfile.TemporaryDirectory() as tmp:
                subprocess.run(["pdftoppm", "-f", str(i), "-l", str(i), "-r", "200", "-gray",
                                "-png", str(pdf_path), f"{tmp}/p"], check=True)
                img = next(Path(tmp).glob("p*.png"))
                subprocess.run(["tesseract", str(img), str(f.with_suffix("")), "-l", "eng",
                                "--psm", "3"], check=True, capture_output=True)
        yield i, f.read_text(encoding="utf-8", errors="replace")


def main(years):
    INTERIM.mkdir(parents=True, exist_ok=True)
    for y in years:
        src = SOURCES[y]
        if src["method"] == "tesseract":
            it = tesseract(src["pdf"], y)
        else:
            it = textlayer(src["pdf"], two_cols=src["method"].endswith("2col"))
        out = INTERIM / f"pages_{y}.jsonl"
        with out.open("w", encoding="utf-8") as fh:
            n = 0
            for i, txt in it:
                fh.write(json.dumps({"year": y, "pdf_page": i, "text": txt}, ensure_ascii=False) + "\n")
                n += 1
        print(f"{y}: {n} pages -> {out.relative_to(ROOT)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", nargs="*", type=int, default=sorted(SOURCES))
    main(ap.parse_args().years)
