# dubdub crossword engine

Take-home assignment: "Build a crossword engine that learns."

## Status

Built modules: LLM client, dated news fetch and cache, 9x9 grid packer and numbering, validator wrapper, JSON serialization, prompt loader, trace logger, and a static visual observability viewer.

Stubs left to implement: creator agent, player agent and simulator, improver, and loop/final orchestration.

## Visual observability viewer

Open `viewer/index.html` or the self-contained [viewer/standalone.html](viewer/standalone.html) in any browser. It shows:

- **Overview**: end-to-end architecture flow, what training means here, puzzle cards.
- **Grid & clues**: clickable 9x9 grid, active-word highlight, clue lists, answer toggle, inspector with source link and persona read access, validator result.
- **Players**: step-by-step replay of each persona with miss-streak meter, solved letters revealed on the grid, solve matrix, and the reading-access table (full text versus headline only).
- **Creator & traces**: pipeline stages, placed word cards, and raw LLM prompt/response traces.
- **Learning loop**: score chart against the 5 to 6 target band, round table, policy snapshots, memory.
- **News corpus**: cached articles by date and topic with per-persona read access.
- **Architecture**: module status, symbols, data flow, and trace JSONL contract.

Rebuild the data after new runs or news:

```bash
python scripts/build_viewer_data.py
# rebuilds viewer/data.js and viewer/standalone.html
```

## Layout

```
run.py                      CLI: news, llm, loop, ablation, final, validate
check_puzzle.py             starter validator, unchanged
crossword/                  package: news, grid, llm, io, validate, prompts, trace, types, config, stubs
prompts/                    simple editable prompt templates with $placeholders
scripts/build_viewer_data.py  collects repo artifacts into viewer data
viewer/                     static dashboard (index.html, standalone.html, app.js, styles.css)
examples/                   sample_puzzle.json from the assignment
data/news/                  cached daily news corpora (YYYY-MM-DD.json)
runs/                       loop/final outputs and traces
state/                      evolving policy.json and memory.md
submission/                 final materials
tests/                      unit tests
```

## Run

```bash
cp .env.example .env    # fill LLM_API_KEY, keep LLM_MODEL=@cf/openai/gpt-oss-120b
python run.py llm       # LLM smoke test, logs to runs/traces/llm_calls.jsonl
python run.py news 2026-12-30
python run.py validate examples/sample_puzzle.json
python -m pytest -q tests
python run.py viewer        # same as python scripts/build_viewer_data.py
```

LLM provider: any OpenAI-compatible chat completions API. Local `.env` uses the free Cloudflare Workers AI model `@cf/openai/gpt-oss-120b` for every role. OpenCode's API serves its free models only inside the OpenCode app, and paid models are disabled in the current workspace.

## News pipeline

`news.py` queries Google News RSS with single-keyword date-bounded queries for sports, entertainment and current affairs, keeps only articles published on the requested IST date, resolves Google News links to publisher URLs, fetches the page and extracts article text (JSON-LD `articleBody` or paragraphs), caps two articles per outlet, keeps 8 per topic, and caches `data/news/<date>.json`.

## Training meaning

No model weights are trained or fine-tuned. The creator improves itself by updating its own policy JSON and memory notes after reading play logs. Those updates are fed back into the next creator prompt in context.

## Build order

1. `creator.py`: candidates, filter, grid fit, clue and source assembly.
2. `player.py`: public view, persona reading pack, LLM guesses, miss-streak simulator.
3. `improve.py`: round summary, bounded policy patch, memory and log writers.
4. `loop.py`: 5 training rounds, ablation, final-1..3, submission copy.
5. Run the loop, inspect the viewer and improvement log, run final on unseen days including the day before submission.
