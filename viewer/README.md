# Viewer

Static visual observability dashboard for the crossword engine.

## Open

- `viewer/index.html` (loads `data.js`, `app.js`, `styles.css`)
- `viewer/standalone.html` (single self-contained file, good for sharing)

## Screenshots

- `viewer/previews/overview.png`
- `viewer/previews/grid.png`
- `viewer/previews/players.png`
- `viewer/previews/news.png`

## Rebuild data

```bash
python scripts/build_viewer_data.py
```

The builder collects:

- `examples/sample_puzzle.json`
- `runs/final/*.json`, `submission/final-*.json`, `runs/loop/round-*/puzzle.json`
- `data/news/*.json`
- `runs/loop/round-*/log_entry.json`, `policy_before.json`, `policy_after.json`, `improvement_log.json`
- `runs/traces/*.jsonl` and `runs/loop/**/*.jsonl`
- `state/policy.json`, `state/memory.md`
- module status by scanning for `NotImplementedError`

It never embeds API keys. Only `LLM_MODEL` and the base URL host are shown.

## Trace event shape

One JSON object per line in `runs/traces/*.jsonl`:

```json
{"ts":"2026-12-30T10:00:00Z","round":1,"agent":"creator","event":"llm_call","purpose":"creator.candidates","model":"@cf/openai/gpt-oss-120b","elapsed_s":14.2,"usage":{"total_tokens":1200},"prompt":"...","response":"..."}
```

`OpenAICompatLLM` logs calls automatically when `LLM_TRACE_PATH` is set.

## Notes

The viewer is pure HTML, CSS and JS with no external dependencies. If a run has no plays or rounds yet, the relevant tab says so instead of inventing data.
