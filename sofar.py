"""SoFar core: answer questions about a story using only the graph up to the reader's position.

The spoiler guard lives in the Cypher: every read filters `pos <= $pos`, so nothing past the
reader's chapter ever leaves the store. The LLM (optional) only rephrases what the graph returned.

CLI:  python sofar.py --pos 3 "Who is Red Shirt?"
"""
import argparse
import json
import os
import re
from pathlib import Path

import relate
from dotenv import load_dotenv

load_dotenv()
STORE = Path(os.getenv("SOFAR_STORE", Path(__file__).parent / "data" / "botchan" / "botchan.rl"))
NOT_YET = "Nothing about that has come up by this point in the story."

FIND = """
MATCH (a:Alias)
SEARCH a IN (FULLTEXT INDEX alias_name FOR $q LIMIT 25) SCORE AS score
MATCH (a)-[:REFERS_TO]->(c:Character)
WHERE a.pos <= $pos AND c.pos <= $pos
RETURN c.id AS id, max(score) AS score
ORDER BY score DESC
"""
CARD = """
MATCH (c:Character {id: $id}) WHERE c.pos <= $pos
RETURN c.name AS name, c.pos AS first_seen,
  [(a:Alias)-[:REFERS_TO]->(c) WHERE a.pos <= $pos | a.name] AS also_called,
  [(c)-[:HAS_FACT]->(f:Fact) WHERE f.pos <= $pos | {pos: f.pos, fact: f.text}] AS facts,
  [(c)-[r:RELATES]-(o:Character) WHERE r.pos <= $pos AND o.pos <= $pos |
     {pos: r.pos, kind: r.kind, with: o.name, direction: CASE WHEN startNode(r) = c THEN 'out' ELSE 'in' END,
      note: r.note}] AS relationships,
  [(c)-[:IN_EVENT]->(e:Event) WHERE e.pos <= $pos | {pos: e.pos, seq: e.seq, event: e.summary}] AS events
"""
RECAP = """
MATCH (e:Event) WHERE e.pos <= $pos
RETURN e.pos AS pos, e.summary AS event ORDER BY e.pos DESC, e.seq DESC LIMIT 15
"""
GRAPH = """
MATCH (a:Character)-[r:RELATES]->(b:Character)
WHERE r.pos <= $pos AND a.pos <= $pos AND b.pos <= $pos
RETURN a.name AS a, b.name AS b, r.kind AS kind, r.pos AS pos
"""


def connect(path: Path = STORE):
    return relate.connect(str(path), read_only=True)


def max_pos(conn) -> int:
    return conn.execute("MATCH (w:Work) RETURN w.max_pos AS n").single()["n"]


def find_characters(conn, question: str, pos: int) -> list[str]:
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z'-]+", question) if len(w) >= 3]
    if not words:
        return []
    q = " ".join(f"{w}~" if len(w) >= 5 else w for w in words)  # ~ = fuzzy, so typos still match
    rows = conn.execute(FIND, {"q": q, "pos": pos}).fetchall()
    if not rows:
        return []
    top = rows[0]["score"]
    # shortcut: keeps hits within half the best score; a question naming 4+ characters loses some.
    return [r["id"] for r in rows if r["score"] >= top / 2][:3]


def context(conn, question: str, pos: int) -> dict:
    """Everything the reader may know that bears on the question. Empty dict = nothing yet."""
    ids = find_characters(conn, question, pos)
    if ids:
        cards = [conn.execute(CARD, {"id": i, "pos": pos}).single() for i in ids]
        for c in cards:
            for key in ("facts", "relationships", "events"):
                c[key].sort(key=lambda x: (x["pos"], x.get("seq", 0)))
        return {"position": pos, "characters": cards}
    if re.search(r"\b(happen|so far|recap|summar|story|plot)", question, re.I):
        return {"position": pos, "recent_events": conn.execute(RECAP, {"pos": pos}).fetchall()[::-1]}
    return {}


def plain_answer(ctx: dict) -> str:
    if not ctx:
        return NOT_YET
    lines = []
    for c in ctx.get("characters", []):
        lines += [f"**{c['name']}** (first seen in chapter {c['first_seen']})", ""]
        if len(c["also_called"]) > 1:
            lines += ["Also called: " + ", ".join(c["also_called"]), ""]
        lines += [f"- ch{f['pos']}: {f['fact']}" for f in c["facts"]]
        lines += [f"- ch{r['pos']}: " + (f"{c['name']} {r['kind']} {r['with']}" if r["direction"] == "out"
                  else f"{r['with']} {r['kind']} {c['name']}") + f": {r['note']}" for r in c["relationships"]]
        lines += [f"- ch{e['pos']}: {e['event']}" for e in c["events"]]
    lines += [f"- ch{e['pos']}: {e['event']}" for e in ctx.get("recent_events", [])]
    return "\n".join(lines)


SYSTEM = f"""You are a spoiler-free reading companion. The reader is at chapter {{pos}}.
Answer ONLY from the FACTS JSON below, which holds everything the reader has seen so far.
Never use your own knowledge of the book, never guess what happens next, never hint at the future.
If the FACTS do not answer the question, reply exactly: {NOT_YET}
Cite chapters like (ch3). Be brief. Answer in the language of the question."""


def llm_answer(question: str, ctx: dict, pos: int) -> str:
    from openai import OpenAI
    resp = OpenAI().chat.completions.create(
        model=os.getenv("SOFAR_ANSWER_MODEL", "gpt-6-luna"),  # only rephrases graph facts, so a small model is enough
        messages=[
            {"role": "system", "content": SYSTEM.format(pos=pos) + "\n\nFACTS:\n" + json.dumps(ctx, ensure_ascii=False)},
            {"role": "user", "content": question},
        ],
    )
    return resp.choices[0].message.content


def ask(conn, question: str, pos: int, use_llm: bool | None = None) -> str:
    ctx = context(conn, question, pos)
    if not ctx:  # nothing reaches the LLM, so it cannot leak what it knows about the book
        return NOT_YET
    if use_llm is None:
        use_llm = bool(os.getenv("OPENAI_API_KEY"))
    return llm_answer(question, ctx, pos) if use_llm else plain_answer(ctx)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Ask about Botchan without spoilers.")
    p.add_argument("--pos", type=int, required=True, help="last chapter you have read")
    p.add_argument("--no-llm", action="store_true", help="print the graph facts only")
    p.add_argument("question")
    a = p.parse_args()
    print(ask(connect(), a.question, a.pos, use_llm=False if a.no_llm else None))
