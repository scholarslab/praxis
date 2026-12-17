#!/usr/bin/env python3
"""Copy session files into a dated output folder for one calendar.

Picks the latest ``calendar_<years>.csv`` in this directory (as written by
``1_generate_calendar.py`` and adjusted in ``calendar_editor.html``), or the
one for the academic year given on the command line, creates
``output/<years>/`` and copies each row's session file from ``sessions/``
into it, renamed to the row's date. For example, the row
``2026-08-25,G-F00.md`` in ``calendar_2026-2027.csv`` produces
``output/2026-2027/2026-08-25.md``, a copy of ``sessions/G-F00.md``.

This is step 4 of 5 in README.md. Afterwards, replace
``../_sessions/<years>/`` with the output folder.

Rules:
    * Rows with a blank session column (dates with no session) are skipped.
    * Rows with a blank date (sessions the editor pushed past the end of a
      semester) are skipped with a warning.
    * A row whose session file is missing from ``sessions/`` is skipped with
      a warning.
    * The year's output folder is deleted and recreated before copying, so
      files from a previous run with different dates don't linger.

Usage (from the ``scripts/`` directory)::

    uv run 2_generate_sessions.py            # latest calendar
    uv run 2_generate_sessions.py 2026       # same as 2026-2027
    uv run 2_generate_sessions.py 2026-2027
"""

import argparse
import csv
import re
import shutil
import sys
from pathlib import Path

#: Directory containing this script; calendar CSVs live here.
SCRIPT_DIR = Path(__file__).resolve().parent
#: Directory holding one markdown file per class session.
SESSIONS_DIR = SCRIPT_DIR / "sessions"
#: Parent directory for the per-calendar output folders.
OUTPUT_DIR = SCRIPT_DIR / "output"
#: Matches calendar filenames and captures the years, e.g. ``"2026-2027"``.
CALENDAR_PATTERN = re.compile(r"calendar_(\d{4}-\d{4})\.csv")


def find_calendars() -> list[tuple[str, Path]]:
    """Find every calendar CSV in the script directory.

    Returns:
        ``(years, path)`` pairs sorted by filename, where ``years`` is the
        part of the name between ``calendar_`` and ``.csv``, e.g.
        ``"2026-2027"``. Files that don't match ``CALENDAR_PATTERN`` are
        ignored.
    """
    calendars = []
    for path in sorted(SCRIPT_DIR.glob("calendar_*.csv")):
        match = CALENDAR_PATTERN.fullmatch(path.name)
        if match:
            calendars.append((match.group(1), path))
    return calendars


def parse_years(value: str) -> str:
    """Normalize an academic year argument to ``"YYYY-YYYY"`` form.

    Args:
        value: Either a single starting year (``"2026"``, meaning
            2026-2027) or a hyphenated pair of consecutive years
            (``"2026-2027"``).

    Returns:
        The years in hyphenated form, e.g. ``"2026-2027"``.

    Raises:
        argparse.ArgumentTypeError: If ``value`` is in neither form, or the
            two years aren't consecutive.
    """
    match = re.fullmatch(r"(\d{4})(?:-(\d{4}))?", value.strip())
    if not match:
        raise argparse.ArgumentTypeError(
            f"invalid year {value!r}: use YYYY or YYYY-YYYY, e.g. 2026 or 2026-2027"
        )
    start = int(match.group(1))
    end = int(match.group(2)) if match.group(2) else start + 1
    if end != start + 1:
        raise argparse.ArgumentTypeError(
            f"invalid year {value!r}: second year must follow the first"
        )
    return f"{start}-{end}"


def copy_sessions(calendar: Path, out_dir: Path) -> int:
    """Copy one calendar's session files into a folder, named by date.

    ``out_dir`` is deleted and recreated first, so it holds only this
    run's files. Rows with a
    blank session are skipped. Rows with a blank date (past the end of a
    semester) or whose session file doesn't exist are skipped with a warning
    on stderr.

    Args:
        calendar: Path to a CSV with ``date`` and ``session`` columns.
        out_dir: Folder to write ``<date>.md`` files into. Any existing
            folder and its contents are deleted.

    Returns:
        The number of files copied.
    """
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)

    copied = 0
    # utf-8-sig also reads files that start with a byte-order mark.
    with calendar.open(newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            day, session = row["date"], row["session"]
            if not session:
                continue
            if not day:
                print(
                    f"Warning: {calendar.name}: {session} has no date, skipped",
                    file=sys.stderr,
                )
                continue
            source = SESSIONS_DIR / session
            if not source.is_file():
                print(
                    f"Warning: {calendar.name} {day}: {session} not found "
                    f"in {SESSIONS_DIR}",
                    file=sys.stderr,
                )
                continue
            shutil.copyfile(source, out_dir / f"{day}.md")
            copied += 1
    return copied


def main() -> None:
    """Copy session files for one calendar CSV into ``output/<years>/``.

    Uses the calendar for the year given on the command line, or the latest
    (highest year) one if none is given.
    """
    parser = argparse.ArgumentParser(
        description="Copy session files into output/<years>/ for one calendar."
    )
    parser.add_argument(
        "year",
        nargs="?",
        type=parse_years,
        help="academic year, as YYYY (e.g. 2026 for 2026-2027) or YYYY-YYYY; "
        "defaults to the latest calendar",
    )
    args = parser.parse_args()

    calendars = dict(find_calendars())
    if not calendars:
        print(f"No calendar_<years>.csv files found in {SCRIPT_DIR}", file=sys.stderr)
        sys.exit(1)

    if args.year:
        years = args.year
        if years not in calendars:
            print(
                f"No calendar_{years}.csv found in {SCRIPT_DIR}; available: "
                f"{', '.join(sorted(calendars))}",
                file=sys.stderr,
            )
            sys.exit(1)
    else:
        years = max(calendars)

    path = calendars[years]
    out_dir = OUTPUT_DIR / years
    count = copy_sessions(path, out_dir)
    noun = "session" if count == 1 else "sessions"
    print(f"Copied {count} {noun} from {path.name} to {out_dir}")


if __name__ == "__main__":
    main()
