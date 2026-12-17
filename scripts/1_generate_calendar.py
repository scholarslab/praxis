#!/usr/bin/env python3
"""Generate a year's class calendar mapping dates to session files.

Reads ``calendar_config.json`` and the session files in ``sessions/``, then
writes ``calendar_<year>-<year+1>.csv``, a CSV file with a ``date,session``
header and one row per class date, in date order. Each row gives the date
(formatted ``"YYYY-MM-DD"``) and the name of the session markdown file taught
on that date. If that file already exists, the script asks before
overwriting it, since it may hold changes made in the editor.

This is step 2 of 5 in README.md, after filling out the config. Next,
adjust the calendar in ``calendar_editor.html`` and run
``2_generate_sessions.py``.

Scheduling rules:
    * The class has two tracks, general (files starting with ``G``) and tech
      (files starting with ``T``). Each track meets at most once per week, on
      the weekday given in the config (for example ``"fall-tech": "Tue 10:30"``
      means tech meets on Tuesdays in the fall). Only the weekday is used
      for scheduling; the time is informational.
    * The year has two semesters, fall (``F``) and spring (``S``). Fall dates
      use the config ``year``; spring dates use the following year.
    * Session files are named ``<track>-<semester><NN>...md``, e.g.
      ``T-F00-codelab01.md`` or ``G-S03.md``. Within a semester, each track's
      files are assigned in filename order, one per week, starting on the
      first matching weekday on or after the semester start date.
    * The first session of each semester must be a general session. If the
      first tech meeting day would fall before the first general meeting day,
      the two swap dates for that first week only. If the semester starts
      after the tech weekday has already passed, tech simply begins the
      following week (no swap needed). From the second week on, both tracks
      meet on their normal weekdays.
    * Every meeting date through the semester end gets a row. If the
      semester ends before a track's files are used up, the leftover files
      are reported as a warning.
    * When one track runs out of files before the other, its remaining
      meeting dates get a blank session until the other track also finishes.
      Once both tracks have finished (after the last real session of the
      semester), the fall leaves remaining dates blank while the spring
      fills them with ``X-praxathon.md``. Break and holiday dates always get
      their placeholder file. A warning is printed if the spring has fewer
      than ``MIN_PRAXATHON_SESSIONS`` praxathon dates.
    * Breaks come from the config ``breaks`` list of inclusive
      ``["MM-DD", "MM-DD"]`` ranges. A break date in a month on or after the
      fall start month belongs to the config ``year``; earlier months belong
      to the following year (so a range like ``["12-20", "01-05"]`` works).
      When a track's meeting day falls inside a break, that date is filled
      with ``X-break.md`` and the session that would have been taught is
      pushed to the next week, along with every later session in the track.
    * Holidays come from the config ``holidays`` list of identifiers, which
      are holiday names as used by the ``holidays`` library for the US with
      Virginia state holidays (e.g. ``"Labor Day"``). Each holiday's actual
      date is used, not a shifted "observed" weekday. Observed or
      additional days off must be listed as breaks. A meeting day that lands on a
      holiday is handled like a break day, but gets ``X-holiday.md``. A
      date that is both a holiday and a break day gets ``X-holiday.md``.

Usage (from the ``scripts/`` directory, using uv)::

    uv run 1_generate_calendar.py

uv creates the virtual environment and installs the dependencies listed in
``pyproject.toml`` on first run.

Expected ``calendar_config.json`` keys:
    year (int): Calendar year in which the fall semester begins.
    fall-general, fall-tech, spring-general, spring-tech (str): Meeting
        weekday and time, e.g. ``"Wed 13:00"``.
    fall-startdate, fall-enddate, spring-startdate, spring-enddate (str):
        Semester bounds as ``"MM-DD"``, inclusive.
    breaks (list[list[str]]): Inclusive ``["MM-DD", "MM-DD"]`` ranges with
        no class.
    holidays (list[str]): Holiday identifiers, as named by
        ``holidays.US(subdiv="VA")``, on which no class is held.
"""

import csv
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import holidays

#: Directory containing this script; config and output files live here.
SCRIPT_DIR = Path(__file__).resolve().parent
#: Path to the calendar configuration file.
CONFIG_PATH = SCRIPT_DIR / "calendar_config.json"
#: Directory holding one markdown file per class session.
SESSIONS_DIR = SCRIPT_DIR / "sessions"

#: Three-letter weekday abbreviation -> ``date.weekday()`` value (Mon = 0).
WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
#: Track name as used in config keys -> session filename prefix letter.
TRACKS = {"general": "G", "tech": "T"}
#: Semester name as used in config keys -> session filename semester letter.
SEMESTERS = {"fall": "F", "spring": "S"}
#: Session file placed on a meeting date that falls during a break.
BREAK_FILE = "X-break.md"
#: Session file placed on a meeting date that falls on a holiday. Takes
#: precedence over ``BREAK_FILE`` when a date is both.
HOLIDAY_FILE = "X-holiday.md"
#: Session value (blank) for meeting dates left over after a track runs out
#: of files.
NO_SESSION = ""
#: Session file for spring meeting dates after both tracks have finished.
PRAXATHON_FILE = "X-praxathon.md"
#: Minimum number of spring praxathon dates before a warning is printed.
MIN_PRAXATHON_SESSIONS = 8
#: Country and subdivision whose holidays the config identifiers refer to.
HOLIDAY_COUNTRY = "US"
HOLIDAY_SUBDIV = "VA"


def parse_month_day(md: str, year: int) -> date:
    """Combine a ``"MM-DD"`` string with a year into a date.

    Args:
        md: Month and day formatted as ``"MM-DD"``, e.g. ``"08-25"``.
        year: The four-digit year to attach.

    Returns:
        The corresponding ``datetime.date``.

    Raises:
        ValueError: If ``md`` is not a valid ``"MM-DD"`` date in ``year``.
    """
    return datetime.strptime(f"{md}-{year}", "%m-%d-%Y").date()


def parse_weekday(schedule: str) -> int:
    """Extract the weekday from a meeting schedule string.

    Only the first three letters of the first word are used, so ``"Wed"``,
    ``"wed"`` and ``"Wednesday"`` are all accepted. Any time that follows is
    ignored.

    Args:
        schedule: Meeting schedule such as ``"Wed 13:00"``.

    Returns:
        The weekday as an int compatible with ``date.weekday()``
        (Monday = 0 ... Sunday = 6). For example, ``"Wed 13:00"`` returns 2.

    Raises:
        KeyError: If the weekday abbreviation is not recognized.
    """
    return WEEKDAYS[schedule.split()[0][:3].lower()]


def session_files(track_code: str, sem_code: str) -> list[str]:
    """List the session files for one track and semester, in order.

    Args:
        track_code: Track prefix letter, ``"G"`` (general) or ``"T"`` (tech).
        sem_code: Semester letter, ``"F"`` (fall) or ``"S"`` (spring).

    Returns:
        Filenames (not full paths) in ``SESSIONS_DIR`` matching
        ``<track_code>-<sem_code>*.md``, sorted alphabetically. Because
        session numbers are zero-padded, this is also teaching order.
    """
    prefix = f"{track_code}-{sem_code}"
    return sorted(p.name for p in SESSIONS_DIR.glob(f"{prefix}*.md"))


def meeting_dates(start: date, end: date, weekday: int) -> list[date]:
    """List every date on a given weekday within a date range.

    Args:
        start: First date of the range, inclusive.
        end: Last date of the range, inclusive.
        weekday: Weekday to match, as from ``date.weekday()`` (Monday = 0).

    Returns:
        Dates in ascending order, one per week, starting with the first
        matching weekday on or after ``start``.
    """
    day = start + timedelta(days=(weekday - start.weekday()) % 7)
    dates = []
    while day <= end:
        dates.append(day)
        day += timedelta(weeks=1)
    return dates


def break_days(config: dict) -> set[date]:
    """Expand the config's break ranges into a set of individual dates.

    Each ``"MM-DD"`` is assigned a year by academic-year position: months
    on or after the fall start month use the config ``year``, earlier
    months use ``year + 1``. This lets a single range span New Year.

    Args:
        config: Parsed ``calendar_config.json`` contents. Reads ``year``,
            ``fall-startdate`` and the optional ``breaks`` list.

    Returns:
        Every date that falls within any break, endpoints included.

    Raises:
        ValueError: If a break's end date comes before its start date, or a
            date string is not a valid ``"MM-DD"``.
    """
    year = int(config["year"])
    fall_month = int(config["fall-startdate"].split("-")[0])

    def to_date(md: str) -> date:
        month = int(md.split("-")[0])
        return parse_month_day(md, year if month >= fall_month else year + 1)

    days = set()
    for first, last in config.get("breaks", []):
        day, end = to_date(first), to_date(last)
        if end < day:
            raise ValueError(f"Break {first} to {last} ends before it starts")
        while day <= end:
            days.add(day)
            day += timedelta(days=1)
    return days


def holiday_days(config: dict) -> set[date]:
    """Look up the dates of the config's holidays for the academic year.

    Uses the ``holidays`` library for ``HOLIDAY_COUNTRY`` and
    ``HOLIDAY_SUBDIV`` with ``observed=False``, so each holiday's actual date
    is returned. Both calendar years the academic year touches (``year`` and
    ``year + 1``) are searched.

    Args:
        config: Parsed ``calendar_config.json`` contents. Reads ``year`` and the
            optional ``holidays`` list.

    Returns:
        Every date in ``year`` or ``year + 1`` on which a listed holiday
        falls.

    Raises:
        ValueError: If an identifier does not match any holiday the library
            knows for those years, which usually means a typo.
    """
    year = int(config["year"])
    calendar = holidays.country_holidays(
        HOLIDAY_COUNTRY,
        subdiv=HOLIDAY_SUBDIV,
        years=[year, year + 1],
        observed=False,
    )

    days = set()
    for name in config.get("holidays", []):
        found = calendar.get_named(name, lookup="exact")
        if not found:
            raise ValueError(f"Unknown holiday identifier: {name!r}")
        days.update(found)
    return days


def schedule_semester(
    config: dict,
    semester: str,
    year: int,
    closures: dict[date, str] | None = None,
    after_done: str = NO_SESSION,
) -> dict[date, str]:
    """Assign one semester's session files to class dates.

    Each track meets weekly on its configured weekday between the semester
    start and end dates. If the first tech meeting would come before the
    first general meeting, those two first-week dates are swapped so the
    semester opens with a general session. Session files are then assigned
    to each track's dates in order. A date listed in ``closures`` gets its
    placeholder file instead, and the pending session moves to the track's
    next date.

    Every meeting date through the semester end is filled. Once a track runs
    out of files, its later dates get ``NO_SESSION`` while the other track
    is still teaching, and ``after_done`` once both tracks have finished
    (that is, after the semester's last real session). If the semester ends
    before every file is scheduled, a warning listing the unscheduled files
    is printed to stderr.

    Args:
        config: Parsed ``calendar_config.json`` contents.
        semester: ``"fall"`` or ``"spring"``; selects the config keys and
            session filename letter to use.
        year: Calendar year in which this semester's dates fall.
        closures: Dates on which no class is held, mapped to the
            placeholder file to put there (``BREAK_FILE`` or
            ``HOLIDAY_FILE``). Defaults to no closures.
        after_done: Session value for dates after both tracks have run out
            of files. Defaults to ``NO_SESSION`` (blank).

    Returns:
        A mapping from class date to session filename covering both tracks
        for this semester. Keys are not guaranteed to be in date order.
    """
    start = parse_month_day(config[f"{semester}-startdate"], year)
    end = parse_month_day(config[f"{semester}-enddate"], year)

    dates = {
        track: meeting_dates(start, end, parse_weekday(config[f"{semester}-{track}"]))
        for track in TRACKS
    }

    # The semester must open with a general session. Both first dates fall
    # within the first seven days, so if tech comes first, swap them for
    # that week only; later weeks keep their normal weekdays.
    general, tech = dates["general"], dates["tech"]
    if general and tech and tech[0] < general[0]:
        general[0], tech[0] = tech[0], general[0]

    closures = closures or {}
    calendar: dict[date, str] = {}
    leftover: list[date] = []  # Open dates after a track ran out of files.
    # Date of the semester's last real session. A track that never runs out
    # of files never finishes, so nothing counts as "after both are done".
    last_session = date.min

    for track, track_code in TRACKS.items():
        remaining = session_files(track_code, SEMESTERS[semester])
        for day in dates[track]:
            if day in closures:
                # A closed day holds its placeholder; the session waits a week.
                calendar[day] = closures[day]
            elif remaining:
                calendar[day] = remaining.pop(0)
                last_session = max(last_session, day)
            else:
                leftover.append(day)

        if remaining:
            last_session = date.max
            print(
                f"Warning: {semester} {track} ran out of dates; "
                f"{len(remaining)} unscheduled: {', '.join(remaining)}",
                file=sys.stderr,
            )

    for day in leftover:
        calendar[day] = after_done if day > last_session else NO_SESSION

    return calendar


def confirm_overwrite(path: Path) -> bool:
    """Ask whether to replace an existing file.

    Args:
        path: The file that would be overwritten.

    Returns:
        True only if the user answers yes. Any other answer, end of input
        (such as when input is not a terminal) or Ctrl+C counts as no.
    """
    try:
        answer = input(f"{path.name} already exists. Overwrite it? [y/N] ")
    except (EOFError, KeyboardInterrupt):
        print()
        return False
    return answer.strip().lower() in ("y", "yes")


def main() -> None:
    """Build the full-year calendar and write it to a CSV file.

    Schedules the fall semester in the config ``year`` and the spring
    semester in ``year + 1``, skipping configured breaks and holidays, then
    writes the combined calendar, sorted by date, to
    ``SCRIPT_DIR/calendar_<year>-<year+1>.csv`` with ``date`` and
    ``session`` columns. Dates are written as ``"YYYY-MM-DD"`` strings.

    If the CSV already exists, asks first and exits without writing
    anything unless the user agrees.
    """
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    year = int(config["year"])

    out_path = SCRIPT_DIR / f"calendar_{year}-{year + 1}.csv"
    if out_path.exists() and not confirm_overwrite(out_path):
        sys.exit(f"Cancelled; {out_path.name} was not changed.")

    # Holidays are added last so they win on dates that are also breaks.
    closures = {day: BREAK_FILE for day in break_days(config)}
    closures.update({day: HOLIDAY_FILE for day in holiday_days(config)})

    calendar = {}
    calendar.update(schedule_semester(config, "fall", year, closures))
    spring = schedule_semester(config, "spring", year + 1, closures, PRAXATHON_FILE)
    calendar.update(spring)

    praxathons = sum(1 for f in spring.values() if f == PRAXATHON_FILE)
    if praxathons < MIN_PRAXATHON_SESSIONS:
        print(
            f"Warning: spring has only {praxathons} praxathon sessions "
            f"(minimum {MIN_PRAXATHON_SESSIONS})",
            file=sys.stderr,
        )

    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["date", "session"])
        for day, session in sorted(calendar.items()):
            writer.writerow([day.isoformat(), session])
    print(f"Wrote {len(calendar)} dates to {out_path}")


if __name__ == "__main__":
    main()
