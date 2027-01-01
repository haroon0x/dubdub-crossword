# Prompts

Simple placeholder prompts. Rewrite them as you like. The loader in
`crossword/prompts.py` fills `$name` placeholders with `string.Template`.

Files and placeholders:

- `creator.md`: `$news_date`, `$policy`, `$memory`, `$news_digest`
- `player.md`: `$persona`, `$favorite_topics`, `$miss_limit`, `$news_date`, `$reading_pack`, `$clues`
- `improver.md`: `$round_no`, `$policy`, `$memory`, `$summary`, `$history`

Usage:

```python
from crossword.prompts import render_prompt

text = render_prompt("creator", news_date="2026-12-30", policy="...", memory="...", news_digest="...")
```
