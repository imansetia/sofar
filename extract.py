"""Read each chapter with an LLM and write what it reveals to data/<work>/extracted/chNN.json.

Runs chapter by chapter, in order, and passes along the characters already known so ids stay stable.
Chapters that already have a JSON file are skipped, so a failed run can be resumed.
"""
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
MODEL = os.getenv("SOFAR_MODEL", "gpt-6.2-sol")  # accuracy matters most here: a misplaced fact is a spoiler

PROMPT = """You extract a story graph from ONE chapter of a novel, for a spoiler-free reading companion.

Rules:
- Use ONLY what this chapter's text states or clearly shows. Never use outside knowledge of the book,
  even if you know it: a reader at this chapter must not learn anything from later chapters.
- Reuse the id of a KNOWN character when the chapter mentions them (under any name or nickname).
- New character ids: lowercase snake_case of their best name at first appearance, e.g. "red_shirt".
- The narrator is a character too (id "narrator" unless already known under another id).
- "facts": short facts about the character revealed in THIS chapter (job, traits, what others call them).
- "relations": how two characters relate as revealed in THIS chapter. "kind" is a short UPPER_SNAKE label
  (e.g. COLLEAGUE_OF, DISLIKES, SERVANT_OF, BOARDS_WITH, ALLY_OF). "note" is one short sentence.
- "events": 3 to 8 key events of the chapter in story order, one sentence each, with participant ids.
- Skip characters who are only named in passing and do nothing.

Reply with JSON only, in this shape:
{"characters": [{"id": "...", "name": "...", "aliases": ["..."], "facts": ["..."]}],
 "relations": [{"from": "id", "to": "id", "kind": "...", "note": "..."}],
 "events": [{"summary": "...", "participants": ["id"]}]}
"characters" lists every character who appears in this chapter, known or new. For a known character,
"aliases" and "facts" hold only what is NEW in this chapter."""


def extract_chapter(client: OpenAI, n: int, text: str, known: list[dict]) -> dict:
    msg = f"Chapter {n}.\n\nKNOWN characters (id: names):\n" + (
        "\n".join(f"- {c['id']}: {', '.join(c['names'])}" for c in known) or "(none yet)"
    ) + f"\n\nCHAPTER TEXT:\n{text}"
    resp = client.chat.completions.create(
        model=MODEL,
        response_format={"type": "json_object"},
        messages=[{"role": "system", "content": PROMPT}, {"role": "user", "content": msg}],
    )
    return json.loads(resp.choices[0].message.content)


def main(work: str = "botchan") -> None:
    root = Path(__file__).parent / "data" / work
    out = root / "extracted"
    out.mkdir(parents=True, exist_ok=True)
    client = OpenAI()  # reads OPENAI_API_KEY and OPENAI_BASE_URL
    known: dict[str, set] = {}
    for path in sorted((root / "chapters").glob("ch*.txt")):
        n = int(path.stem[2:])
        target = out / f"{path.stem}.json"
        if target.exists():
            data = json.loads(target.read_text(encoding="utf-8"))
            print(f"{path.stem}: cached")
        else:
            data = extract_chapter(client, n, path.read_text(encoding="utf-8"),
                                   [{"id": k, "names": sorted(v)} for k, v in known.items()])
            target.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"{path.stem}: {len(data.get('characters', []))} characters, "
                  f"{len(data.get('relations', []))} relations, {len(data.get('events', []))} events")
        for c in data.get("characters", []):
            known.setdefault(c["id"], set()).update([c["name"], *c.get("aliases", [])])


if __name__ == "__main__":
    main(*sys.argv[1:])
