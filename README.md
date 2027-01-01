# dubdub crossword engine

Take-home assignment: "Build a crossword engine that learns."

## Status

Built: LLM client, dated news fetch and cache, 9x9 grid packer and numbering, validator wrapper, JSON serialization, prompt loader, trace logger, run store, static viewer, and the viewer data builder.

Stubs left to implement: creator agent, player agent and simulator, improver, and loop/final orchestration.

## Run storage

Every run or experiment writes one self-contained folder under `runs/<run_id>/` and is listed in `runs/index.json`.

```text
runs/<run_id>/
  manifest.json          run_id, kind, name, started_at, finished_at, status,
                         model, base_url_host, git_commit, dates, notes, summary
  config/                config.json, prompts.json, policy_before.json,
                         policy_after.json, memory_before.md, memory_after.md,
                         round-N/ snapshots and log_entry.json
  news/                  copies of the day corpora used (YYYY-MM-DD.json)
  puzzles/               puzzle JSON files
  plays/                 play logs per puzzle
  improvement_log.json   policy update log
  traces/                events.jsonl and llm_calls.jsonl
```

Run ids are sortable and filesystem-safe: `YYYYMMDD-HHMMSS-<kind>-<slug>`, for example `20270101-191500-loop-topic-quota-a1b2`. Kinds are `loop`, `final`, `ablation`, and `experiment`.

`crossword/runs.py` exposes `RunStore`, `RunHandle`, and module helpers (`create_run`, `load_run`, `list_runs`, `finish_run`):

```python
from crossword.runs import RunStore

store = RunStore("runs")
run = store.create("experiment", "prompt tweak", dates=["2026-12-30"])
run.snapshot_state("state", when="before")
run.save_config({"temperature": 0.2})
run.save_policy(policy, when="after")
run.save_memory(memory, when="after")
run.save_news(corpus)                # or run.save_news("data/news/2026-12-30.json")
run.save_puzzle(puzzle)
run.save_plays("round-1", plays)
run.save_round(1, puzzle=puzzle, plays=plays, policy_before=p0, policy_after=p1, log_entry=entry)
run.save_log(entries)                # improvement_log.json
trace = run.trace()                  # traces/events.jsonl + traces/llm_calls.jsonl
trace.event(agent="creator", event="start", round=1, data={"date": "2026-12-30"})
trace.llm_call(agent="creator", purpose="candidates", model=model, system=sys, prompt=p, response=r, elapsed_s=1.2)
run.finish("completed", summary={"mean_solved": 5.3})
```

`TraceLogger` keeps its single-file API (`TraceLogger(path)`), and run loggers scrub credential-like tokens and Bearer headers before writing. Manifests store only the base URL host, never keys.

Legacy paths (`runs/loop/`, `runs/final/`, `runs/ablation/`, `runs/traces/`, `submission/`) still work. The viewer builder reads both layouts. The existing smoke trace is imported as an example run by `python scripts/import_smoke_run.py` (idempotent).

## Viewer

Open `viewer/index.html` or the self-contained `viewer/standalone.html` in any browser. Zero dependencies, no CDN, works from `file://` and GitHub Pages.

Minimal editorial layout with a global run selector at the top. Seven tabs:

- **Overview**: run manifest, counts, puzzles, policy and memory snapshots, files.
- **Grid**: clickable 9x9 grid, highlighted word, clue lists, answer toggle, word inspector with source link and validator state.
- **Players**: persona switch, replay controls, miss streak, solved letters, attempt timeline, solve matrix, reading access.
- **Creator**: pipeline stages and raw trace timeline with agent filter.
- **Loop**: score chart against the 5 to 6 band, round table, improvement log, policy diff, memory.
- **News**: cached articles by date and topic with search and expandable full text.
- **System**: flow, module status, run folder layout, trace contract.

The bundled sample puzzle is always available as a run, even before live runs exist. Rebuild data after new runs or news:

```bash
python scripts/build_viewer_data.py
# rebuilds viewer/data.js and viewer/standalone.html
```

## Layout

```text
run.py                      CLI: news, llm, loop, ablation, final, validate
check_puzzle.py             starter validator, unchanged
crossword/                  package: news, grid, llm, io, validate, prompts, trace, runs, types, config, stubs
prompts/                    editable prompt templates with $placeholders
scripts/build_viewer_data.py  collects repo artifacts into viewer data
scripts/import_smoke_run.py   imports runs/traces/llm_calls.jsonl as an example run
viewer/                     static viewer (index.html, standalone.html, app.js, styles.css)
examples/                   sample_puzzle.json from the assignment
data/news/                  cached daily news corpora (YYYY-MM-DD.json)
runs/                       run folders, index.json, legacy loop/final/traces paths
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

LLM provider: any OpenAI-compatible chat completions API. The local `.env` uses the free Cloudflare Workers AI model `@cf/openai/gpt-oss-120b` for every role. OpenCode's API serves its free models only inside the OpenCode app, and paid models are disabled in the workspace.

## News pipeline

`news.py` queries Google News RSS with single-keyword date-bounded queries for sports, entertainment and current affairs, keeps only articles published on the requested IST date, resolves Google News links to publisher URLs, fetches the page and extracts article text (JSON-LD `articleBody` or paragraphs), caps two articles per outlet, keeps 8 per topic, and caches `data/news/<date>.json`.

## Training meaning

No model weights are trained or fine-tuned. The creator improves itself by updating its own policy JSON and memory notes after reading play logs. Those updates are fed back into the next creator prompt in context.

## Build order

1. `creator.py`: candidates, filter, grid fit, clue and source assembly.
2. `player.py`: public view, persona reading pack, LLM guesses, miss-streak simulator.
3. `improve.py`: round summary, bounded policy patch, memory and log writers.
4. `loop.py`: 5 training rounds, ablation, final-1..3, submission copy, using `RunStore` for artifacts.
5. Run the loop, inspect the viewer and improvement log, run final on unseen days including the day before submission.
