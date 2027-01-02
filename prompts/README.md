# Prompts

Plain text prompts with `$name` placeholders. Edit them freely, no code change needed.
The loader in `crossword/prompts.py` fills placeholders with `string.Template`.

Files and placeholders:

- `creator.md`: `$news_date`, `$policy`, `$memory`, `$news_digest`
- `player_system.md`: `$persona_label`, `$favorite_topics`, `$miss_limit`, `$news_date`
- `player_user.md`: `$news_date`, `$reading_pack`, `$clues`, `$word_count`
- `improver.md`: `$round_no`, `$policy`, `$memory`, `$summary`, `$history`

Usage:

```python
from crossword.prompts import render_prompt

text = render_prompt("creator", news_date="2026-12-30", policy="...", memory="...", news_digest="...")
```
