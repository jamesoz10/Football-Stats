"""Live feeds for the England v Ghana World Cup 2026 match.

Two free sources are wired up:

* :class:`ApiFootballFeed` - API-Football (https://www.api-football.com/).
  Real-time, in-play events (goals, cards, subs) on the free plan. Needs a
  free API key (no credit card) exposed as the ``APIFOOTBALL_KEY`` env var.

* :class:`OpenFootballFeed` - openfootball/worldcup.json. Public-domain JSON,
  no key required. Reliable for fixtures and results but not minute-by-minute
  live, so it is used as a zero-config fallback.

Both return the same lightweight :class:`Match` / :class:`MatchEvent` shapes so
callers don't care which source answered.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import requests

ENGLAND = "England"
GHANA = "Ghana"

# Reference data for the FIFA World Cup 2026 on API-Football.
# League id 1 is the World Cup; the season is the tournament's calendar year.
WORLD_CUP_LEAGUE_ID = 1
WORLD_CUP_SEASON = 2026

OPENFOOTBALL_URL = (
    "https://raw.githubusercontent.com/openfootball/worldcup.json/master/2026/worldcup.json"
)
APIFOOTBALL_BASE = "https://v3.football.api-sports.io"

DEFAULT_TIMEOUT = 20


@dataclass
class MatchEvent:
    """A single in-play event (goal, card, substitution, ...)."""

    minute: Optional[int]
    team: str
    player: Optional[str]
    kind: str  # e.g. "Goal", "Card", "subst"
    detail: str = ""

    def __str__(self) -> str:
        when = f"{self.minute}'" if self.minute is not None else "  "
        bits = [b for b in (self.detail, self.player) if b]
        return f"{when:>4}  {self.team:<10}  {self.kind}: {' - '.join(bits)}".rstrip()


@dataclass
class Match:
    """A normalised view of a single match, source-agnostic."""

    home: str
    away: str
    home_score: Optional[int] = None
    away_score: Optional[int] = None
    status: str = "scheduled"  # "scheduled" | "live" | "finished"
    minute: Optional[int] = None
    kickoff: Optional[str] = None
    venue: Optional[str] = None
    source: str = ""
    events: list[MatchEvent] = field(default_factory=list)

    @property
    def is_live(self) -> bool:
        return self.status == "live"

    @property
    def score_line(self) -> str:
        if self.home_score is None or self.away_score is None:
            return "vs"
        return f"{self.home_score}-{self.away_score}"

    def __str__(self) -> str:
        head = f"{self.home} {self.score_line} {self.away}"
        extra = []
        if self.status == "live" and self.minute is not None:
            extra.append(f"LIVE {self.minute}'")
        elif self.status == "live":
            extra.append("LIVE")
        else:
            extra.append(self.status)
        if self.venue:
            extra.append(self.venue)
        extra.append(f"via {self.source}")
        return f"{head}  [{', '.join(extra)}]"


def _is_england_ghana(team1: str, team2: str) -> bool:
    names = {team1.strip().lower(), team2.strip().lower()}
    return {"england", "ghana"}.issubset(names)


class OpenFootballFeed:
    """No-key fallback backed by openfootball/worldcup.json."""

    source = "openfootball"

    def __init__(self, url: str = OPENFOOTBALL_URL, timeout: int = DEFAULT_TIMEOUT):
        self.url = url
        self.timeout = timeout

    def fetch(self) -> Optional[Match]:
        resp = requests.get(self.url, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        for m in data.get("matches", []):
            t1, t2 = m.get("team1", ""), m.get("team2", "")
            if not _is_england_ghana(t1, t2):
                continue
            score = m.get("score") or {}
            ft = score.get("ft")
            home_score = away_score = None
            status = "scheduled"
            if ft and len(ft) == 2:
                home_score, away_score = ft[0], ft[1]
                status = "finished"
            events: list[MatchEvent] = []
            for side, key in ((t1, "goals1"), (t2, "goals2")):
                for goal in m.get(key, []) or []:
                    minute = goal.get("minute")
                    events.append(
                        MatchEvent(
                            minute=_to_int(minute),
                            team=side,
                            player=goal.get("name"),
                            kind="Goal",
                        )
                    )
            events.sort(key=lambda e: (e.minute is None, e.minute or 0))
            return Match(
                home=t1,
                away=t2,
                home_score=home_score,
                away_score=away_score,
                status=status,
                kickoff=f"{m.get('date', '')} {m.get('time', '')}".strip(),
                venue=m.get("ground"),
                source=self.source,
                events=events,
            )
        return None


class ApiFootballFeed:
    """Real-time feed backed by API-Football (free plan)."""

    source = "api-football"

    def __init__(
        self,
        api_key: str,
        base_url: str = APIFOOTBALL_BASE,
        timeout: int = DEFAULT_TIMEOUT,
    ):
        if not api_key:
            raise ValueError(
                "APIFOOTBALL_KEY is required. Get a free key (no credit card) "
                "at https://www.api-football.com/ and export it as APIFOOTBALL_KEY."
            )
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _get(self, path: str, params: dict) -> dict:
        resp = requests.get(
            f"{self.base_url}{path}",
            headers={"x-apisports-key": self.api_key},
            params=params,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()

    def _find_fixture(self) -> Optional[dict]:
        """Locate the England v Ghana fixture in the World Cup 2026 league."""
        payload = self._get(
            "/fixtures",
            {"league": WORLD_CUP_LEAGUE_ID, "season": WORLD_CUP_SEASON},
        )
        for item in payload.get("response", []):
            teams = item.get("teams", {})
            home = (teams.get("home") or {}).get("name", "")
            away = (teams.get("away") or {}).get("name", "")
            if _is_england_ghana(home, away):
                return item
        return None

    def fetch(self) -> Optional[Match]:
        fixture = self._find_fixture()
        if fixture is None:
            return None

        info = fixture.get("fixture", {})
        teams = fixture.get("teams", {})
        goals = fixture.get("goals", {})
        status = info.get("status", {})
        home = (teams.get("home") or {}).get("name", "England")
        away = (teams.get("away") or {}).get("name", "Ghana")

        short = status.get("short", "")
        live_codes = {"1H", "2H", "HT", "ET", "BT", "P", "LIVE", "INT"}
        if short in live_codes:
            state = "live"
        elif short in {"FT", "AET", "PEN"}:
            state = "finished"
        else:
            state = "scheduled"

        match = Match(
            home=home,
            away=away,
            home_score=goals.get("home"),
            away_score=goals.get("away"),
            status=state,
            minute=status.get("elapsed"),
            kickoff=info.get("date"),
            venue=(info.get("venue") or {}).get("name"),
            source=self.source,
        )

        fixture_id = info.get("id")
        if fixture_id is not None and state in {"live", "finished"}:
            match.events = self._events(fixture_id)
        return match

    def _events(self, fixture_id: int) -> list[MatchEvent]:
        payload = self._get("/fixtures/events", {"fixture": fixture_id})
        events: list[MatchEvent] = []
        for e in payload.get("response", []):
            events.append(
                MatchEvent(
                    minute=_to_int((e.get("time") or {}).get("elapsed")),
                    team=(e.get("team") or {}).get("name", ""),
                    player=(e.get("player") or {}).get("name"),
                    kind=e.get("type", ""),
                    detail=e.get("detail", "") or "",
                )
            )
        events.sort(key=lambda ev: (ev.minute is None, ev.minute or 0))
        return events


def find_england_ghana(api_key: Optional[str] = None) -> Optional[Match]:
    """Return the England v Ghana match from the best available feed.

    Tries API-Football first when an ``api_key`` is supplied (real-time), then
    falls back to the no-key openfootball feed. Network/HTTP errors from the
    primary source are swallowed so the fallback still gets a chance.
    """
    if api_key:
        try:
            match = ApiFootballFeed(api_key).fetch()
            if match is not None:
                return match
        except (requests.RequestException, ValueError):
            pass
    return OpenFootballFeed().fetch()


def _to_int(value) -> Optional[int]:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None
