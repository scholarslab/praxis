#!/usr/bin/env python3
"""Generate a year's class calendar mapping dates to session files.

Reads ``config.json`` and the session files in ``sessions/``, then writes
``syllabus_<year>-<year+1>.json``, a JSON object that maps each class date
(formatted ``"MM-DD-YYYY"``) to the name of the session markdown file taught
on that date.

Scheduling rules:
    * The class has two tracks, general (files starting with ``G``) and tech
      (files starting with ``T``). Each track meets at most once per week, on
      the weekday given in the config (for example ``"fall-tech": "Tue 10:30"``
      means tech meets on Tuesdays in the fall). Times are currently ignored.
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
    * Scheduling stops when a track runs out of files or the semester end
      date is reached. Any files left over are reported as a warning.
    * Breaks and holidays are not handled yet.

Usage:
    python3 generate_calendar.py

Expected ``config.json`` keys:
    year (int): Calendar year in which the fall semester begins.
    fall-general, fall-tech, spring-general, spring-tech (str): Meeting
        weekday and time, e.g. ``"Wed 13:00"``.
    fall-startdate, fall-enddate, spring-startdate, spring-enddate (str):
        Semester bounds as ``"MM-DD"``, inclusive.
    breaks (list[list[str]]): ``["MM-DD", "MM-DD"]`` ranges (not used yet).
"""

import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

#: Directory containing this script; config and output files live here.
SCRIPT_DIR = Path(__file__).resolve().parent
#: Path to the syllabus configuration file.
CONFIG_PATH = SCRIPT_DIR / "config.json"
#: Directory holding one markdown file per class session.
SESSIONS_DIR = SCRIPT_DIR / "sessions"

#: Three-letter weekday abbreviation -> ``date.weekday()`` value (Mon = 0).
WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
#: Track name as used in config keys -> session filename prefix letter.
TRACKS = {"general": "G", "tech": "T"}
#: Semester name as used in config keys -> session filename semester letter.
SEMESTERS = {"fall": "F", "spring": "S"}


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


def schedule_semester(config: dict, semester: str, year: int) -> dict[date, str]:
    """Assign one semester's session files to class dates.

    Each track meets weekly on its configured weekday between the semester
    start and end dates. If the first tech meeting would come before the
    first general meeting, those two first-week dates are swapped so the
    semester opens with a general session. Session files are then assigned
    to each track's dates in order until the files or the dates run out. If
    the semester ends before every file is scheduled, a warning listing the
    unscheduled files is printed to stderr.

    Args:
        config: Parsed ``config.json`` contents.
        semester: ``"fall"`` or ``"spring"``; selects the config keys and
            session filename letter to use.
        year: Calendar year in which this semester's dates fall.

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

    calendar: dict[date, str] = {}
    for track, track_code in TRACKS.items():
        files = session_files(track_code, SEMESTERS[semester])
        calendar.update(zip(dates[track], files))

        unscheduled = files[len(dates[track]):]
        if unscheduled:
            print(
                f"Warning: {semester} {track} ran out of dates; "
                f"{len(unscheduled)} unscheduled: {', '.join(unscheduled)}",
                file=sys.stderr,
            )

    return calendar


def main() -> None:
    """Build the full-year calendar and write it to a JSON file.

    Schedules the fall semester in the config ``year`` and the spring
    semester in ``year + 1``, then writes the combined calendar, sorted by
    date, to ``SCRIPT_DIR/syllabus_<year>-<year+1>.json``. Dates are written
    as ``"MM-DD-YYYY"`` strings.
    """
    config = json.loads(CONFIG_PATH.read_text())
    year = int(config["year"])

    calendar = {}
    calendar.update(schedule_semester(config, "fall", year))
    calendar.update(schedule_semester(config, "spring", year + 1))

    output = {d.strftime("%m-%d-%Y"): f for d, f in sorted(calendar.items())}
    out_path = SCRIPT_DIR / f"syllabus_{year}-{year + 1}.json"
    out_path.write_text(json.dumps(output, indent=4) + "\n")
    print(f"Wrote {len(output)} sessions to {out_path}")


if __name__ == "__main__":
    main()
