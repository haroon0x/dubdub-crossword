# Plan: a crossword engine that learns

## What we are building

Two agents and one learning loop:

1. **Creator agent**: turns one day of news into a valid 9x9 crossword with exactly 8 connected words and clues that only use facts from that day.
2. **Player agent**: plays the same puzzle three times, once per persona, using only the day's news as a reading pack. It never sees answers and keeps no memory between puzzles.
3. **Learner**: after each of 5 rounds, reads the three play logs, updates the creator's policy, and the creator makes the next day's puzzle with the new policy. No hand edits between rounds.

The loop runs on 5 days (2026-12-26 to 2026-12-30). The evolved creator then runs untouched on 3 unseen days (2026-12-31, 2027-01-01, 2027-01-02, the day before the 3 January submission) to produce `final-1`, `final-2` and `final-3`.

## News source

- **Google News RSS** with date-bounded queries (`after:` / `before:`), one query per topic bucket: sports, entertainment, current affairs (politics, business, tech). India edition plus world results.
- Each item gives a title, outlet, publication time and a Google News link. The link is resolved to the publisher URL with Google's public article-decoding call, then the article page is fetched.
- Article text is extracted with the standard library (JSON-LD `articleBody` first, then paragraph extraction). Articles whose body cannot be fetched are dropped. Everything is cached in `data/news/YYYY-MM-DD.json` so runs are reproducible offline.
- Dates are converted to IST and filtered to the exact `news_date`. Every word in a puzzle cites one cached article, so `source.published_date` equals the puzzle's `news_date` by construction.

## Creator agent

1. **Candidates**: one LLM call reads a digest of the day's articles (title, source, topic, body for up to about 30 articles) and the current policy. It returns 14 ranked candidate answers with clues, topics, source article ids, evidence scope (`headline` or `body`) and a one-line definition.
2. **Grid packing**: a deterministic backtracking packer fits 8 candidates into a 9x9 grid. Rules: only crossing letters touch, no accidental word runs, all word cells connected, no duplicate answers. It picks the best subset that fits the policy's topic quota, prefers higher-ranked candidates, and maximises crossings and compactness. The packer renumbers words with standard crossword numbering.
3. **Validation**: every puzzle is checked with the bundled `check_puzzle.py` rules before it can be played. Clues are rejected if they contain the answer.
4. **Policy**: the creator's behaviour is driven by `state/policy.json`, a small set of readable knobs: topic quota, answer length range, proper noun limit, clue length, share of headline-grounded clues, clue style and creator notes. `state/memory.md` holds short lessons from earlier rounds. Both are edited only by the improver.

## Player personas

- One LLM call per persona per puzzle. Three separate calls, stateless, no answers in any prompt.
- The player receives:
  - all article headlines, sources and topics for the day;
  - **full article text only for articles in its favourite topics** (sports fan: sport; entertainment fan: entertainment; current affairs fan: politics, business, tech);
  - the clue list (id, length, clue); no source mapping and no solutions.
- The player returns an ordered attempt list: 8 entries, a single-word guess or an empty string. The simulator enforces the miss streak (3 / 4 / 6), stops the play at the limit, and records `gave_up`, `words_solved` and full attempts.
- Target band for every persona: 5 or 6 of 8.

## Self-improvement

- After each round the **improver** (an LLM call plus code checks) reads the puzzle features and all three plays, with per-persona stats: solved, missed, gave-up point, and which words were solved by favourite-topic readers versus headline-only readers.
- It writes a diagnosis, a list of changes, and a bounded patch to policy fields plus short lessons for memory. Code applies only allowed keys and ranges, rejects notes containing that day's answers, bumps the policy version, and saves before/after snapshots.
- The next round's creator prompt includes the new policy and memory. A code-written improvement log records scores, policy diff and changes for every round.
- **Real improvement check**: the same 5 training days are replayed with the frozen round-0 policy (`ablation`), same player, to compare mean solved words and target-band hit rate against the learned creator. This separates learning from day-to-day news difficulty.

## Final run

- `python run.py final` loads the final policy, creates and plays `final-1..3` on the three held-out days, validates every file with `check_puzzle.py`, and copies the submission files into `submission/`.
- One command runs the whole thing: `python run.py all` (news fetch, 5-round loop, final 3 days, validation). `python run.py loop`, `final`, `ablation`, `validate` and `news` are available separately.

## Models, tools and cost

- Python 3 standard library only for the engine, grid, news, validation and viewer. No new dependencies.
- One model for every role: `@cf/openai/gpt-oss-120b` on Cloudflare Workers AI free plan, through a generic OpenAI-compatible HTTP client (`LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`). It was the most reliable free model in a local benchmark. OpenCode's free models are restricted to the OpenCode app and its paid models are disabled in this workspace; NVIDIA NIM `qwen/qwen4-35b-a3b` is the tested fallback.
- Free-tier usage: Cloudflare Workers AI allows 10,000 neurons per day on the free plan. A creator call uses about 120 to 150 neurons and a player call about 32, so the 5-round loop and final run fit comfortably.
- Cost estimate: 0 USD on the free plan. If switched to a paid DeepSeek model, a full run of about 40 calls would cost only a few cents.
- Every LLM call can be logged as JSONL to `runs/traces/` via `LLM_TRACE_PATH`, including prompt, response, latency and token usage. `scripts/build_viewer_data.py` turns run artifacts and traces into the static dashboard in `viewer/`.

## Repo layout

```
dubdub-crossword/
  README.md                 steps to run, design, results
  PLAN.md                   this plan
  check_puzzle.py           bundled validator (unchanged copy)
  run.py                    CLI: news, llm, loop, ablation, final, validate
  crossword/                types, config, llm, trace, news, grid, io, validate, prompts, creator, player, improve, loop
  prompts/                  simple editable prompt templates
  viewer/                   static observability dashboard and generated data
  scripts/                  build_viewer_data.py
  examples/                 sample_puzzle.json from the assignment
  data/news/                cached day corpora
  state/                    evolving policy.json and memory.md
  runs/loop/                round-1..5 puzzles, play logs, snapshots, improvement log
  runs/final/               final-1..3 with plays
  runs/ablation/            frozen-policy replay on the 5 training days
  runs/traces/              JSONL agent and LLM traces
  submission/               final puzzle files, improvement log, write-up
  tests/                    unit tests
```

Built: LLM client, news fetch and cache, grid packer, validator wrapper, serialization, prompts loader, trace logger, viewer. Stubs left: creator, player, improver, loop and final runner.

## Known limits to state in the write-up

- Player is an LLM using world knowledge plus the reading pack, not a human solving a printed grid. It does not see letters revealed by solved crossings, plans all attempts in one call, and treats each clue independently. It also never asks for hints and never skips a word without it counting as a miss.
- News bodies come from public pages; paywalled or blocked outlets are dropped, which biases the corpus toward accessible publishers.
- 5 rounds are few. The ablation and the kept policy snapshots are there to show whether the gain comes from learning.
