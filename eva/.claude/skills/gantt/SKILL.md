---
name: gantt
description: Draw a project timeline (Gantt chart) as an SVG, and optionally an editable draw.io diagram, in the house design (dark canvas, one bar per phase stepping down the page, dated gridlines, a today line, and under the dates a bulleted list of what each phase covers). Use when asked to make, draw, build, update or redraw a Gantt chart, project timeline, roadmap, phase plan or schedule graphic, usually from Jira epics and their stories, sometimes from a spreadsheet or a list. Maps the phases and their dates, confirms anything uncertain, writes a JSON file and runs the bundled gantt.py to produce the SVG (and .drawio) in documents\images, ready to upload with confluence_upload_attachment. Not for a Microsoft Project file or a resource plan.
---

# Gantt

Turn a project's phases into a timeline in the house design. You do the
thinking (which issue is a phase, what its dates are, what sits under it); the
bundled script does the drawing, so every timeline has the same spacing, type
and gridlines.

- **Script:** `gantt.py`, in this skill's folder (normally
  `H:\Eva\.claude\skills\gantt\gantt.py`). Standard library only.
- **Run it with** the interpreter in `EVA_PYTHON`:
  PowerShell `& $env:EVA_PYTHON "<skill folder>\gantt.py" "<json>"`,
  Bash `"$EVA_PYTHON" "<skill folder>/gantt.py" "<json>"`.
- **Output folder:** `H:\Eva\documents\images` (or `%EVA_DOCUMENTS_DIR%\images`).
  Write the JSON there and the SVG lands beside it. It is the folder
  `confluence_upload_attachment` reads images from.

## 1. Get the data

The chart has **phases** (the bars) and, under each, **items** (the bullets).

- **From Jira** (the usual case): phases are normally the project's epics,
  items their stories. Search results show each issue's dates and epic:
  1. `jira_search_jql` with `project = ABC AND issuetype = Epic ORDER BY
     "Target start"` (add `AND fixVersion = "..."` or a label to narrow it).
     Each result's `dates` line gives `start` and `end` (Jira Plans Target
     start / end) and `due`.
  2. `jira_search_jql` with `"Epic Link" in (ABC-1, ABC-2, ...)` for the
     stories; each result's `belongs` line names its epic. Raise `limit` to
     50, and page with narrower queries if there are more.
  If the user says phases are something else (fix versions from
  `jira_list_versions`, which carry start and release dates; a label; a
  component), use that.
- **From a spreadsheet, a page or a list:** read it as given.
- **An earlier timeline's JSON** in `documents\images`: read it, apply the
  change, redraw. The quickest way to update one.

Read every phase. A timeline that quietly drops one is worse than none.

## 2. Work out each phase's dates

- **start:** Target start. **end:** Target end, else the due date.
- **Missing a date:** never invent one, and never take it from the stories
  without saying so. List the phase as unplaced and ask: the user may give
  the dates, accept the span of its stories' dates (say which), or leave it
  off.
- **Items:** the stories' summaries as Jira has them, in Jira's order unless
  the user wants otherwise. Keep them short: if summaries are long, offer to
  show fewer (the open ones, say) rather than rewrite them.

**Confirm before drawing** when anything was a judgement call: what you took
as the phases, any date you derived, and anything unplaced. One short table
(phase, start, end, item count) plus the unplaced, and ask once. When the data
is clean, say what you mapped and go straight on.

## 3. Write the JSON

Save it as `H:\Eva\documents\images\<Chart name>.json`, where the name is what
the user would call it (`Portal Timeline`). The format:

```json
{
  "title": "Mission Portal",
  "subtitle": "Timeline",
  "as_of": "2026-02-20",
  "theme": "dark",
  "phases": [
    {
      "name": "Research and discovery",
      "start": "2026-01-05",
      "end": "2026-01-18",
      "items": ["Hypothesis", "User research", "Competitive analysis"]
    },
    {"name": "Define", "start": "2026-01-19", "end": "2026-02-01",
     "items": ["Interview", "Survey", "Persona card"]}
  ]
}
```

- Dates are `YYYY-MM-DD`. A phase's bar runs to the end of its `end` day.
- Phases draw top to bottom in the order given: normally by start date.
- `as_of`: the date the data is true at (today, for data you just pulled from
  Jira). `""` prints no date.
- `today`: the today line. Leave it out for today's date, give a date to draw
  it there, or `false` to hide it.
- `ticks`: `auto` (default), `week`, `fortnight`, `month` or `quarter`.
- `start` / `end`: widen the date axis past the phases (never narrow it).
- `theme`: `dark` (house design) or `light` (dark bars on white). Use `light`
  only when asked.

## 4. Draw it

Run the script on the JSON. It writes `<Chart name>.svg` beside it and prints
a summary to stderr: size, phases, items, the date range, the tick unit, and
where the today line fell.

- **A draw.io version:** add `--drawio` when the user wants to edit it in
  draw.io or their Confluence pages use draw.io diagrams. It also writes
  `<Chart name>.drawio`, every bar, line and label its own shape.
- **Output of that name already exists:** the script refuses. Re-run with
  `--overwrite` only when the user asked to redraw that timeline (updating one
  is asking), otherwise pick another name with `-o`.
- **A data error** (exit code 2) names the field. Fix the JSON from the
  source, or ask. Do not paper over it.
- **Notes** in the summary: a today line outside the timeline, bullet lists
  moved right because phases start close together, a name drawn past a bar
  too short to hold it. Pass them on; suggest `ticks` or shorter names only
  if the result reads badly.

## 5. Hand it over

Say where the SVG is and what is on it (phases, the date range, the as-of
date) and list any assumptions from step 2. Then offer the next step rather
than taking it:

- **Replacing a timeline image on a Confluence page:** `confluence_list_attachments`
  for the current image's exact name, then `confluence_upload_attachment` with
  `file` = the SVG's name, `attach_as` = the name on the page and
  `overwrite: true`. Only when asked; if the upload tool is missing,
  Confluence writing is off (`CONFLUENCE_ALLOW_WRITE=true`). Say so.
- **A new image on a page:** upload it (no `overwrite`), then add
  `![](<Chart name.svg>)` with `confluence_update_section` or
  `confluence_append_to_page`.
- **Into a draw.io diagram:** the user does this, because a draw.io diagram
  only refreshes its picture on the page when saved in the draw.io editor.
  Tell them: open the `.drawio` file in Notepad and copy it all; on the page,
  edit (or add) the draw.io diagram; **Extras > Edit Diagram**, replace
  everything in the box, **OK**, then **Save**. Do not upload the `.drawio`
  over a draw.io diagram's attachment: the page would keep the old picture.

## Limits

- **One row per phase.** Past about twelve phases the chart gets tall; offer
  one timeline per release or workstream.
- **Text is wrapped by estimate.** SVG cannot wrap, so the script does, using
  estimated widths: a name may sit a little loose in its bar.
- **Fonts:** Segoe UI and Consolas, on every Windows machine; nothing embedded.
