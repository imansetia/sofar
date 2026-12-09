# SoFar

Ask about the book you are reading, and get answers that only use the chapters you have already read.

## Use case

You put a novel down for two weeks. You pick it up again: *who was Red Shirt again, and why does the narrator hate him?* Searching the web for the answer means reading spoilers. Asking a chatbot is no better, because it has read the ending.

SoFar answers from a **story graph** in which every character, nickname, fact, relationship and event carries `pos`, the chapter where the reader first learns it. Every query filters `pos <= your chapter`, so nothing from a later chapter can reach the answer.

The relationships that matter:

- **who is who**: one character, many names. *Botchan* is a good test because most characters are known only by nicknames (Red Shirt, Badger, Porcupine, Clown, Hubbard Squash), and some nicknames show up chapters after the character does.
- **who relates to whom, and since when**: colleague, enemy, ally. A relationship can change, and the reader at chapter 3 must see the chapter 3 version.
- **who took part in what**: the events of each chapter, linked to the people in them.

Demo book: *Botchan* by Natsume Sōseki, English translation from [Project Gutenberg #8868](https://www.gutenberg.org/ebooks/8868) (public domain), 11 chapters.

## How it uses Relate

- **Mode: single file**, [`data/botchan/botchan.rl`](data/botchan/botchan.rl).
- **Why this mode:** one graph per title, in one file. The `.rl` file is a shareable "graph pack", like a subtitle file for a film: someone builds it once, other readers download it and ask questions offline. It holds the map of characters and events, not the book's text, which also works for books whose text an app can't read (DRM). The app opens it `read_only`, so answering a question can never change the graph.
- **What the graph models:**

```
(:Alias {name, pos})-[:REFERS_TO]->(:Character {id, name, pos})
(:Character)-[:HAS_FACT]->(:Fact {text, pos})
(:Character)-[:RELATES {kind, note, pos}]->(:Character)
(:Character)-[:IN_EVENT]->(:Event {summary, pos, seq})
(:Work {title, unit, max_pos})
```

Facts live in their own `Fact` nodes rather than as properties on `Character`, because a property has no chapter of its own: a description written on the character node would leak a chapter-9 reveal to a chapter-2 reader. Nicknames are `Alias` nodes for the same reason.

Relate features used:

| Feature | Where | What it does here |
|---|---|---|
| Cypher pattern comprehensions with `pos` filters | `CARD` in [`sofar.py`](sofar.py) | One query builds a character card: names, facts, relationships, events, each filtered to `pos <= $pos` |
| Full-text index with fuzzy terms | `alias_name` index, `FIND` in [`sofar.py`](sofar.py) | Finds the character a question is about, even with a typo (`Mirra` → `Mira`) or a partial nickname |
| Uniqueness constraint, `MERGE` | [`build_graph.py`](build_graph.py) | A character keeps one node and its first-appearance `pos` across all chapters |
| Transactions | `build()` in [`build_graph.py`](build_graph.py) | The whole book loads in one commit |
| Single-file store, read-only open | `connect()` in [`sofar.py`](sofar.py) | The graph pack ships in the repo and can't be modified by the app |

### The spoiler guard

1. Every read in [`sofar.py`](sofar.py) filters on `pos`. A question finds nothing past the reader's chapter, because those nodes and relationships never match.
2. If nothing matches, the app replies with one fixed sentence and **does not call the LLM**, so the model's own knowledge of the book never comes into play. A name that appears later in the book and a name that never exists get the exact same reply, so the reply itself gives nothing away.
3. With an API key, the LLM only rephrases the facts the graph returned, under a prompt that forbids outside knowledge. Without a key, SoFar prints the graph facts directly, so everything works offline.

[`test_spoilers.py`](test_spoilers.py) checks all of this on a tiny two-chapter story with a twist in chapter 2.

## Setup and run

Prerequisites: Python 3.10 or later. The graph is already built and committed, so no API key is needed to try it.

```bash
git clone <this repo> && cd sofar
pip install -r requirements.txt
python -m pytest -q                                          # spoiler tests
python sofar.py --pos 2 --no-llm "Who is Red Shirt?"         # CLI, graph facts only
streamlit run app.py                                         # web app
```

In the app, pick your chapter with the slider and ask a question. Then move the slider: the same question is answered again with more chapters read, and the relationship graph on the right grows.

Optional, for natural-language answers: copy `.env.example` to `.env` and set `OPENAI_API_KEY` (and `OPENAI_BASE_URL` for any OpenAI-compatible endpoint). Defaults: `gpt-6.2-sol` reads the chapters, `gpt-6-luna` phrases answers; change them with `SOFAR_MODEL` and `SOFAR_ANSWER_MODEL`.

You can also inspect the store with the Relate CLI:

```bash
relate --database data/botchan/botchan.rl --read-only \
  "MATCH (c:Character)-[r:RELATES]->(o) WHERE r.pos <= 3 RETURN c.name, r.kind, o.name, r.pos ORDER BY r.pos"
```

### Rebuild the graph, or make a graph pack for another book

```bash
python fetch_text.py      # Botchan text, split into data/botchan/chapters/chNN.txt
python extract.py         # LLM reads each chapter -> data/botchan/extracted/chNN.json (needs OPENAI_API_KEY)
python build_graph.py     # JSON -> data/botchan/botchan.rl
```

`extract.py` reads the chapters in order and passes the characters known so far, so ids stay the same across chapters, and it tells the model to use only the chapter in front of it. The JSON files are kept in the repo, so you can read exactly what the LLM extracted, and `build_graph.py` rebuilds the same store from them without any API calls. For another book, put its chapters in `data/<work>/chapters/`, then run `python extract.py <work>` and `python build_graph.py <work> "<Title>"`; open the result with `SOFAR_STORE=data/<work>/<work>.rl`.

## Where the data lives

- `data/botchan/botchan.rl`: the Relate store (single file)
- `data/botchan/extracted/chNN.json`: what the LLM extracted from each chapter, the source of the store
- `data/botchan/chapters/chNN.txt`: the public-domain text

## Limits and next steps

- Extraction is only as good as the LLM. A fact the model files in the wrong chapter is a spoiler, so the per-chapter JSON is kept in the repo to be reviewed and fixed by hand.
- Films and series: the engine doesn't care what `pos` counts, so minutes or episodes work the same way. What's missing is the data: subtitles don't say who is speaking, and scripts do.
