"""Run the full pipeline: python pipeline/run_all.py  (add --skip-ocr to reuse cached OCR)."""
import runpy, sys
from pathlib import Path
here = Path(__file__).parent
steps = ["01_extract_text.py", "02_parse_entries.py", "03_harmonize.py", "04_link_periodicals.py", "04b_corrections_names.py",
         "05_render_pages.py", "06_title_tokens.py", "07_ad_pages.py"]
for s in steps:
    print(f"\n=== {s}")
    sys.argv = [s]
    runpy.run_path(str(here / s), run_name="__main__")
