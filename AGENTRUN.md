# Build task for an agent: produce the Botchan graph pack

You are working in the SoFar repository (read `README.md` first). The code is done and tested. Your job is to produce the data: run the LLM extraction, review it for spoilers, build the Relate store, and check it. Do not change the code unless a step below fails because of it; if so, make the smallest fix and run `python -m pytest -q` again.

## Environment

- Python 3.10+. Run `pip install -r requirements.txt`.
- `OPENAI_API_KEY` must be set (and `OPENAI_BASE_URL` if the endpoint is not api.openai.com). Never print it, never write it to a file that gets committed. `.env` is git-ignored.
- `SOFAR_MODEL` is the extraction model, default `gpt-6.2-sol` (11 chapters cost well under $1). `SOFAR_ANSWER_MODEL` phrases answers, default `gpt-6-luna`. If a name is rejected, set one the endpoint lists.

## Steps

1. `python -m pytest -q`: all tests pass before you start.
2. `python extract.py`: writes `data/botchan/extracted/ch01.json` … `ch11.json`. It skips chapters that already have a file, so after a failure just run it again.
   **No API key in your environment?** Do the extraction yourself instead: for each chapter in order, read `data/botchan/chapters/chNN.txt` and write `data/botchan/extracted/chNN.json` exactly as the `PROMPT` in `extract.py` describes (same JSON shape, same rules, reuse ids from earlier chapters, nothing from later chapters). Then continue with step 3. Without a key the app still works: it shows the graph facts instead of phrased answers.
3. **Review for spoilers. This is the most important step.** For each `chNN.json`, open `data/botchan/chapters/chNN.txt` and check that every fact, alias and relationship is stated or clearly shown **in that chapter**. The model knows this famous novel and may slip in something from a later chapter. Fix the JSON by hand: delete what the chapter doesn't support, or move it to the JSON of the chapter where it is revealed. Also merge duplicate characters (two ids for one person): keep the first id and replace the other everywhere.
4. `python build_graph.py`: writes `data/botchan/botchan.rl` and prints node counts. Expect roughly 15–40 characters and 30–90 events.
5. Check, with `--no-llm` so you see the raw graph facts:
   - `python sofar.py --pos 1 --no-llm "Who is Kiyo?"` returns a card.
   - `python sofar.py --pos 2 --no-llm "Who is Red Shirt?"`, then the same at `--pos 11`: the second has more facts, and nothing in the first comes from chapter 3 or later (every line starts with `ch1` or `ch2`).
   - Ask at `--pos 1` about a character who first appears in a later chapter: the reply must be exactly `Nothing about that has come up by this point in the story.`
   - `python sofar.py --pos 4 --no-llm "What happened so far?"` lists only events from ch1–ch4.
6. With the key set, ask the same questions without `--no-llm` and check that the answers don't add anything outside the facts.
7. Report: the node counts, which JSON entries you fixed in step 3 and why, and the outputs from step 5.

## Done means

`data/botchan/extracted/*.json` (reviewed) and `data/botchan/botchan.rl` exist, the tests pass, the step 5 checks hold, and everything except `.env` is committed.
