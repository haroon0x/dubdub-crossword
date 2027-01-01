# dubdub crossword engine

Architecture scaffold for the "Build a crossword engine that learns" take-home.

## Status

Symbols and interfaces only. Every core function raises `NotImplementedError` and is marked `TODO`. The CLI, validator wrapper and tests run.

## Architecture map

| Module | Symbols | Role |
| --- | --- | --- |
| `crossword/types.py` | `Persona`, `Topic`, `Direction`, `EvidenceScope`, `Article`, `NewsCorpus`, `CandidateAnswer`, `Word`, `Puzzle`, `Attempt`, `Play`, `PuzzleView`, `RoundSummary`, `PolicyUpdate`, `ImprovementEntry`, `RoundResult`, `FinalResult` | Shared data model |
| `crossword/config.py` | `PERSONA_SPECS`, `TRAINING_DATES`, `FINAL_DATES`, `FINAL_PUZZLE_IDS`, `SEED_POLICY`, target bounds | Static settings |
| `crossword/llm.py` | `LLMClient` protocol, `OpenAICompatLLM`, `extract_json`, `build_default_llm` | LLM access |
| `crossword/news.py` | `NewsSource`, `NewsStore`, `fetch_news`, `load_news`, `build_creator_digest`, `build_reading_pack` | Dated news, cache, persona reading views |
| `crossword/grid.py` | `GridBuilder.build`, `.number`, `.check`, `build_grid`, `validate_puzzle_file` | 9x9 layout and numbering |
| `crossword/creator.py` | `CreatorAgent.propose_candidates`, `.filter_candidates`, `.fit_grid`, `.attach_clues`, `.create`, `render_policy`, `check_policy` | Creator agent |
| `crossword/player.py` | `PlayerAgent.public_view`, `.reading_pack`, `.decide_attempts`, `.play`, `simulate_play` | Three persona players and miss-streak simulation |
| `crossword/improve.py` | `ImproverAgent.summarize`, `.propose_update`, `.apply_update`, `.write_log_entry`, `load_policy`, `save_policy`, `load_memory`, `save_memory`, `append_memory`, `write_improvement_log` | Self-improvement and log |
| `crossword/loop.py` | `SelfImprovementLoop.run`, `.run_round`, `.run_ablation`, `FinalRunner.run`, `.copy_submission` | 5-round loop, ablation, final run |
| `crossword/io.py` | `puzzle_to_dict`, `puzzle_from_dict`, `save_puzzle`, `load_puzzle`, `corpus_to_dict`, `corpus_from_dict` | JSON serialization |
| `run.py` | `news`, `loop`, `ablation`, `final`, `validate` commands | Entry points |

## Layout

```
run.py                 CLI skeleton
check_puzzle.py        starter validator, unchanged
examples/              sample_puzzle.json from the assignment
crossword/             modules and symbols listed above
state/policy.json      seed creator policy
PLAN.md                proposed approach (edit freely)
runs/                  output for loop and final runs
submission/            final materials
tests/                 smoke tests and symbol import test
```

## Run

```
cp .env.example .env   # add OPENCODE_API_KEY
python run.py llm      # LLM smoke test (run.py loads .env automatically)
python run.py validate examples/sample_puzzle.json
python -m pytest -q tests
make test
```

LLM provider: any OpenAI-compatible chat completions API. The local `.env` uses the free Cloudflare Workers AI model `@cf/openai/gpt-oss-120b` for all roles (creator, three personas, improver). It was the most reliable free model in the benchmark, and using one model everywhere keeps testing simple. OpenCode's own API serves free models only inside the OpenCode app, and its paid models are disabled in the current workspace.

Implemented helpers: `llm.py` (OpenAI-compatible client), `io.py` (JSON serialization), `validate.py` (validator wrapper), `prompts.py` + `prompts/` (simple placeholder prompt templates), `run.py` (.env loading and wiring), `Makefile`, `WRITEUP.md` template.

Still stubs for you to build: `news.py`, `grid.py`, `creator.py`, `player.py`, `improve.py`, `loop.py`.

## Build order

1. `llm.py`: backend and JSON parser.
2. `news.py`: dated fetch, cache, digest, reading pack.
3. `grid.py`: packer, numbering, checks.
4. `creator.py`: candidates, grid fit, clue assembly.
5. `player.py`: public view, persona prompt, simulator.
6. `improve.py`: summary, bounded patch, policy/memory/log writers.
7. `loop.py`: storage layout, loop, ablation, final, submission copy.
