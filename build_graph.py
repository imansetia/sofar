"""Load data/<work>/extracted/chNN.json into one Relate single-file store: data/<work>/<work>.rl.

Every node and relationship gets `pos`, the chapter where the reader first learns it.
Rebuilds from scratch each run, so the store always matches the JSON files.
"""
import json
import sys
from pathlib import Path

import relate

SCHEMA = [
    "CREATE CONSTRAINT character_id IF NOT EXISTS FOR (c:Character) REQUIRE c.id IS UNIQUE",
    "CREATE FULLTEXT INDEX alias_name IF NOT EXISTS FOR (a:Alias) ON EACH [a.name]",
]

# A character's first appearance fixes its pos; later chapters only add aliases, facts and relationships.
MERGE_CHARACTER = """
MERGE (c:Character {id: $id})
ON CREATE SET c.name = $name, c.pos = $pos
"""
ADD_ALIAS = """
MATCH (c:Character {id: $id})
MERGE (a:Alias {key: $key})
ON CREATE SET a.name = $alias, a.pos = $pos
MERGE (a)-[:REFERS_TO]->(c)
"""
ADD_FACT = "MATCH (c:Character {id: $id}) CREATE (c)-[:HAS_FACT]->(:Fact {text: $text, pos: $pos})"
ADD_RELATION = """
MATCH (a:Character {id: $from}), (b:Character {id: $to})
CREATE (a)-[:RELATES {kind: $kind, note: $note, pos: $pos}]->(b)
"""
ADD_EVENT = "CREATE (:Event {id: $id, summary: $summary, pos: $pos, seq: $seq})"
ADD_PARTICIPANT = "MATCH (c:Character {id: $cid}), (e:Event {id: $eid}) CREATE (c)-[:IN_EVENT]->(e)"


def ensure_character(conn, cid: str, name: str, pos: int) -> None:
    conn.execute(MERGE_CHARACTER, {"id": cid, "name": name, "pos": pos})
    conn.execute(ADD_ALIAS, {"id": cid, "key": f"{cid}|{name.lower()}", "alias": name, "pos": pos})


def ensure_listed(conn, cid: str, pos: int) -> None:
    """The LLM sometimes relates someone it did not list: create them from the id, once."""
    if not conn.execute("MATCH (c:Character {id: $id}) RETURN c.id AS id", {"id": cid}).fetchall():
        ensure_character(conn, cid, cid.replace("_", " ").title(), pos)


def load_chapter(conn, pos: int, data: dict) -> None:
    for c in data.get("characters", []):
        ensure_character(conn, c["id"], c["name"], pos)
        for alias in c.get("aliases", []):
            conn.execute(ADD_ALIAS, {"id": c["id"], "key": f"{c['id']}|{alias.lower()}", "alias": alias, "pos": pos})
        for fact in c.get("facts", []):
            conn.execute(ADD_FACT, {"id": c["id"], "text": fact, "pos": pos})
    for r in data.get("relations", []):
        for cid in (r["from"], r["to"]):
            ensure_listed(conn, cid, pos)
        conn.execute(ADD_RELATION, {"from": r["from"], "to": r["to"], "kind": r["kind"],
                                    "note": r.get("note", ""), "pos": pos})
    for i, e in enumerate(data.get("events", [])):
        eid = f"{pos}:{i}"
        conn.execute(ADD_EVENT, {"id": eid, "summary": e["summary"], "pos": pos, "seq": i})
        for cid in e.get("participants", []):
            ensure_listed(conn, cid, pos)
            conn.execute(ADD_PARTICIPANT, {"cid": cid, "eid": eid})


def build(conn, title: str, chapters: list[dict]) -> None:
    for stmt in SCHEMA:
        conn.execute(stmt)
    conn.autocommit = False
    conn.execute("CREATE (:Work {title: $title, unit: 'chapter', max_pos: $n})", {"title": title, "n": len(chapters)})
    for pos, data in enumerate(chapters, 1):
        load_chapter(conn, pos, data)
    conn.commit()
    conn.autocommit = True


def main(work: str = "botchan", title: str = "Botchan") -> None:
    root = Path(__file__).parent / "data" / work
    files = sorted((root / "extracted").glob("ch*.json"))
    assert files, f"no extracted chapters in {root / 'extracted'}; run extract.py first"
    store = root / f"{work}.rl"
    store.unlink(missing_ok=True)
    conn = relate.connect(str(store))
    build(conn, title, [json.loads(f.read_text(encoding="utf-8")) for f in files])
    counts = conn.execute(
        "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n ORDER BY label").fetchall()
    conn.close()
    print(f"wrote {store}: " + ", ".join(f"{r['n']} {r['label']}" for r in counts))


if __name__ == "__main__":
    main(*sys.argv[1:])
