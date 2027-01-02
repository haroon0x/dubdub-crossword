# Viewer

Static, zero-dependency observability viewer for the crossword engine. Editorial ink-on-paper design, system serif and sans fonts, no CDN, works from `file://` and GitHub Pages.

## Open

- `viewer/index.html` (loads `data.js`, `app.js`, `styles.css`)
- `viewer/standalone.html` (single self-contained file, good for sharing)

## Story (default)

The viewer lands on **Story**, a nine-slide walkthrough of the take-home: the brief, the three readers, one round loop, the call budget, what training changes, the five truth layers, how learning is scored, what is built versus stubbed, and how the LLM player differs from a person.

Controls: Previous / Next buttons, the step rail, or Left / Right arrows (Home and End jump to the ends). The masthead run picker and footer stay out of the way on this tab. Content is driven by `data.js` (model, persona specs, dates, target band, module statuses, news cache, sample puzzle), so it updates when the repo does. Open `#overview`, `#grid`, or another tab hash to land there instead.

## Run selector

The selector in the masthead switches between saved runs and experiments. It lists new run folders from `runs/<run_id>/`, legacy views from `runs/loop`, `runs/final`, `runs/ablation`, `submission`, `runs/traces`, and the bundled sample puzzle.

Each run view shows its manifest, config, policy and memory snapshots, puzzles, plays, improvement log, and traces. The sample puzzle stays available as a run even before live runs exist.

## Tabs

- **Story**: default landing tab. Nine-slide presentation deck with step rail, prev/next buttons and arrow-key navigation.
- **Overview**: run facts, counts, puzzle cards, summary, policy and memory snapshots, manifest and file list.
- **Grid**: clickable 9x9 grid, highlighted word, clue lists, answer toggle, word inspector with source link and validator state.
- **Players**: persona switch, replay controls, miss streak, solved letters, attempt timeline, solve matrix, reading access table.
- **Creator**: pipeline stages and raw trace timeline with agent filter.
- **Loop**: score chart against the 5 to 6 target band, round table, improvement log, policy diff, memory.
- **News**: cached articles by date and topic with search and expandable full text.
- **System**: flow, modules, run folder layout and trace event contract.

## Previews

- `viewer/previews/story.png`
- `viewer/previews/overview.png`
- `viewer/previews/grid.png`
- `viewer/previews/players.png`
- `viewer/previews/creator.png`
- `viewer/previews/loop.png`
- `viewer/previews/news.png`

Captured at a 1440 x 900 viewport from the local build with real repo artifacts. `story.png` shows the opening slide of the walkthrough.

## Rebuild data

```bash
python scripts/build_viewer_data.py
```

The builder aggregates:

- run folders under `runs/<run_id>/` via `manifest.json` (config, news, puzzles, plays, improvement log, traces)
- legacy `examples/sample_puzzle.json`, `runs/final/*.json`, `submission/final-*.json`, `runs/loop/round-*/puzzle.json`, `runs/loop/round-*.json`, `runs/ablation`, `runs/traces/*.jsonl`
- `data/news/*.json`
- `runs/loop/round-*/log_entry.json`, policy snapshots and `improvement_log.json`
- `state/policy.json`, `state/memory.md`
- module status by scanning for `NotImplementedError`

It never reads or embeds API keys: only `LLM_MODEL` and the base URL host from `.env` are shown, and the payload is scrubbed before writing.

## Run folder layout

```text
runs/<run_id>/
  manifest.json
  config/
  news/
  puzzles/
  plays/
  improvement_log.json
  traces/
    events.jsonl
    llm_calls.jsonl
```

`RunStore` in `crossword/runs.py` writes these folders and maintains `runs/index.json`.

## Trace event shape

One JSON object per line in a run's `traces/*.jsonl` or legacy `runs/traces/*.jsonl`:

```json
{"ts":"2026-12-30T10:00:00Z","round":1,"agent":"creator","event":"llm_call","purpose":"creator.candidates","model":"@cf/openai/gpt-oss-120b","elapsed_s":14.2,"usage":{"total_tokens":1200},"prompt":"...","response":"..."}
```

`OpenAICompatLLM` logs calls automatically when a trace path or `LLM_TRACE_PATH` is set. `RunHandle.trace()` returns a `TraceLogger` that writes events to `events.jsonl` and LLM calls to `llm_calls.jsonl`, with credential patterns redacted.

## Notes

The viewer is pure HTML, CSS and JS with no external dependencies. When a run has no puzzles, plays, rounds or traces, the relevant view says so and points to the sample puzzle or the next step.
