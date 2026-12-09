"""Spoiler guard tests on a tiny made-up story. Run: python -m pytest -q"""
import relate

from build_graph import build
from sofar import NOT_YET, ask, context

STORY = [
    {  # chapter 1
        "characters": [{"id": "mira", "name": "Mira", "aliases": [], "facts": ["A young clockmaker."]},
                       {"id": "tall_man", "name": "the Tall Man", "aliases": [], "facts": ["Visits the shop at night."]}],
        "relations": [{"from": "tall_man", "to": "mira", "kind": "CUSTOMER_OF", "note": "Buys a broken watch."}],
        "events": [{"summary": "Mira opens her shop.", "participants": ["mira"]}],
    },
    {  # chapter 2: the twist
        "characters": [{"id": "tall_man", "name": "the Tall Man", "aliases": ["Uncle Brann"],
                        "facts": ["Is secretly Mira's uncle."]},
                       {"id": "oskar", "name": "Oskar", "aliases": [], "facts": ["A thief."]}],
        "relations": [{"from": "tall_man", "to": "mira", "kind": "UNCLE_OF", "note": "Revealed at the fair."},
                      {"from": "oskar", "to": "tall_man", "kind": "ROBS", "note": "Steals the watch."}],
        "events": [{"summary": "Brann reveals he is Mira's uncle.", "participants": ["tall_man", "mira"]}],
    },
]


def graph():
    conn = relate.connect(":memory:")
    build(conn, "Test", STORY)
    return conn


def text(ctx):
    return str(ctx)


def test_chapter_one_hides_the_twist():
    ctx = text(context(graph(), "Who is the Tall Man?", pos=1))
    assert "Visits the shop" in ctx
    for spoiler in ("uncle", "Brann", "UNCLE_OF", "Oskar", "ROBS"):
        assert spoiler.lower() not in ctx.lower(), spoiler


def test_chapter_two_shows_the_twist():
    ctx = text(context(graph(), "Who is the Tall Man?", pos=2))
    assert "secretly Mira's uncle" in ctx and "Uncle Brann" in ctx and "Oskar" in ctx


def test_future_name_looks_like_unknown_name():
    conn = graph()
    # A later alias and a name that never exists must get the same reply, or the reply itself leaks.
    assert ask(conn, "Who is Brann?", pos=1, use_llm=False) == NOT_YET
    assert ask(conn, "Who is Zebediah?", pos=1, use_llm=False) == NOT_YET
    assert ask(conn, "Who is Oskar?", pos=1, use_llm=False) == NOT_YET


def test_fuzzy_name_and_recap():
    conn = graph()
    assert "clockmaker" in ask(conn, "who is Mirra", pos=1, use_llm=False)
    recap = ask(conn, "What happened so far?", pos=1, use_llm=False)
    assert "opens her shop" in recap and "reveals" not in recap
