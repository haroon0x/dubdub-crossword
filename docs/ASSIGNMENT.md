# Build a crossword engine that learns

Assignment for AI Engineer (Intern - Content Engine) at dubdub.

Source PDF: `dubdub_AI_intern_assignment_crossword_engine.pdf`. Transcribed here for repo context and easy reference.

## Task

Build two agents: the creator agent makes news crosswords, and the player agent plays them. The creator must improve itself automatically using only how the player plays. You do not step in between rounds.

New to crosswords? Words cross each other in a grid and share letters, and each word has a clue.

### 1. Self-improving creator agent

Turns one day's news into a crossword:

- 9x9 grid
- Exactly 8 words, all connected
- Every clue and answer comes from that day's news

### 2. Player agent

Plays each puzzle as three personas. All three play the same puzzle.

| Persona | Reads full articles on | Everything else | Gives up after |
| --- | --- | --- | --- |
| Sports fan | Cricket, football, other sports | Headlines only | 3 misses in a row |
| Entertainment fan | Films, music, celebrities | Headlines only | 4 misses in a row |
| Current affairs fan | Politics, business, tech | Headlines only | 6 misses in a row |

The player has no memory between puzzles, never changes, and never sees the answers.

Target: each persona solves 5 or 6 of the 8 words. Fewer means the puzzle is too hard; more means it is too easy.

### 3. The self-improvement loop

Run 5 rounds, each on a different day's news. After each round, the creator must do the following on its own:

1. Read how each persona played.
2. Work out what to change.
3. Update itself and create the next puzzle.

One command should run all 5 rounds. Do not edit prompts, code or settings by hand between rounds.

### 4. The final run

Run your final creator on 3 days of news it has not seen, including the day before you submit. These are the 3 puzzles you send.

## What they will look at

- How your creator works, and how it improves itself
- Which tools, models and algorithms you chose, and why
- Whether the improvement is real
- Whether they would enjoy playing the puzzles
- Where your player is unlike a real person

## What to send

Email supan@godubdub.com from the address you applied with. Use this exact subject, with your own name:

`Crossword Assignment - Your Full Name`

Include:

1. **Code**: a repo link to your final version, with steps to run it.
2. **3 puzzle files**: one JSON file for each puzzle from the final run, including how each persona played.
3. **Improvement log**: written by your code, with one entry per round showing how many words each persona solved and what the creator changed.
4. **One page**: your key choices, what you rejected, what the creator learned, whether it improved, and where your player is unlike a real person.

## Puzzle file format

Two starter files came with the assignment. `sample_puzzle.json` is a complete example (also copied at `examples/sample_puzzle.json`), and `check_puzzle.py` checks files against the format. Run `python check_puzzle.py your_puzzle.json` on every file before sending. Files that fail are not reviewed.

### Sample shape

```json
{
  "puzzle_id": "final-1",
  "news_date": "2026-12-30",
  "grid": [
    "T#####W##",
    "R#####I##",
    "ALBUM#C##",
    "I#U#E#K#M",
    "L#D#D#E#E",
    "E#G#ACTOR",
    "R#E#L###G",
    "##T#####E",
    "###SINGER"
  ],
  "words": [
    {
      "id": "1D",
      "direction": "down",
      "row": 1,
      "col": 1,
      "answer": "TRAILER",
      "clue": "Two-minute preview that broke a one-day viewing record",
      "topic": "entertainment",
      "source": {
        "title": "Space drama trailer breaks one-day viewing record",
        "url": "https://example.com/news/space-drama-trailer",
        "published_date": "2026-12-30"
      }
    }
  ],
  "plays": [
    {
      "persona": "sports_fan",
      "attempts": [
        {"word": "2D", "guess": "WICKET"},
        {"word": "5D", "guess": "MEDAL"},
        {"word": "1D", "guess": "TRAILER"},
        {"word": "3A", "guess": "ALBUM"},
        {"word": "7A", "guess": "ACTOR"},
        {"word": "8A", "guess": ""},
        {"word": "4D", "guess": ""},
        {"word": "6D", "guess": ""}
      ],
      "gave_up": true,
      "words_solved": 5
    }
  ]
}
```

The sample in the brief is shortened; the complete version has 8 words and 3 plays. In that made-up sample, the remaining attempts after the first five empty or wrong guesses reach the 3-miss limit and the play ends with `gave_up: true`.

### Field meanings

| Field | Meaning |
| --- | --- |
| `puzzle_id` | `final-1`, `final-2` or `final-3` |
| `news_date` | The day the news comes from |
| `grid` | 9 rows of 9 characters; `#` is an empty cell |
| `id` | Standard crossword number plus A (across) or D (down) |
| `row`, `col` | Where the word starts, counting from 1 at the top left |
| `answer` | Capital letters A-Z only, at least 3 letters |
| `topic` | `sports`, `entertainment`, `current_affairs` or `other` |
| `published_date` | Must match the puzzle's `news_date` |
| `persona` | `sports_fan`, `entertainment_fan` or `current_affairs_fan` |
| `guess` | Leave empty if the player has no answer; it counts as a miss |
| `gave_up` | `true` if the persona reached its miss limit |

## Validator rules enforced by `check_puzzle.py`

- Grid: 9 strings of 9 characters, only A-Z and `#`.
- Exactly 8 words with unique ids and unique answers.
- Standard numbering: scan cells top-left to bottom-right; every cell that starts an across or down run gets the next number; id is that number plus A or D.
- Grid runs must match the listed words by id, direction, row, col and answer.
- All word cells must be connected (4-neighbour).
- Every answer is at least 3 letters and its clue must not contain the answer (letters-only, case-insensitive substring check).
- `news_date` is a valid ISO date; source URL starts with `http`; source `published_date` equals `news_date`.
- Plays: exactly one per persona.
- Within a play: correct guess adds the word to solved and resets the miss streak to 0; wrong, non-matching or empty guess increments the streak. Once streak reaches the persona limit (3, 4, 6) no further attempts are allowed. `gave_up` must equal the final streak reaching the limit. `words_solved` must equal the number of distinct correct words.
