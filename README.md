# Football-Stats

Live feeds for the **England v Ghana** match at the FIFA World Cup 2026.

Two free data sources are wired up, both behind one helper so callers don't
care which one answered:

| Source | Key needed? | Live? | Use |
| --- | --- | --- | --- |
| [API-Football](https://www.api-football.com/) | Free key, no credit card | Yes — in-play goals, cards, subs (~15s) | Primary |
| [openfootball/worldcup.json](https://github.com/openfootball/worldcup.json) | None | Results only, not minute-by-minute | Fallback |

`find_england_ghana()` tries API-Football first when a key is present and
falls back to the no-key openfootball feed otherwise.

## Setup

```bash
pip install -r requirements.txt
```

For real-time data, grab a free API-Football key (no credit card) and add it:

```bash
cp .env.example .env
# edit .env and paste your APIFOOTBALL_KEY
```

Without a key everything still runs on the openfootball fallback.

## Usage

```bash
python -m football_stats           # one-shot snapshot
python -m football_stats --watch   # poll every 30s until full time
```

In Python:

```python
from football_stats import find_england_ghana

match = find_england_ghana(api_key="...")  # api_key optional
print(match)                 # England 1-0 Ghana  [LIVE 67', via api-football]
for event in match.events:
    print(event)             # 67'  England   Goal: Harry Kane
```

## Layout

- `football_stats/feeds.py` — feed clients (`ApiFootballFeed`,
  `OpenFootballFeed`) and the `Match` / `MatchEvent` data shapes.
- `football_stats/__main__.py` — the CLI.
