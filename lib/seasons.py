"""Which season, race and year apply on a given day. No Streamlit, no database."""

from datetime import date, timedelta

from lib.config import DATA_START_DATE, SEASONS, Season


def next_race_season(today: date) -> Season | None:
    """Season of the next race (race day included), or None if none is planned."""
    upcoming = [s for s in SEASONS if s.race_date >= today]
    return min(upcoming, key=lambda s: s.race_date) if upcoming else None


def season_for_year(year: int, today: date) -> Season | None:
    """Latest season of `year` that has started by `today`."""
    started = [s for s in SEASONS if s.start.year == year and s.start <= today]
    return max(started, key=lambda s: s.start) if started else None


def season_end(season: Season) -> date:
    """Last day counted: the day before the next season that year, else 31 Dec."""
    later = [
        s.start
        for s in SEASONS
        if s.start > season.start and s.start.year == season.start.year
    ]
    if later:
        return min(later) - timedelta(days=1)
    return date(season.start.year, 12, 31)


def available_years(today: date) -> list[int]:
    """Years with data, newest first."""
    return list(range(today.year, date.fromisoformat(DATA_START_DATE).year - 1, -1))


def week_starts(year: int, today: date) -> list[date]:
    """Mondays of every week touching `year`, up to the current week."""
    monday = date(year, 1, 1) - timedelta(days=date(year, 1, 1).weekday())
    end = min(date(year, 12, 31), today)
    weeks = []
    while monday <= end:
        weeks.append(monday)
        monday += timedelta(weeks=1)
    return weeks
