#!/usr/bin/env python3
"""Copy session files into dated output folders, one per syllabus.

For every ``syllabus_<years>.csv`` in this directory (as written by
``generate_calendar.py``), creates ``output/<years>/`` and copies each
row's session file from ``sessions/`` into it, renamed to the row's date.
For example, the row ``2026-08-25,G-F00.md`` in ``syllabus_2026-2027.csv``
produces ``output/2026-2027/2026-08-25.md``, a copy of ``sessions/G-F00.md``.

Rules:
    * Rows with a blank session column (dates with no session) are skipped.
    * A row whose session file is missing from ``sessions/`` is skipped with
      a warning.
    * Each output folder is emptied of ``.md`` files before copying, so
      files from a previous run with different dates don't linger.

Usage (from the ``scripts/`` directory)::

    uv run generate_sessions.py
"""

import csv
import re
import shutil
import sys
from pathlib import Path

#: Directory containing this script; syllabus CSVs live here.
SCRIPT_DIR = Path(__file__).resolve().parent
#: Directory holding one markdown file per class session.
SESSIONS_DIR = SCRIPT_DIR / "sessions"
#: Parent directory for the per-syllabus output folders.
OUTPUT_DIR = SCRIPT_DIR / "output"
#: Matches syllabus filenames and captures the years, e.g. ``"2026-2027"``.
SYLLABUS_PATTERN = re.compile(r"syllabus_(\d{4}-\d{4})\.csv")


def find_syllabi() -> list[tuple[str, Path]]:
    """Find every syllabus CSV in the script directory.

    Returns:
        ``(years, path)`` pairs sorted by filename, where ``years`` is the
        part of the name between ``syllabus_`` and ``.csv``, e.g.
        ``"2026-2027"``. Files that don't match ``SYLLABUS_PATTERN`` are
        ignored.
    """
    syllabi = []
    for path in sorted(SCRIPT_DIR.glob("syllabus_*.csv")):
        match = SYLLABUS_PATTERN.fullmatch(path.name)
        if match:
            syllabi.append((match.group(1), path))
    return syllabi


def copy_sessions(syllabus: Path, out_dir: Path) -> int:
    """Copy one syllabus's session files into a folder, named by date.

    Existing ``.md`` files in ``out_dir`` are removed first. Rows with a
    blank session are skipped, and rows whose session file doesn't exist
    are skipped with a warning on stderr.

    Args:
        syllabus: Path to a CSV with ``date`` and ``session`` columns.
        out_dir: Folder to write ``<date>.md`` files into. Created if it
            doesn't exist.

    Returns:
        The number of files copied.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.md"):
        old.unlink()

    copied = 0
    with syllabus.open(newline="") as f:
        for row in csv.DictReader(f):
            day, session = row["date"], row["session"]
            if not session:
                continue
            source = SESSIONS_DIR / session
            if not source.is_file():
                print(
                    f"Warning: {syllabus.name} {day}: {session} not found "
                    f"in {SESSIONS_DIR}",
                    file=sys.stderr,
                )
                continue
            shutil.copyfile(source, out_dir / f"{day}.md")
            copied += 1
    return copied


def main() -> None:
    """Copy session files for every syllabus CSV into ``output/<years>/``."""
    syllabi = find_syllabi()
    if not syllabi:
        print(f"No syllabus_<years>.csv files found in {SCRIPT_DIR}", file=sys.stderr)
        return

    for years, path in syllabi:
        out_dir = OUTPUT_DIR / years
        count = copy_sessions(path, out_dir)
        print(f"Copied {count} sessions from {path.name} to {out_dir}")


if __name__ == "__main__":
    main()
