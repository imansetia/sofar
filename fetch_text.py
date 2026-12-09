"""Download Botchan (Project Gutenberg #8868, public domain) and split it into one file per chapter."""
import re
import urllib.request
from pathlib import Path

URL = "https://www.gutenberg.org/cache/epub/8868/pg8868.txt"
OUT = Path(__file__).parent / "data" / "botchan" / "chapters"


def split_chapters(text: str) -> list[str]:
    body = text.split("*** START OF THE PROJECT GUTENBERG EBOOK", 1)[1]
    body = body.split("*** END OF THE PROJECT GUTENBERG EBOOK", 1)[0]
    # Real headings sit alone on a line; the table of contents lists them too, so drop everything before the 2nd "CHAPTER I".
    parts = re.split(r"(?m)^CHAPTER [IVX]+\.?\s*$", body)
    chapters = [p.strip() for p in parts[1:] if p.strip()]
    chapters = chapters[-11:]
    assert len(chapters) == 11, len(chapters)
    return chapters


if __name__ == "__main__":
    text = urllib.request.urlopen(URL).read().decode("utf-8-sig")
    OUT.mkdir(parents=True, exist_ok=True)
    for i, ch in enumerate(split_chapters(text), 1):
        (OUT / f"ch{i:02d}.txt").write_text(ch, encoding="utf-8")
        print(f"ch{i:02d}: {len(ch.split())} words")
