#!/usr/bin/env python3
"""Generate a year's class calendar mapping dates to session files.

Reads config.json and the session files in sessions/, then writes
syllabus_<year>-<year+1>.json mapping "MM-DD-YYYY" -> session filename.

Each track (general = G, tech = T) meets once a week on the weekday given
in the config. Session files are assigned in filename order, starting at
the semester start date, until that semester's files run out or the
semester end date is reached. Fall uses the config year; spring uses the
following year.

Breaks and holidays are not handled yet.
"""

import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
CONFIG_PATH = SCRIPT_DIR / "config.json"
SESSIONS_DIR = SCRIPT_DIR / "sessions"

WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
TRACKS = {"general": "G", "tech": "T"}
SEMESTERS = {"fall": "F", "spring": "S"}


def parse_month_day(md: str, year: int) -> date:
    return datetime.strptime(f"{md}-{year}", "%m-%d-%Y").date()


def parse_weekday(schedule: str) -> int:
    """'Wed 13:00' -> 2"""
    return WEEKDAYS[schedule.split()[0][:3].lower()]


def session_files(track_code: str, sem_code: str) -> list[str]:
    prefix = f"{track_code}-{sem_code}"
    return sorted(p.name for p in SESSIONS_DIR.glob(f"{prefix}*.md"))


def schedule_semester(config: dict, semester: str, year: int) -> dict[date, str]:
    start = parse_month_day(config[f"{semester}-startdate"], year)
    end = parse_month_day(config[f"{semester}-enddate"], year)
    calendar: dict[date, str] = {}

    for track, track_code in TRACKS.items():
        weekday = parse_weekday(config[f"{semester}-{track}"])
        files = session_files(track_code, SEMESTERS[semester])

        # First meeting day on or after the semester start.
        day = start + timedelta(days=(weekday - start.weekday()) % 7)
        remaining = list(files)
        while remaining and day <= end:
            calendar[day] = remaining.pop(0)
            day += timedelta(weeks=1)

        if remaining:
            print(
                f"Warning: {semester} {track} ran out of dates; "
                f"{len(remaining)} unscheduled: {', '.join(remaining)}",
                file=sys.stderr,
            )

    return calendar


def main() -> None:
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
