"""Step 5 - Render light page images used by the app's "see in context" viewer.

Output: app/static/pages/<year>/p<NNN>.jpg   (grey JPEG, 1000 px high)

~600 pages x ~60 KB = ~35 MB. If you prefer not to store images in git,
skip this step: the app then falls back to the IIIF links (1931/1935) or
renders the page on the fly from data/raw/pdf/*.pdf when present.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "data" / "raw" / "pdf"
OUT = ROOT / "app" / "static" / "pages"
SOURCES = {1931: "CrowDirectory_1931.pdf", 1933: "Crow_1933_OCR.pdf",
           1935: "CrowDirectory_1935.pdf", 1937: "Crow_1937_OCR.pdf"}


def npages(pdf: Path) -> int:
    out = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout
    return int(next(l.split()[-1] for l in out.splitlines() if l.startswith("Pages:")))


def render(args):
    pdf, year, i = args
    dst = OUT / str(year) / f"p{i:03d}.jpg"
    if dst.exists():
        return
    stem = dst.with_suffix("")
    subprocess.run(["pdftoppm", "-f", str(i), "-l", str(i), "-singlefile", "-gray", "-scale-to-y", "1000",
                    "-scale-to-x", "-1", "-jpeg", "-jpegopt", "quality=60", str(pdf), str(stem)],
                   check=True, capture_output=True)


def main(years):
    jobs = []
    for y in years:
        pdf = PDF / SOURCES[y]
        done = list((OUT / str(y)).glob("p*.jpg"))
        if done and not FORCE:
            print(f"skip {y}: {len(done)} page images already present (use --force to redo)")
            continue
        if not pdf.exists():
            print(f"skip {y}: {pdf} not found")
            continue
        if not (shutil.which("pdfinfo") and shutil.which("pdftoppm")):
            print(f"skip {y}: poppler (pdfinfo/pdftoppm) not installed - e.g. `brew install poppler`")
            continue
        (OUT / str(y)).mkdir(parents=True, exist_ok=True)
        jobs += [(pdf, y, i) for i in range(1, npages(pdf) + 1)]
    with ThreadPoolExecutor(2) as ex:
        list(ex.map(render, jobs))
    print(f"rendered {len(jobs)} pages -> {OUT.relative_to(ROOT)}")


FORCE = "--force" in sys.argv

if __name__ == "__main__":
    main([int(a) for a in sys.argv[1:] if a.isdigit()] or list(SOURCES))
