# Praxis calendar scripts

TODO: Support scheduling G and T sessions on the same day of the week.

These scripts build each year's Praxis sessions for the website. You start from a folder of session templates and a short config file, and end up with one Markdown file per class date in `_sessions/<years>/`. The year's curriculum page (for example `curriculum/2026-2027.md`) lists those files in date order.

The basic workflow is:

1. **Fill out the config.** The calendar_config.json file contains dates that must be updated every year: semester start/end dates, meeting times, breaks, etc.
2. **Generate a calendar.** `1_generate_calendar.py` assigns the session templates to class dates and writes `calendar_<years>.csv`.
3. **Adjust it by hand.** `calendar_editor.html` lets you drag sessions between dates and save the CSV. Then commit the CSV. Once the calendar has been adjusted by hand, running the calendar generation script again can override it with the default computed values.
4. **Generate the session files.** `2_generate_sessions.py` copies each template to `output/<years>/<date>.md`.
5. **Publish.** Copy (or replace) the `_sessions/<years>` directory with `scripts/output/<years>` and commit.

Jekyll excludes the whole `scripts/` folder (see `_config.yml`), so nothing here is published to the site.

## What's in this folder

| Path | What it is |
|---|---|
| `sessions/` | One Markdown template per session, plus the `X-` placeholders. You edit these. |
| `calendar_config.json` | Step 1: the year, meeting days, semester dates, breaks and holidays. You edit this each year. |
| `1_generate_calendar.py` | Step 2: writes `calendar_<years>.csv`. |
| `calendar_editor.html` | Step 3: the calendar editor. Open it in a browser. |
| `calendar_<years>.csv` | The calendar for one academic year. Commit it. |
| `2_generate_sessions.py` | Step 4: writes `output/<years>/`. |
| `output/` | Generated session files. Ignored by git. |
| `pyproject.toml`, `uv.lock` | The Python version and packages the scripts need. |

## Requirements

- [uv](https://docs.astral.sh/uv/), which runs the Python scripts. It installs the right Python version and the [`holidays`](https://pypi.org/project/holidays/) package the first time you run a script. To install it, run `brew install uv` (with Homebrew, as in the main README), or see [uv's installation guide](https://docs.astral.sh/uv/getting-started/installation/).
- A web browser for the editor. Chrome or Edge works best, because they can save straight to the file you choose. Firefox and Safari work too, but they save by downloading.

Run every command below from this `scripts/` folder:

```sh
cd scripts
```

## Before you start: session templates (`sessions/`)

Each class session is a Markdown file with a `title` in its front matter. The title appears on the curriculum page next to the date.

```markdown
---
title: Plan for the Year
---

First Hour
...
```

The filename tells the scripts where the session goes. For example:

```
G-F00.md            T-F00-codelab01.md
│ │└┴─ number         │ │└┴─ number, then any label
│ └─── semester       │ └─── semester: F (fall) or S (spring)
└───── track          └───── track: G (general) or T (tech)
```

After the Track and Semester codes, the number and labels are only meaningful insofar as their sorting order.

- Within a semester, each track's files are taught in filename order, one per week. By default, numbers are zero-padded (`00`, `01` … `13`) so that filename order is teaching order.
- To add, drop or reorder sessions for every future year, add, delete or renumber the files.
- Three placeholder files fill dates that have no regular session. The scripts never schedule them as sessions:

  | File | Used for |
  |---|---|
  | `X-break.md` | Meeting dates during a break |
  | `X-holiday.md` | Meeting dates on a holiday |
  | `X-praxathon.md` | Spring dates after the last session |

## Step 1: Fill out the config

Update `calendar_config.json` for the new year:

```json
{
    "year": 2026,
    "fall-general": "Wed 13:00",
    "fall-tech": "Tue 10:30",
    "spring-general": "Wed 13:00",
    "spring-tech": "Tue 13:00",
    "fall-startdate": "08-25",
    "fall-enddate": "12-08",
    "spring-startdate": "01-20",
    "spring-enddate": "05-04",
    "breaks": [["10-03", "10-06"], ["11-25", "11-29"], ["03-06", "03-14"], ["12-24", "12-31"]],
    "holidays": ["Labor Day", "Election Day", "Thanksgiving Day", "Martin Luther King Jr. Day"]
}
```

| Key | Meaning |
|---|---|
| `year` | The year the fall semester starts. Spring is the year after. |
| `fall-general`, `fall-tech`, `spring-general`, `spring-tech` | Each track's meeting day, for example `"Wed 13:00"`. Only the day is used; the time is for reference. |
| `fall-startdate`, `fall-enddate`, `spring-startdate`, `spring-enddate` | The first and last day of each semester, as `"MM-DD"`. Both days are included. |
| `breaks` | Ranges with no class, as `["MM-DD", "MM-DD"]`. Both days are included, and a range may cross New Year. |
| `holidays` | Holidays with no class, named as in the [`holidays`](https://pypi.org/project/holidays/) package for the US and Virginia, for example `"Labor Day"`. Each holiday's actual date is used. If the university also closes on another day, such as an observed holiday, add that day as a break. |

## Step 2: Generate the calendar

```sh
uv run 1_generate_calendar.py
```

This writes `calendar_<year>-<year+1>.csv`, for example `calendar_2026-2027.csv`, with one row per class date:

```csv
date,session
2026-08-25,G-F00.md
2026-08-26,T-F00-codelab01.md
...
2027-04-07,
2027-04-13,T-S10-codelab14.md
2027-04-14,X-praxathon.md
```

> [!WARNING]
> If the year's CSV already exists, step 2 asks `calendar_2026-2027.csv already exists. Overwrite it? [y/N]`. Answering `y` replaces it, including any changes you made in the editor. Any other answer leaves the file alone and writes nothing. Commit the CSV after step 3, so you can get your changes back from git if you overwrite it by mistake.

**How dates are assigned:**

- Each track meets once a week on its own day, and its files are assigned in filename order.
- Each semester opens with a general session. If the tech day falls earlier in the first week, the two tracks swap days for that week only.
- On a break or holiday, the date gets `X-break.md` or `X-holiday.md`, and that track's remaining sessions move back a week.
- If one track runs out of sessions before the other, its dates are left blank until the other track finishes, as on `2027-04-07` above.
- After the last session of the semester, the remaining fall dates are left blank, and the remaining spring dates get `X-praxathon.md`.

The full rules are in the docstring at the top of `1_generate_calendar.py`.

**Warnings:**

| Warning | What to do |
|---|---|
| `fall tech ran out of dates; 2 unscheduled: …` | The semester is too short for every session. Remove sessions, shorten breaks, or rearrange them in step 3. |
| `spring has only 6 praxathon sessions (minimum 8)` | Spring has fewer Praxathon dates than intended. Rearrange or remove spring sessions in step 3, or accept it. |
| `Unknown holiday identifier: …` | A name in `holidays` isn't one the `holidays` package knows. Check the spelling. |

## Step 3: Adjust the calendar in the editor

1. Open `calendar_editor.html` in your browser, for example by double-clicking it. It runs entirely in the browser, with no server or internet connection.
2. Click **📂 Open** and choose the year's CSV. You can also paste the CSV's text into the text box.
3. Rearrange the sessions. Each change you make in the tables also updates the CSV text.
4. Click **💾 Save**:
   - **Chrome and Edge** show a save dialog that starts in the opened file's folder and suggests its name. Accept it and confirm overwriting the file.
   - **Firefox and Safari** download the CSV instead. Move it into `scripts/`, replacing the old one.

   You can also click **Copy CSV** and paste the text into the file in your text editor.
5. Commit the CSV, so the adjusted calendar is saved in git:

   ```sh
   git add calendar_2026-2027.csv
   git commit -m "Adjust 2026-2027 calendar"
   ```

### Using the editor

The tables show fall and spring separately. The dates on the left are fixed: you only ever move the session cards between them.

| To… | Do this |
|---|---|
| Move a session | Drag its card. Drop it on the top or bottom half of another card to put it before or after that card, or on an empty slot to fill that slot. Sessions in the way are pushed to later dates. |
| Move several sessions | Select them first, then drag any one of them. Click selects a card, Ctrl-click (⌘-click on a Mac) adds or removes one, and Shift-click selects a range. A selection stays within one semester. |
| Delete a session | Click its **✕**, or select cards and press Delete. The date is left empty. |
| Close a gap | On an empty date, click **↑ Move later sessions up**. Every later session in that semester moves up one date. |
| Undo or redo | **↶ Undo** / **↷ Redo**, or Ctrl+Z (⌘Z), and Ctrl+Shift+Z or Ctrl+Y (⌘⇧Z). |

**Options:**

- **Edit session names** turns the session names into text fields. You can then rename a session, or type a filename into an empty date. While it's ticked, drag cards by their ⠿ handle.
- **Move/delete X sessions** unlocks `X-break.md` and `X-holiday.md`. They are locked by default, and moved sessions flow around them.
- **Leave blank slots on move** changes what happens to the date a session is dragged from:
  - **Unticked** (the default): the later sessions move up to fill it, so the semester keeps the same number of dates.
  - **Ticked**: the date is left empty. Dropping a session just above or below itself also inserts an empty date there, pushing the following sessions down.

  Either way, dropping a session on an empty slot just moves it there and leaves its old date empty.
- **Praxathon sessions** sets the minimum and maximum number of Praxathon dates. It is 7–10 by default.

**Praxathon dates:** `X-praxathon.md` cards behave like empty slots, so you can drop sessions onto them. After every change, the editor places `X-praxathon.md` on the empty dates after spring's last session, in date order, up to the slider's maximum; any later dates stay empty. If spring has fewer than the minimum, a warning appears under the Spring table.

**Sessions past the end of a semester:** if moves push sessions past a semester's last date, they appear in red rows marked "⚠ no date", with a warning under the table. Make room by deleting or moving sessions until those rows disappear. Step 4 skips any session still without a date.

## Step 4: Generate the session files

```sh
uv run 2_generate_sessions.py
```

This reads the newest `calendar_<years>.csv` and copies each row's template from `sessions/` to `output/<years>/<date>.md`. For example, the row `2026-08-25,G-F00.md` becomes `output/2026-2027/2026-08-25.md`, a copy of `sessions/G-F00.md`.

To use another year's calendar, give the year:

```sh
uv run 2_generate_sessions.py 2026        # same as 2026-2027
uv run 2_generate_sessions.py 2026-2027
```

- Dates with no session are skipped, so they don't appear on the site.
- `output/<years>/` is deleted and recreated first, so it holds only this run's files, and files for dates that no longer have a session don't linger.
- It warns about, and skips, any session with no date and any session whose template is missing from `sessions/`.

## Step 5: Publish to the site

Replace the year's folder in `_sessions/` with the new output:

```sh
rm -rf ../_sessions/2026-2027
cp -r output/2026-2027 ../_sessions/
```

Replace the folder rather than copying files into it. The curriculum page lists every file in `_sessions/<years>/`, so a file for a date that has since changed would still appear.

Then preview the site (see the main README), and commit:

```sh
git add ../_sessions/2026-2027
git commit -m "Update 2026-2027 sessions"
```

A new academic year also needs its own curriculum page. Copy last year's page in `curriculum/` and change the years in it, including the `{% if session.path contains '2026-2027' %}` line, which selects that year's sessions.

## Making changes later

- **To change a session's content for this year only**, edit the file in `_sessions/<years>/` directly. Steps 4 and 5 overwrite it, though, so for changes you want to keep, edit the template in `sessions/` and run steps 4 and 5 again.
- **To move sessions after publishing**, open the committed CSV in the editor, make the changes, save and commit it, then run steps 4 and 5 again. Don't run step 2 again: if you let it overwrite the CSV, your adjustments are lost.
