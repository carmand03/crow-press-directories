"""Step 6 - Segment Chinese titles into words for the title network.

Input : data/processed/entries.csv, config/title_lexicon.csv (word,category)
Output: data/processed/title_tokens.csv   (entry_id, token, category)

Forward maximum matching against the lexicon (longest word first). Characters
left over are kept as single-character tokens with category "OTHER", so that
nothing is silently discarded; add words to the lexicon to refine.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PROCESSED, CONFIG = ROOT / "data" / "processed", ROOT / "config"
VARIANTS = str.maketrans({"靑": "青", "淸": "清", "敎": "教", "鎭": "鎮", "强": "強", "毎": "每", "温": "溫"})


def segment(title: str, lex: dict[str, str], maxlen: int):
    s = "".join(re.findall(r"[\u3400-\u9fff]", title or ""))
    out, i = [], 0
    while i < len(s):
        for L in range(min(maxlen, len(s) - i), 0, -1):
            w = s[i:i + L]
            key = w if w in lex else w.translate(VARIANTS) if w.translate(VARIANTS) in lex else None
            if key:
                out.append((key, lex[key])); i += L
                break
        else:
            out.append((s[i], "OTHER")); i += 1
    return out


def main():
    lex = dict(pd.read_csv(CONFIG / "title_lexicon.csv").values)
    lex.update({k.translate(VARIANTS): v for k, v in list(lex.items())})
    maxlen = max(map(len, lex))
    e = pd.read_csv(PROCESSED / "entries.csv", usecols=["entry_id", "title_zh"])
    rows = [(r.entry_id, t, c) for r in e.itertuples() if isinstance(r.title_zh, str)
            for t, c in segment(r.title_zh, lex, maxlen)]
    df = pd.DataFrame(rows, columns=["entry_id", "token", "category"])
    df.to_csv(PROCESSED / "title_tokens.csv", index=False)
    print(f"  {df.entry_id.nunique()} titles -> {len(df)} tokens, {df.token.nunique()} distinct; "
          f"{(df.category == 'OTHER').mean():.0%} uncategorised")
    print(df[df.category == "OTHER"].token.value_counts().head(25).to_dict())


if __name__ == "__main__":
    main()
